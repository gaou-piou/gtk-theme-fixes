"""The apps themetest measures, one or more per kind of window decoration.

Kinds follow the code paths the fixes care about: native GTK4/libadwaita and GTK3 headerbars,
GTK3 windows without a headerbar (default decoration, a `dialog` in LXAppearance), Electron
(Chromium's kDefault frame: `headerbar.default-decoration.titlebar`), FreeTube's Electron 42
(legacy ClientFrameViewLinux), Chromium browsers (kBrowser frame: `headerbar.header-bar.titlebar`),
the same two under --gtk-version=3, and X11 windows decorated by mutter-x11-frames.
The flags that change geometry are given here; the user's *-flags.conf files are not used.
"""
import functools
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

KINDS = ('gtk4', 'gtk3', 'gtk3-dd', 'electron', 'electron-legacy', 'electron-gtk3', 'browser', 'browser-gtk3',
         'x11-frame')
BROWSER_FLAGS = ('--user-data-dir={profile}', '--password-store=basic', '--no-first-run',
                 '--no-default-browser-check', '--disable-background-networking', '--gtk-version={gtk}',
                 '--ozone-platform=wayland', 'about:blank')
ELECTRON_FLAGS = ('--password-store=basic', '--gtk-version={gtk}', '--ozone-platform=wayland')
GTK = {'GDK_BACKEND': 'wayland'}
# no default-browser dialog over the window
_EPIPHANY = ('sh', '-c', 'gsettings set org.gnome.Epiphany ask-for-default false; '
             'exec epiphany --new-window about:blank')
CHOOSER = Path(__file__).resolve().parent / '_chooser.py'
TABGEOM = Path(__file__).resolve().parent / '_tabgeom.py'


def _seed_sourcegit(home):
    # with no preference file SourceGit draws its own frame; the system frame is mutter's X11 frame
    p = Path(home) / '.config/SourceGit/preference.json'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text('{"UseSystemWindowFrame": true}\n')


def _seed_bookmarks(home):
    # enough bookmarks that Nautilus' sidebar scrolls: its top/bottom undershoot is what is looked at
    home = Path(home)
    lines = []
    for i in range(30):
        d = home / f'Folder{i:02d}'
        d.mkdir(parents=True, exist_ok=True)
        lines.append(f'file://{d} Folder{i:02d}')
    p = home / '.config/gtk-3.0/bookmarks'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text('\n'.join(lines) + '\n')


def _seed_work_bookmark(home):
    # the folder Nautilus opens is a bookmark: its sidebar row is the selected one (the notch cut
    # into the row's right side)
    home = Path(home)
    work = home.parent / 'tmp/work'
    work.mkdir(parents=True, exist_ok=True)
    p = home / '.config/gtk-3.0/bookmarks'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f'file://{work} Work\n')


def _new_tab(session, win, mods=(0xffe3, 0xffe1)):
    """Ctrl+Shift+T (Ctrl+T with mods=(Control_L,)): a second tab, so the tab bar with its close
    buttons shows"""
    for kv in mods:                           # Control_L, Shift_L down
        session.call('keydown', keyval=kv, pressed=True)
    session.call('key', keys=[0x74])          # t
    for kv in reversed(mods):
        session.call('keydown', keyval=kv, pressed=False)
    time.sleep(2.0)
    if os.environ.get('TT_BLACKBOX_HOVER'):
        # the active tab's close button: 100px from the window's right edge, 24px down (Fluent)
        x, y, w, h = win.rect
        session.call('move', x=x + w // 2, y=y + h // 2)
        time.sleep(1.0)
        session.call('key', keys=[0xff1b])
        session.call('move', x=x + w - 100, y=y + 24)
        time.sleep(1.0)


def _nautilus_new_tab(session, win):
    """Nautilus: Ctrl+T, three times (one key press alone was lost in most themes, focused window or
    not, 2026-11-19); two or three tabs show the same bar"""
    for _ in range(3):
        time.sleep(1.5)
        _new_tab(session, win, (0xffe3,))


def _hover(session, win):
    """TT_HOVER="dx,dy": leave the pointer there, relative to the window (a negative dx counts from
    its right edge), to see a hover state"""
    dx, dy = (int(v) for v in os.environ.get('TT_HOVER', '0,0').split(','))
    x, y, w, h = win.rect
    session.call('move', x=x + w // 2, y=y + h // 2)   # first motion: hot corner, Escape closes it
    time.sleep(1.0)
    session.call('key', keys=[0xff1b])
    time.sleep(0.5)
    session.call('move', x=x + (w + dx if dx < 0 else dx), y=y + dy)
    time.sleep(1.0)
    session.call('move', x=x + (w + dx if dx < 0 else dx) + 1, y=y + dy)   # Chromium repaints on the second motion
    time.sleep(1.0)


def _scroll_sidebar(session, win):
    """scroll the sidebar down a little: its top undershoot shows"""
    x, y, w, h = win.rect
    # the first pointer motion of the session lands the pointer from the top-left corner: the hot
    # corner opens the overview, Escape closes it again
    session.call('move', x=x + 130, y=y + 190)
    time.sleep(1.0)
    session.call('key', keys=[0xff1b])
    time.sleep(1.0)
    session.call('move', x=x + 130, y=y + 200)   # a new motion: the overview took the pointer focus
    time.sleep(0.5)
    for _ in range(5):
        session.call('scroll', dy=60.0)
        time.sleep(0.1)
    time.sleep(1.0)
    session.call('move', x=x + w - 20, y=y + h - 20)   # off the sidebar: no hover state on a row


@dataclass(frozen=True)
class AppSpec:
    name: str
    kind: str
    cmd: tuple
    env: dict = field(default_factory=dict, hash=False)
    x11: bool = False
    primary: bool = False
    wait: float = 3.0
    settle: float = 20.0
    nbuttons: int = 3
    wm_class: str | None = None
    gtk: int = 4
    seed: object = field(default=None, hash=False, compare=False)
    # after(session, win): drive the app into the state to measure once its window is up
    after: object = field(default=None, hash=False, compare=False)
    # tags of our own, e.g. 'fix:blackbox-tabs' for an app that guards one fix
    extra_tags: frozenset = frozenset()
    # the app's own binary when cmd starts something else (a launcher script)
    binary: str | None = None
    # which Chromium frame the app draws its window buttons with: its own titlebar
    # (FrameType::kDefault: headerbar.default-decoration.titlebar) or the browsers' header bar
    # (FrameType::kBrowser: headerbar.header-bar.titlebar, which Electron 42's ClientFrameViewLinux
    # adds its own padding to). Meaningful for the Chromium-based kinds only.
    frame: str = 'default-decoration'

    @property
    def tags(self):
        t = {self.kind, self.name, *self.extra_tags}
        if self.gtk == 3 and self.kind.endswith('-gtk3'):
            t.add('gtk-version-3')
        return frozenset(t)

    def argv(self, profile, work):
        return [a.format(profile=profile, work=work, gtk=self.gtk) for a in self.cmd]

    def version(self):
        return _version(self.binary or self.cmd[0])

    def installed(self):
        return shutil.which(self.binary or self.cmd[0]) is not None


def _real_binary(cmd):
    """The binary a launcher ends up running: follows `exec X` / `electronNN app.asar` in shell
    wrappers (freetube -> electron42, vesktop -> /usr/lib/vesktop/vesktop)."""
    path = shutil.which(cmd)
    if not path:
        return None, []
    extra = []
    try:
        head = open(path, 'rb').read(4096)
    except OSError:
        return path, extra
    if head.startswith(b'#!'):
        text = head.decode(errors='replace')
        m = re.search(r'^\s*(?:exec\s+)?(electron\d+)\b', text, re.M)
        if m:
            extra.append(m.group(1))
        m = re.search(r'^\s*exec\s+"?(/[^"\s]+)', text, re.M)
        if m and Path(m.group(1)).exists():
            return m.group(1), extra
    return path, extra


@functools.cache
def _version(cmd):
    path, extra = _real_binary(cmd)
    if not path:
        return 'missing'
    parts = []
    owner = subprocess.run(['pacman', '-Qo', '-q', path], capture_output=True, text=True).stdout.strip()
    if owner:
        parts.append(subprocess.run(['pacman', '-Q', owner], capture_output=True, text=True).stdout.strip())
    for pkg in extra:
        parts.append(subprocess.run(['pacman', '-Q', pkg], capture_output=True, text=True).stdout.strip())
    # Electron bundled into the app binary (Bitwarden, Vesktop)
    real = Path(path).resolve()
    for binary in (real, real.with_name(real.name + '-app')):
        if binary.is_file() and binary.stat().st_size > 50 << 20:
            out = subprocess.run(['grep', '-a', '-o', '-m1', '-E', r'Electron/[0-9]+\.[0-9]+\.[0-9]+', str(binary)],
                                 capture_output=True, text=True).stdout.split()
            if out:
                parts.append(out[0])
                break
    return ' '.join(p for p in parts if p) or path


def _browser(name, binary, primary=False):
    return [AppSpec(name, 'browser', (binary, *BROWSER_FLAGS), primary=primary, wait=4, frame='header-bar'),
            AppSpec(name + '@gtk3', 'browser-gtk3', (binary, *BROWSER_FLAGS), primary=primary, wait=4, gtk=3,
                    frame='header-bar')]


def _electron(name, binary, kind, primary=False):
    # Electron 42 (ClientFrameViewLinux) adds the browsers' header bar padding to its own: its
    # buttons come from the same nodes as theirs
    frame = 'header-bar' if kind == 'electron-legacy' else 'default-decoration'
    return [AppSpec(name, kind, (binary, *ELECTRON_FLAGS), primary=primary, wait=5, frame=frame),
            AppSpec(name + '@gtk3', 'electron-gtk3', (binary, *ELECTRON_FLAGS), primary=primary, wait=5, gtk=3,
                    frame=frame)]


APPS = [
    AppSpec('nautilus', 'gtk4', ('nautilus', '--new-window', '{work}'), env=GTK, primary=True),
    # the portal's Open dialog: Nautilus' file chooser, a window of Nautilus' own process
    # the same with a sidebar that scrolls (30 bookmarks): the undershoot shadow at its top edge
    AppSpec('nautilus-scroll', 'gtk4', ('nautilus', '--new-window', '{work}'), env=GTK, binary='nautilus',
            seed=_seed_bookmarks, after=_scroll_sidebar),
    AppSpec('nautilus-sel', 'gtk4', ('nautilus', '--new-window', '{work}'), env=GTK, binary='nautilus',
            seed=_seed_work_bookmark),
    # TT_HOVER="dx,dy": a hover state (the path bar's menu button, relic, 2026-11-18)
    AppSpec('nautilus-hover', 'gtk4', ('nautilus', '--new-window', '{work}'), env=GTK, binary='nautilus',
            after=_hover),
    # with a second tab (Ctrl+T): the gaps around the tabs (user report 2026-11-19, 0 above and below)
    AppSpec('nautilus-tabs', 'gtk4', ('nautilus', '--new-window', '{work}'), env=GTK, binary='nautilus', wait=5,
            after=_nautilus_new_tab),
    # a Nautilus-like tab bar that writes its geometry to /tmp/tabgeom/<theme>.json (2026-11-19)
    AppSpec('tabgeom', 'gtk4', ('python3', '-I', str(TABGEOM)), env=GTK, binary='python3'),
    AppSpec('nautilus-chooser', 'gtk4', ('python3', '-I', str(CHOOSER), '{work}'), env=GTK, primary=True,
            wm_class='org.gnome.Nautilus', binary='nautilus'),
    # GNOME Web: its header bar (address entry, icon buttons) sits in a `fullscreenbox`, like Ptyxis'
    AppSpec('epiphany', 'gtk4', _EPIPHANY, env={**GTK, 'GTK_A11Y': 'none'}, wait=8),
    # primary: its header bar sits in a `fullscreenbox` of its own, as GNOME Web's (2026-12-27)
    AppSpec('text-editor', 'gtk4', ('gnome-text-editor', '--new-window', '--standalone'), env=GTK, primary=True),
    # libadwaita's AdwToolbarView: its top bar is meant to be flat (Adwaita: `toolbarview > .top-bar
    # headerbar { box-shadow: none }`), the app the user saw a line in (2026-10-26)
    AppSpec('gnome-extensions', 'gtk4', ('gnome-extensions-app',), env=GTK, wait=4),
    # an extension's settings: Shell's own Adw.PreferencesWindow around the extension's pages (the user
    # saw oval window buttons in Lavanda's mac build, 2026-11-10)
    AppSpec('extension-prefs', 'gtk4', ('gnome-extensions', 'prefs', 'just-perfection-desktop@just-perfection'),
            env=GTK, wait=8, binary='gnome-extensions', nbuttons=1),
    # Black Box (GTK4, its own headerbar widgets): the user saw the buttons clipped in MacTahoe (2026-11-11)
    AppSpec('blackbox', 'gtk4', ('blackbox-terminal',), env=GTK, wait=4),
    # with a second tab (the tab bar shown): the user saw oval tab close buttons in Fluent (2026-11-17)
    AppSpec('blackbox-tabs', 'gtk4', ('blackbox-terminal',), env=GTK, wait=4, binary='blackbox-terminal',
            after=_new_tab, extra_tags=frozenset({'fix:blackbox-tabs'})),
    # Ptyxis with a second tab: the collapsed tab bar under the headerbar (2026-11-19)
    AppSpec('ptyxis-tabs', 'gtk4', ('ptyxis', '--new-window'), env=GTK, wait=4, binary='ptyxis',
            after=_new_tab),
    AppSpec('gedit', 'gtk3', ('gedit', '--new-window', '--standalone'), env=GTK, primary=True),
    # a GTK3 headerbar full of image buttons (new tab, split, search, menu): the user saw them
    # taller than wide in the relic themes (2026-10-29)
    AppSpec('tilix', 'gtk3', ('tilix', '--new-process'), env=GTK, wait=4),
    # Marker (GTK3, split headerbar + WebKit preview): "something goes outside the window" (2026-11-18)
    AppSpec('marker', 'gtk3', ('marker',), env=GTK, wait=5),
    AppSpec('lxappearance', 'gtk3-dd', ('lxappearance',), env=GTK, primary=True),
    *_electron('bitwarden', 'bitwarden', 'electron', primary=True),
    # Electron 45 with its own frame (titleBarStyle default): oval window buttons in Fluent (2026-10-31)
    *_electron('muster-agent', '/opt/muster-agent/muster-agent', 'electron'),
    AppSpec('vesktop', 'electron', ('vesktop', *ELECTRON_FLAGS), wait=5, nbuttons=2),
    *_electron('freetube', 'freetube', 'electron-legacy', primary=True),
    *_browser('chromium', 'chromium', primary=True),
    # a Chrome window without a tab strip (--app, like an undocked DevTools): the browsers' header bar
    # nodes in a shorter top area, which scales the buttons down when the button box is taller than it
    # (Colloid and Orchis mac: 34px and 36px, the circles touched, 2026-11-24)
    AppSpec('chrome-app', 'browser', ('google-chrome-stable', *BROWSER_FLAGS[:-1],
                                      '--app=data:text/html,<title>app</title>'),
            wait=4, frame='header-bar', extra_tags=frozenset({'fix:chrome-app'})),
    *_browser('helium', 'helium-browser', primary=True),
    *_browser('brave', 'brave'),
    *_browser('chrome', 'google-chrome-stable'),
    AppSpec('sourcegit', 'x11-frame', ('sourcegit',), x11=True, primary=True, wait=5, seed=_seed_sourcegit),
]


def by_name(name):
    for a in APPS:
        if a.name == name:
            return a
    raise KeyError(name)
