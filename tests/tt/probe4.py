"""GTK4 probe, run inside a test session (`python3 -I probe4.py <out.json> chromium|adw [extra.css]`).

Two modes, two processes, because libadwaita replaces the theme: an app that initialises it gets
Adwaita's stylesheet plus the user CSS (~/.config/gtk-4.0/gtk.css), not the theme by name.
- chromium: plain GTK, as Chromium/Electron use it (theme by name + user CSS)
- adw: libadwaita, as Nautilus and mutter-x11-frames use it

Self-contained: -I keeps tt/ off sys.path. The theme comes from the session (settings.ini +
~/.config/gtk-4.0/gtk.css), loaded exactly as in the apps. GTK_CSS_DEBUG=1 keeps each rule's
location, so a node's style lists where every value came from.

Nodes (key "<kind>/<node>[:<state>]", values in [top, right, bottom, left] / [w, h]):
- browser, electron: the boxes Chromium's ui/gtk builds under GTK4 (gtk_util.cc: one GtkBox per
  CSS node with css-name and classes, "chromium" added to every node, each the child of the last;
  nav_button_provider_gtk.cc: header > windowcontrols > button.titlebutton.<type> > image).
  "min" is Chromium's GetMinimumContentSize: gtk_widget_measure minus margin, border, padding.
- gtk4: a real Adw.HeaderBar in an Adw.ApplicationWindow, window controls at the start and the end;
  "bounds" is the button's rect in the window.
- x11-frame: what mutter-x11-frames builds (window.ssd-frame, header widget.default-decoration,
  headerbar.titlebar.default-decoration), as tools/gtk-theme-check.py's frame scene.
"""
import json
import os
import sys
import warnings

os.environ['GTK_CSS_DEBUG'] = '1'
warnings.simplefilter('ignore', DeprecationWarning)

import gi  # noqa: E402
gi.require_version('Gtk', '4.0')
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

MODE = sys.argv[2]
EXTRA = sys.argv[3] if len(sys.argv) > 3 else None
if MODE == 'adw':
    gi.require_version('Adw', '1')
    from gi.repository import Adw  # noqa: E402

LAYOUTS = {'start': 'close,minimize,maximize:', 'end': ':minimize,maximize,close'}
CHROMIUM = {
    'browser': 'window.background.csd > headerbar.header-bar.titlebar',
    'electron': 'window.background.csd > headerbar.default-decoration.titlebar',
}
STYLE_PROPS = ('margin', 'padding', 'border', 'min-width', 'min-height')


def sides(b):
    return [b.top, b.right, b.bottom, b.left]


def style_text(w):
    """the box-model lines of the node's style, each with the location of its rule"""
    txt = w.get_style_context().to_string(Gtk.StyleContextPrintFlags.SHOW_STYLE)
    return '\n'.join(l.strip() for l in txt.splitlines() if l.strip().startswith(STYLE_PROPS))


def box_model(w, content_min=True):
    ctx = w.get_style_context()
    m, b, p = ctx.get_margin(), ctx.get_border(), ctx.get_padding()
    mw = w.measure(Gtk.Orientation.HORIZONTAL, -1)[0]
    mh = w.measure(Gtk.Orientation.VERTICAL, -1)[0]
    if content_min:
        mw -= m.left + m.right + b.left + b.right + p.left + p.right
        mh -= m.top + m.bottom + b.top + b.bottom + p.top + p.bottom
    return dict(margin=sides(m), border=sides(b), padding=sides(p), min=[max(0, mw), max(0, mh)],
                style=style_text(w))


def chromium_nodes(out):
    keep = []
    for kind, path in CHROMIUM.items():
        for maximized in (False, True):
            for backdrop in (False, True):
                parent = None
                for spec in path.split(' > '):
                    name, *classes = spec.split('.')
                    if name == 'window' and maximized:
                        classes.append('maximized')
                    w = Gtk.Box(css_name=name)
                    w.set_css_classes(classes + ['chromium'])
                    if backdrop:
                        w.set_state_flags(Gtk.StateFlags.BACKDROP, False)
                    if parent is not None:
                        w.set_parent(parent)
                    keep.append(w)
                    parent = w
                header = parent
                wc = Gtk.Box(css_name='windowcontrols')
                wc.set_css_classes(['chromium'])
                wc.set_parent(header)
                keep.append(wc)
                suffix = (':backdrop' if backdrop else '') + (':maximized' if maximized else '')
                out[f'{kind}/header{suffix}'] = box_model(header)
                out[f'{kind}/windowcontrols{suffix}'] = box_model(wc)
                for t in ('minimize', 'maximize', 'close'):
                    btn = Gtk.Box(css_name='button')
                    btn.set_css_classes(['titlebutton', t, 'chromium'])
                    btn.set_parent(wc)
                    img = Gtk.Box(css_name='image')
                    img.set_css_classes(['chromium'])
                    img.set_parent(btn)
                    keep += [btn, img]
                    out[f'{kind}/{t}{suffix}'] = box_model(btn)
                    out[f'{kind}/{t}/image{suffix}'] = box_model(img)
    return keep


def menu_nodes(out):
    """the item Chromium paints a hovered menu entry with (gtk_util.cc builds "popover.menu
    modelbutton" the same way); menu/plain is the theme's own item, without .chromium, which is the
    radius the Chromium one has to keep"""
    keep = []
    for key, chromium in (('item', True), ('plain', False)):
        for state in ('', ':hover'):
            pop = Gtk.Box(css_name='popover')
            pop.set_css_classes(['background', 'menu'] + (['chromium'] if chromium else []))
            item = Gtk.Box(css_name='modelbutton')
            item.set_css_classes(['chromium'] if chromium else [])
            item.set_parent(pop)
            if state:
                item.set_state_flags(Gtk.StateFlags.PRELIGHT, False)
            keep += [pop, item]
            out[f'menu/{key}{state}'] = box_model(item)
    return keep


def descendants(w):
    c = w.get_first_child()
    while c:
        yield c
        yield from descendants(c)
        c = c.get_next_sibling()


def iterate(seconds=0.4):
    ctx = GLib.MainContext.default()
    end = GLib.get_monotonic_time() + int(seconds * 1e6)
    while GLib.get_monotonic_time() < end:
        ctx.iteration(False)


def controls(kind, win, out, suffix):
    for wc in (d for d in descendants(win) if d.get_css_name() == 'windowcontrols'):
        side = 'start' if 'start' in wc.get_css_classes() else 'end'
        if 'empty' in wc.get_css_classes():
            continue
        out[f'{kind}/{side}/windowcontrols{suffix}'] = box_model(wc, content_min=False)
        for btn in (d for d in descendants(wc) if d.get_css_name() == 'button'):
            t = next((c for c in ('close', 'minimize', 'maximize') if c in btn.get_css_classes()), None)
            if not t:
                continue
            ok, r = btn.compute_bounds(win)
            node = box_model(btn, content_min=False)
            node.update(classes=list(btn.get_css_classes()),
                        bounds=[round(r.get_x()), round(r.get_y()), round(r.get_width()), round(r.get_height())] if ok else [])
            out[f'{kind}/{side}/{t}{suffix}'] = node
            img = btn.get_first_child()
            if img is not None:
                out[f'{kind}/{side}/{t}/image{suffix}'] = box_model(img, content_min=False)


def native(out):
    settings = Gtk.Settings.get_default()
    wins = {}
    adw = Adw.ApplicationWindow(application=APP, default_width=700, default_height=300)
    tv = Adw.ToolbarView()
    tv.add_top_bar(Adw.HeaderBar())
    tv.set_content(Gtk.Label(label='x'))
    adw.set_content(tv)
    wins['gtk4'] = adw
    gw = Gtk.ApplicationWindow(application=APP, default_width=700, default_height=300)
    gw.set_titlebar(Gtk.HeaderBar())
    wins['gtk4-plain'] = gw
    # mutter-x11-frames: window.ssd-frame with a default-decoration header around a GtkHeaderBar
    fw = Gtk.Window(default_width=700, default_height=300)
    fw.add_css_class('ssd-frame')
    hb = Gtk.HeaderBar()
    hb.add_css_class('titlebar')
    hb.add_css_class('default-decoration')
    header = Adw.Bin(child=hb)
    header.add_css_class('default-decoration')
    fw.set_titlebar(header)
    wins['x11-frame'] = fw
    for w in wins.values():
        w.present()
    for side, layout in LAYOUTS.items():
        settings.set_property('gtk-decoration-layout', layout)
        iterate(0.6)
        for kind, w in wins.items():
            controls(kind, w, out, '')
            w.set_state_flags(Gtk.StateFlags.BACKDROP, False)
        iterate(0.3)
        for kind, w in wins.items():
            controls(kind, w, out, ':backdrop')
            w.unset_state_flags(Gtk.StateFlags.BACKDROP)
    return list(wins.values())


def run(app):
    out = {}
    keep = (chromium_nodes(out) + menu_nodes(out)) if MODE == 'chromium' else native(out)
    json.dump({'gtk': '%d.%d.%d' % (Gtk.get_major_version(), Gtk.get_minor_version(), Gtk.get_micro_version()),
               'nodes': out}, open(sys.argv[1], 'w'), indent=1, sort_keys=True)
    app.quit()


def startup(app):
    if EXTRA:
        prov = Gtk.CssProvider()
        prov.load_from_path(EXTRA)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)


APP = (Adw.Application if MODE == 'adw' else Gtk.Application)(application_id=f'org.themetest.Probe4.{MODE}')
APP.connect('startup', startup)
APP.connect('activate', lambda a: GLib.idle_add(lambda: run(a)))
APP.run([])
