"""Fit Chromium's model to the screenshots: the top area its buttons are centred in and the frame
inset on each side, per kind (baselines/calibration.json). The probe's prediction then says
where a CSS change puts the buttons, without starting the apps."""
import json
from collections import Counter
from pathlib import Path

from .probe import chromium_model

CALIBRATION = Path(__file__).resolve().parent.parent / 'baselines' / 'calibration.json'
TOP_AREAS = range(24, 61)


def fit(probe, kind, left, right):
    """top area whose predicted size and pitch match the measurement best, and the insets that
    make the predicted side offset the measured side on the left and on the right"""
    best = None
    for ta in TOP_AREAS:
        p = chromium_model(probe, kind, ta)['pred']
        err = abs(p['size'][0] - left.size[0]) + abs(p['size'][1] - left.size[1]) \
            + sum(abs(p['pitch'] - x) for x in left.pitches)
        if best is None or err < best[0]:
            best = (err, ta, p)
    _, ta, p = best
    return {'top_area': ta, 'inset_left': left.side - p['side_offset'],
            'inset_right': right.side - p['side_offset'], 'error': best[0]}


def calibrate(run, apps=None):
    """per kind: the most common fit over the run's themes"""
    from .apps import by_name
    from .rules import CHROMIUM_KINDS
    fits = {}
    for theme, tr in run.themes.items():
        for name, res in tr.apps.items():
            kind = by_name(name).kind
            if kind not in CHROMIUM_KINDS or (apps and name not in apps):
                continue
            l, r = res.views.get('active-left'), res.views.get('active-right')
            if not (l and r and l.status == r.status == 'measured'):
                continue
            model_kind = 'electron' if kind == 'electron-legacy' else kind
            try:
                f = fit(tr.probe, model_kind, l, r)
            except KeyError:
                continue
            fits.setdefault(name, []).append((theme, f))
    out = {}
    for name, fs in fits.items():
        common = Counter((f['top_area'], f['inset_left'], f['inset_right']) for _, f in fs).most_common(1)[0][0]
        out[name] = {'top_area': common[0], 'inset_left': common[1], 'inset_right': common[2],
                     'themes': {t: f for t, f in fs}}
    return out


def save(cal):
    CALIBRATION.parent.mkdir(parents=True, exist_ok=True)
    CALIBRATION.write_text(json.dumps(cal, indent=1, sort_keys=True) + '\n')
