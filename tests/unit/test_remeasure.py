from pathlib import Path

from tt.detect import Measurement
from tt.measure_app import VIEWS, AppResult
from tt.remeasure import remeasure
from tt.results import RunResult, ThemeResult

FIX = Path(__file__).parent / 'fixtures'


def test_remeasure_uses_current_detector_and_nbuttons():
    shot = FIX / 'run-Catppuccin-vesktop-active-left.png'
    stale = Measurement('unmeasured', 'no row of 3 window buttons in the left corner')
    run = RunResult('old', {'settings': {}}, {'T': ThemeResult({}, {
        'vesktop': AppResult('vesktop', 'v', {v: stale for v in VIEWS}, {'active-left': shot})})})
    new = remeasure(run)
    m = new.themes['T'].apps['vesktop'].views['active-left']
    assert (m.status, m.side, m.top, m.pitches) == ('measured', 15, 15, [22])
    assert new.run_id != 'old' and new.env['remeasured_from'] == 'old'
    # views without a stored shot stay as they were
    assert new.themes['T'].apps['vesktop'].views['backdrop-left'].status == 'unmeasured'


def test_remeasure_skips_selected_themes():
    run = RunResult('old', {}, {'T': ThemeResult({}, {}), 'U': ThemeResult({}, {})})
    assert set(remeasure(run, skip_themes={'U'}).themes) == {'T'}


def test_remeasure_prefers_stored_rect(monkeypatch):
    import tt.remeasure as rm
    calls = []
    monkeypatch.setattr(rm, 'window_rect_from_pixels', lambda img: calls.append(1) or (0, 0, 1, 1))
    shot = FIX / 'run-Catppuccin-vesktop-active-left.png'
    res = AppResult('vesktop', 'v', {v: Measurement('unmeasured', 'x') for v in VIEWS}, {'active-left': shot},
                    rects={'active-left': (398, 190, 1002, 744)})  # Vesktop did not take the Place
    run = RunResult('old', {}, {'T': ThemeResult({}, {'vesktop': res})})
    m = remeasure(run).themes['T'].apps['vesktop'].views['active-left']
    assert calls == [] and m.status == 'measured'


def test_results_keep_rects(tmp_path, monkeypatch):
    from tt import results
    monkeypatch.setattr(results, 'RUNS', tmp_path)
    res = AppResult('vesktop', 'v', {v: Measurement('unmeasured', 'x') for v in VIEWS}, {}, rects={'active-left': (1, 2, 3, 4)})
    p = results.save(RunResult('r', {}, {'T': ThemeResult({}, {'vesktop': res})}))
    assert results.load(p).themes['T'].apps['vesktop'].rects == {'active-left': (1, 2, 3, 4)}


def test_remeasure_snaps_old_shots_to_the_placed_rect(monkeypatch):
    # run 1 stored no rects; a GTK3 window's shadow moves the pixel rect by ~2px
    import tt.remeasure as rm
    monkeypatch.setattr(rm, 'window_rect_from_pixels', lambda img: (38, 38, 1142, 802))
    assert rm._rect_for_old_shot(None) == (40, 40, 1140, 800)
    monkeypatch.setattr(rm, 'window_rect_from_pixels', lambda img: (398, 190, 1002, 744))
    assert rm._rect_for_old_shot(None) == (398, 190, 1002, 744)     # not placed (Vesktop)


def test_remeasure_decides_placement_per_app_from_active_view(monkeypatch):
    import tt.remeasure as rm
    rects = {'a': (38, 38, 1142, 802), 'b': (30, 20, 1150, 810)}   # backdrop: shadow/helper move it
    monkeypatch.setattr(rm, 'window_rect_from_pixels', lambda img: rects[img])
    assert rm._placed_rect({'active-left': 'a', 'backdrop-left': 'b'}, lambda p: p) == rm.PLACED
    rects['a'] = (398, 190, 1002, 744)
    assert rm._placed_rect({'active-left': 'a', 'backdrop-left': 'b'}, lambda p: p) is None


def test_refine_backdrop_uses_focused_buttons():
    import json
    from tt.measure_app import refine_backdrop
    meta = json.loads((FIX / 'run-Magnetic-chromium-backdrop-left.json').read_text())
    active = Measurement('measured', buttons=[tuple(b) for b in meta['hint']], side=6, top=9, size=(22, 22), pitches=[34, 34])
    garbage = Measurement('measured', side=111, top=17, size=(10, 10), pitches=[20, 16])
    res = AppResult('chromium', 'v', {'active-left': active, 'backdrop-left': garbage},
                    {'backdrop-left': FIX / 'run-Magnetic-chromium-backdrop-left.png'},
                    rects={'backdrop-left': tuple(meta['rect'])})
    refine_backdrop(res, 3)
    m = res.views['backdrop-left']
    assert (m.side, m.top, m.size) == (6, 9, (22, 22)) and any('focused' in n for n in res.notes)


def test_refine_backdrop_keeps_consistent_results():
    from tt.measure_app import refine_backdrop
    a = Measurement('measured', buttons=[(1, 1, 2, 2)], side=14, top=15, size=(16, 16), pitches=[22, 22])
    b = Measurement('measured', side=14, top=15, size=(16, 16), pitches=[22, 22])
    res = AppResult('nautilus', 'v', {'active-left': a, 'backdrop-left': b}, {'backdrop-left': 'missing.png'})
    refine_backdrop(res, 3)
    assert res.views['backdrop-left'] is b and not res.notes
