"""The invariants every theme must keep, checked on measured apps.

close-gap     the outer window button as far from the window side as from the top (user decision
              2026-10-23; was 1px closer); Helium exempt (its 34px tab strip puts the buttons higher)
              (Chromium's tab strip puts them at top 12, Helium's at 9, from the same CSS)
spacing       the buttons equally spaced (centre to centre, within 1px)
size          Chromium-based apps: the buttons as big as Nautilus' (within 1px)
match-native  Chromium-based apps: spaced like Nautilus' (within 1px per pitch)
mark          Chromium-based apps: the outer button's circle or glyph as bright as Nautilus' (±7%, at
              least ±10 luminance; Chromium under GTK4 drew glyphs at their alpha squared, 2026-10-23);
              focused views only (Chromium and Electron do not dim their buttons in :backdrop)
round         Chromium-based apps: a button the theme rounds to a circle (border-radius of half its
              shorter side, as 9999px/50% are) must be square: Chromium and Electron paint that box
              themselves, a rounded 28x24 box is a stadium (tt/round.py)
menu-item     Chromium browsers (GTK4): the hovered item of a context menu or bookmark folder is inset
              from the menu's edges and shows the theme's own radius, not a square or smaller one
              (tt/menu.py; read from the probe, like round)
seam          no 1px horizontal line 2-8px below the window's top edge across the headerbar: the
              theme's hairline belongs on the edge. Orchis, Colloid, Lavanda and Orianin drew it
              3px down in a collapsed toolbar bar (Nautilus' pathbar, GNOME Extensions' top bar,
              2026-10-26); the generic fixes-4.0 now give that bar's 3px gap to the headerbar
square        the close (outer) window button as wide as it is tall (±1px): a circle must not be an oval. A header
              bar's children fill its row, so a taller neighbour (the 34px view switcher of an
              extension's settings, next to Lavanda's 32px buttons) stretched the mac circles to
              14x16 (user, 2026-11-10; generic fixes-4.0 `headerbar viewswitcher.wide`)
icon-square   GTK3 header bars: the icon-only buttons (image button, toggle, menu button) as wide as they
              are tall and alike (±1px; Colloid 34x36, Graphite 36x38, Orchis 36x40, Lavanda's menu button 32
              next to 34px ones, user 2026-12-17; tt/icons.py, from the probe)
hover         themetest --hover: minimize and maximize show their glyph (in proportion to the circle), close a dot,
              with the pointer on the button (tt/hovercheck.py; Chromium's buttons stayed empty, 2026-11-30)
parity        every .nautilus-window rule also for .nautilus-file-chooser (tt/parity.py, from the probe)
"""
from dataclasses import dataclass

from .apps import by_name
from .recipes import family_of

RULES = ('close-gap', 'spacing', 'size', 'match-native', 'mark', 'round', 'menu-item', 'seam', 'square', 'icon-square', 'hover', 'parity')
CHROMIUM_KINDS = ('browser', 'browser-gtk3', 'electron', 'electron-gtk3', 'electron-legacy')
REFERENCE = 'nautilus'
# a seam this close below the window's top edge is the theme's hairline drawn on the wrong node (the
# band is part of detect.SEAM_BAND; a control's own outline inside the headerbar sits lower, e.g.
# MacTahoe's pathbar at y=9)
SEAM_Y = 8
# (theme or '*', app or '*', rule) -> reason: exceptions the user decided on (Task 9 of PLAN.md)
EXEMPT = {
    # the 1px lines at y=6-7 across x 315-779 are the outline of MacTahoe's pill-shaped view switcher
    # (an extension's settings), not the headerbar's hairline (checked on the screenshot, 2026-11-10)
    ('MacTahoe-Dark-solid-alt', 'extension-prefs', 'seam'): "MacTahoe's view switcher pill outline (2026-11-10)",
    # GNOME Web's address entry is wide enough to count as a line, and its outline starts 6px down
    **{(theme, 'epiphany', 'seam'): "GNOME Web's address entry outline (2026-12-27)"
       for theme in ('Jasper-Dark-Dracula', 'Jasper-Mac-Dark-Dracula', 'MacTahoe-Dark-solid-alt')},
    # Black Box's folder tab outline: with the 14px mac circles the tab is wide enough to count as a line
    # (the normal build draws the same outline at the same height, checked on the screenshots)
    ('Fluent-round-Mac-Dark', 'blackbox-tabs', 'seam'): "Black Box's tab outline (2026-12-29)",
    # Lavanda's faint 24px circle ends 1px under the top of the short --app top area: the detector
    # takes it for the window's border and measures the 8px glyph
    ('Lavanda-Dark', 'chrome-app', 'size'): 'faint circle against the window top edge (2026-12-27)',
    # the browsers follow Chromium's 40px tab strip (Chromium, Chrome, Brave); Helium's 34px one puts
    # its buttons higher with the same CSS (user decision 2026-10-23)
    ('*', 'helium', 'close-gap'): "Helium's 34px tab strip: buttons higher than Chromium's (2026-10-23)",
    ('*', 'helium@gtk3', 'close-gap'): "Helium's 34px tab strip: buttons higher than Chromium's (2026-10-23)",
    # a Chrome window without a tab strip reads the same header nodes as the tabbed one, so its side gap
    # is the browsers'; its top area is shorter and puts the buttons higher (2026-11-24)
    ('*', 'chrome-app', 'close-gap'): "Chrome --app / DevTools: shorter top area, the browsers' side gap (2026-11-24)",
    # Electron 42 (FreeTube) ignores button margins: Electron's side gap is all header padding and
    # its buttons stay 6px apart, narrower than the native ones in these themes (user decision
    # 2026-10-22: the side gap right for both Electron generations first)
    **{(theme, app, 'match-native'): 'Electron: buttons 6px apart, Electron 42 ignores margins (2026-10-22)'
       for theme in ('Jasper-Dark-Dracula', 'Magnetic-Dark', 'Colloid-Dark', 'Lavanda-Dark', 'Graphite-Dark',
                     'Orchis-Dark-Dracula', 'Fluent-round-Dark', 'Orianin-Dark-Nord')
       for app in ('bitwarden', 'bitwarden@gtk3', 'freetube', 'freetube@gtk3', 'vesktop',
                   'muster-agent', 'muster-agent@gtk3')},
    # Chromium and Electron draw the icon theme's glyph, not the theme's: 8px in GTK4, 10px in GTK3
    # and in :backdrop, where these themes' own glyphs differ (user decision 2026-10-22, after the
    # sheets); position and spacing stay checked
    **{(theme, '*', 'size'): "Chromium/Electron glyph comes from the icon theme (2026-10-22)"
       for theme in ('Graphite-Dark', 'Orchis-Dark-Dracula', 'Fluent-round-Dark', 'Orianin-Dark-Nord')},
    # rule `round`: Electron paints the theme's button box itself, so a 9999px radius on a box that
    # is not square is an oval, not a circle. Orchis' Electron box was 28x24 until 2026-10-26 (fixed
    # in its variables.scss); these themes have the same, not fixed yet.
}
# the families that set $chromium-gtk3-side (tests/tt/recipes.py family_of names)
GTK3_CLOSE_MARGIN = {'relic', 'jasper-gtk-theme-fixed-git', 'magnetic-gtk-theme-fixed-git', 'colloid-gtk-theme-fixed-git',
                     'lavanda-gtk-theme-fixed-git', 'graphite-gtk-theme-fixed-git', 'orchis-theme-fixed-git',
                     'fluent-gtk-theme-fixed-git', 'orianin-gtk-theme-fixed-git'}
# (app, rule) -> (views, reason): exceptions for some views only, in the GTK3_CLOSE_MARGIN families
EXEMPT_VIEWS = {
    # FreeTube (Electron 42, ClientFrameViewLinux) adds the GTK3 browser header padding to its own,
    # so under GTK3 the browsers take their side gap as the close button's margin, which faces the
    # other buttons when they are on the right (user decision 2026-10-22)
    **{(f'{b}@gtk3', rule): (('active-right', 'backdrop-right'),
                             'GTK3 browsers: right layout not fixed, FreeTube first (2026-10-22)')
       for b in ('chromium', 'helium', 'brave', 'chrome')
       for rule in ('close-gap', 'spacing', 'match-native')},
}


@dataclass
class Check:
    theme: str
    app: str
    view: str
    rule: str
    ok: bool | None          # None: could not be checked (unmeasured, no reference)
    detail: str = ''


def _kind(app):
    try:
        return by_name(app).kind
    except KeyError:
        return ''


def _exempt(theme, app, rule, view=None):
    views, why = EXEMPT_VIEWS.get((app, rule), ((), None))
    if view in views and family_of(theme) in GTK3_CLOSE_MARGIN:
        return why
    return next((EXEMPT[k] for k in ((theme, app, rule), ('*', app, rule), (theme, '*', rule)) if k in EXEMPT), None)


def check_rules(theme, apps):
    out = []
    ref = apps.get(REFERENCE)
    for name, res in apps.items():
        for view, m in res.views.items():
            def add(rule, ok, detail):
                why = _exempt(theme, name, rule, view)
                if why and ok is False:
                    ok, detail = True, f'exempt ({why}): {detail}'
                out.append(Check(theme, name, view, rule, ok, detail))
            if m.status != 'measured':
                for rule in ('close-gap', 'spacing'):
                    add(rule, None, f'unmeasured: {m.reason}')
                continue
            add('close-gap', m.side == m.top, f'side {m.side}, top {m.top}')
            add('spacing', not m.pitches or max(m.pitches) - min(m.pitches) <= 1, f'pitches {m.pitches}')
            # the outer (close) button only: glyph themes draw a minimize dash (8x2) beside the square marks
            w, h = m.size
            add('square', abs(w - h) <= 1, f'close button {w}x{h}')
            down = [ln for ln in m.lines if ln[0] <= SEAM_Y]
            if down:
                detail = 'line ' + ', '.join(f'y={y} x {x0}-{x1}' for y, x0, x1 in down) + ' below the top edge'
            elif m.lines:
                detail = 'only lower lines: ' + ', '.join(f'y={y}' for y, _, _ in m.lines)
            else:
                detail = 'no line in the headerbar'
            add('seam', not down, detail)
            if _kind(name) not in CHROMIUM_KINDS:
                continue
            r = ref.views.get(view) if ref else None
            if r is None or r.status != 'measured':
                for rule in ('size', 'match-native', 'mark'):
                    add(rule, None, f'no measured {REFERENCE} {view}')
                continue
            add('size', all(abs(a - b) <= 1 for a, b in zip(m.size, r.size)), f'{m.size} vs {REFERENCE} {r.size}')
            # focused views only: Chromium and Electron keep their buttons bright in :backdrop
            if view.startswith('active') and m.mark and r.mark:
                add('mark', abs(m.mark - r.mark) <= max(10, r.mark * 7 // 100), f'mark {m.mark} vs {REFERENCE} {r.mark}')
            elif view.startswith('active'):
                add('mark', None, 'no mark in this measurement (run before 2026-10-23)')
            # fewer buttons (Vesktop: 2): Nautilus' pitches next to the close button
            n = len(m.pitches)
            near = r.pitches[:n] if view.endswith('left') else r.pitches[len(r.pitches) - n:]
            add('match-native', 0 < n <= len(r.pitches) and all(abs(a - b) <= 1 for a, b in zip(m.pitches, near)),
                f'pitches {m.pitches} vs {REFERENCE} {r.pitches}')
        for button, (ok, detail) in res.hover.items():
            _add = Check(theme, name, 'active-right', 'hover', ok, f'{button}: {detail}')
            why = _exempt(theme, name, 'hover', 'active-right')
            if why and not ok:
                _add = Check(theme, name, 'active-right', 'hover', True, f'exempt ({why}): {button}: {detail}')
            out.append(_add)
    return out
