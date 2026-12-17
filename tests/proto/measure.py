"""measure.py <png> [corner: left|right] : window buttons of the top-most window, relative to it.
The test session paints the desktop #ff00ff, so the window is the non-magenta box above the panel.
Prints JSON: window box, buttons (x0,y0,x1,y1 inside the window), side/top gap of the outer
button, gaps between the visible buttons."""
import sys, json
from collections import Counter
from PIL import Image

MAGENTA = (255, 0, 255)
# the desktop and the window shadow over it (darkened magenta: r = b, no green)
def is_bg(p): return p[1] < 24 and abs(p[0]-p[2]) < 24 and p[0] > 110

def window_box(im):
    w, h = im.size; px = im.load()
    # the panel: bottom rows that are mostly not magenta across the whole width
    full = lambda y: sum(not is_bg(px[x, y]) for x in range(0, w, 7)) > 0.9 * len(range(0, w, 7))
    bottom = h
    y = h - 1
    while y > h // 2 and not full(y): y -= 1          # margin under the panel
    while y > h // 2 and full(y): bottom = y; y -= 1
    xs, ys = [], []
    for y in range(0, bottom, 2):
        for x in range(0, w, 2):
            if not is_bg(px[x, y]): xs.append(x); ys.append(y)
    return min(xs), min(ys), max(xs)+1, min(max(ys)+1, bottom)

def blobs(im, box, thr=60, minpx=12):
    reg = im.crop(box); w, h = reg.size; px = reg.load()
    bg = Counter(px[x, y] for x in range(w) for y in range(h)).most_common(1)[0][0]
    far = lambda p: sum(abs(a-b) for a, b in zip(p, bg)) > thr and not is_bg(p)
    seen = set(); out = []
    for y in range(h):
        for x in range(w):
            if (x, y) in seen or not far(px[x, y]): continue
            st = [(x, y)]; seen.add((x, y)); pts = []
            while st:
                cx, cy = st.pop(); pts.append((cx, cy))
                for nx, ny in ((cx+1, cy), (cx-1, cy), (cx, cy+1), (cx, cy-1)):
                    if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in seen and far(px[nx, ny]):
                        seen.add((nx, ny)); st.append((nx, ny))
            if len(pts) >= minpx:
                xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
                out.append((min(xs), min(ys), max(xs), max(ys), len(pts)))
    return sorted(out)

def measure(path, corner='left', span=(130, 64), nbuttons=3):
    im = Image.open(path).convert('RGB')
    wx0, wy0, wx1, wy1 = window_box(im)
    sw, sh = span
    # skip the 3px window edge/border lines: start the search one row/column in
    box = (wx0+1, wy0+1, wx0+sw, wy0+sh) if corner == 'left' else (wx1-sw, wy0+1, wx1-1, wy0+sh)
    bs = blobs(im, box)
    # window buttons: a row of blobs centred on the same line (flat themes: a close cross next to
    # a 1-2px minimize bar), not borders or separators (longer than any button)
    bs = [b for b in bs if b[2]-b[0] < 40 and b[3]-b[1] < 40]
    ox, oy = box[0]-wx0, box[1]-wy0
    bs = [(b[0]+ox, b[1]+oy, b[2]+ox, b[3]+oy) for b in bs]
    rows = []
    for b in sorted(bs, key=lambda b: (b[1]+b[3])):
        cy = (b[1]+b[3]) / 2
        for r in rows:
            if abs(r['cy'] - cy) <= 2: r['b'].append(b); break
        else: rows.append(dict(cy=cy, b=[b]))
    rows = [r for r in rows if len(r['b']) >= nbuttons]
    bs = sorted(min(rows, key=lambda r: r['cy'])['b']) if rows else []
    bs = bs[:nbuttons] if corner == 'left' else bs[-nbuttons:]
    ww = wx1 - wx0
    res = dict(window=[wx0, wy0, wx1, wy1], buttons=bs)
    if bs:
        outer = bs[0] if corner == 'left' else bs[-1]
        res['side'] = outer[0] if corner == 'left' else ww - 1 - outer[2]
        res['top'] = outer[1]
        res['size'] = [outer[2]-outer[0]+1, outer[3]-outer[1]+1]
        res['gaps'] = [bs[i+1][0] - bs[i][2] - 1 for i in range(len(bs)-1)]
        res['centre_y'] = [ (b[1]+b[3])/2 for b in bs]
    return res

if __name__ == '__main__':
    print(json.dumps(measure(sys.argv[1], *(sys.argv[2:3] or ['left']))))
