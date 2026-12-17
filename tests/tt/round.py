"""Round window buttons: a theme that rounds its buttons to a circle needs a square button box.

Chromium and Electron do not let GTK paint their window controls: they build a real GtkButton from
the theme's CSS for every state and draw that image (nav_button_provider_gtk.cc), so the button's
box is the shape on screen. GTK clamps a 9999px radius to half of the box: on a 28x24 box the
background becomes a squashed circle 28 wide and 24 tall - "the action buttons are not round"
(Orchis, Electron, 2026-10-26: $electron-gtk3-button-padding `0 2px` widened a 24x24 box to 28x24 to
line two Electron generations' glyphs up; the screenshot of the forced background was 28x24).

The box is the node's min size plus its padding and border. Only Electron's titlebar is checked: its
`headerbar.default-decoration` buttons have a 24px min size of their own, so the box is the CSS's.
The browsers' (and Electron 42's) `headerbar.header-bar` buttons have no min height, and the box
then follows the size of the icon Chromium puts in them - the icon theme's, not the theme's, which
the probe cannot see: Orchis' browsers are 28x28 on screen where the probe's numbers suggest 28x22.
Native GTK windows are not checked either: GTK paints those with the theme's own radius and
background image, and what a theme draws there is its decision, not a box we can reason about.
"""
import re

from .apps import by_name
from .rules import Check, _exempt

RADIUS = re.compile(r'border-(?:top-left|top-right|bottom-left|bottom-right)-radius: ([\d.]+)(px|%)')
# the kinds whose buttons come from Electron's own titlebar, and the probe nodes they use: Electron
# reads the GTK3 sheet for them even with --gtk-version=4
KINDS = ('electron', 'electron-gtk3')
NODES = 'electron-gtk3'
TYPES = ('close', 'minimize', 'maximize')
STATES = ('', ':backdrop', ':maximized', ':backdrop:maximized')


def box(node):
    """the button's box: its content (the CSS min size) plus padding and border, i.e. what GTK
    paints the background over - and what Chromium renders into an image"""
    pad, bor, mn = node['padding'], node['border'], node['min']
    return (mn[0] + pad[1] + pad[3] + bor[1] + bor[3],
            mn[1] + pad[0] + pad[2] + bor[0] + bor[2])


def radius(node):
    """the smallest of the four corner radii in px, or None when the theme rounds nothing"""
    got = [(float(v), unit) for v, unit in RADIUS.findall(node.get('style') or '')]
    if not got:
        return None
    # a percentage is relative to the box: 50% is half of every side, as round as it gets
    return min(v if unit == 'px' else 1000.0 for v, unit in got)


def findings(kind, nodes):
    """[(node key, w, h, radius)] for the buttons the theme rounds to a circle but leaves non-square"""
    out = []
    for state in STATES:
        for t in TYPES:
            node = nodes.get(f'{kind}/{t}{state}')
            if not node:
                continue
            w, h = box(node)
            r = radius(node)
            if r is None or 2 * r < min(w, h) or abs(w - h) <= 1:
                continue
            out.append((f'{t}{state}', w, h, r))
    return out


def round_checks(theme, apps, probe):
    """one check per Electron app: its window buttons round (none for probes from before the radii
    were recorded)"""
    nodes = (probe or {}).get('nodes')
    if not nodes:
        return []
    out = []
    for name in apps:
        try:
            app = by_name(name)
        except KeyError:
            continue
        if app.kind not in KINDS or app.frame != 'default-decoration':
            continue
        if f'{NODES}/close' not in nodes:
            out.append(Check(theme, name, 'css', 'round', None, f'no {NODES} nodes in the probe'))
            continue
        bad = findings(NODES, nodes)
        ok = not bad
        detail = 'button box square' if ok else \
            (f'{bad[0][1]}x{bad[0][2]} box rounded to a circle (radius {bad[0][3]:g}px) is an oval: '
             + ', '.join(f'{k} {w}x{h}' for k, w, h, _ in bad[:4]))
        why = _exempt(theme, name, 'round')
        if why and not ok:
            ok, detail = True, f'exempt ({why}): {detail}'
        out.append(Check(theme, name, 'css', 'round', ok, detail))
    return out
