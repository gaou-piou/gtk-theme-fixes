from pathlib import Path

from tt.calibrate import fit
from tt.detect import Measurement

FIX = Path(__file__).parent / 'fixtures/css/Catppuccin-Rosewater-Dark-MB'


def test_fit_finds_top_area_and_insets():
    # the Catppuccin probe values (unit/test_probe.py): at top_area 40 Chromium's model predicts
    # side 20 (inset 0), 16px, pitch 21 — what the screenshot shows
    nodes = {}
    for t in ('minimize', 'maximize', 'close'):
        nodes[f'browser/{t}'] = {'margin': [16, -20, 16, 22], 'border': [0] * 4, 'padding': [3] * 4, 'min': [14, 14]}
        nodes[f'browser/{t}/image'] = {'margin': [0] * 4, 'border': [0] * 4, 'padding': [0] * 4, 'min': [0, 0]}
    nodes['browser/header'] = {'margin': [0] * 4, 'border': [0] * 4, 'padding': [0, 8, 0, 6], 'min': [0, 0]}
    left = Measurement('measured', side=20, top=12, size=(16, 16), pitches=[21, 21])
    right = Measurement('measured', side=22, top=12, size=(16, 16), pitches=[21, 21])
    c = fit({'nodes': nodes}, 'browser', left, right)
    assert c['top_area'] == 40 and c['inset_left'] == 0 and c['inset_right'] == 2
