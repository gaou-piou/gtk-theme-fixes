"""Header bar text buttons in every theme (2026-10-27): python3 proto/textbuttons.py OUT [--installed] THEME...

Runs textbuttons-probe.py in a test session per theme (the text buttons forced to :hover), saves
OUT/<theme>.png (the header) and OUT/<theme>.json (rects, paddings, rule locations), then prints
for each text button: side gap / vertical gap around the letters (text ink), button height.
Default: themes built from the dev fixes (tt.build); --installed: /usr/share/themes.
"""
import glob, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from tt.session import Session  # noqa: E402
from tt.theme import ThemeRef  # noqa: E402

PROBE = HERE / 'textbuttons-probe.py'


def one(t, out, installed):
    try:
        if installed:
            ref = ThemeRef.installed(t)
        else:
            from tt.build import build
            ref = build(t)
        with Session(ref) as s:
            js = s.run.tmp / 'tb.json'
            win = s.launch(['python3', '-I', str(PROBE), str(js), 'hover'], env={'GDK_BACKEND': 'wayland'})
            for _ in range(40):
                if js.exists() and js.stat().st_size:
                    break
                time.sleep(0.25)
            time.sleep(0.5)
            img, (x0, y0, x1, y1) = s.shot(win, s.run.tmp / 'shot.png')
            img.crop((x0, y0, x1, y0 + 130)).save(out / f'{t}.png')
            d = json.loads(js.read_text())
            (out / f'{t}.json').write_text(json.dumps(d, indent=1))
            s.close(win)
        return t, 'ok'
    except Exception as e:
        return t, f'ERR {e}'


def table(out):
    print(f"{'theme':30} | {'Open hb':>12} | {'Save hb':>12} | {'▾ w':>4} | {'Cancel hb':>12} | {'Body btn':>12} | {'Body split':>12}")
    print('   (side gap / vertical gap around the letters, button height)')
    for f in sorted(glob.glob(str(out / '*.json'))):
        W = {w['widget']: w for w in json.load(open(f))['widgets']}

        def cell(name, idx=0):
            b = W[name]['buttons'][idx]
            if 'inset' not in b or 'text_ink_h' not in b:
                return '-'
            return f"{b['inset']['left']:>4g}/{(b['rect'][3] - b['text_ink_h']) / 2:<4g}h{b['rect'][3]:g}"
        print(f"{Path(f).stem:30} | {cell('open'):>12} | {cell('save'):>12} | {W['save']['buttons'][1]['rect'][2]:>4g}"
              f" | {cell('cancel'):>12} | {cell('body-button'):>12} | {cell('body-split'):>12}")


if __name__ == '__main__':
    args = sys.argv[1:]
    installed = '--installed' in args
    args = [a for a in args if a != '--installed']
    out = Path(args[0]); out.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(3) as ex:
        for t, r in ex.map(lambda t: one(t, out, installed), args[1:]):
            if r != 'ok':
                print(t, r, flush=True)
    table(out)
