import pytest

from tt.detect import Measurement
from tt.measure_app import VIEWS, AppResult
from tt import baseline, results
from tt.rules import check_rules


def m(side, top, size=16, pitches=(22, 22)):
    return Measurement('measured', side=side, top=top, size=(size, size), pitches=list(pitches))


def app(name, meas):
    return AppResult(name, 'v1', {v: meas for v in VIEWS})


def checks(apps, rule=None):
    out = check_rules('T', {a.app: a for a in apps})
    return [c for c in out if rule is None or c.rule == rule]


def oks(apps, rule, name):
    return {c.ok for c in checks(apps, rule) if c.app == name}


def test_close_gap():
    # user decision 2026-10-23: the outer button as far from the side as from the top (was top - 1)
    assert oks([app('nautilus', m(15, 15))], 'close-gap', 'nautilus') == {True}
    assert oks([app('nautilus', m(14, 15))], 'close-gap', 'nautilus') == {False}
    assert oks([app('chromium', m(20, 12))], 'close-gap', 'chromium') == {False}
    assert oks([app('text-editor', m(14, 12))], 'close-gap', 'text-editor') == {False}


def test_spacing_uses_pitch():
    glyphs = Measurement('measured', side=18, top=19, size=(10, 10), pitches=[36, 36], gaps=[27, 28])
    assert oks([app('nautilus', glyphs)], 'spacing', 'nautilus') == {True}
    assert oks([app('nautilus', m(15, 15, pitches=(22, 29)))], 'spacing', 'nautilus') == {False}


def test_match_native_elementwise():
    nat = app('nautilus', m(15, 15))
    assert oks([nat, app('chromium', m(11, 12, pitches=(21, 21)))], 'match-native', 'chromium') == {True}
    assert oks([nat, app('helium', m(11, 12, pitches=(27, 27)))], 'match-native', 'helium') == {False}
    assert oks([nat, app('bitwarden', m(13, 14, size=14))], 'size', 'bitwarden') == {False}


def test_match_native_only_for_chromium_based():
    assert not [c for c in checks([app('nautilus', m(15, 15)), app('gedit', m(15, 15))]) if c.rule == 'match-native']


def test_match_native_without_nautilus_is_unknown():
    assert oks([app('chromium', m(11, 12))], 'match-native', 'chromium') == {None}


def test_unmeasured_never_ok():
    u = Measurement('unmeasured', 'no row')
    assert {c.ok for c in checks([app('nautilus', u)])} == {None}


def test_square():
    # an oval close button: Lavanda's mac circle, 14x16 beside the 34px view switcher of an
    # extension's settings (2026-11-10)
    oval = Measurement('measured', side=15, top=15, size=(14, 16), pitches=[20, 20],
                       buttons=[(15, 15, 28, 30)])
    assert oks([app('extension-prefs', oval)], 'square', 'extension-prefs') == {False}
    assert oks([app('extension-prefs', m(15, 15, size=14))], 'square', 'extension-prefs') == {True}
    # a glyph theme's minimize dash (8x2) beside its square close mark is not an oval button: only
    # the outer button counts
    glyphs = Measurement('measured', side=15, top=15, size=(8, 8), pitches=[24, 24],
                         buttons=[(15, 15, 22, 22), (39, 20, 46, 21), (63, 14, 72, 23)])
    assert oks([app('nautilus', glyphs)], 'square', 'nautilus') == {True}
    # a window with a single window button has no pitch to compare: spacing must not choke on it
    single = Measurement('measured', side=15, top=15, size=(14, 14), pitches=[], buttons=[(15, 15, 28, 28)])
    assert oks([app('extension-prefs', single)], 'spacing', 'extension-prefs') == {True}


def test_seam():
    # a 1px line just below the window's top edge across the headerbar (Orchis/Colloid/Lavanda: the
    # content pane's headerbar hairline, 3px into the window, 2026-10-26)
    top = Measurement('measured', side=15, top=15, size=(10, 10), pitches=[36, 36], lines=[(3, 300, 1080)])
    assert oks([app('nautilus', top)], 'seam', 'nautilus') == {False}
    # a control's own outline inside the headerbar sits lower (MacTahoe's pathbar at y=9)
    low = Measurement('measured', side=15, top=15, size=(10, 10), pitches=[36, 36], lines=[(9, 370, 950)])
    assert oks([app('nautilus', low)], 'seam', 'nautilus') == {True}
    assert oks([app('nautilus', m(15, 15))], 'seam', 'nautilus') == {True}


def test_exemption(monkeypatch):
    monkeypatch.setitem(__import__('tt.rules', fromlist=['EXEMPT']).EXEMPT,
                        ('*', 'text-editor', 'close-gap'), 'user decision 2026-10-22')
    c = [c for c in checks([app('text-editor', m(14, 12))], 'close-gap')]
    assert {x.ok for x in c} == {True} and all('exempt' in x.detail for x in c)


@pytest.fixture
def tmp_baselines(tmp_path, monkeypatch):
    monkeypatch.setattr(baseline, 'BASELINES', tmp_path)
    monkeypatch.setattr(baseline, 'ACCEPTED', tmp_path / 'accepted')
    return tmp_path


def run_of(apps, probe=None, env=None):
    return results.RunResult('r1', env or {'settings': {'font': 'Inter Variable 11'}},
                             {'T': results.ThemeResult(probe or {'nodes': {}}, {a.app: a for a in apps})})


def test_accept_refuses_failed_without_force(tmp_baselines):
    run = run_of([app('chromium', m(20, 12))])
    with pytest.raises(baseline.AcceptError):
        baseline.accept(run)
    baseline.accept(run, force=True)
    assert baseline.load('T')['apps']['chromium']['active-left']['side'] == 20


def test_accept_refuses_unmeasured_even_with_force(tmp_baselines):
    with pytest.raises(baseline.AcceptError):
        baseline.accept(run_of([app('nautilus', Measurement('unmeasured', 'x'))]), force=True)


def test_baseline_roundtrip_and_compare(tmp_baselines):
    baseline.accept(run_of([app('nautilus', m(15, 15))]))
    assert all(c.ok for c in baseline.compare('T', {'nautilus': app('nautilus', m(15, 15))}))
    assert not all(c.ok for c in baseline.compare('T', {'nautilus': app('nautilus', m(13, 15))}))


def test_accept_updates_probe_only_for_accepted_kinds(tmp_baselines):
    probe0 = {'nodes': {'browser/close': {'margin': [1]}, 'gtk4/start/close': {'margin': [1]}}}
    baseline.accept(run_of([app('nautilus', m(15, 15)), app('chromium', m(12, 12))], probe0))
    probe1 = {'nodes': {'browser/close': {'margin': [2]}, 'gtk4/start/close': {'margin': [2]}}}
    baseline.accept(run_of([app('chromium', m(12, 12))], probe1), apps={'chromium'})
    nodes = baseline.load_probe('T')['nodes']
    assert nodes['browser/close']['margin'] == [2] and nodes['gtk4/start/close']['margin'] == [1]


def test_accept_refuses_other_env(tmp_baselines):
    baseline.accept(run_of([app('nautilus', m(15, 15))]))
    with pytest.raises(baseline.AcceptError):
        baseline.accept(run_of([app('nautilus', m(15, 15))], env={'settings': {'font': 'Cantarell 11'}}))


def test_results_save_and_load(tmp_path, monkeypatch):
    monkeypatch.setattr(results, 'RUNS', tmp_path)
    p = results.save(run_of([app('nautilus', m(15, 15))]))
    back = results.load(p)
    assert back.themes['T'].apps['nautilus'].views['active-left'].side == 15
    assert results.load_last().run_id == 'r1'


def test_theme_wide_exemption(monkeypatch):
    import tt.rules as rules
    monkeypatch.setitem(rules.EXEMPT, ('T', '*', 'close-gap'), 'whole theme')
    out = check_rules('T', {'gedit': app('gedit', m(20, 10))})
    assert {c.ok for c in out if c.rule == 'close-gap'} == {True}


def test_layan_dropped():
    # uninstalled 2026-10-22: no longer a representative, so no exemption either
    import tt.rules as rules
    from tt.recipes import REPRESENTATIVES
    assert 'Layan-Dark' not in REPRESENTATIVES and not any(k[0] == 'Layan-Dark' for k in rules.EXEMPT)


def test_browsers_exact_helium_exempt():
    # user decision 2026-10-23: the browsers with Chromium's 40px tab strip (Chromium, Chrome, Brave)
    # exact; Helium's 34px one puts its buttons higher with the same CSS: exempt
    assert oks([app('chromium', m(12, 12))], 'close-gap', 'chromium') == {True}
    assert oks([app('chromium', m(10, 12))], 'close-gap', 'chromium') == {False}
    assert oks([app('chromium@gtk3', m(12, 12))], 'close-gap', 'chromium@gtk3') == {True}
    out = check_rules('T', {'helium': app('helium', m(12, 9)), 'helium@gtk3': app('helium@gtk3', m(12, 9))})
    gaps = [c for c in out if c.rule == 'close-gap']
    assert {c.ok for c in gaps} == {True} and all('exempt' in c.detail for c in gaps)
    assert oks([app('bitwarden', m(14, 14))], 'close-gap', 'bitwarden') == {True}


def test_gtk3_browsers_right_layout_exempt():
    # user decision 2026-10-22: FreeTube (Electron 42) adds the GTK3 browser header padding to its
    # own, so the GTK3 browsers take their side gap as the close button's margin: right only wrong
    out = check_rules('Jasper-Dark-Dracula', {'chromium@gtk3': app('chromium@gtk3', m(30, 12, pitches=(22, 32)))})
    right = {c.ok for c in out if c.view.endswith('right') and c.rule in ('close-gap', 'spacing')}
    left = {c.ok for c in out if c.view.endswith('left') and c.rule == 'close-gap'}
    assert right == {True} and left == {False}


def test_gtk3_right_layout_exempt_only_where_the_fix_is_in():
    # the close margin facing the other buttons comes from $chromium-gtk3-side: a family without it
    # (MacTahoe) keeps its right layout checked
    for theme in ('MacTahoe-Dark-solid-alt', 'Some-New-Theme'):
        out = check_rules(theme, {'chromium@gtk3': app('chromium@gtk3', m(30, 12, pitches=(22, 32)))})
        assert {c.ok for c in out if c.view.endswith('right') and c.rule == 'spacing'} == {False}
    out = check_rules('Gruvbox-Dark', {'chromium@gtk3': app('chromium@gtk3', m(30, 12, pitches=(22, 32)))})
    assert {c.ok for c in out if c.view.endswith('right') and c.rule == 'spacing'} == {True}


def test_electron_pitch_exempt_in_spaced_themes():
    # user decision 2026-10-22: Electron 42 (FreeTube) ignores button margins, so Electron's side gap
    # is all padding and its buttons stay 6px apart; the themes whose native buttons are spaced
    # wider keep Electron out of match-native
    import tt.rules as rules
    for theme in ('Jasper-Dark-Dracula', 'Magnetic-Dark', 'Colloid-Dark', 'Lavanda-Dark', 'Graphite-Dark',
                  'Orchis-Dark-Dracula', 'Fluent-round-Dark', 'Orianin-Dark-Nord'):
        for a in ('bitwarden', 'bitwarden@gtk3', 'freetube', 'freetube@gtk3', 'vesktop'):
            assert (theme, a, 'match-native') in rules.EXEMPT


def test_glyph_size_exempt_in_glyph_themes():
    # user decision 2026-10-22: Chromium and Electron draw the icon theme's glyph (8px in GTK4, 10px
    # in GTK3 and in :backdrop), not the theme's; position and spacing stay checked
    import tt.rules as rules
    nat = app('nautilus', m(15, 15, size=10))
    for theme in ('Graphite-Dark', 'Orchis-Dark-Dracula', 'Fluent-round-Dark', 'Orianin-Dark-Nord'):
        out = check_rules(theme, {'nautilus': nat, 'chromium': app('chromium', m(13, 12, size=8))})
        assert {c.ok for c in out if c.rule == 'size'} == {True}
    out = check_rules('Jasper-Dark-Dracula', {'nautilus': nat, 'chromium': app('chromium', m(13, 12, size=8))})
    assert {c.ok for c in out if c.rule == 'size'} == {False}


def test_accept_is_all_or_nothing(tmp_baselines):
    # a refused theme must not leave the themes before it written
    good = results.ThemeResult({'nodes': {}}, {'nautilus': app('nautilus', m(15, 15))})
    bad = results.ThemeResult({'nodes': {}}, {'nautilus': app('nautilus', Measurement('unmeasured', 'x'))})
    run = results.RunResult('r1', {'settings': {}}, {'A': good, 'B': bad})
    with pytest.raises(baseline.AcceptError):
        baseline.accept(run)
    assert baseline.load('A')['apps'] == {}


def test_partial_accept_leaves_nodes_other_kinds_read(tmp_baselines):
    # electron/* is read by Bitwarden (electron) and FreeTube (electron-legacy): accepting Bitwarden
    # alone must not move FreeTube's probe baseline, nor the CSS hashes of the kinds not accepted
    p0 = {'nodes': {'electron/close': {'margin': [1]}}, 'css_sha256': {'gtk3': 'a'}}
    baseline.accept(run_of([app('nautilus', m(15, 15)), app('bitwarden', m(14, 14, size=16)),
                            app('freetube', m(14, 14, size=16))], p0))
    p1 = {'nodes': {'electron/close': {'margin': [2]}}, 'css_sha256': {'gtk3': 'b'}}
    baseline.accept(run_of([app('nautilus', m(15, 15)), app('bitwarden', m(14, 14, size=16))], p1),
                    apps={'bitwarden'}, force=True)
    probe = baseline.load_probe('T')
    assert probe['nodes']['electron/close']['margin'] == [1] and probe['css_sha256'] == {'gtk3': 'a'}


def test_match_native_with_fewer_buttons_compares_next_to_close():
    # Vesktop has 2 buttons (minimize, close): its one pitch is Nautilus' pitch next to the close
    # button, the first one with the buttons on the left, the last one on the right
    nat = AppResult('nautilus', 'v1', {v: m(15, 15, pitches=(24, 31) if v.endswith('left') else (31, 24))
                                       for v in VIEWS})
    ves = app('vesktop', m(13, 14, pitches=(24,)))
    out = check_rules('T', {'nautilus': nat, 'vesktop': ves})
    assert {c.ok for c in out if c.rule == 'match-native'} == {True}
    bad = app('vesktop', m(13, 14, pitches=(31,)))
    assert {c.ok for c in check_rules('T', {'nautilus': nat, 'vesktop': bad}) if c.rule == 'match-native'} == {False}


def test_mark_like_native():
    # Chromium-based apps' buttons as bright (or dark) as Nautilus' (within 7%, at least 10)
    def mc(mark):
        return Measurement('measured', side=12, top=12, size=(10, 10), pitches=[36, 36], mark=mark)
    nat = app('nautilus', mc(204))
    assert oks([nat, app('chromium', mc(195))], 'mark', 'chromium') == {True}
    assert oks([nat, app('chromium', mc(157))], 'mark', 'chromium') == {False}
    assert oks([nat, app('chromium', mc(255))], 'mark', 'chromium') == {False}
    assert not [c for c in checks([nat, app('gedit', mc(60))]) if c.rule == 'mark']


def test_mark_only_for_focused_views():
    # Chromium and Electron keep their buttons bright in :backdrop, Nautilus dims them (Colloid: 196
    # vs 97) in every theme: Chromium's behaviour, not the theme's; only focused views are checked
    nat = AppResult('nautilus', 'v1', {v: Measurement('measured', side=12, top=12, size=(10, 10), pitches=[36, 36],
                                                      mark=204 if v.startswith('active') else 97) for v in VIEWS})
    chrom = app('chromium', Measurement('measured', side=12, top=12, size=(10, 10), pitches=[36, 36], mark=200))
    marks = {c.view: c.ok for c in check_rules('T', {'nautilus': nat, 'chromium': chrom}) if c.rule == 'mark'}
    assert set(marks) == {'active-left', 'active-right'} and set(marks.values()) == {True}


def test_accept_ignores_the_cursor_theme(tmp_baselines):
    # the cursor does not move window buttons: a new cursor theme must not block an accept
    env = {'settings': {'font': 'Inter Variable 11', 'cursor_theme': 'A', 'cursor_size': 24}}
    baseline.accept(run_of([app('nautilus', m(15, 15))], env=env))
    env2 = {'settings': {'font': 'Inter Variable 11', 'cursor_theme': 'B', 'cursor_size': 32}}
    baseline.accept(run_of([app('nautilus', m(15, 15))], env=env2))
    with pytest.raises(baseline.AcceptError):
        baseline.accept(run_of([app('nautilus', m(15, 15))], env={'settings': {'font': 'Cantarell 11'}}))
