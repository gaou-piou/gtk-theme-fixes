"""Hover check of the window buttons: the pointer on each button of the focused window with the buttons
on the right (themetest --hover). minimize and maximize must show their glyph on hover (a theme that
hides it left Chromium's buttons empty, user 2026-11-30), close must show a dot, and the glyph must be
of a size in proportion to the circle everywhere (native GTK4 draws it at about 43% of the circle,
Chromium and Electron at up to 60%: their icon is always 16px)."""
import time

NAMES = ('minimize', 'maximize', 'close')
DIFF = 60            # summed channel difference from the circle's colour that counts as glyph
GLYPH_MIN, GLYPH_MAX = 0.28, 0.72     # the glyph's longest side as a fraction of the circle


def _diff(a, b):
    return sum(abs(x - y) for x, y in zip(a[:3], b[:3]))


def analyse(img, rect, box, name):
    """(ok, detail, glyph size) of one hovered button; box = (x0, y0, x1, y1) window-relative, inclusive."""
    ox, oy = rect[0], rect[1]
    x0, y0, x1, y1 = (box[0] + ox, box[1] + oy, box[2] + ox, box[3] + oy)
    w, h = x1 - x0 + 1, y1 - y0 + 1
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    px = img.load()
    ring = px[x0 + 2, cy]                     # the circle's colour, near its left edge
    r = int(min(w, h) * 0.42)
    hit = [(x, y) for x in range(cx - r, cx + r + 1) for y in range(cy - r, cy + r + 1)
           if (x - cx) ** 2 + (y - cy) ** 2 <= r * r and _diff(px[x, y], ring) > DIFF]
    if name == 'close':
        centre = _diff(px[cx, cy], ring) > DIFF
        return centre, ('dot' if centre else 'no dot on hover'), 0
    if len(hit) < 5:
        return False, 'no glyph on hover', 0
    size = max(max(x for x, _ in hit) - min(x for x, _ in hit), max(y for _, y in hit) - min(y for _, y in hit)) + 1
    ok = GLYPH_MIN <= size / min(w, h) <= GLYPH_MAX
    return ok, f'glyph {size}px in a {min(w, h)}px circle', size


def check_hover(session, win, m, outdir, app_name):
    """{button: (ok, detail)} for the buttons of measurement `m` (focused view, buttons on the right)."""
    out = {}
    boxes = sorted(m.buttons, key=lambda b: b[0])
    names = NAMES[-len(boxes):] if boxes else ()
    _, rect = session.shot(win, outdir / f'{app_name}-hover-{boxes and names[0]}.png')
    # the first pointer motion of a session lands from the top-left corner: the hot corner opens the
    # overview, Escape closes it again (tt/apps.py _hover)
    session.call('move', x=rect[0] + (rect[2] - rect[0]) // 2, y=rect[1] + (rect[3] - rect[1]) // 2)
    time.sleep(1.0)
    session.call('key', keys=[0xff1b])
    time.sleep(0.5)
    for name, box in zip(names, boxes):
        x, y, x1, y1 = box
        cx, cy = rect[0] + (x + x1) // 2, rect[1] + (y + y1) // 2
        session.call('move', x=cx, y=cy)
        time.sleep(0.8)
        session.call('move', x=cx + 1, y=cy)      # Chromium repaints on the second motion
        time.sleep(1.0)
        img, rect = session.shot(win, outdir / f'{app_name}-hover-{name}.png')
        ok, detail, _ = analyse(img, rect, box, name)
        out[name] = (ok, detail)
    return out
