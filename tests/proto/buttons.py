"""buttons.py <png> [x0 y0 x1 y1] : window-button blobs in the titlebar corner.
Background = most common colour of the region; blobs = 4-connected pixels further than THR from it."""
import sys, json
from collections import Counter
from PIL import Image
THR = 60
def blobs(path, box=(0, 0, 130, 60), minpx=12):
    im = Image.open(path).convert('RGB').crop(box)
    w, h = im.size; px = im.load()
    bg = Counter(px[x, y] for x in range(w) for y in range(h)).most_common(1)[0][0]
    far = lambda p: sum(abs(a - b) for a, b in zip(p, bg)) > THR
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
                out.append(dict(x0=min(xs)+box[0], y0=min(ys)+box[1], x1=max(xs)+box[0], y1=max(ys)+box[1], n=len(pts)))
    return sorted(out, key=lambda b: b['x0'])
if __name__ == '__main__':
    box = tuple(map(int, sys.argv[2:6])) if len(sys.argv) > 5 else (0, 0, 130, 60)
    for b in blobs(sys.argv[1], box): print(b)
