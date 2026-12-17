from PIL import Image, ImageDraw
import pytest

from conftest import expected
from tt.detect import measure, window_rect_from_pixels

EXPECTED = {k: v for k, v in expected().items() if v is not None}
EXPECTED_NULL = [k for k, v in expected().items() if v is None]


def measured(img, corner='left', n=3):
    return measure(img, window_rect_from_pixels(img), corner, n)


@pytest.mark.parametrize('name', sorted(EXPECTED))
def test_fixture_buttons(load, name):
    want = EXPECTED[name]
    m = measured(load(name), n=want.get('n', 3))
    assert m.status == 'measured', m.reason
    assert (m.side, m.top, m.size, m.pitches) == (want['side'], want['top'], tuple(want['size']), want['pitches'])


def test_circles_native_gaps(load):
    assert measured(load('circles-nautilus.png')).gaps == [6, 6]


@pytest.mark.parametrize('name', EXPECTED_NULL)
def test_unrecognisable_is_unmeasured(load, name):
    assert measured(load(name)).status == 'unmeasured'


def synthetic(circles):
    img = Image.new('RGB', (400, 300), (255, 0, 255))
    d = ImageDraw.Draw(img)
    d.rectangle((50, 40, 349, 259), fill=(36, 36, 48))
    for x in circles:
        d.ellipse((50 + x, 40 + 14, 50 + x + 15, 40 + 29), fill=(240, 140, 160))
    return img


def test_no_buttons_is_unmeasured():
    assert measured(synthetic([])).status == 'unmeasured'


def test_uneven_spacing_is_measured_not_rejected():
    m = measured(synthetic([14, 36, 66]))
    assert m.status == 'measured' and m.pitches == [22, 30]


def test_right_corner():
    img = synthetic([300 - 1 - 14 - 15, 300 - 1 - 36 - 15, 300 - 1 - 58 - 15])
    m = measured(img, corner='right')
    assert (m.side, m.top, m.size, m.pitches) == (14, 14, (16, 16), [22, 22])


def test_toolbar_row_is_not_window_buttons():
    # Helium in :backdrop right after a layout change: no buttons in the top-right yet, only the
    # toolbar's extension icons ~40px down
    img = Image.new('RGB', (400, 300), (255, 0, 255))
    d = ImageDraw.Draw(img)
    d.rectangle((50, 40, 349, 259), fill=(36, 36, 48))
    for x in (20, 50, 80):
        d.ellipse((350 - 1 - x - 15, 40 + 40, 350 - 1 - x, 40 + 55), fill=(200, 200, 220))
    assert measured(img, corner='right').status == 'unmeasured'


def test_backdrop_measured_near_focused_buttons(load):
    # Magnetic, Chromium in :backdrop: the glyphs nearly vanish and the faint circles are all that
    # is left; without a hint the corner search took a row 111px in. The buttons do not move when
    # the window loses focus, so the focused view's buttons are the hint.
    import json
    from conftest import FIXTURES
    meta = json.loads((FIXTURES / 'run-Magnetic-chromium-backdrop-left.json').read_text())
    img = load('run-Magnetic-chromium-backdrop-left.png')
    m = measure(img, tuple(meta['rect']), 'left', 3, hint=[tuple(b) for b in meta['hint']])
    assert (m.status, m.side, m.top, m.size) == ('measured', 6, 9, (22, 22))


def test_mark_of_the_outer_button():
    # the luminance of the outer button's most distinct pixel (circle or glyph), not its difference
    # from the bar: the browsers' tab strip is another colour than Nautilus' headerbar (relic: 37 vs
    # 32 under the same circles); Chromium under GTK4 drew glyphs at their alpha squared (Colloid 157
    # vs Nautilus 204)
    m = measured(synthetic([14, 36, 58]))
    lum = lambda c: (299 * c[0] + 587 * c[1] + 114 * c[2]) // 1000
    assert m.mark == lum((240, 140, 160))


def sealed(line_y, buttons=(14, 36, 58)):
    """a window with a 1px horizontal line `line_y` below its top edge, across the headerbar"""
    img = synthetic(buttons)
    d = ImageDraw.Draw(img)
    d.line((56, 40 + line_y, 344, 40 + line_y), fill=(58, 60, 71))
    return img


def test_line_in_the_headerbar_is_reported():
    # Orchis/Colloid/Lavanda: the content pane's headerbar hairline, 3px below the window's edge
    m = measured(sealed(3))
    assert m.status == 'measured'
    assert [y for y, _, _ in m.lines] == [3]
    assert m.lines[0][1] >= 5 and m.lines[0][2] <= 295


def test_short_or_low_lines_are_not_seams():
    # a line over a part of the width (a pill's outline) or below the band: not a headerbar seam
    assert measured(sealed(3, buttons=(290, 300, 310))).status == 'unmeasured'  # no buttons either
    img = synthetic([14, 36, 58])
    d = ImageDraw.Draw(img)
    d.line((150, 40 + 3, 250, 40 + 3), fill=(58, 60, 71))      # 100px of a 300px window
    assert measured(img).lines == []
    d = ImageDraw.Draw(synthetic([14, 36, 58]))
    img = sealed(40)                                            # below the band
    assert measured(img).lines == []
