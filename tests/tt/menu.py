"""Chromium menus: the hovered item is inset from the menu's edges and keeps the theme's radius.

Under GTK4 Chromium paints the hovered entry of a context menu or a bookmark folder with the theme's
own `popover.menu modelbutton:hover` node over the item's full rect, flush to the menu's edges (the
node carries `.chromium`; Chromium lays menus out itself, so margins and padding do not count). The
generic fixes-4.0 inset it with a transparent border and `background-clip: padding-box`, the gap of
Nautilus' sidebar rows, and raise `border-radius` by that border so the visible corners are the
theme's again (`$chromium-menu-item-radius`, 2026-11-03).

What the rule guards, from the probe's `menu/item:hover` (the node Chromium paints) against
`menu/plain:hover` (the theme's own item, without `.chromium`):
 - the item is inset, equally on both sides of each axis;
 - its visible radius equals the theme's own. GTK takes the border of the OTHER axis off each radius
   (rx - top/bottom border, ry - left/right border; measured in Brave 2026-11-03 by pixel rows), so
   `border-radius: R+v / R+h` shows R. Without `$chromium-menu-item-radius` the radius is R-v / R-h:
   a square corner on a theme that rounds its menu items, e.g. 6px under 10px.
Pill radii (>= 100px) are left alone: GTK clamps them to half the box either way. GTK3 mode is not
checked: Chromium draws the highlight itself there and no CSS reaches it.
"""
import re

from .apps import by_name
from .rules import Check, _exempt

CORNER = re.compile(r'border-(?:top-left|top-right|bottom-right|bottom-left)-radius: ([\d.]+)px(?: ([\d.]+)px)?')
KIND = 'browser'
TOLERANCE = 1.0
PILL = 100.0


def radii(node):
    """(rx, ry) of the node's smallest corner, 0 0 when the theme rounds nothing"""
    got = [(float(x), float(y) if y else float(x)) for x, y in CORNER.findall(node.get('style') or '')]
    return min(got) if got else (0.0, 0.0)


def findings(nodes):
    """[reason] the hovered item breaks the rule; [] when it keeps it (None when not probed)"""
    item, plain = nodes.get('menu/item:hover'), nodes.get('menu/plain:hover')
    if not item or not plain:
        return None
    top, right, bottom, left = item['border']
    if not any((top, right, bottom, left)):
        return ['the hovered item is flush to the menu edges (no inset)']
    out = []
    if top != bottom or left != right:
        out.append(f'inset not symmetric: border {top} {right} {bottom} {left}')
    want = radii(plain)[0]
    if want >= PILL:
        return out
    rx, ry = radii(item)
    # GTK subtracts the other axis' border from each radius
    seen = (rx - max(top, bottom), ry - max(left, right))
    if any(abs(s - want) > TOLERANCE for s in seen):
        out.append(f'visible radius {seen[0]:g}x{seen[1]:g}px, the theme\'s item has {want:g}px '
                   f'(border-radius {rx:g}px {ry:g}px under a {top}px/{left}px inset: '
                   'set $chromium-menu-item-radius)')
    return out


def menu_checks(theme, apps, probe):
    """one check per GTK4 Chromium browser: the hovered menu item keeps the theme's radius (none for
    probes from before the menu nodes were recorded)"""
    nodes = (probe or {}).get('nodes')
    if not nodes or 'menu/plain:hover' not in nodes:
        return []
    bad = findings(nodes)
    out = []
    for name in apps:
        try:
            app = by_name(name)
        except KeyError:
            continue
        if app.kind != KIND:
            continue
        ok = not bad
        detail = 'hovered menu item inset, theme radius kept' if ok else '; '.join(bad)
        why = _exempt(theme, name, 'menu-item')
        if why and not ok:
            ok, detail = True, f'exempt ({why}): {detail}'
        out.append(Check(theme, name, 'css', 'menu-item', ok, detail))
    return out
