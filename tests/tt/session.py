"""A headless gnome-shell for one theme, in the isolated environment of env.RunDir.

    systemd-run --user --scope (MemoryMax) -> env -i <whitelist> -> dbus-run-session -> _inner.py

The scope is stopped on exit, which takes every process with it (Chromium zygotes, Electron
helpers, Xwayland, dconf-service). _inner.py owns the shell and talks to the themetest-helper
extension; this side sends it requests over a Unix socket.
"""
import json
import os
import secrets
import socket
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from .env import LAYOUTS, RunDir, Settings

INNER = Path(__file__).resolve().parent / '_inner.py'
HELPER_WINDOW = Path(__file__).resolve().parent / '_helper_window.py'
# where the app under test and the helper window go (virtual monitor 1400x900)
APP_RECT = (40, 40, 1100, 760)
HELPER_RECT = (1180, 760, 200, 100)
HEADER_H = 70


class SessionError(RuntimeError):
    pass


class StateError(SessionError):
    pass


@dataclass
class AppWindow:
    id: int
    pid: int
    wm_class: str
    rect: tuple
    focus: bool


def _memory_max():
    try:
        total = int(open('/proc/meminfo').read().split()[1]) // (1 << 20)   # GiB
    except (OSError, ValueError, IndexError):
        total = 8
    return '6G' if total >= 24 else '3G'


class Session:
    def __init__(self, theme, x11=False, layout='left', settings=None):
        self.theme = theme
        self.x11 = x11
        self.layout = layout
        self.run = RunDir(theme, settings or Settings(), layout)
        self.display = f'wl-tt-{os.getpid()}-{secrets.token_hex(2)}'
        self.unit = f'themetest-{self.run.id}'
        self._helper = None
        self._sock = None

    # -- lifecycle -----------------------------------------------------------------------------

    def __enter__(self):
        self.run.__enter__()
        try:
            self._start()
        except BaseException:
            self._stop()
            raise
        return self

    def __exit__(self, *exc):
        self._stop()
        return False

    def _start(self):
        keyfile = self.run.root / 'dconf.ini'
        keyfile.write_text(self.run.dconf_keyfile())
        sock = self.run.runtime / 'tt.sock'
        env = self.run.env()
        cmd = ['systemd-run', '--user', '--scope', '--quiet', f'--unit={self.unit}',
               '-p', f'MemoryMax={_memory_max()}', '--',
               'env', '-i', *[f'{k}={v}' for k, v in env.items()],
               'dbus-run-session', '--', 'python3', '-I', str(INNER), str(sock), str(keyfile), self.display,
               '1' if self.x11 else '0']
        log = open(self.run.root / 'session.log', 'w')
        self._proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        deadline = time.time() + 60
        while time.time() < deadline:
            if self._proc.poll() is not None:
                raise SessionError(f'session exited ({self._proc.returncode}), see {self.run.root}/session.log, '
                                   f'{self.run.root}/logs/gnome-shell.log')
            if sock.exists():
                try:
                    s = socket.socket(socket.AF_UNIX)
                    s.connect(str(sock))
                    self._sock = s
                    self._f = s.makefile('rw')
                    self.call('ping')
                    return
                except OSError:
                    pass
            time.sleep(0.2)
        raise SessionError('session not ready after 60 s')

    def _stop(self):
        if self._sock:
            try:
                self._sock.settimeout(15)
                self._f.write(json.dumps({'op': 'quit'}) + '\n')
                self._f.flush()
                self._f.readline()
            except OSError:
                pass
            self._sock.close()
            self._sock = None
        if getattr(self, '_proc', None):
            try:
                self._proc.wait(15)
            except subprocess.TimeoutExpired:
                pass
        subprocess.run(['systemctl', '--user', 'stop', f'{self.unit}.scope'], capture_output=True)
        # a scope stopped by signal ends up 'failed' and stays listed: forget it
        subprocess.run(['systemctl', '--user', 'reset-failed', f'{self.unit}.scope'], capture_output=True)
        if getattr(self, '_proc', None):
            try:
                self._proc.wait(10)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self.run.__exit__(None, None, None)

    def call(self, op, **kw):
        self._f.write(json.dumps({'op': op, **kw}) + '\n')
        self._f.flush()
        line = self._f.readline()
        if not line:
            raise SessionError(f'session closed during {op}')
        r = json.loads(line)
        if not r['ok']:
            raise SessionError(f'{op}: {r["error"]}')
        return r.get('result')

    # -- windows -------------------------------------------------------------------------------

    def windows(self):
        return self.call('windows')

    def _window(self, id_):
        for w in self.windows():
            if w['id'] == id_:
                return AppWindow(w['id'], w['pid'], w['wm_class'], tuple(w['rect']), w['focus'])
        raise StateError(f'window {id_} is gone')

    def screenshot(self, path):
        path = Path(path)
        for attempt in range(2):
            if self.call('shot', path=str(path)) and path.exists() and path.stat().st_size > 0:
                return Image.open(path).convert('RGB')
            time.sleep(0.5)
        raise SessionError(f'empty screenshot {path}')

    def shot(self, win, path):
        """(screenshot, frame rect as x0, y0, x1, y1) of an app window."""
        win = self._window(win.id)
        img = self.screenshot(path)
        x, y, w, h = win.rect
        return img, (x, y, x + w, y + h)

    def _header(self, win):
        tmp = self.run.tmp / 'settle.png'
        img, (x0, y0, x1, _) = self.shot(win, tmp)
        return img.crop((x0, y0, x1, y0 + HEADER_H)).tobytes()

    def _settle(self, win, timeout):
        """Wait until the window's header is the same in 3 screenshots 0.5 s apart."""
        deadline = time.time() + timeout
        last, same = None, 0
        while time.time() < deadline:
            h = self._header(win)
            same = same + 1 if h == last else 0
            if same >= 2:
                return
            last = h
            time.sleep(0.5)
        raise StateError(f'header of {win.wm_class or win.id} not stable after {timeout} s')

    def _candidates(self, before, pid, argv, wm_class):
        group = set(self.call('children', pid=pid)) | {pid}
        new = [w for w in self.windows() if w['id'] not in before
               and (w['title'] != 'themetest-helper') != (argv[-1] == str(HELPER_WINDOW))]
        return [w for w in new if w['pid'] in group or (wm_class and w['wm_class'] == wm_class)] or new

    def _pick(self, before, pid, argv, wm_class, deadline):
        """(the biggest of the app's windows, all their ids), once they stay the same for two looks
        0.5 s apart"""
        last = None
        while time.time() < deadline:
            mine = self._candidates(before, pid, argv, wm_class)
            seen = sorted((w['id'], tuple(w['rect'])) for w in mine) or None
            if seen and seen == last:
                return max(mine, key=lambda w: w['rect'][2] * w['rect'][3]), {w['id'] for w in mine}
            last = seen
            time.sleep(0.5)
        return None, set()

    def launch(self, argv, env=None, x11=False, wait=5.0, settle=15.0, wm_class=None, rect=APP_RECT):
        """Start an app, pick its window, place it, focus it, wait for a stable header.

        No fixed wait: the window is picked once the app's windows stay the same for two looks 0.5 s
        apart, and picked again when it goes away or a bigger window of the app comes after it (a
        splash, as Vesktop's); `wait` only lengthens the timeout.
        """
        before = {w['id'] for w in self.windows()}
        pid = self.call('launch', argv=list(argv), env=env or {}, x11=x11, cwd=str(self.run.root / 'tmp/work'))
        deadline = time.time() + wait + max(settle, 10)
        while True:
            win, seen = self._pick(before, pid, argv, wm_class, deadline)
            if not win:
                raise StateError(f'no window from {argv[0]} after {wait + max(settle, 10):.0f} s')
            app = AppWindow(win['id'], pid, win['wm_class'], tuple(win['rect']), win['focus'])
            try:
                self.call('place', id=app.id, rect=list(rect))
                self.call('activate', id=app.id)
                time.sleep(0.5)
                self._settle(app, settle)
            except SessionError:
                if any(w['id'] == app.id for w in self.windows()):
                    raise
            now = self._candidates(before, pid, argv, wm_class)
            area = win['rect'][2] * win['rect'][3]
            if any(w['id'] == app.id for w in now) and not any(
                    w['id'] not in seen and w['rect'][2] * w['rect'][3] > area for w in now):
                break
            before.add(app.id)
        # an app can restore its own size right after it maps (Nautilus): place it again
        for _ in range(3):
            if all(abs(a - b) <= 2 for a, b in zip(self._window(app.id).rect, rect)):
                break
            self.call('place', id=app.id, rect=list(rect))
            time.sleep(0.5)
            self._settle(app, settle)
        self.assert_focus(app, True)
        return self._with_pid(app.id, pid)

    def _with_pid(self, id_, pid):
        w = self._window(id_)
        w.pid = pid
        return w

    def close(self, win):
        self.call('kill', pid=win.pid)
        deadline = time.time() + 10
        while time.time() < deadline and any(w['id'] == win.id for w in self.windows()):
            time.sleep(0.3)

    def assert_focus(self, win, expected):
        deadline = time.time() + 5
        while time.time() < deadline:
            if self._window(win.id).focus == expected:
                return
            if expected:
                self.call('activate', id=win.id)
            time.sleep(0.3)
        raise StateError(f'{win.wm_class or win.id}: focus is not {expected}')

    # -- state changes ---------------------------------------------------------------------------

    def set_layout(self, side, wins=()):
        old = LAYOUTS[self.layout]
        self.layout = side
        self.call('gsettings', schema='org.gnome.desktop.wm.preferences', key='button-layout',
                  value=LAYOUTS[side])
        # GTK apps without a settings daemon (X11 clients: mutter-x11-frames) read it from settings.ini
        for gtk in ('gtk-3.0', 'gtk-4.0'):
            p = self.run.root / 'home/.config' / gtk / 'settings.ini'
            p.write_text(p.read_text().replace(old, LAYOUTS[side]))

        time.sleep(1)
        for w in wins:
            self._settle(w, 10)

    def backdrop(self, on, app=None):
        """on: focus the helper window (started once and kept for the session); off: focus `app`
        again (or the first other window)."""
        if on and not self._helper:
            self._helper = self.launch(['python3', '-I', str(HELPER_WINDOW)], env={'GDK_BACKEND': 'wayland'},
                                       wait=1, settle=10, rect=HELPER_RECT)
        elif on:
            self.call('activate', id=self._helper.id)
        else:
            for w in self.windows():
                if (w['id'] == app.id) if app else w['id'] != getattr(self._helper, 'id', None):
                    self.call('activate', id=w['id'])
                    break
        time.sleep(0.5)
