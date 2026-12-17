from tt.parity import parity_checks, unmatched

W, C = '.nautilus-window', '.nautilus-file-chooser'


def test_rule_for_the_window_only_is_unmatched():
    css = '.nautilus-window .sidebar-pane { background-color: #111; border-radius: 8px; }'
    assert unmatched(css, W, C) == ['.nautilus-window .sidebar-pane { background-color: #111; border-radius: 8px }']


def test_rule_for_both_is_matched():
    css = '.nautilus-window .x, .nautilus-file-chooser .x { margin: 6px; }'
    assert unmatched(css, W, C) == []


def test_counterpart_in_another_rule_counts():
    css = '.nautilus-window .x { margin: 6px; }\n.nautilus-file-chooser .x { margin: 6px; padding: 1px; }'
    assert unmatched(css, W, C) == []


def test_counterpart_with_another_value_is_unmatched():
    css = '.nautilus-window .x { margin: 6px; padding: 2px; }\n.nautilus-file-chooser .x { margin: 6px; padding: 1px; }'
    assert unmatched(css, W, C) == ['.nautilus-window .x { padding: 2px }']


def test_later_rule_wins_for_the_same_selector():
    css = ('.nautilus-window .x { margin: 6px; }\n.nautilus-file-chooser .x { margin: 6px; }\n'
           '.nautilus-window .x { margin: 9px; }')
    assert unmatched(css, W, C) == ['.nautilus-window .x { margin: 9px }']


def test_class_token_boundaries_and_nested_commas():
    css = ('.nautilus-window-like .x { margin: 1px; }\n'
           '.nautilus-window row:not(.a, .b) { margin: 2px; }\n'
           '.nautilus-file-chooser row:not(.a, .b) { margin: 2px; }\n'
           '/* .nautilus-window .comment { margin: 3px; } */\n'
           '@keyframes spin { to { transform: rotate(1turn); } }')
    assert unmatched(css, W, C) == []


def test_parity_checks_from_probe():
    assert parity_checks('T', {'parity': {'nautilus-file-chooser': []}})[0].ok is True
    bad = parity_checks('T', {'parity': {'nautilus-file-chooser': ['.nautilus-window .x { margin: 1px }']}})
    assert bad[0].ok is False and bad[0].app == 'nautilus-chooser' and bad[0].rule == 'parity'
    assert '.nautilus-window .x' in bad[0].detail
    assert parity_checks('T', {'nodes': {}}) == []


def test_relic_catppuccin_before_the_fix_is_unmatched():
    # a relic Catppuccin build from before .nautilus-file-chooser extended .nautilus-window (the
    # unit fixture): the chooser missed the panes and the sidebar rows
    from pathlib import Path
    css = (Path(__file__).parent / 'fixtures/css/Catppuccin-Rosewater-Dark-MB/gtk-4.0/gtk.css').read_text()
    missing = unmatched(css, W, C)
    assert any('.sidebar-pane' in m for m in missing) and any('navigation-sidebar' in m for m in missing)


def test_extend_output_counts_as_the_counterpart():
    # Sass @extend writes `.csd.nautilus-file-chooser` for `window.background.csd.nautilus-window`
    # and reorders compounds: both windows are window.background.csd, so the twin matches the same
    css = ('window.background.csd.nautilus-window .navigation-sidebar > row, '
           '.csd.nautilus-file-chooser .navigation-sidebar > row { min-height: 32px; }\n'
           '.nautilus-window.view, .view.nautilus-file-chooser { background-color: #111; }')
    assert unmatched(css, W, C) == []


def test_negations_and_selectors_with_both_classes_are_left_out():
    css = ('window:not(.nautilus-window) .content-pane headerbar { color: red; }\n'
           '.background.csd.nautilus-window .nautilus-file-chooser treeview.view { padding: 1px; }')
    assert unmatched(css, W, C) == []


def test_a_rule_without_the_state_covers_the_state():
    # Sass drops `.nautilus-file-chooser:backdrop` from an @extend when the stateless
    # `.nautilus-file-chooser` is in the same rule: it matches in :backdrop too
    css = '.nautilus-window.background.csd, .background.csd.nautilus-file-chooser, .nautilus-window.background.csd:backdrop { background-image: none; }'
    assert unmatched(css, W, C) == []
    # a stateless rule with another value does not
    css = '.nautilus-window .x:hover { color: red; }\n.nautilus-file-chooser .x { color: blue; }'
    assert unmatched(css, W, C) == ['.nautilus-window .x:hover { color: red }']


def test_both_sides_cascade_the_same_way():
    # Magnetic: a 6px margin then a 0 margin for both windows, each pair in the same rule; the
    # window's first selector alone is not what Nautilus shows (2026-10-23, a false difference)
    css = ('.nautilus-window .v, .nautilus-file-chooser .v { margin: 0 6px 6px; }\n'
           '.background.csd.nautilus-window .v, .csd.nautilus-file-chooser .v { margin: 0; }')
    assert unmatched(css, W, C) == []
    css += '\nwindow.background.csd.nautilus-file-chooser .v { margin: 0 6px 6px; }'
    assert unmatched(css, W, C) == ['.background.csd.nautilus-window .v { margin: 0 }']
