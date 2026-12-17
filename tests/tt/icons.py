"""Square icon buttons in a GTK3 header bar: the `icon-square` rule.

An icon-only button (an image button, a toggle, a menu button: gnome-terminal's search and menu)
has to be as wide as it is tall, and the three alike. The row stretches the buttons to a height
the theme sets ($headerbar-button-height; Orchis' bar leaves 36 of its 38), their width is 24px
plus the theme's side padding, which was sized for other buttons in most themes: Colloid 34x36,
Graphite and Magnetic 36x38, Orchis 36x40, and Lavanda's menu button 32 next to its 34px image
buttons (user, 2026-12-17). generic/fixes-3.0.scss sets the padding from the bar's geometry.

Read from the probe's `gtk3/icon/*` nodes (a real GtkHeaderBar, no session of its own); the
buttons' bounds are without their CSS margins. Judged once per native GTK3 app with a header bar
(`gtk3`), as the GTK3 sheet is what they all read.
"""
from .apps import by_name
from .rules import Check, _exempt

KIND = 'gtk3'
NODES = ('image', 'toggle', 'menu')
TOLERANCE = 1


def findings(nodes):
    """[reason] the icon buttons are not square or not alike; [] when they are (None: not probed)"""
    sizes = {k: nodes[f'gtk3/icon/{k}'].get('bounds') for k in NODES if f'gtk3/icon/{k}' in nodes}
    sizes = {k: (b[2], b[3]) for k, b in sizes.items() if b}
    if not sizes:
        return None
    out = [f'{k} button {w}x{h}' for k, (w, h) in sizes.items() if abs(w - h) > TOLERANCE]
    widths = [w for w, _ in sizes.values()]
    if max(widths) - min(widths) > TOLERANCE:
        out.append('buttons of different widths: ' + ', '.join(f'{k} {w}' for k, (w, _) in sizes.items()))
    return out


def icon_checks(theme, apps, probe):
    """one check per native GTK3 app (none for probes from before the icon nodes were recorded)"""
    bad = findings((probe or {}).get('nodes') or {})
    if bad is None:
        return []
    out = []
    for name in apps:
        try:
            app = by_name(name)
        except KeyError:
            continue
        if app.kind != KIND:
            continue
        ok = not bad
        detail = 'icon buttons square' if ok else '; '.join(bad)
        why = _exempt(theme, name, 'icon-square')
        if why and not ok:
            ok, detail = True, f'exempt ({why}): {detail}'
        out.append(Check(theme, name, 'css', 'icon-square', ok, detail))
    return out
