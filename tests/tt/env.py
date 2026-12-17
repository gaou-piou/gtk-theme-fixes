"""The isolated environment every session and probe runs in.

Nothing reaches the real session: a fake HOME with private XDG dirs and runtime dir, an
environment built from a whitelist (no DISPLAY, WAYLAND_DISPLAY, session bus, GTK_*/GDK_*), and a
generated dconf database instead of a copy of the user's. The theme is installed as
`tt-<name>` in a private XDG_DATA_DIRS entry and linked from ~/.config/gtk-4.0 the way our
themes install themselves, so GTK3, GTK4 and Chromium load it at the same priorities.
"""
import os
import secrets
import shutil
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

TESTS = Path(__file__).resolve().parent.parent
EXTENSION = TESTS / 'extension' / 'themetest-helper@local'
CACHE = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache') / 'themetest'
REAL_HOME = Path.home()

ENV_WHITELIST = ('PATH', 'LANG', 'LANGUAGE', 'USER', 'LOGNAME', 'SHELL')
LAYOUTS = {'left': 'close,minimize,maximize:appmenu', 'right': 'appmenu:maximize,minimize,close'}
# read-only links from the fake HOME: fonts and icons the apps need
HOME_LINKS = ('.local/share/fonts', '.fonts', '.local/share/icons', '.icons')


@dataclass(frozen=True)
class Settings:
    """Everything in the session that changes geometry, pinned so both machines measure alike."""
    font: str = 'Inter Variable 11'
    text_scaling: float = 1.0
    hinting: str = 'slight'
    antialiasing: str = 'grayscale'
    rgba: str = 'rgb'
    # pinned, not the user's (decision 2026-10-23): the icon theme gives Chromium its window-button
    # glyphs, and a new desktop icon theme must not move the baselines; the cursor moves nothing
    icon_theme: str = os.environ.get('TT_ICON_THEME', 'Tela-circle-dracula-dark')
    cursor_theme: str = 'Adwaita'
    cursor_size: int = 24

    def as_env_record(self):
        return asdict(self)


class RunDir:
    """<cache>/runs/<ts>-<id>/ with home/, tmp/work, share/ (+ a short runtime/TMPDIR dir); removed on
    exit except the logs/ and whatever the caller wrote next to them."""

    def __init__(self, theme, settings=None, layout='left', root=None):
        self.theme = theme
        self.settings = settings or Settings()
        self.layout = layout
        self.id = time.strftime('%Y%m%d-%H%M%S-') + secrets.token_hex(3)
        self.root = Path(root) if root else CACHE / 'runs' / self.id
        # runtime dir and TMPDIR hold sockets (Chromium's SingletonSocket, our tt.sock), whose paths
        # must stay under 108 bytes: a short private dir in the real runtime dir
        self.short = Path(os.environ.get('XDG_RUNTIME_DIR') or '/tmp') / 'tt' / secrets.token_hex(3)

    @property
    def theme_name(self):
        return 'tt-' + self.theme.name

    def __enter__(self):
        home = self.root / 'home'
        for d in ('home/.config', 'home/.local/share', 'home/.local/state', 'home/.cache', 'tmp/work',
                  'share/themes'):
            (self.root / d).mkdir(parents=True, exist_ok=True)
        for d in (self.runtime, self.tmp):
            d.mkdir(mode=0o700, parents=True, exist_ok=True)
            d.chmod(0o700)
        for rel in HOME_LINKS:
            src = REAL_HOME / rel
            if src.exists():
                dst = home / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.symlink_to(src)
        self._install_theme()
        self._write_settings()
        ext = home / '.local/share/gnome-shell/extensions' / EXTENSION.name
        shutil.copytree(EXTENSION, ext)
        for e in filter(None, os.environ.get('TT_EXTRA_EXT', '').split(',')):
            # an absolute path = an extension under development (its uuid is the directory's name)
            src = e if e.startswith('/') else '/usr/share/gnome-shell/extensions/' + e
            shutil.copytree(src, home / '.local/share/gnome-shell/extensions' / os.path.basename(src))
        return self

    @property
    def runtime(self):
        return self.short / 'r'

    @property
    def tmp(self):
        return self.short / 't'

    def __exit__(self, *exc):
        logs = self.root / 'logs'
        logs.mkdir(exist_ok=True)
        for f in self.tmp.glob('*.log'):
            shutil.copy(f, logs / f.name)
        for d in ('home', 'tmp', 'share'):
            shutil.rmtree(self.root / d, ignore_errors=True)
        shutil.rmtree(self.short, ignore_errors=True)
        return False

    def _install_theme(self):
        dst = self.root / 'share/themes' / self.theme_name
        dst.mkdir(parents=True, exist_ok=True)
        for gtk, d in (('gtk-3.0', self.theme.gtk3_dir), ('gtk-4.0', self.theme.gtk4_dir)):
            if d:
                (dst / gtk).symlink_to(Path(d).resolve())
        cfg4 = self.root / 'home/.config/gtk-4.0'
        cfg4.mkdir(parents=True, exist_ok=True)
        if self.theme.gtk4_dir:
            # everything, as the themes' own --libadwaita install does: the CSS refers to its
            # images relative to ~/.config/gtk-4.0 (assets/, MacTahoe's windows-assets/)
            for entry in sorted((dst / 'gtk-4.0').iterdir()):
                if not (cfg4 / entry.name).exists():
                    (cfg4 / entry.name).symlink_to(entry)

    def _write_settings(self):
        s = self.settings
        body = (f'[Settings]\ngtk-theme-name={self.theme_name}\ngtk-icon-theme-name={s.icon_theme}\n'
                f'gtk-cursor-theme-name={s.cursor_theme}\ngtk-cursor-theme-size={s.cursor_size}\n'
                f'gtk-font-name={s.font}\ngtk-application-prefer-dark-theme={int(self.theme.dark)}\n'
                f'gtk-xft-antialias=1\ngtk-xft-hinting=1\ngtk-xft-hintstyle=hint{s.hinting}\n'
                f'gtk-xft-rgba=none\ngtk-decoration-layout={LAYOUTS[self.layout]}\n')
        for gtk in ('gtk-3.0', 'gtk-4.0'):
            d = self.root / 'home/.config' / gtk
            d.mkdir(parents=True, exist_ok=True)
            (d / 'settings.ini').write_text(body)

    def env(self, extra=None):
        home = self.root / 'home'
        env = {k: os.environ[k] for k in ENV_WHITELIST if k in os.environ}
        env.update({k: v for k, v in os.environ.items() if k.startswith('LC_')})
        env.update(
            HOME=str(home),
            XDG_CONFIG_HOME=str(home / '.config'),
            XDG_DATA_HOME=str(home / '.local/share'),
            XDG_STATE_HOME=str(home / '.local/state'),
            XDG_CACHE_HOME=str(home / '.cache'),
            XDG_RUNTIME_DIR=str(self.runtime),
            XDG_DATA_DIRS=f'{self.root / "share"}:/usr/local/share:/usr/share',
            TMPDIR=str(self.tmp),
            GSETTINGS_BACKEND='dconf',
            NO_AT_BRIDGE='1',
        )
        env.update(extra or {})
        return env

    def dconf_keyfile(self):
        s = self.settings
        return '\n'.join([
            '[org/gnome/desktop/interface]',
            f"gtk-theme='{self.theme_name}'",
            f"icon-theme='{s.icon_theme}'",
            f"cursor-theme='{s.cursor_theme}'",
            f'cursor-size={s.cursor_size}',
            f"font-name='{s.font}'",
            f'text-scaling-factor={s.text_scaling}',
            'scaling-factor=uint32 0',
            f"color-scheme='{'prefer-dark' if self.theme.dark else 'default'}'",
            'enable-animations=false',
            f"font-hinting='{s.hinting}'",
            f"font-antialiasing='{s.antialiasing}'",
            f"font-rgba-order='{s.rgba}'",
            '',
            '[org/gnome/desktop/wm/preferences]',
            f"button-layout='{LAYOUTS[self.layout]}'",
            '',
            '[org/gnome/desktop/background]',
            "picture-uri=''",
            "picture-uri-dark=''",
            "picture-options='none'",
            "color-shading-type='solid'",
            "primary-color='#ff00ff'",
            '',
            '[org/gnome/desktop/notifications]',
            'show-banners=false',
            '',
            '[org/gnome/shell]',
            "enabled-extensions=" + repr(['themetest-helper@local'] + [os.path.basename(e) for e in os.environ.get('TT_EXTRA_EXT', '').split(',') if e]),
            'disable-user-extensions=false',
            'disable-extension-version-validation=true',
            "welcome-dialog-last-shown-version='999'",
            '',
            # TT_DCONF_EXTRA: more keyfile lines (\n-separated), e.g. an app's own settings
            # (Marker's view-mode, 2026-11-18)
            *os.environ.get('TT_DCONF_EXTRA', '').split('\\n'),
            '',
        ])
