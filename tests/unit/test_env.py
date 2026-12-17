import os
from pathlib import Path

from tt.env import RunDir, Settings
from tt.theme import ThemeRef

THEME = 'Catppuccin-Rosewater-Dark-MB'


def test_env_whitelist(monkeypatch):
    for k, v in {'DISPLAY': ':0', 'WAYLAND_DISPLAY': 'wayland-0', 'DBUS_SESSION_BUS_ADDRESS': 'unix:path=/x',
                 'GTK_THEME': 'Adwaita', 'GDK_SCALE': '2', 'ELECTRON_RUN_AS_NODE': '1', 'XAUTHORITY': '/x'}.items():
        monkeypatch.setenv(k, v)
    with RunDir(ThemeRef.installed(THEME), Settings()) as run:
        env = run.env()
        for k in ('DISPLAY', 'WAYLAND_DISPLAY', 'DBUS_SESSION_BUS_ADDRESS', 'GTK_THEME', 'GDK_SCALE',
                  'ELECTRON_RUN_AS_NODE', 'XAUTHORITY'):
            assert k not in env
        for k in ('HOME', 'XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_STATE_HOME', 'XDG_CACHE_HOME'):
            assert Path(env[k]).is_relative_to(run.root), k
        # sockets (Chromium's SingletonSocket) need paths under 108 bytes: a short private dir
        for k in ('XDG_RUNTIME_DIR', 'TMPDIR'):
            assert Path(env[k]).is_relative_to(run.short), k
        assert len(env['TMPDIR'] + '/org.chromium.Chromium.XXXXXX/SingletonSocket') < 100
        assert env['XDG_DATA_DIRS'].split(':')[0] == str(run.root / 'share')
        assert oct(os.stat(env['XDG_RUNTIME_DIR']).st_mode & 0o777) == '0o700'
        assert env['PATH'] == os.environ['PATH']


def test_dconf_keyfile_has_pinned_keys():
    with RunDir(ThemeRef.installed(THEME), Settings()) as run:
        kf = run.dconf_keyfile()
    for line in ("gtk-theme='tt-Catppuccin-Rosewater-Dark-MB'", "font-name='Inter Variable 11'",
                 'text-scaling-factor=1.0', "font-hinting='slight'", "font-antialiasing='grayscale'",
                 "color-scheme='prefer-dark'", "button-layout='close,minimize,maximize:appmenu'",
                 "primary-color='#ff00ff'", "picture-options='none'",
                 "enabled-extensions=['themetest-helper@local']", 'show-banners=false',
                 'enable-animations=false'):
        assert line in kf, line


def test_layout_right_keyfile():
    with RunDir(ThemeRef.installed(THEME), Settings(), layout='right') as run:
        assert "button-layout='appmenu:maximize,minimize,close'" in run.dconf_keyfile()


def test_theme_installed_like_package():
    with RunDir(ThemeRef.installed(THEME), Settings()) as run:
        themedir = run.root / 'share/themes/tt-Catppuccin-Rosewater-Dark-MB'
        assert (themedir / 'gtk-4.0/gtk.css').is_file() and (themedir / 'gtk-3.0/gtk.css').is_file()
        cfg = Path(run.env()['XDG_CONFIG_HOME'])
        assert (cfg / 'gtk-4.0/gtk.css').resolve() == (themedir / 'gtk-4.0/gtk.css').resolve()
        assert 'gtk-theme-name=tt-Catppuccin-Rosewater-Dark-MB' in (cfg / 'gtk-3.0/settings.ini').read_text()
        assert 'gtk-theme-name=tt-Catppuccin-Rosewater-Dark-MB' in (cfg / 'gtk-4.0/settings.ini').read_text()
        ext = Path(run.env()['XDG_DATA_HOME']) / 'gnome-shell/extensions/themetest-helper@local/extension.js'
        assert ext.is_file()


def test_rundir_removed_after_exit():
    with RunDir(ThemeRef.installed(THEME), Settings()) as run:
        root, short = run.root, run.short
    assert not (root / 'home').exists() and not short.exists()


def test_every_gtk4_entry_linked_into_config():
    # MacTahoe's GTK4 window buttons are url("windows-assets/…"), resolved next to
    # ~/.config/gtk-4.0/gtk.css: every entry of the theme's gtk-4.0 dir must be there
    ref = ThemeRef.installed('MacTahoe-Dark-solid-alt')
    with RunDir(ref, Settings()) as run:
        cfg = Path(run.env()['XDG_CONFIG_HOME']) / 'gtk-4.0'
        for entry in ref.gtk4_dir.iterdir():
            assert (cfg / entry.name).exists(), entry.name


def test_icon_and_cursor_themes_are_pinned():
    # user decision 2026-10-23: the icon theme (Chromium's window-button glyphs) is pinned, not read
    # from the user's settings, so a new desktop icon theme neither moves nor blocks the baselines
    import tt.env as env
    s = env.Settings()
    assert s.icon_theme == 'Tela-circle-dracula-dark' and s.cursor_theme == 'Adwaita'
