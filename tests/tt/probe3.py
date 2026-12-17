"""GTK3 probe, run inside a test session (`python3 -I probe3.py <out.json> [extra.css]`).

Self-contained (see probe4.py). Nodes:
- browser-gtk3, electron-gtk3: Chromium's GTK3 style contexts (gtk_util.cc: a GtkWidgetPath per
  node, G_TYPE_NONE with object name and classes, "chromium" on every node, each context the
  parent of the next); "min" is the min-width/min-height style property, as Chromium reads it.
- gtk3: a real GtkHeaderBar with the window buttons, as a window titlebar; "bounds" in the window.
- gtk3-dd: a GtkDialog without a headerbar of its own: GTK's default-decoration titlebar.
- gtk3/icon/*: the icon-only buttons of a header bar (an image button, a toggle, a menu button),
  "bounds" = the button without its CSS margins, as it shows (the icon-square rule).
"""
import json
import os
import sys
import warnings

os.environ['GTK_CSS_DEBUG'] = '1'
warnings.simplefilter('ignore', DeprecationWarning)

import gi  # noqa: E402
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GLib, GObject, Gtk  # noqa: E402

LAYOUTS = {'start': 'close,minimize,maximize:', 'end': ':minimize,maximize,close'}
CHROMIUM = {
    'browser-gtk3': 'window.background.csd > headerbar.header-bar.titlebar',
    'electron-gtk3': 'window.background.csd > headerbar.default-decoration.titlebar',
}
STYLE_PROPS = ('margin', 'padding', 'border', 'min-width', 'min-height')
N = Gtk.StateFlags.NORMAL


def sides(b):
    return [b.top, b.right, b.bottom, b.left]


def style_text(ctx):
    txt = ctx.to_string(Gtk.StyleContextPrintFlags.SHOW_STYLE)
    return '\n'.join(l.strip() for l in txt.splitlines() if l.strip().startswith(STYLE_PROPS))


def ctx_model(ctx, state):
    return dict(margin=sides(ctx.get_margin(state)), border=sides(ctx.get_border(state)),
                padding=sides(ctx.get_padding(state)),
                min=[ctx.get_property('min-width', state), ctx.get_property('min-height', state)],
                style=style_text(ctx))


def node_ctx(parent, spec, state, extra_classes=()):
    name, *classes = spec.split('.')
    path = parent.get_path().copy() if parent else Gtk.WidgetPath()
    pos = path.append_type(GObject.TYPE_NONE)
    path.iter_set_object_name(pos, name)
    for c in [*classes, *extra_classes, 'chromium']:
        path.iter_add_class(pos, c)
    ctx = Gtk.StyleContext()
    ctx.set_path(path)
    if parent:
        ctx.set_parent(parent)
    ctx.set_state(state)
    return ctx


def chromium_nodes(out):
    keep = []
    for kind, path in CHROMIUM.items():
        for maximized in (False, True):
            for backdrop in (False, True):
                state = Gtk.StateFlags.BACKDROP if backdrop else N
                ctx = None
                for spec in path.split(' > '):
                    ctx = node_ctx(ctx, spec, state, ('maximized',) if maximized and spec.startswith('window') else ())
                    keep.append(ctx)
                header = ctx
                wc = node_ctx(header, 'windowcontrols', state)
                suffix = (':backdrop' if backdrop else '') + (':maximized' if maximized else '')
                out[f'{kind}/header{suffix}'] = ctx_model(header, state)
                out[f'{kind}/windowcontrols{suffix}'] = ctx_model(wc, state)
                for t in ('minimize', 'maximize', 'close'):
                    btn = node_ctx(wc, f'button.titlebutton.{t}', state)
                    img = node_ctx(btn, 'image', state)
                    keep += [wc, btn, img]
                    out[f'{kind}/{t}{suffix}'] = ctx_model(btn, state)
                    out[f'{kind}/{t}/image{suffix}'] = ctx_model(img, state)
    return keep


def all_children(w):
    if isinstance(w, Gtk.Container):
        kids = []
        w.forall(kids.append)
        for k in kids:
            yield k
            yield from all_children(k)


def iterate(seconds=0.4):
    ctx = GLib.MainContext.default()
    end = GLib.get_monotonic_time() + int(seconds * 1e6)
    while GLib.get_monotonic_time() < end:
        ctx.iteration(False)


def widget_model(w):
    ctx = w.get_style_context()
    st = w.get_state_flags()
    return ctx_model(ctx, st)


def controls(kind, win, out, suffix):
    for btn in all_children(win):
        if not isinstance(btn, Gtk.Button):
            continue
        ctx = btn.get_style_context()
        if not ctx.has_class('titlebutton'):
            continue
        t = next((c for c in ('close', 'minimize', 'maximize') if ctx.has_class(c)), None)
        if not t:
            continue
        alloc = btn.get_allocation()
        x, y = btn.translate_coordinates(win, 0, 0) or (0, 0)
        hb = btn.get_ancestor(Gtk.HeaderBar)
        layout = Gtk.Settings.get_default().get_property('gtk-decoration-layout')
        side = 'start' if t in layout.split(':')[0] else 'end'
        node = widget_model(btn)
        node.update(classes=ctx.list_classes(), bounds=[x, y, alloc.width, alloc.height])
        out[f'{kind}/{side}/{t}{suffix}'] = node
        img = btn.get_child()
        if img is not None:
            out[f'{kind}/{side}/{t}/image{suffix}'] = widget_model(img)
        if hb is not None and f'{kind}/{side}/headerbar{suffix}' not in out:
            out[f'{kind}/{side}/headerbar{suffix}'] = widget_model(hb)


def native(out):
    settings = Gtk.Settings.get_default()
    win = Gtk.Window(default_width=700, default_height=300)
    hb = Gtk.HeaderBar(show_close_button=True, title='x')
    win.set_titlebar(hb)
    dlg = Gtk.Dialog(use_header_bar=0, default_width=500, default_height=300, title='x')
    wins = {'gtk3': win, 'gtk3-dd': dlg}
    for w in wins.values():
        w.show_all()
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


def icons(out):
    """icon-only buttons in a header bar of their own (not the measured window's: its row must stay
    as it is), no subtitle: the bar is the theme's, not an app's"""
    win = Gtk.Window(default_width=500, default_height=200)
    hb = Gtk.HeaderBar(show_close_button=False, title='x', has_subtitle=False)
    win.set_titlebar(hb)
    image = Gtk.Button.new_from_icon_name('edit-find-symbolic', Gtk.IconSize.MENU)
    toggle = Gtk.ToggleButton()
    toggle.add(Gtk.Image.new_from_icon_name('view-fullscreen-symbolic', Gtk.IconSize.MENU))
    menu = Gtk.MenuButton()
    menu.add(Gtk.Image.new_from_icon_name('open-menu-symbolic', Gtk.IconSize.MENU))
    btns = {'image': image, 'toggle': toggle, 'menu': menu}
    for b in btns.values():
        hb.pack_end(b)
    win.show_all()
    iterate(0.6)
    for kind, b in btns.items():
        ctx = b.get_style_context()
        m = ctx.get_margin(N)
        a = b.get_allocation()
        node = widget_model(b)
        node.update(classes=ctx.list_classes(), bounds=[a.x + m.left, a.y + m.top,
                                                        a.width - m.left - m.right,
                                                        a.height - m.top - m.bottom])
        out[f'gtk3/icon/{kind}'] = node
    return [win]


def main():
    if len(sys.argv) > 2:
        prov = Gtk.CssProvider()
        prov.load_from_path(sys.argv[2])
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
    out = {}
    keep = chromium_nodes(out)
    keep += native(out)
    keep += icons(out)
    json.dump({'gtk': '%d.%d.%d' % (Gtk.get_major_version(), Gtk.get_minor_version(), Gtk.get_micro_version()),
               'nodes': out}, open(sys.argv[1], 'w'), indent=1, sort_keys=True)


Gtk.init(None)
main()
