"""Headless sessions (slow: each starts gnome-shell)."""
import hashlib
import subprocess
import threading
from pathlib import Path

import pytest

from tt.detect import measure
from tt.session import Session
from tt.theme import ThemeRef

pytestmark = [pytest.mark.slow, pytest.mark.session]
THEME = ThemeRef.installed('Catppuccin-Rosewater-Dark-MB')
HOME = Path.home()


def corner_pixels(img, rect, corner='left'):
    x0, y0, x1, _ = rect
    box = (x0, y0, x0 + 90, y0 + 40) if corner == 'left' else (x1 - 90, y0, x1, y0 + 40)
    return img.crop(box).tobytes()


def test_ready_and_no_overview(tmp_path):
    with Session(THEME) as s:
        img = s.screenshot(tmp_path / 'empty.png')
        px = img.convert('RGB').load()
        w, h = img.size
        magenta = sum(1 for x in range(0, w, 10) for y in range(0, h, 10) if px[x, y] == (255, 0, 255))
        assert magenta > 0.8 * (w // 10) * (h // 10)


def test_nautilus_focus_and_rect(tmp_path):
    with Session(THEME) as s:
        win = s.launch(['nautilus', '--new-window', str(s.run.root / 'tmp/work')], env={'GDK_BACKEND': 'wayland'})
        assert win.focus
        x, y, w, h = win.rect
        assert abs(x - 40) <= 2 and abs(y - 40) <= 2 and abs(w - 1100) <= 2 and abs(h - 760) <= 2
        img, rect = s.shot(win, tmp_path / 'n.png')
        assert measure(img, rect, 'left', 3).status == 'measured'


def test_backdrop_toggles_focus(tmp_path):
    with Session(THEME) as s:
        win = s.launch(['nautilus', '--new-window', str(s.run.root / 'tmp/work')], env={'GDK_BACKEND': 'wayland'})
        img_a, rect = s.shot(win, tmp_path / 'a.png')
        s.backdrop(True)
        s.assert_focus(win, False)
        img_b, rect_b = s.shot(win, tmp_path / 'b.png')
        assert corner_pixels(img_a, rect) != corner_pixels(img_b, rect_b)
        s.backdrop(False)
        s.assert_focus(win, True)


def test_layout_switch_live_gtk4(tmp_path):
    with Session(THEME) as s:
        win = s.launch(['nautilus', '--new-window', str(s.run.root / 'tmp/work')], env={'GDK_BACKEND': 'wayland'})
        s.set_layout('right')
        img, rect = s.shot(win, tmp_path / 'r.png')
        assert measure(img, rect, 'right', 3).status == 'measured'


def test_parallel_sessions_isolated():
    roots, errors = [], []

    def one():
        try:
            with Session(THEME) as s:
                roots.append((s.run.root, s.display))
        except Exception as e:      # noqa: BLE001 - collected and asserted below
            errors.append(e)

    ts = [threading.Thread(target=one) for _ in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert not errors, errors
    assert len({r for r, _ in roots}) == 2 and len({d for _, d in roots}) == 2


def leftovers():
    units = subprocess.run(['systemctl', '--user', 'list-units', '--plain', '--no-legend', 'themetest-*'],
                           capture_output=True, text=True).stdout.strip()
    shells = subprocess.run(['pgrep', '-f', 'gnome-shell --headless'], capture_output=True, text=True,
                            timeout=20).stdout.strip()
    return units, shells


def test_no_leftover_processes():
    with Session(THEME) as s:
        s.launch(['gedit', '--new-window', '--standalone'], env={'GDK_BACKEND': 'wayland'})
    assert leftovers() == ('', '')


WATCHED = [
    # not watched: ~/.local/share/gnome-shell/application_state, which the real shell rewrites on
    # every app focus change of the user's own session (it changed during runs that started no
    # app outside the test sessions' fake HOME)
    '.local/share/recently-used.xbel',
    '.local/share/gnome-shell/session.gvdb', '.local/share/keyrings',
    '.config/FreeTube', '.config/Bitwarden', '.config/vesktop', '.config/chromium',
    '.config/BraveSoftware', '.config/net.imput.helium', '.cache/com.bitwarden.desktop',
    '.config/gtk-3.0', '.config/gtk-4.0', '.local/share/nautilus', '.local/share/gedit',
]


# watched dirs that the user's own running apps write to by themselves: skipped while they run
OWNERS = {'.config/chromium': '^/usr/lib/chromium/chromium', '.config/BraveSoftware': '^/opt/brave-bin/brave',
          '.config/net.imput.helium': '^/opt/helium-browser-bin/helium', '.config/FreeTube': 'freetube-git/app.asar',
          '.config/Bitwarden': '^/opt/Bitwarden/bitwarden', '.cache/com.bitwarden.desktop': '^/opt/Bitwarden/bitwarden',
          '.config/vesktop': 'vesktop', '.local/share/gedit': '^gedit|^/usr/bin/gedit',
          '.local/share/nautilus': '^/usr/bin/nautilus|^nautilus'}


def real_session_pids(pattern):
    """pids matching pattern outside the themetest scopes (Electron makes /proc/<pid>/environ
    unreadable, the cgroup is always readable)"""
    out = subprocess.run(['pgrep', '-f', pattern], capture_output=True, text=True, timeout=20).stdout.split()
    real = []
    for pid in out:
        try:
            if 'themetest-' not in open(f'/proc/{pid}/cgroup').read():
                real.append(pid)
        except OSError:
            pass
    return real


def running_owners():
    return {rel for rel, pattern in OWNERS.items() if real_session_pids(pattern)}


# keys the user's own session rewrites while they type (us/gr switching): not a leak
DCONF_VOLATILE = ('mru-sources=',)


def dconf_content():
    """the real dconf database as text, minus DCONF_VOLATILE (the db file itself also changes
    when the user switches keyboard layout)"""
    dump = subprocess.run(['dconf', 'dump', '/'], capture_output=True, text=True, timeout=20).stdout
    return '\n'.join(l for l in dump.splitlines() if not l.startswith(DCONF_VOLATILE))


def snapshot(skip=()):
    out = {'dconf': hashlib.sha256(dconf_content().encode()).hexdigest()}
    for rel in WATCHED:
        if rel in skip:
            continue
        p = HOME / rel
        files = [p] if p.is_file() else sorted(q for q in p.rglob('*') if q.is_file()) if p.is_dir() else []
        for f in files:
            try:
                st = f.stat()
                out[str(f)] = (st.st_mtime_ns, st.st_size,
                               hashlib.sha256(f.read_bytes()).hexdigest() if st.st_size < 4 << 20 else '')
            except OSError:
                pass
    return out


def test_real_session_untouched(tmp_path):
    skip = running_owners()
    if skip:
        import warnings
        warnings.warn(f'not watched, in use by the real session: {sorted(skip)}')
    before = snapshot(skip)
    with Session(THEME) as s:
        for argv in (['nautilus', '--new-window', str(s.run.root / 'tmp/work')],
                     ['gedit', '--new-window', '--standalone'],
                     ['gnome-text-editor', '--new-window', '--standalone'],
                     ['chromium', f'--user-data-dir={s.run.root}/profile-chromium', '--password-store=basic',
                      '--no-first-run', '--no-default-browser-check', '--gtk-version=4', '--ozone-platform=wayland',
                      'about:blank'],
                     ['bitwarden', '--password-store=basic', '--gtk-version=4', '--ozone-platform=wayland'],
                     ['freetube', '--password-store=basic', '--ozone-platform=wayland']):
            win = s.launch(argv, env={'GDK_BACKEND': 'wayland'})
            s.close(win)
    # owners are checked before the session only: right after it, pgrep can block on its exiting
    # processes' /proc entries
    after = snapshot(skip)
    changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    assert changed == []
