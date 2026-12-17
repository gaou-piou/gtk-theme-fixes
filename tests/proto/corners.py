"""corners.py <dir> <out.png> : top-left 220x70 of every <dir>/*.png, 3x, labelled"""
import sys, glob, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from measure import window_box
from PIL import Image, ImageDraw, ImageFont
d, out = sys.argv[1:3]
f = ImageFont.truetype('/usr/share/fonts/TTF/DejaVuSans-Bold.ttf', 18)
ims = []
for p in sorted(glob.glob(d + '/*.png')):
    im = Image.open(p).convert('RGB')
    try: x0, y0, _, _ = window_box(im)
    except ValueError: x0 = y0 = 0
    im = im.crop((x0, y0, x0 + 220, y0 + 70)).resize((660, 210), Image.NEAREST)
    t = Image.new('RGB', (660, 240), '#111'); t.paste(im, (0, 30))
    ImageDraw.Draw(t).text((6, 4), os.path.basename(p)[:-4], fill='white', font=f); ims.append(t)
cols = 3; rows = (len(ims) + cols - 1) // cols
G = Image.new('RGB', (cols * 670, rows * 250), '#000')
for i, t in enumerate(ims): G.paste(t, ((i % cols) * 670, (i // cols) * 250))
G.save(out)
