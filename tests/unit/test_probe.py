"""The GTK probe (slow: runs inside a headless session)."""
from pathlib import Path

import pytest

from tt.probe import chromium_model, probe
from tt.theme import ThemeRef

pytestmark = [pytest.mark.slow, pytest.mark.session]
FIXTURE = ThemeRef.from_dir(Path(__file__).parent / 'fixtures/css/Catppuccin-Rosewater-Dark-MB',
                            'Catppuccin-Rosewater-Dark-MB', 'pkg')


@pytest.fixture(scope='module')
def base():
    return probe(FIXTURE)


def test_browser_close_legacy_chromium_rules(base):
    n = base['nodes']
    assert n['browser/close']['margin'] == [16, -20, 16, 22]
    assert n['browser/close']['padding'] == [3, 3, 3, 3]           # 2.5px, rounded by GTK
    assert n['browser/close/image']['min'] == [0, 0]
    assert n['browser/header']['padding'] == [0, 8, 0, 6]


def test_chromium_model_predicts_the_screenshot(base):
    # Chromium --gtk-version=4 on Catppuccin-Rosewater, measured 2026-10-22: close 20px from the
    # side, 16px circles, centre-to-centre 21px
    m = chromium_model(base, 'browser', top_area=40)
    assert m['scale'] < 1 and m['buttons']['close']['size'] == [22, 22]
    assert m['pred'] == {'side_offset': 20, 'size': [16, 16], 'pitch': 21}


def test_gtk3_chromium_nodes_present(base):
    assert 'browser-gtk3/close' in base['nodes'] and 'electron-gtk3/close' in base['nodes']


def test_states_and_layouts_present(base):
    n = base['nodes']
    assert 'browser/close:backdrop' in n and 'electron/close:backdrop' in n
    assert 'gtk4/end/close' in n and 'gtk4/start/close:backdrop' in n


def test_native_gtk4_close_is_real_adw(base):
    c = base['nodes']['gtk4/start/close']
    assert 'close' in c['classes'] and len(c['bounds']) == 4
    assert c['bounds'][2] > 0


def test_native_gtk3_and_dd_present(base):
    n = base['nodes']
    assert n['gtk3/start/close']['bounds'][2] > 0
    assert 'gtk3-dd/start/close' in n and 'x11-frame/start/close' in n


def test_explain_has_rule_locations(base):
    style = base['nodes']['browser/close']['style']
    assert 'margin-left' in style and 'gtk.css:' in style


def test_probe_ignores_real_user_css(tmp_path, monkeypatch, base):
    cfg = tmp_path / '.config/gtk-4.0'
    cfg.mkdir(parents=True)
    (cfg / 'gtk.css').write_text('headerbar, button { padding: 33px; margin: 33px; }\n')
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / '.config'))
    monkeypatch.setenv('GTK_THEME', 'Adwaita:dark')
    assert probe(FIXTURE)['nodes'] == base['nodes']


def test_extra_css_with_chromium_class_changes_only_browser(tmp_path, base):
    extra = tmp_path / 'extra.css'
    extra.write_text('window.background.csd.chromium > headerbar.header-bar.titlebar > windowcontrols > '
                     'button.titlebutton { margin-top: 0; margin-bottom: 0; }\n')
    after = probe(FIXTURE, extra_css=extra)['nodes']
    changed = {k.split('/')[0] for k in base['nodes'] if base['nodes'][k]['margin'] != after[k]['margin']}
    assert changed == {'browser'}
