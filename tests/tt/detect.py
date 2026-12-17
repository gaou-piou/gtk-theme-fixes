"""Window buttons in a screenshot of the test session.

The session paints the desktop #ff00ff; the window rect comes from the shell (session.py) or, for
the stored fixtures, from the pixels. Inside the rect, the buttons are the first row of `n` blobs
in the titlebar corner. The visible button is the theme's button background where it draws one
(Catppuccin circles, Colloid's faint 22px circle), else the glyph (Graphite, Fluent: X / - / □),
as the fixes measure them ($titlebutton-size, $titlebutton-box-height).
"""
from collections import Counter
from dataclasses import dataclass, field

# how far into the window the corner search goes (Layan: Nautilus' buttons come after its 48px sidebar)
CORNER_W = 220
CORNER_H = 70
# blobs starting lower than this are not window buttons: they start 8-20px down in every theme and
# app measured (2026-10-22); browser toolbar icons start at ~40px
ROW_MAX_TOP = 32
# the window's rounded corner and top border: blobs reaching this close to the top edge, or to the
# side edge (a 22px corner's outline reaches below EDGE there: relic's lxappearance, 2026-11-18;
# no window button sits that close to the side)
EDGE = 3
# the outer button sits this close to the corner at most (Layan's Nautilus: 74px)
MAX_SIDE = 120
# a blob this big in either direction is not a button (borders, tab outlines, separators)
MAX_BLOB = 40
MIN_PIXELS = 12
# background distance (sum of |dR|+|dG|+|dB|) of the marks that find the row: the glyphs or solid
# circles, found the same way in every app (a low threshold merges faint shapes with the
# surroundings in some apps and not in others: Lavanda's 24px circles read as 10px glyphs in Text
# Editor). Then each mark grows over FAINT, into its button background where the theme draws one
# (Colloid, Lavanda, Magnetic circles) and into its antialiased edge (Graphite's 10px glyphs).
THRESHOLDS = (60, 30)
FAINT = 10
# how far a mark may grow into its background
GROW = 16
# centre to centre, window buttons are at least this far apart (Helium's 14px buttons: 19px);
# letters of a title are closer
MIN_PITCH = 15
# a 1px horizontal line in the top band of the window: rows SEAM_BAND, a run of at least
# SEAM_SHARE of the window's width, tolerating SEAM_GAP px of interruptions (a glyph over the line)
SEAM_BAND = (2, 36)
SEAM_SHARE = 0.40
SEAM_GAP = 3
SEAM_DELTA = 6
# header colours tried as the background of the row: the most common ones in the corner (the most
# common is a tab or a button in some apps: Chromium's active tab, Text Editor's Open button)
BG_CANDIDATES = 3


@dataclass
class Measurement:
    status: str                      # 'measured' | 'unmeasured'
    reason: str = ''
    buttons: list = field(default_factory=list)   # (x0, y0, x1, y1), window-relative, inclusive
    side: int = 0
    top: int = 0
    size: tuple = (0, 0)
    pitches: list = field(default_factory=list)   # centre to centre
    gaps: list = field(default_factory=list)      # edge to edge, for reference
    mark: int = 0                    # outer button: luminance of its pixel most distinct from the bar
    lines: list = field(default_factory=list)     # (y, x0, x1): 1px horizontal lines in the top band


def _lum(p):
    return (299 * p[0] + 587 * p[1] + 114 * p[2]) // 1000


def is_desktop(p):
    """The #ff00ff desktop and the window shadow over it (darkened magenta: r = b, no green)."""
    return p[1] < 24 and abs(p[0] - p[2]) < 24 and p[0] > 110


def window_rect_from_pixels(img):
    """Bounding box of the largest connected non-desktop area above the panel (fixtures only)."""
    w, h = img.size
    px = img.load()
    step = 2
    gw, gh = w // step, h // step
    full = lambda gy: sum(not is_desktop(px[gx * step, gy * step]) for gx in range(0, gw, 4)) > 0.9 * len(range(0, gw, 4))
    bottom = gh
    gy = gh - 1
    while gy > gh // 2 and not full(gy):     # margin under the panel
        gy -= 1
    while gy > gh // 2 and full(gy):         # the panel
        bottom = gy
        gy -= 1
    cells = {(gx, gy) for gy in range(bottom) for gx in range(gw) if not is_desktop(px[gx * step, gy * step])}
    best = None
    seen = set()
    for c in cells:
        if c in seen:
            continue
        stack, comp = [c], []
        seen.add(c)
        while stack:
            x, y = stack.pop()
            comp.append((x, y))
            for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if n in cells and n not in seen:
                    seen.add(n)
                    stack.append(n)
        if best is None or len(comp) > len(best):
            best = comp
    if not best:
        return None
    xs = [c[0] for c in best]
    ys = [c[1] for c in best]
    return min(xs) * step, min(ys) * step, (max(xs) + 1) * step, (max(ys) + 1) * step


def seams(px, rect):
    """1px horizontal lines inside the window's top band, window-relative (y, x0, x1).

    A line is a row that differs from the rows above and below it by more than SEAM_DELTA over one
    run of at least SEAM_SHARE of the window's width (SEAM_GAP px of interruptions allowed: a
    window button's glyph crosses it). The window's own top edge is not in the band."""
    rx0, ry0, rx1, ry1 = rect
    w = rx1 - rx0
    out = []
    for y in range(ry0 + SEAM_BAND[0], min(ry0 + SEAM_BAND[1], ry1 - 1)):
        cols = [x for x in range(rx0 + 2, rx1 - 2)
                if sum(abs(a - b) for a, b in zip(px[x, y], px[x, y - 1])) > SEAM_DELTA
                and sum(abs(a - b) for a, b in zip(px[x, y], px[x, y + 1])) > SEAM_DELTA]
        if len(cols) < w * SEAM_SHARE:
            continue
        start = prev = cols[0]
        for c in cols[1:] + [None]:
            if c is not None and c - prev <= SEAM_GAP:
                prev = c
                continue
            if prev - start >= w * SEAM_SHARE:
                out.append((y - ry0, start - rx0, prev - rx0))
            if c is not None:
                start = prev = c
    return out


def _blobs(px, box, bg, thr):
    x0, y0, x1, y1 = box
    far = lambda p: sum(abs(a - b) for a, b in zip(p, bg)) > thr and not is_desktop(p)
    seen = set()
    out = []
    for y in range(y0, y1):
        for x in range(x0, x1):
            if (x, y) in seen or not far(px[x, y]):
                continue
            stack, pts = [(x, y)], []
            seen.add((x, y))
            while stack:
                cx, cy = stack.pop()
                pts.append((cx, cy))
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if x0 <= nx < x1 and y0 <= ny < y1 and (nx, ny) not in seen and far(px[nx, ny]):
                        seen.add((nx, ny))
                        stack.append((nx, ny))
            if len(pts) >= MIN_PIXELS:
                xs = [p[0] for p in pts]
                ys = [p[1] for p in pts]
                out.append((min(xs), min(ys), max(xs), max(ys)))
    return out


def _local_bg(px, lim):
    """the most common colour on the border of lim: the header around one button"""
    x0, y0, x1, y1 = lim
    ring = [px[x, y] for x in range(x0, x1 + 1) for y in (y0, y1)] + \
           [px[x, y] for y in range(y0, y1 + 1) for x in (x0, x1)]
    return Counter(ring).most_common(1)[0][0]


def _grow(px, box, b):
    """the mark b extended over the pixels that differ from the header around it by more than
    FAINT and touch it, within GROW px; b itself if that region gets bigger than a button (it
    merged with a tab, a border or a gradient)"""
    x0, y0, x1, y1 = b
    lim = (max(box[0], x0 - GROW), max(box[1], y0 - GROW), min(box[2] - 1, x1 + GROW), min(box[3] - 1, y1 + GROW))
    bg = _local_bg(px, lim)
    far = lambda p: sum(abs(a - c) for a, c in zip(p, bg)) > FAINT and not is_desktop(p)
    seen = set()
    stack = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1) if far(px[x, y])]
    seen.update(stack)
    gx0, gy0, gx1, gy1 = x0, y0, x1, y1
    while stack:
        cx, cy = stack.pop()
        gx0, gy0, gx1, gy1 = min(gx0, cx), min(gy0, cy), max(gx1, cx), max(gy1, cy)
        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            if lim[0] <= nx <= lim[2] and lim[1] <= ny <= lim[3] and (nx, ny) not in seen and far(px[nx, ny]):
                seen.add((nx, ny))
                stack.append((nx, ny))
    touches = gx0 <= lim[0] or gy0 <= lim[1] or gx1 >= lim[2] or gy1 >= lim[3]
    if touches or gx1 - gx0 >= MAX_BLOB or gy1 - gy0 >= MAX_BLOB:
        return b
    return gx0, gy0, gx1, gy1


def _row(blobs, n, corner):
    """The topmost row of n blobs that overlap vertically, nearest the corner."""
    rows = []
    for b in sorted(blobs, key=lambda b: b[1]):
        for r in rows:
            if b[1] <= r['y1'] + 3 and b[3] >= r['y0'] - 3:
                r['b'].append(b)
                r['y0'] = min(r['y0'], b[1])
                r['y1'] = max(r['y1'], b[3])
                break
        else:
            rows.append(dict(y0=b[1], y1=b[3], b=[b]))
    rows = [r for r in rows if len(r['b']) >= n]
    if not rows:
        return None
    for r in sorted(rows, key=lambda r: r['y0']):
        row = sorted(r['b'], key=lambda b: b[0], reverse=(corner == 'right'))[:n]
        row.sort(key=lambda b: b[0])
        centres = [(b[0] + b[2]) / 2 for b in row]
        if all(centres[i + 1] - centres[i] >= MIN_PITCH for i in range(len(row) - 1)):
            return row
    return None


# with a hint (the same window's buttons when focused), only around them, down to fainter marks:
# a theme's :backdrop buttons (Magnetic, Lavanda in Chromium: glyphs nearly gone, faint circles)
HINT_MARGIN = 8
HINT_THRESHOLDS = (60, 30, 15, 8)


def measure(img, rect, corner='left', n=3, hint=None):
    if rect is None:
        return Measurement('unmeasured', 'no window')
    rx0, ry0, rx1, ry1 = rect
    w = rx1 - rx0
    if hint:
        box = (max(rx0 + 1, rx0 + min(b[0] for b in hint) - HINT_MARGIN),
               max(ry0 + EDGE + 1, ry0 + min(b[1] for b in hint) - HINT_MARGIN),
               min(rx1 - 1, rx0 + max(b[2] for b in hint) + HINT_MARGIN + 1),
               min(ry1, ry0 + max(b[3] for b in hint) + HINT_MARGIN + 1))
    elif corner == 'left':
        box = (rx0 + 1, ry0 + 1, rx0 + min(CORNER_W, w), ry0 + CORNER_H)
    else:
        box = (rx1 - min(CORNER_W, w), ry0 + 1, rx1 - 1, ry0 + CORNER_H)
    px = img.load()
    colours = Counter(px[x, y] for x in range(box[0], box[2]) for y in range(box[1], box[3])).most_common(BG_CANDIDATES)
    for bg, thr in ((c, t) for c, _ in colours for t in (HINT_THRESHOLDS if hint else THRESHOLDS)):
        blobs = [b for b in _blobs(px, box, bg, thr)
                 if b[2] - b[0] < MAX_BLOB and b[3] - b[1] < MAX_BLOB
                 and max(b[2] - b[0], b[3] - b[1]) >= 4
                 and EDGE < b[1] - ry0 < ROW_MAX_TOP
                 and EDGE < b[0] - rx0 and EDGE < rx1 - 1 - b[2]]
        row = _row(blobs, n, corner)
        if row:
            row = [_grow(px, box, b) for b in row]
            side = row[0][0] - rx0 if corner == 'left' else rx1 - 1 - row[-1][2]
            if side <= MAX_SIDE:
                break
    else:
        return Measurement('unmeasured', f'no row of {n} window buttons in the {corner} corner')
    rel = [(b[0] - rx0, b[1] - ry0, b[2] - rx0, b[3] - ry0) for b in row]
    outer = rel[0] if corner == 'left' else rel[-1]
    ob = row[0] if corner == 'left' else row[-1]
    mark = _lum(max((px[x, y] for x in range(ob[0], ob[2] + 1) for y in range(ob[1], ob[3] + 1)),
                    key=lambda p: abs(_lum(p) - _lum(bg))))
    centres = [(b[0] + b[2]) / 2 for b in rel]
    return Measurement(
        'measured',
        buttons=rel,
        side=outer[0] if corner == 'left' else w - 1 - outer[2],
        top=outer[1],
        size=(outer[2] - outer[0] + 1, outer[3] - outer[1] + 1),
        pitches=[round(centres[i + 1] - centres[i]) for i in range(len(rel) - 1)],
        gaps=[rel[i + 1][0] - rel[i][2] - 1 for i in range(len(rel) - 1)],
        mark=mark,
        lines=seams(px, rect),
    )
