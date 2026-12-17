import subprocess

import pytest

from tt import apps
from tt.apps import APPS, KINDS, by_name

PRIMARY_KINDS = {'gtk4', 'gtk3', 'gtk3-dd', 'electron', 'electron-legacy', 'browser', 'browser-gtk3',
                 'electron-gtk3', 'x11-frame'}


def test_kinds_are_known():
    assert {a.kind for a in APPS} == PRIMARY_KINDS == set(KINDS)


def test_every_kind_has_primary():
    for kind in PRIMARY_KINDS:
        assert any(a.primary for a in APPS if a.kind == kind), kind


def test_gtk3_variants():
    for name in ('chromium', 'helium', 'brave', 'chrome', 'bitwarden', 'freetube'):
        base, v3 = by_name(name), by_name(name + '@gtk3')
        assert '--gtk-version=4' in base.argv(profile='/p', work='/w')
        assert '--gtk-version=3' in v3.argv(profile='/p', work='/w')
        assert 'gtk-version-3' in v3.tags and v3.kind.endswith('-gtk3')


def test_tags_include_kind_and_name():
    for a in APPS:
        assert a.kind in a.tags and a.name in a.tags


def test_browsers_get_fresh_profile_and_flags():
    argv = by_name('chromium').argv(profile='/p', work='/w')
    for flag in ('--user-data-dir=/p', '--password-store=basic', '--no-first-run', '--ozone-platform=wayland'):
        assert flag in argv


def test_signal_is_not_listed():
    with pytest.raises(KeyError):
        by_name('signal')


def test_version_resolves_wrappers(tmp_path, monkeypatch):
    # a launcher script that execs an electronNN runtime: the version names both packages
    wrapper = tmp_path / 'freetube'
    wrapper.write_text('#!/bin/sh\nexec electron42 /usr/lib/freetube/app.asar "$@"\n')
    wrapper.chmod(0o755)
    monkeypatch.setattr(apps.shutil, 'which', lambda cmd: str(wrapper))

    def fake_run(argv, **kw):
        # pacman -Qo <path> names the owning package, pacman -Q <pkg> its version
        out = 'freetube-git' if argv[1] == '-Qo' else f'{argv[-1]} 1.0-1'
        return subprocess.CompletedProcess(argv, 0, out + '\n', '')

    monkeypatch.setattr(apps.subprocess, 'run', fake_run)
    apps._version.cache_clear()
    v = by_name('freetube').version()
    assert 'freetube' in v and 'electron42 1.0-1' in v
    apps._version.cache_clear()


PRIMARY = [a for a in APPS if a.primary]


@pytest.mark.slow
@pytest.mark.session
@pytest.mark.parametrize('app', PRIMARY, ids=lambda a: a.name)
def test_measure_app_views(app, tmp_path):
    from tt.measure_app import VIEWS, measure_app
    from tt.session import Session
    from tt.theme import ThemeRef
    with Session(ThemeRef.installed('Catppuccin-Rosewater-Dark-MB'), x11=app.x11) as s:
        r = measure_app(s, app, tmp_path)
    assert list(r.views) == list(VIEWS)
    bad = {v: m.reason for v, m in r.views.items() if m.status != 'measured'}
    assert not bad, bad
    print(app.name, {v: (m.side, m.top, m.size, m.pitches) for v, m in r.views.items()})


def test_gtk_version_from_cmdline():
    from tt.measure_app import gtk_version_of
    assert gtk_version_of(['/usr/lib/chromium/chromium', '--gtk-version=4', '--x', '--gtk-version=3']) == 3
    assert gtk_version_of(['/opt/Bitwarden/bitwarden-app', '--ozone-platform=wayland']) is None
    # Electron rewrites its argv as one space-separated string (the process title)
    assert gtk_version_of(['/opt/Bitwarden/bitwarden-app --password-store=basic --gtk-version=4 --x', '']) == 4


def test_vesktop_has_two_buttons():
    # Vesktop's window is not maximizable: close and minimize only (full run 2026-10-22)
    assert by_name('vesktop').nbuttons == 2


def test_nautilus_chooser_is_a_primary_gtk4_app_of_nautilus():
    # Nautilus' file chooser, as the portal opens it: the window comes from Nautilus' process
    from tt.apps import by_name
    a = by_name('nautilus-chooser')
    assert a.kind == 'gtk4' and a.primary and a.wm_class == 'org.gnome.Nautilus'
    assert a.version() == by_name('nautilus').version()
    assert a.installed() == by_name('nautilus').installed()
