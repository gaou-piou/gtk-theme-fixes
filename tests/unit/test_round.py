"""The `round` rule: Electron paints the theme's button box itself, so a box the theme rounds to a
circle has to be square (tt/round.py)."""
from tt.detect import Measurement
from tt.measure_app import VIEWS, AppResult
from tt.round import box, findings, radius, round_checks

CSS = ('border-top-left-radius: 9999px;\nborder-top-right-radius: 9999px;\n'
       'border-bottom-right-radius: 9999px;\nborder-bottom-left-radius: 9999px;')


def node(min_size=(24, 24), padding=(0, 2, 0, 2), style=CSS):
    return {'min': list(min_size), 'padding': list(padding), 'border': [0, 0, 0, 0], 'style': style}


def apps(*names):
    meas = Measurement('measured', side=17, top=17, size=(10, 10), pitches=[34, 34])
    return {n: AppResult(n, 'v1', {v: meas for v in VIEWS}) for n in names}


def oks(probe, *names):
    return {c.ok for c in round_checks('T', apps(*names), probe)}


def test_box_is_what_chromium_paints():
    # Electron's default decoration: the 24px min size the theme sets, plus its padding
    assert box(node()) == (28, 24)
    assert box(node(padding=(2, 2, 2, 2))) == (28, 28)


def test_radius_is_the_smallest_corner():
    assert radius(node()) == 9999
    assert radius(node(style='border-top-left-radius: 2px; border-bottom-right-radius: 8px;')) == 2
    assert radius(node(style='')) is None
    # a percentage is relative to the box: 50% rounds every side fully
    assert radius(node(style='border-top-left-radius: 50%;')) >= 1000


def test_electron_oval_is_flagged():
    # Orchis until 2026-10-26: $electron-gtk3-button-padding `0 2px` made a 24x24 box 28x24, and the
    # forced background in a screenshot was 28 wide by 24 tall
    assert oks({'nodes': {'electron-gtk3/close': node()}}, 'bitwarden') == {False}
    assert oks({'nodes': {'electron-gtk3/close': node(padding=(2, 2, 2, 2))}}, 'bitwarden') == {True}


def test_findings_report_every_state():
    nodes = {f'electron-gtk3/{t}{s}': node() for t in ('close', 'minimize', 'maximize') for s in ('', ':backdrop')}
    got = findings('electron-gtk3', nodes)
    assert [k for k, _, _, _ in got] == ['close', 'minimize', 'maximize', 'close:backdrop',
                                         'minimize:backdrop', 'maximize:backdrop']
    assert all((w, h) == (28, 24) for _, w, h, _ in got)


def test_rounded_rect_is_not_a_circle():
    # a theme that rounds 6px of a non-square box wants a rounded rectangle, not a circle
    assert oks({'nodes': {'electron-gtk3/close': node(style='border-top-left-radius: 6px;')}}, 'bitwarden') == {True}


def test_only_the_box_the_css_fixes_is_checked():
    # native GTK windows: GTK paints them with the theme's own radius and image
    assert oks({'nodes': {'gtk4/start/close': node()}}, 'nautilus') == set()
    # the browsers' and Electron 42's buttons take their height from the icon Chromium puts in them
    assert oks({'nodes': {'browser-gtk3/close': node()}}, 'chromium@gtk3') == set()
    assert oks({'nodes': {'browser-gtk3/close': node()}}, 'freetube@gtk3') == set()
    # ... and an Electron app at its own titlebar without its nodes in the probe is not judged
    assert oks({'nodes': {'gtk4/start/close': node()}}, 'bitwarden') == {None}


def test_exemption():
    from tt import rules
    rules.EXEMPT[('Fluent-round-Dark', '*', 'round')] = 'test'
    try:
        got = {c.ok for c in round_checks('Fluent-round-Dark', apps('bitwarden'),
                                          {'nodes': {'electron-gtk3/close': node()}})}
        assert got == {True}
    finally:
        del rules.EXEMPT[('Fluent-round-Dark', '*', 'round')]
