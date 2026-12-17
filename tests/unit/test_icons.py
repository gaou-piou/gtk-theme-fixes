"""The `icon-square` rule: icon-only buttons of a GTK3 header bar are square and alike (tt/icons.py),
and generic/fixes-3.0.scss derives their padding from the bar's geometry for every theme."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tt.detect import Measurement
from tt.icons import findings, icon_checks
from tt.measure_app import VIEWS, AppResult

FIXES = Path(__file__).resolve().parents[2] / 'generic' / 'fixes-3.0.scss'


def node(w, h):
    return {'bounds': [0, 0, w, h]}


def probe(**sizes):
    return {'nodes': {f'gtk3/icon/{k}': node(*v) for k, v in sizes.items()}}


def apps(*names):
    meas = Measurement('measured', side=17, top=17, size=(10, 10), pitches=[34, 34])
    return {n: AppResult(n, 'v1', {v: meas for v in VIEWS}) for n in names}


def oks(p, *names):
    return {c.ok for c in icon_checks('T', apps(*names), p)}


def test_square_buttons_pass():
    assert findings(probe(image=(34, 34), toggle=(34, 34), menu=(34, 34))['nodes']) == []
    # a pixel off is the row's rounding, not a shape
    assert findings(probe(image=(34, 35), toggle=(34, 34), menu=(34, 34))['nodes']) == []


def test_lavandas_menu_button_was_narrower():
    # 2026-12-17: Lavanda's toggle and menu buttons 32x34 next to its 34x34 image buttons
    bad = findings(probe(image=(34, 34), toggle=(32, 34), menu=(32, 34))['nodes'])
    assert any('toggle button 32x34' in b for b in bad)
    assert any('different widths' in b for b in bad)


@pytest.mark.parametrize('w,h', [(34, 36), (36, 38), (36, 40)])
def test_themes_that_were_taller_than_wide(w, h):
    # Colloid, Graphite and Magnetic, Orchis before the generic padding rule
    assert findings(probe(image=(w, h), toggle=(w, h), menu=(w, h))['nodes'])


def test_not_probed_is_not_judged():
    assert findings({}) is None
    assert icon_checks('T', apps('gedit'), {'nodes': {}}) == []
    assert icon_checks('T', apps('gedit'), None) == []


def test_only_native_gtk3_apps_are_checked():
    p = probe(image=(34, 36), toggle=(34, 36), menu=(34, 36))
    assert oks(p, 'gedit', 'nautilus', 'bitwarden', 'lxappearance') == {False}
    assert [c.app for c in icon_checks('T', apps('gedit', 'nautilus', 'bitwarden'), p)] == ['gedit']
    assert oks(probe(image=(34, 34), toggle=(34, 34), menu=(34, 34)), 'gedit') == {True}


def test_exemption():
    from tt import rules
    rules.EXEMPT[('T', 'gedit', 'icon-square')] = 'test'
    try:
        got = icon_checks('T', apps('gedit'), probe(image=(34, 36), toggle=(34, 36), menu=(34, 36)))
    finally:
        del rules.EXEMPT[('T', 'gedit', 'icon-square')]
    assert [c.ok for c in got] == [True] and 'exempt' in got[0].detail


# --- the stylesheet: the padding that makes them square, from each family's variables ---------

SASSC = shutil.which('sassc')


def compile_fixes(**variables):
    pre = ''.join(f'${k.replace("_", "-")}: {v};\n' for k, v in variables.items())
    r = subprocess.run([SASSC, '--stdin'], input=pre + FIXES.read_text(), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


def icon_rule(css):
    m = re.search(r'(headerbar[^{]*button\.image-button:not\(\.text-button\)[^{]*button\.toggle[^{]*)\{([^}]*)\}', css)
    return m and dict(re.findall(r'([\w-]+):\s*([^;]+);', m.group(2)))


@pytest.mark.skipif(not SASSC, reason='sassc missing')
@pytest.mark.parametrize('height,button,fix,width', [
    (44, 34, 4, 34),    # Lavanda: 42px content, 34px buttons
    (46, 36, 4, 36),    # Colloid
    (48, 38, 4, 38),    # Graphite, Magnetic
    (48, 38, 6, 36),    # Orchis, Orianin: 6px margins leave 36 of the 38
    (44, 32, 4, 32),    # Fluent
])
def test_padding_squares_the_buttons(height, button, fix, width):
    # the width is 24px content + the padding on both sides, and the height the bar gives its
    # buttons: the content height of the bar less the margins (the generic row, vpad rule)
    css = compile_fixes(headerbar_height=f'{height}px', headerbar_button_height=f'{button}px',
                        fix_size=f'{fix}px')
    rule = icon_rule(css)
    assert rule and rule['min-width'] == '24px'
    pad = int(rule['padding-left'].rstrip('px'))
    assert rule['padding-left'] == rule['padding-right']
    assert 24 + 2 * pad == width


@pytest.mark.skipif(not SASSC, reason='sassc missing')
def test_a_theme_without_geometry_gets_no_rule():
    assert icon_rule(compile_fixes()) is None


@pytest.mark.skipif(not SASSC, reason='sassc missing')
def test_a_theme_can_set_its_own_padding():
    css = compile_fixes(headerbar_height='44px', headerbar_button_height='34px', fix_size='4px',
                        gtk3_headerbar_image_button_hpadding='8px')
    assert icon_rule(css)['padding-left'] == '8px'
