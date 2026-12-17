"""The `menu-item` rule: Chromium's hovered menu entry is inset and keeps the theme's radius
(tt/menu.py)."""
from tt.detect import Measurement
from tt.measure_app import VIEWS, AppResult
from tt.menu import findings, menu_checks, radii


def style(rx, ry=None):
    v = f'{rx}px' if ry is None else f'{rx}px {ry}px'
    return '\n'.join(f'border-{c}-radius: {v};' for c in ('top-left', 'top-right', 'bottom-right', 'bottom-left'))


def node(border=(0, 0, 0, 0), rx=6, ry=None):
    return {'border': list(border), 'style': style(rx, ry)}


def probe(item, plain=None):
    return {'nodes': {'menu/item:hover': item, 'menu/plain:hover': plain or node()}}


def apps(*names):
    meas = Measurement('measured', side=17, top=17, size=(10, 10), pitches=[34, 34])
    return {n: AppResult(n, 'v1', {v: meas for v in VIEWS}) for n in names}


def test_radii_reads_both_axes():
    assert radii(node(rx=8, ry=16)) == (8, 16)
    assert radii(node(rx=6)) == (6, 6)
    assert radii({'style': ''}) == (0, 0)


def test_flush_item_is_flagged():
    # Chromium menus before 2026-11-03: the highlight touched the menu's edges
    assert findings(probe(node())['nodes']) == ['the hovered item is flush to the menu edges (no inset)']


def test_inset_with_the_axis_swapped_radius_passes():
    # MacTahoe: border 2px 10px, radius 6 + 2 / 6 + 10 shows a 6px corner
    assert findings(probe(node((2, 10, 2, 10), rx=8, ry=16))['nodes']) == []


def test_inset_without_a_radius_variable_is_flagged():
    # the unset fallback: the theme's 6px radius minus the inset, 4x(-4) -> square on screen
    got = findings(probe(node((2, 10, 2, 10), rx=6, ry=6))['nodes'])
    assert len(got) == 1 and 'visible radius' in got[0]


def test_radius_without_the_swap_is_flagged():
    # rx and ry raised by one border only: the other axis' border eats it
    assert findings(probe(node((2, 10, 2, 10), rx=16, ry=8))['nodes'])


def test_asymmetric_inset_is_flagged():
    got = findings(probe(node((2, 10, 2, 6), rx=8, ry=16))['nodes'])
    assert any('not symmetric' in g for g in got)


def test_pill_radius_is_left_alone():
    assert findings(probe(node((2, 10, 2, 10), rx=2, ry=2), plain=node(rx=9999))['nodes']) == []


def test_unprobed_menu_gives_no_findings():
    assert findings({}) is None


def test_one_check_per_gtk4_browser():
    got = menu_checks('T', apps('brave', 'brave@gtk3', 'nautilus', 'bitwarden'), probe(node()))
    assert [(c.app, c.rule, c.ok) for c in got] == [('brave', 'menu-item', False)]
    got = menu_checks('T', apps('brave'), probe(node((2, 10, 2, 10), rx=8, ry=16)))
    assert [c.ok for c in got] == [True]


def test_old_probe_without_menu_nodes_is_skipped():
    assert menu_checks('T', apps('brave'), {'nodes': {}}) == []
    assert menu_checks('T', apps('brave'), None) == []
