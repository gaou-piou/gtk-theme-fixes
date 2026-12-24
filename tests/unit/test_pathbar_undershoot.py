"""generic/fixes-4.0.scss: Nautilus' path bar keeps its shape where the path is scrolled away (2026-12-24).

With the start of the path hidden, Nautilus draws a shade and a 1px line there
(`.nautilus-pathbar > scrolledwindow undershoot.left`) with its own 9px corners, whatever the theme
gave the bar: a box sticking out of Orchis' pill. The undershoot and the viewport (which clips the
path: the hover of a half-hidden button had a straight edge there) inherit the bar's corners on that
side, through the scrolled window; the other side ends inside the bar, next to the menu button, and
stays straight. Compiled with sassc, as test_icons."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

FIXES = Path(__file__).resolve().parents[2] / 'generic' / 'fixes-4.0.scss'
SASSC = shutil.which('sassc')
pytestmark = pytest.mark.skipif(not SASSC, reason='sassc missing')

PRE = '$headerbar-height: 48px; $headerbar-button-height: 38px; $fix-size: 6px;\n'
SCROLLED = '.nautilus-pathbar > scrolledwindow'


@pytest.fixture(scope='module')
def rules():
    r = subprocess.run([SASSC, '--stdin'], input=PRE + FIXES.read_text(), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    css = re.sub(r'/\*.*?\*/', '', r.stdout, flags=re.S)
    out = {}
    for sel, body in re.findall(r'([^{}]+)\{([^{}]*)\}', css):
        decls = dict(re.findall(r'([\w-]+):\s*([^;]+?)\s*(?:;|$)', body.strip()))
        for one in sel.split(','):
            out.setdefault(' '.join(one.split()), {}).update(decls)
    return out


@pytest.mark.parametrize('direction, side, undershoot', [('ltr', 'left', 'left'), ('rtl', 'right', 'right')])
def test_the_start_side_inherits_the_bar_corners(rules, direction, side, undershoot):
    window = f'{SCROLLED}:dir({direction})'
    for selector in (window, f'{window} > undershoot.{undershoot}', f'{window} > viewport'):
        decls = rules.get(selector, {})
        for corner in ('top', 'bottom'):
            assert decls.get(f'border-{corner}-{side}-radius') == 'inherit', selector


def test_the_end_side_is_left_alone(rules):
    assert not [s for s in rules if s.startswith(f'{SCROLLED}:dir(ltr) > undershoot.right')]
    assert 'border-radius' not in rules.get(f'{SCROLLED}:dir(ltr)', {})
    assert 'border-top-right-radius' not in rules.get(f'{SCROLLED}:dir(ltr)', {})
