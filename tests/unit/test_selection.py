import pytest

from tt import apps as appmod, baseline, selection
from tt.apps import by_name


def node(m=0):
    return {'margin': [m, 0, 0, 0], 'border': [0] * 4, 'padding': [0] * 4, 'min': [0, 0]}


BASE_PROBE = {'css_sha256': {'gtk4': 'a', 'gtk3': 'b'},
              'nodes': {'browser/close': node(), 'browser-gtk3/close': node(), 'electron/close': node(),
                        'electron-gtk3/close': node(),
                        'gtk4/start/close': node(), 'gtk4-plain/start/close': node(), 'gtk3/start/close': node(),
                        'x11-frame/start/close': node()}}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(baseline, 'BASELINES', tmp_path)
    versions = {a: 'v1' for a in ('nautilus', 'gedit', 'lxappearance', 'bitwarden', 'freetube', 'chromium',
                                  'helium', 'sourcegit', 'bitwarden@gtk3', 'freetube@gtk3', 'chromium@gtk3',
                                  'helium@gtk3')}
    state = {'probe': BASE_PROBE, 'versions': versions}
    baseline._write('probe', 'T', BASE_PROBE)
    baseline._write('measure', 'T', {'env': {}, 'apps': {a: {'_version': 'v1'} for a in versions}})
    # the host's installed apps must not leak in: every app counts as installed
    monkeypatch.setattr(appmod.AppSpec, 'installed', lambda self: True)
    monkeypatch.setattr(selection, '_theme_ref', lambda theme, source: theme)
    monkeypatch.setattr(selection, '_probe', lambda ref: state['probe'])
    monkeypatch.setattr(selection, '_version', lambda app: state['versions'].get(app.name, 'v1'))
    return state


def names(jobs):
    return {a.name for j in jobs for a in j.apps}


def changed(*keys):
    p = {'css_sha256': {'gtk4': 'x', 'gtk3': 'b'}, 'nodes': dict(BASE_PROBE['nodes'])}
    for k in keys:
        p['nodes'][k] = node(5)
    return p


def test_auto_nothing_changed(env):
    jobs, warn = selection.select(['T'])
    assert names(jobs) == set() and warn == []


def test_auto_selects_kind_of_changed_node(env):
    env['probe'] = changed('browser/close')
    assert names(selection.select(['T'])[0]) == {'chromium', 'helium', 'nautilus'}


def test_auto_gtk3_section_change_selects_gtk3_variants(env):
    # FreeTube (Electron 42) centres its glyphs in the GTK3 browser button box and adds the GTK3
    # browser header padding to its own, under both GTK versions
    env['probe'] = changed('browser-gtk3/close')
    assert names(selection.select(['T'])[0]) == {'chromium@gtk3', 'helium@gtk3', 'freetube', 'freetube@gtk3',
                                                 'bitwarden@gtk3', 'nautilus'}


def test_auto_electron_gtk3_nodes_select_every_electron(env):
    # Electron draws its buttons from the GTK3 default-decoration nodes even with --gtk-version=4
    env['probe'] = changed('electron-gtk3/close')
    assert names(selection.select(['T'])[0]) == {'bitwarden', 'freetube', 'bitwarden@gtk3', 'freetube@gtk3',
                                                 'nautilus'}


def test_auto_electron_nodes_select_both_electron_kinds(env):
    env['probe'] = changed('electron/close')
    assert names(selection.select(['T'])[0]) == {'bitwarden', 'freetube', 'nautilus'}


def test_auto_plain_gtk4_node_selects_gtk4(env):
    # the file chooser is a gtk4 primary too: a GTK4 change is checked on both Nautilus windows, and on
    # Text Editor, whose header bar sits in a `fullscreenbox`
    env['probe'] = changed('gtk4-plain/start/close')
    assert names(selection.select(['T'])[0]) == {'nautilus', 'nautilus-chooser', 'text-editor'}


def test_auto_version_change(env):
    env['versions']['freetube'] = 'v2'
    assert names(selection.select(['T'])[0]) == {'freetube', 'nautilus'}


def test_auto_css_changed_not_probed_warns(env):
    env['probe'] = {'css_sha256': {'gtk4': 'x', 'gtk3': 'b'}, 'nodes': BASE_PROBE['nodes']}
    jobs, warn = selection.select(['T'])
    assert any('not probed' in w for w in warn)
    assert names(jobs) == {a.name for a in selection.primaries()}


def test_auto_no_baseline_runs_all_primaries(env):
    assert names(selection.select(['U'])[0]) == {a.name for a in selection.primaries()}


def test_tags_or_within_and_across(env):
    jobs, _ = selection.select(['T'], tags={'browser', 'electron'})
    assert names(jobs) == {'chromium', 'helium', 'bitwarden', 'nautilus'}
    jobs, _ = selection.select(['T'], tags={'browser', 'spacing'})
    assert names(jobs) == {'chromium', 'helium', 'nautilus'} and jobs[0].rules == {'spacing'}


def test_tag_gtk_version_3(env):
    assert names(selection.select(['T'], tags={'gtk-version-3'})[0]) == {
        'chromium@gtk3', 'helium@gtk3', 'bitwarden@gtk3', 'freetube@gtk3', 'nautilus'}


def test_app_names(env):
    assert names(selection.select(['T'], apps={'brave'})[0]) == {'brave', 'nautilus'}


def test_all(env):
    from tt.apps import APPS
    assert names(selection.select(['T'], all_=True)[0]) == {a.name for a in APPS}


def test_family_picks_representative():
    assert selection.themes_for(families=['Graphite']) == ['Graphite-Dark']


def test_active_theme_read_from_symlink(tmp_path, monkeypatch):
    t = tmp_path / 'themes/My-Theme/gtk-4.0'
    t.mkdir(parents=True)
    (t / 'gtk.css').write_text('')
    cfg = tmp_path / 'cfg/gtk-4.0'
    cfg.mkdir(parents=True)
    (cfg / 'gtk.css').symlink_to(t / 'gtk.css')
    monkeypatch.setattr(selection, 'USER_GTK4', cfg / 'gtk.css')
    assert selection.active_theme() == 'My-Theme'


def test_runner_x11_job_gets_second_session(monkeypatch, tmp_path):
    from tt import runner
    from tt.detect import Measurement
    from tt.measure_app import VIEWS, AppResult
    opened = []

    class FakeSession:
        def __init__(self, theme, x11=False, **kw):
            self.x11 = x11
        def __enter__(self):
            opened.append(self.x11)
            return self
        def __exit__(self, *a):
            return False

    monkeypatch.setattr(runner, 'Session', FakeSession)
    monkeypatch.setattr(runner, 'measure_app', lambda s, app, out: AppResult(
        app.name, 'v', {v: Measurement('measured', side=1, top=2, size=(1, 1), pitches=[1, 1]) for v in VIEWS}))
    monkeypatch.setattr(runner, 'RUNS', tmp_path)
    job = selection.Job('T', [by_name('nautilus'), by_name('sourcegit')], ref='T', probe={'nodes': {}})
    run = runner.run([job], jobs_n=1)
    assert sorted(opened) == [False, True]
    assert set(run.themes['T'].apps) == {'nautilus', 'sourcegit'}


def test_runner_app_error_becomes_unmeasured(monkeypatch, tmp_path):
    from tt import runner

    class FakeSession:
        def __init__(self, *a, **kw):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    def boom(s, app, out):
        raise RuntimeError('no window')
    monkeypatch.setattr(runner, 'Session', FakeSession)
    monkeypatch.setattr(runner, 'measure_app', boom)
    monkeypatch.setattr(runner, 'RUNS', tmp_path)
    run = runner.run([selection.Job('T', [by_name('gedit')], ref='T', probe={'nodes': {}})], jobs_n=1)
    v = run.themes['T'].apps['gedit'].views['active-left']
    assert v.status == 'unmeasured' and 'no window' in v.reason


def test_missing_app_is_skipped_with_warning(env, monkeypatch):
    from tt import apps as appmod
    monkeypatch.setattr(appmod.AppSpec, 'installed', lambda self: self.name != 'brave')
    jobs, warn = selection.select(['T'], apps={'brave', 'gedit'})
    assert names(jobs) == {'gedit'} and any('brave' in w and 'not installed' in w for w in warn)


def test_missing_primary_is_replaced_by_same_kind(env, monkeypatch):
    from tt import apps as appmod
    monkeypatch.setattr(appmod.AppSpec, 'installed', lambda self: self.name not in ('bitwarden', 'muster-agent'))
    jobs, warn = selection.select(['T'], tags={'electron'})
    assert names(jobs) == {'vesktop', 'nautilus'} and any('bitwarden' in w and 'vesktop' in w for w in warn)


def test_missing_kind_warns(env, monkeypatch):
    from tt import apps as appmod
    monkeypatch.setattr(appmod.AppSpec, 'installed', lambda self: self.kind != 'x11-frame')
    jobs, warn = selection.select(['T'], tags={'x11-frame'})
    assert names(jobs) == set() and any('x11-frame' in w and 'no installed app' in w for w in warn)


def test_custom_tags_select_apps(env, monkeypatch):
    from tt import apps as appmod
    monkeypatch.setattr(appmod, 'APPS', [*appmod.APPS[:1], appmod.AppSpec(
        'blackbox', 'gtk4', ('blackbox',), extra_tags=frozenset({'fix:blackbox-tabs'}))])
    monkeypatch.setattr(selection, 'APPS', appmod.APPS)
    monkeypatch.setattr(appmod.AppSpec, 'installed', lambda self: True)
    assert names(selection.select(['T'], tags={'fix:blackbox-tabs'})[0]) == {'blackbox'}


def test_auto_ignores_kinds_without_baseline(env, tmp_path):
    # only natives are accepted: browser nodes missing from the baseline probe are not "changes"
    baseline._write('measure', 'T', {'env': {}, 'apps': {'nautilus': {'_version': 'v1'}, 'gedit': {'_version': 'v1'}}})
    baseline._write('probe', 'T', {'css_sha256': BASE_PROBE['css_sha256'],
                                   'nodes': {k: v for k, v in BASE_PROBE['nodes'].items() if k.startswith(('gtk4', 'gtk3'))}})
    jobs, warn = selection.select(['T'])
    assert names(jobs) == set()
    assert any('no baseline' in w and 'browser' in w for w in warn)


def test_runner_measures_identical_probes_once(monkeypatch, tmp_path):
    from tt import runner
    from tt.detect import Measurement
    from tt.measure_app import VIEWS, AppResult
    calls = []

    class FakeSession:
        def __init__(self, theme, x11=False, **kw):
            self.theme = theme
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    def fake_measure(s, app, out):
        calls.append((s.theme, app.name))
        return AppResult(app.name, 'v', {v: Measurement('measured', side=1, top=2, size=(1, 1), pitches=[1, 1]) for v in VIEWS})
    monkeypatch.setattr(runner, 'Session', FakeSession)
    monkeypatch.setattr(runner, 'measure_app', fake_measure)
    monkeypatch.setattr(runner, 'RUNS', tmp_path)
    same = {'nodes': {'browser/close': {'margin': [1, 0, 0, 0]}, 'gtk4/start/close': {'margin': [0] * 4}}}
    other = {'nodes': {'browser/close': {'margin': [2, 0, 0, 0]}, 'gtk4/start/close': {'margin': [0] * 4}}}
    apps = [by_name('nautilus'), by_name('chromium')]
    # three relic themes: one family, one fixes set
    A, B, C = 'Catppuccin-Rosewater-Dark-MB', 'Gruvbox-Dark', 'Everforest-Dark'
    jobs = [selection.Job(A, list(apps), ref=A, probe=same), selection.Job(B, list(apps), ref=B, probe=same),
            selection.Job(C, list(apps), ref=C, probe=other)]
    run = runner.run(jobs, jobs_n=1)
    assert sorted(calls) == [(A, 'chromium'), (A, 'nautilus'), (C, 'chromium')]
    assert f'same probe as {A}' in run.themes[B].apps['chromium'].notes[-1]
    assert run.themes[C].apps['nautilus'].notes and f'same probe as {A}' in run.themes[C].apps['nautilus'].notes[-1]


class _OkSession:
    def __init__(self, *a, **kw):
        pass
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False


def _measured(s, app, out):
    from tt.detect import Measurement
    from tt.measure_app import VIEWS, AppResult
    return AppResult(app.name, 'v', {v: Measurement('measured', side=1, top=2, size=(1, 1), pitches=[1, 1])
                                     for v in VIEWS})


def test_runner_reuses_results_only_within_a_family(monkeypatch, tmp_path):
    # the probe signature is the box model only: paint (circles, borders) differs between families
    from tt import runner
    monkeypatch.setattr(runner, 'Session', _OkSession)
    monkeypatch.setattr(runner, 'measure_app', _measured)
    monkeypatch.setattr(runner, 'RUNS', tmp_path)
    probe = {'nodes': {'browser/close': node()}}
    jobs = [selection.Job(t, [by_name('chromium')], ref=t, probe=probe)
            for t in ('Catppuccin-Rosewater-Dark-MB', 'Gruvbox-Dark', 'Jasper-Dark-Dracula', 'Colloid-Dark')]
    run = runner.run(jobs, jobs_n=1)
    notes = {t: run.themes[t].apps['chromium'].notes for t in run.themes}
    assert any('Catppuccin' in n for n in notes['Gruvbox-Dark'])
    assert not notes['Jasper-Dark-Dracula'] and not notes['Colloid-Dark']


def test_runner_session_failure_keeps_the_other_themes(monkeypatch, tmp_path):
    from tt import runner

    class Flaky(_OkSession):
        def __init__(self, ref, **kw):
            self.ref = ref
        def __enter__(self):
            if self.ref == 'Bad':
                raise RuntimeError('session not ready after 60 s')
            return self
    monkeypatch.setattr(runner, 'Session', Flaky)
    monkeypatch.setattr(runner, 'measure_app', _measured)
    monkeypatch.setattr(runner, 'RUNS', tmp_path)
    jobs = [selection.Job(t, [by_name('gedit')], ref=t, probe={'nodes': {}}) for t in ('Bad', 'Good')]
    run = runner.run(jobs, jobs_n=1)
    assert run.themes['Good'].apps['gedit'].views['active-left'].status == 'measured'
    bad = run.themes['Bad'].apps['gedit'].views['active-left']
    assert bad.status == 'unmeasured' and 'not ready' in bad.reason


@pytest.mark.parametrize('active,source,included', [
    ('Orchis-Light-Dracula', 'build', False),   # no recipe: build() raised KeyError and --all died
    ('Orchis-Light-Dracula', 'installed', True),
    ('Layan-Dark', 'build', True),              # not a representative, but a recipe builds it
])
def test_active_theme_joins_only_when_the_source_has_it(monkeypatch, active, source, included):
    monkeypatch.setattr(selection, 'active_theme', lambda: active)
    themes = selection.themes_for(source=source)
    assert (active in themes) == included
    assert set(selection.REPRESENTATIVES) <= set(themes)
