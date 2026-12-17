"""A Nautilus-like window: AdwToolbarView with a headerbar and an AdwTabBar (three pages) as top bars.
Once mapped it writes the bounds and CSS classes of the top bars' widget tree to
/tmp/tabgeom/<gtk-theme-name>.json, so the gaps around the tabs can be read per theme (2026-11-19)."""
import json
import os
import sys

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, GLib, Gtk  # noqa: E402

OUT = '/tmp/tabgeom'


def tree(w, root, depth=0):
    ok, r = w.compute_bounds(root)
    node = {'type': type(w).__name__, 'css': w.get_css_name(), 'classes': list(w.get_css_classes()),
            'rect': [round(r.get_x()), round(r.get_y()), round(r.get_width()), round(r.get_height())] if ok else None,
            'visible': w.get_mapped(), 'children': []}
    c = w.get_first_child()
    while c is not None:
        node['children'].append(tree(c, root, depth + 1))
        c = c.get_next_sibling()
    return node


def on_activate(app):
    win = Adw.ApplicationWindow(application=app, default_width=1100, default_height=500)
    win.add_css_class('view')
    tv = Adw.ToolbarView()
    view = Adw.TabView()
    for i in range(3):
        page = view.append(Gtk.Label(label=f'page {i}'))
        page.set_title('work')
    hb = Adw.HeaderBar()
    hb.pack_start(Gtk.Button(icon_name='go-previous-symbolic'))
    hb.pack_end(Gtk.MenuButton(icon_name='open-menu-symbolic'))
    tv.add_top_bar(hb)
    tv.add_top_bar(Adw.TabBar(view=view, autohide=False))
    tv.set_content(view)
    win.set_content(tv)

    def dump():
        # libadwaita reports Adwaita-empty; the harness writes the theme into settings.ini
        ini = os.path.join(os.environ['HOME'], '.config/gtk-3.0/settings.ini')
        theme = next(l.split('=', 1)[1].strip().removeprefix('tt-') for l in open(ini)
                     if l.startswith('gtk-theme-name='))
        os.makedirs(OUT, exist_ok=True)
        with open(os.path.join(OUT, theme + '.json'), 'w') as f:
            json.dump(tree(tv, tv), f)
        return False

    win.connect('map', lambda *_: GLib.timeout_add(1500, dump))
    win.present()


app = Adw.Application(application_id='local.themetest.tabgeom')
app.connect('activate', on_activate)
app.run(sys.argv[:1])
