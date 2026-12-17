from pathlib import Path

import pytest

from tt.build import build, cache_key, oracle_css, recipe_for_theme
from tt.recipes import FIXES, PACKAGING, RELIC_FIXES, REPRESENTATIVES


def norm(s):
    return '\n'.join(l for l in s.splitlines() if l.strip())


def test_recipe_for_every_representative():
    for t in REPRESENTATIVES:
        assert recipe_for_theme(t).package


def test_unknown_theme_raises():
    with pytest.raises(KeyError):
        recipe_for_theme('No-Such-Theme')


def test_relic_reads_dev_not_sync_copy():
    r = recipe_for_theme('Catppuccin-Rosewater-Dark-MB')
    files = r.dev_files()
    assert files and all(p.is_relative_to(FIXES.parent) for p in files.values())
    assert files['generic/fixes-4.0.scss'] == FIXES / 'fixes-4.0.scss'
    assert files['relic/fixes-variables.scss'] == RELIC_FIXES / 'fixes-variables.scss'


def test_package_dev_files_from_fixes_tree():
    files = recipe_for_theme('Graphite-Dark').dev_files()
    assert files['gtk-theme-fixes/generic/fixes-4.0.scss'] == FIXES / 'fixes-4.0.scss'
    assert 'fixes-4.0.scss' not in files
    assert files['gtk-theme-fixes/graphite/local-fixes-4.0.scss'] == FIXES.parent / 'graphite/local-fixes-4.0.scss'
    assert not any('sync-conflict' in k or '(Copy)' in k for k in files)


def test_cache_key_follows_dev_files(tmp_path):
    r = recipe_for_theme('Graphite-Dark')
    alt = tmp_path / 'fixes-4.0.scss'
    alt.write_text((FIXES / 'fixes-4.0.scss').read_text() + '\n/* tt */\n')
    assert cache_key(r, 'Graphite-Dark') != cache_key(r, 'Graphite-Dark', {'fixes-4.0.scss': alt})


@pytest.mark.slow
@pytest.mark.parametrize('theme', REPRESENTATIVES)
def test_build_matches_oracle(theme):
    o = oracle_css(theme)
    if o is None:
        pytest.skip(f'{theme}: the installed build is older than the dev fixes, another package, '
                    f'or the gtk-theme-fixes commit of the installed relic package differs from the dev files')
    ref = build(theme)
    assert norm(ref.css(4).read_text()) == norm(o[4])
    assert norm(ref.css(3).read_text()) == norm(o[3])


@pytest.mark.slow
@pytest.mark.parametrize('theme', ['Catppuccin-Rosewater-Dark-MB', 'Graphite-Dark'])
def test_dev_edit_reaches_build(theme, tmp_path):
    alt = tmp_path / 'fixes-4.0.scss'
    alt.write_text((FIXES / 'fixes-4.0.scss').read_text() + '\n/* tt-marker */\n')
    ref = build(theme, {'fixes-4.0.scss': alt})
    assert 'tt-marker' in ref.css(4).read_text()


@pytest.mark.slow
def test_build_is_repeatable():
    a = build('Lavanda-Dark', fresh=True).css(4).read_text()
    b = build('Lavanda-Dark', fresh=True).css(4).read_text()
    assert a == b


@pytest.mark.slow
@pytest.mark.parametrize('theme', REPRESENTATIVES)
def test_every_representative_builds(theme):
    ref = build(theme)
    assert ref.css(4).stat().st_size > 10000 and ref.css(3).stat().st_size > 10000
    # the fixes reached the build: every package imports fixes-4.0 into its GTK4 CSS
    assert 'chromium' in ref.css(4).read_text() or 'default-decoration' in ref.css(4).read_text()


def test_pin_never_empty():
    from tt.build import load_pins
    for pkg, pin in load_pins().items():
        assert len(pin.get('commit', '')) >= 7, pkg


def test_extra_git_sources_are_pinned():
    from tt.build import git_sources, pin_for
    r = recipe_for_theme('Fluent-round-Dark')
    assert [s[0] for s in git_sources(r)] == ['fluent-gtk-theme', 'wallpaper']
    assert len(pin_for(r)['extra']['wallpaper']) == 40


@pytest.mark.slow
def test_build_with_makepkg_parity(tmp_path):
    """Lavanda's installed build predates the dev fixes: compare with a real makepkg run instead
    (sources fetched by makepkg, all its dirs in tmp)"""
    import subprocess
    from tt.build import pin_for
    r = recipe_for_theme('Lavanda-Dark')
    env = {**__import__('os').environ, 'BUILDDIR': str(tmp_path / 'build'), 'PKGDEST': str(tmp_path / 'pkg'),
           'SRCDEST': str(tmp_path / 'src'), 'SRCPKGDEST': str(tmp_path / 'srcpkg'), 'LOGDEST': str(tmp_path)}
    p = subprocess.run(['makepkg', '--nodeps', '--noconfirm', '--noarchive', '--force'], cwd=r.pkgdir, env=env,
                       capture_output=True, text=True, timeout=1500)
    assert p.returncode == 0, p.stderr[-2000:]
    head = subprocess.run(['git', '-C', str(next((tmp_path / 'src').glob('*'))), 'rev-parse', 'HEAD'],
                          capture_output=True, text=True).stdout.strip()
    if head != pin_for(r)['commit']:
        pytest.skip(f'upstream moved since the pin ({head[:7]} vs {pin_for(r)["commit"][:7]})')
    made = next((tmp_path / 'build').glob('*/pkg/*/usr/share/themes/Lavanda-Dark'))
    ref = build('Lavanda-Dark')
    assert norm(ref.css(4).read_text()) == norm((made / 'gtk-4.0/gtk.css').read_text())
    assert norm(ref.css(3).read_text()) == norm((made / 'gtk-3.0/gtk.css').read_text())


@pytest.mark.slow
@pytest.mark.session
def test_build_renders_like_installed(tmp_path):
    from tt.apps import by_name
    from tt.measure_app import measure_app
    from tt.session import Session
    from tt.theme import ThemeRef
    theme = 'Catppuccin-Rosewater-Dark-MB'
    out = {}
    for label, ref in (('installed', ThemeRef.installed(theme)), ('build', build(theme))):
        with Session(ref) as s:
            out[label] = {a: {v: (m.side, m.top, m.size, m.pitches) for v, m in
                              measure_app(s, by_name(a), tmp_path / label).views.items()}
                          for a in ('nautilus', 'chromium')}
    assert out['installed'] == out['build']
