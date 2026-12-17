import importlib.machinery
import importlib.util
from pathlib import Path

from tt.detect import Measurement
from tt.measure_app import VIEWS, AppResult
from tt.report import render
from tt.results import RunResult, ThemeResult
from tt.rules import check_rules

TESTS = Path(__file__).resolve().parent.parent


def cli():
    loader = importlib.machinery.SourceFileLoader('themetest_cli', str(TESTS / 'themetest'))
    spec = importlib.util.spec_from_loader('themetest_cli', loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def test_cli_parses_combinations():
    p = cli().parser()
    a = p.parse_args(['--theme', 'A', '--theme', 'B', '--tag', 'browser', '--app', 'gedit', '--jobs', '2',
                      '--source', 'pkg:/tmp/x'])
    assert (a.cmd, a.theme, a.tag, a.app, a.jobs, a.source) == (None, ['A', 'B'], ['browser'], ['gedit'], 2,
                                                                  'pkg:/tmp/x')
    a = p.parse_args(['accept', '--tag', 'browser', '--force'])
    assert a.cmd == 'accept' and a.tag == ['browser'] and a.force
    a = p.parse_args(['probe', '--theme', 'T', '--extra-css', 'x.css', '--diff'])
    assert a.cmd == 'probe' and a.extra_css == 'x.css' and a.diff
    a = p.parse_args(['sources', '--update', 'colloid-gtk-theme-fixed-git'])
    assert a.cmd == 'sources' and a.update == 'colloid-gtk-theme-fixed-git'
    assert p.parse_args(['--family', 'Graphite', '--all']).all
    a = p.parse_args(['remeasure', '--run', 'R1', '--skip-theme', 'MacTahoe-Dark-solid-alt'])
    assert a.cmd == 'remeasure' and a.run == 'R1' and a.skip_theme == ['MacTahoe-Dark-solid-alt']


def test_report_marks_unmeasured_and_failed():
    good = Measurement('measured', side=15, top=15, size=(16, 16), pitches=[22, 22])
    bad = Measurement('measured', side=20, top=12, size=(16, 16), pitches=[21, 21])
    apps = {'nautilus': AppResult('nautilus', 'v', {v: good for v in VIEWS}),
            'chromium': AppResult('chromium', 'v', {v: bad for v in VIEWS}),
            'gedit': AppResult('gedit', 'v', {v: Measurement('unmeasured', 'no window') for v in VIEWS})}
    run = RunResult('r', {'versions': {}}, {'T': ThemeResult({}, apps)}, ['a warning'])
    text = render(run, {'T': check_rules('T', apps)})
    assert 'a warning' in text
    lines = {l.split()[0]: l for l in text.splitlines() if l.strip() and l.split()[0] in apps}
    assert '✓' in lines['nautilus'] and '✗' not in lines['nautilus']
    assert '✗' in lines['chromium'] and '?' in lines['gedit']
    assert 'close-gap' in text and 'side 20, top 12' in text


def test_report_names_reused_results():
    good = Measurement('measured', side=15, top=15, size=(16, 16), pitches=[22, 22])
    a = AppResult('nautilus', 'v', {v: good for v in VIEWS}, notes=['same probe as Everforest-Dark: not measured again'])
    run = RunResult('r', {}, {'Gruvbox-Dark': ThemeResult({}, {'nautilus': a})})
    assert 'nautilus: same probe as Everforest-Dark' in render(run, {'Gruvbox-Dark': check_rules('Gruvbox-Dark', {'nautilus': a})})


def test_run_report_includes_css_parity(tmp_path, monkeypatch):
    # the parity check comes from the probe, with or without the chooser measured
    from tt import baseline, results
    monkeypatch.setattr(results, 'RUNS', tmp_path)
    monkeypatch.setattr(baseline, 'BASELINES', tmp_path / 'b')
    good = Measurement('measured', side=15, top=15, size=(16, 16), pitches=[22, 22])
    apps = {'nautilus': AppResult('nautilus', 'v', {v: good for v in VIEWS})}
    probe = {'nodes': {}, 'parity': {'nautilus-file-chooser': ['.nautilus-window .x { margin: 1px }']}}
    run = RunResult('r', {'versions': {}}, {'T': ThemeResult(probe, apps)})
    assert cli().report_run(run, {}) == 1
    probe['parity']['nautilus-file-chooser'] = []
    assert cli().report_run(run, {}) == 0
