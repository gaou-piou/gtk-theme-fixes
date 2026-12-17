"""Header bar controls as tall as the image buttons, every theme (2026-10-28):
python3 proto/hbcontrols.py OUT installed|build THEME...

A GTK3 window (one header bar per control, next to an image button, and an Evince-like titlebar)
and a GTK4 one (an Adw.HeaderBar with them all) run in a test session per theme; OUT/<theme>.gtk3|gtk4
.json (boxes, margins, paddings, rule locations) and .png. Then a table: each control's height, ✗
when it is not the image button's or it stretched the buttons of its bar. build = the dev fixes
(tt.build), installed = /usr/share/themes. Exit code 1 on any ✗.
"""
import glob, json, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from concurrent.futures import ThreadPoolExecutor
from tt.session import Session
from tt.theme import ThemeRef
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True); src = sys.argv[2]

def one(t):
    try:
        if src == 'installed':
            ref = ThemeRef.installed(t)
        else:
            from tt.build import build
            ref = build(t)
        with Session(ref) as s:
            for g in ('3', '4'):
                js = s.run.tmp / f'hb{g}.json'
                win = s.launch(['python3', '-I', str(HERE / f'hbcontrols-gtk{g}.py'), str(js), 'stay'], env={'GDK_BACKEND': 'wayland'})
                for _ in range(40):
                    if js.exists() and js.stat().st_size: break
                    time.sleep(0.25)
                time.sleep(0.3)
                img, (x0, y0, x1, y1) = s.shot(win, s.run.tmp / 'shot.png')
                img.crop((x0, y0, x1, y1)).save(out / f'{t}.gtk{g}.png')
                (out / f'{t}.gtk{g}.json').write_text(js.read_text())
                s.close(win)
        return t, 'ok'
    except Exception as e:
        return t, f'ERR {e!r}'
SYNTHETIC = {'zoom-entry'}   # GTK4 entry in a vertical box: no real app known
def table(out):
    bad = 0
    for f in sorted(glob.glob(str(out) + '/*.json')):
        d = json.load(open(f)); g3 = f.endswith('gtk3.json')
        if g3:
            ref = d['image-button']['ref']['h']
            rows = {n: (v['control']['h'], v['ref']['h']) for n, v in d.items() if n != 'image-button'}
        else:
            C = d['controls']; ref = round(C['image-button']['frames'][0]['box'][3])
            rows = {n: (round(c['frames'][0]['box'][3]), ref) for n, c in C.items() if n != 'image-button' and c['frames']}
        cells = []
        for n, (h, bar_ref) in rows.items():
            ok = abs(h - ref) <= 1 and abs(bar_ref - ref) <= 1
            if not ok and n not in SYNTHETIC:
                bad += 1
            mark = '' if ok else ('~' if n in SYNTHETIC else '✗')
            cells.append(f"{n}={h:g}" + (f"(buttons {bar_ref:g})" if abs(bar_ref - ref) > 1 else '') + mark)
        print(f"{Path(f).stem:34} button={ref:g} | " + ' '.join(cells))
    print('✗ =', bad, '  (~ = synthetic, informational)')
    return bad


with ThreadPoolExecutor(3) as ex:
    errors = [t for t, r in ex.map(one, sys.argv[3:]) if r != 'ok' and not print(t, r, flush=True)]
sys.exit(1 if table(out) or errors else 0)
