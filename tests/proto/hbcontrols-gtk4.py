"""GTK4 / libadwaita header bar controls, run by hbcontrols.py: python3 -I hbcontrols-gtk4.py out.json [stay]"""
import json, os, sys, warnings
os.environ['GTK_CSS_DEBUG'] = '1'
warnings.simplefilter('ignore', DeprecationWarning)
import gi
gi.require_version('Gtk', '4.0'); gi.require_version('Adw', '1')
from gi.repository import Adw, GLib, Gio, Gtk

OUT = sys.argv[1]
FRAMES = ('splitbutton', 'stackswitcher', 'button', 'entry', 'spinbutton')

def desc(w):
    c = w.get_first_child()
    while c:
        yield c; yield from desc(c); c = c.get_next_sibling()

def build(app):
    win = Adw.ApplicationWindow(application=app, default_width=1300, default_height=300)
    tv = Adw.ToolbarView(); hb = Adw.HeaderBar(); tv.add_top_bar(hb); tv.set_content(Gtk.Label(label='x')); win.set_content(tv)
    W = {}
    def add(n, w, end=False):
        W[n] = w; (hb.pack_end if end else hb.pack_start)(w)
    add('image-button', Gtk.Button(icon_name='document-new-symbolic'))
    add('text-button', Gtk.Button(label='Cancel'))
    add('toggle', Gtk.ToggleButton(icon_name='edit-find-symbolic'))
    add('menubutton', Gtk.MenuButton(icon_name='open-menu-symbolic'))
    add('menubutton-text', Gtk.MenuButton(label='Open'))
    add('splitbutton', Adw.SplitButton(label='Save', menu_model=Gio.Menu()))
    lk = Gtk.Box(); lk.add_css_class('linked')
    for i in ('go-previous-symbolic', 'go-next-symbolic'): lk.append(Gtk.Button(icon_name=i))
    add('linked', lk)
    st = Gtk.Stack(); st.add_titled(Gtk.Label(), 'a', 'One'); st.add_titled(Gtk.Label(), 'b', 'Two')
    add('stackswitcher', Gtk.StackSwitcher(stack=st))
    add('entry', Gtk.Entry(text='entry', width_chars=6), True)
    # Papers' PpsPageSelector: a box with an entry and a label
    ps = Gtk.Box(); ps.add_css_class('numeric'); ps.append(Gtk.Entry(text='1', width_chars=3, xalign=0.9)); ps.append(Gtk.Label(label='of 42', width_chars=5))
    add('page-selector', ps, True)
    ze = Gtk.Entry(text='100%', width_chars=5, xalign=1.0, secondary_icon_name='pan-down-symbolic')
    zb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL); zb.append(ze); add('zoom-entry', zb, True)
    add('searchentry', Gtk.SearchEntry(width_chars=6), True)
    add('spinbutton', Gtk.SpinButton.new_with_range(0, 100, 1), True)
    add('dropdown', Gtk.DropDown.new_from_strings(['Drop']), True)
    win.present()

    def rect(w):
        ok, r = w.compute_bounds(win)
        return [round(r.get_x(), 1), round(r.get_y(), 1), round(r.get_width(), 1), round(r.get_height(), 1)]

    def info(w):
        ctx = w.get_style_context()
        s = lambda b: [b.top, b.right, b.bottom, b.left]
        txt = ctx.to_string(Gtk.StyleContextPrintFlags.SHOW_STYLE)
        return {'name': w.get_css_name(), 'classes': w.get_css_classes(), 'box': rect(w),
                'margin': s(ctx.get_margin()), 'padding': s(ctx.get_padding()), 'border': s(ctx.get_border()),
                'style': [l.strip() for l in txt.splitlines() if l.strip().startswith(('min-height', 'padding-top', 'margin-top', 'border-top-width'))]}

    def done():
        out = {'headerbar': rect(hb), 'controls': {}}
        for n, w in W.items():
            frames = [c for c in [w] + list(desc(w)) if c.get_css_name() in FRAMES and c.get_visible()]
            # spinbutton/entry children that are buttons inside a spinbutton count with it
            out['controls'][n] = {'box': rect(w), 'frames': [info(c) for c in frames]}
        json.dump(out, open(OUT, 'w'), indent=1)
        if 'stay' not in sys.argv: app.quit()
        return False
    GLib.timeout_add(1000, done)

app = Adw.Application(application_id='org.themetest.HbControls', flags=Gio.ApplicationFlags.NON_UNIQUE)
app.connect('activate', build); app.run([])
