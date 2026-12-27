"""generic/fixes-4.0.scss: no gap under a collapsed top bar's last bar (2026-12-17).

The 3px bottom padding of `toolbarview > .top-bar .collapse-spacing` showed the window behind it (the
themes colour the headerbar, not the box) between the headerbar and the scroll shadow
(`scrolledwindow > undershoot.top`, inside the content): GNOME Extensions while scrolling. The padding
is gone; what sat in it keeps its space: a tab bar that ends the bar no longer pulls itself up over it
(net 0, as before), and an open search bar takes it as a margin. Compiled with sassc, as test_icons."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

FIXES = Path(__file__).resolve().parents[2] / 'generic' / 'fixes-4.0.scss'
SASSC = shutil.which('sassc')
pytestmark = pytest.mark.skipif(not SASSC, reason='sassc missing')

BAR = 'toolbarview > .top-bar .collapse-spacing'
GEOMETRIES = [  # headerbar height, button height, fix size: Lavanda, Colloid, Graphite, Orchis
    (44, 34, 4), (46, 36, 4), (48, 38, 4), (48, 38, 6)]


def compile_fixes(height, button, fix, **extra):
    pre = f'$headerbar-height: {height}px; $headerbar-button-height: {button}px; $fix-size: {fix}px;\n'
    pre += ''.join(f'${k.replace("_", "-")}: {v};\n' for k, v in extra.items())
    r = subprocess.run([SASSC, '--stdin'], input=pre + FIXES.read_text(), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


def declared(css, selector, prop):
    """the value the last rule listing exactly this selector gives prop (the cascade between rules of one
    selector), or None"""
    value = None
    for sel, body in re.findall(r'([^{}]+)\{([^{}]*)\}', css):
        if selector in [' '.join(one.split()) for one in sel.split(',')]:
            m = re.search(rf'(?:^|;|\s){re.escape(prop)}:\s*([^;]+?)\s*(?:;|$)', body.strip())
            if m:
                value = m.group(1)
    return value


def px(value):
    return int(value[:-2]) if value and value != '0' else 0


@pytest.fixture(params=GEOMETRIES, ids=lambda g: '%dx%d+%d' % g)
def css(request):
    return compile_fixes(*request.param)


def test_the_top_bar_has_no_padding_below_its_last_bar(css):
    assert px(declared(css, BAR, 'padding-bottom')) == 0


def test_the_top_padding_is_kept(css):
    # the headerbar's buttons stay 6px from the window edge: 3px of the box above it, moved into the headerbar
    assert declared(css, BAR, 'padding-top') == '3px'
    assert declared(css, f'{BAR} headerbar', 'padding-top') == '3px'
    assert declared(css, f'{BAR} headerbar', 'margin-top') == '-3px'


def test_the_headerbar_is_not_stretched_over_what_follows(css):
    # the first attempt: margin-bottom -3px + padding-bottom 3px on the headerbar painted its border
    # inside the tabs below it (Nautilus, Ptyxis)
    assert declared(css, f'{BAR} headerbar', 'margin-bottom') is None
    assert declared(css, f'{BAR} headerbar', 'padding-bottom') in (None, '0')


def test_a_tab_bar_that_ends_the_bar_nets_the_same_gap(css):
    # before: 3px padding - 3px pull. Now no padding and no pull: the same height, nothing painted over
    pull = px(declared(css, f'{BAR} tabbar:last-child', 'margin-bottom'))
    assert px(declared(css, BAR, 'padding-bottom')) + pull == 0
    assert pull == 0


def test_an_open_search_bar_keeps_its_space_below_the_entry(css):
    # the margin sits on the revealed box: a hidden search bar adds no height (GNOME Extensions)
    assert declared(css, f'{BAR} searchbar:last-child > revealer > box', 'margin-bottom') == '3px'


def test_the_bottom_bar_keeps_its_padding(css):
    assert declared(css, 'toolbarview > .bottom-bar .collapse-spacing', 'padding-bottom') == '3px'


PTYXIS = ('.ptyxis-window fullscreenbox > toolbarview > revealer.top-bar > windowhandle > '
          'box.collapse-spacing')


def test_ptyxis_has_no_padding_either(css):
    assert declared(css, PTYXIS, 'padding-top') == '0'
    assert declared(css, PTYXIS, 'padding-bottom') == '0'
    assert declared(css, f'{PTYXIS} tabbar:last-child', 'margin-bottom') == '0'


def specificity(selector):
    """(classes and pseudo-classes, element names) of a selector without ids or :not()"""
    return (len(re.findall(r'[.:][\w-]+', selector)),
            len(re.findall(r'(?:^|[\s>])[a-z][\w-]*', selector)))


def test_ptyxis_with_tabs_keeps_the_headerbar_padding(css):
    # its .visual-bell-area sits inside the bars box, so both rules match that headerbar: the 3px of
    # the has-tab-bar rule have to win over the exception's 0
    tabs = [' '.join(one.split()) for sel, _ in re.findall(r'([^{}]+)\{([^{}]*)\}', css)
            for one in sel.split(',') if 'has-tab-bar .' in one and one.strip().endswith('headerbar')]
    assert tabs
    for sel in tabs:
        assert specificity(sel) > specificity(f'{PTYXIS} headerbar'), sel
        assert declared(css, sel, 'padding-top') == '3px'


def test_only_ptyxis_loses_the_top_padding(css):
    # Text Editor and GNOME Web have a `fullscreenbox` of their own, without Ptyxis' .visual-bell-area:
    # the unscoped rule left their header bar's buttons 3px from the window top (2026-12-27)
    for sel, body in re.findall(r'([^{}]+)\{([^{}]*)\}', css):
        for one in sel.split(','):
            if 'fullscreenbox' in one:
                assert '.ptyxis-window fullscreenbox' in ' '.join(one.split()), f'{one.strip()} {{{body}}}'


def test_the_gap_does_not_depend_on_a_theme_variable():
    # Fluent-style tab gap and a button margin (Magnetic, Jasper) shift the tabs, not the bar's bottom
    css = compile_fixes(44, 32, 4, collapse_tab_gap='8px', headerbar_button_margin='6px')
    assert px(declared(css, BAR, 'padding-bottom')) == 0
