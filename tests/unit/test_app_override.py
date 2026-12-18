"""generic/fixes-3.0.scss: the window buttons of apps that restyle every button (TablePlus), compiled
from a theme's measured $gtk3-window-buttons into a block the app's wrapper copies (2026-12-18)."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

FIXES = Path(__file__).resolve().parents[2] / 'generic' / 'fixes-3.0.scss'
SASSC = shutil.which('sassc')
pytestmark = pytest.mark.skipif(not SASSC, reason='sassc missing')

# MacTahoe, as `gtk3-titlebuttons-user.py THEME --measure` prints it
MAP = '''$gtk3-window-buttons: (
  left: (
    close: (margin: 0 1px 0 12px, padding: 0 0 0 0, min: 16px 16px, height: 16px),
    minimize: (margin: 0 1px 0 1px, padding: 0 0 0 0, min: 16px 16px, height: 16px),
    maximize: (margin: 0 10px 0 1px, padding: 0 0 0 0, min: 16px 16px, height: 16px)
  ),
  right: (
    minimize: (margin: 0 1px 0 10px, padding: 0 0 0 0, min: 16px 16px, height: 16px),
    maximize: (margin: 0 1px 0 1px, padding: 0 0 0 0, min: 16px 16px, height: 16px),
    close: (margin: 0 9px 0 1px, padding: 0 0 0 0, min: 16px 16px, height: 16px)
  )
);
'''


def compile_fixes(pre=''):
    r = subprocess.run([SASSC, '--stdin'], input=pre + FIXES.read_text(), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


def block(css):
    m = re.search(r'/\* app-override:tableplus begin \*/(.*)/\* app-override:tableplus end \*/', css, re.S)
    return m and m.group(1)


def rule(css, selector_end, prop):
    """the value of `prop` in the rule whose selector ends `selector_end` (before its :not boosts)"""
    for sel, body in re.findall(r'([^{}]+)\{([^}]*)\}', css):
        if re.sub(r'(:not\(\.tt-boost\d+\))+', '', sel).strip().endswith(selector_end):
            m = re.search(rf'(?<![\w-]){prop}:\s*([^;]+);', body)
            if m:
                return m.group(1)


def test_a_theme_without_measured_buttons_gets_no_block():
    assert block(compile_fixes()) is None


def test_outer_button_as_far_from_the_side_as_from_the_top():
    b = block(compile_fixes(MAP))
    # the 54px bar centres a 16px button 19px from the top; the bar's own 8px padding is 11px short
    assert rule(b, 'box.left > button.titlebutton.close:first-child', 'margin-left') == '11px'
    assert rule(b, 'box.right > button.titlebutton.close:last-child', 'margin-right') == '11px'


def test_last_button_as_far_from_the_next_widget():
    b = block(compile_fixes(MAP))
    # 19px less the 8px the app's box spacing already puts between them
    assert rule(b, 'box.left > button.titlebutton.maximize:last-child', 'margin-right') == '11px'
    assert rule(b, 'box.right > button.titlebutton.minimize:first-child', 'margin-left') == '11px'


def test_buttons_keep_the_themes_distance_under_the_apps_spacing():
    b = block(compile_fixes(MAP))
    # the theme: 1px + 1px between buttons at GTK's 6px; the app's 8px spacing takes the 2px
    assert rule(b, 'box.left > button.titlebutton.minimize', 'margin') == '0 0px 0 0px'


def test_rules_are_scoped_and_boosted():
    b = block(compile_fixes(MAP))
    assert b.count('.app-override-tableplus headerbar box.') == b.count('button.titlebutton.')
    assert ':not(.tt-boost8)' in b and ':not(.tt-boost9)' not in b
