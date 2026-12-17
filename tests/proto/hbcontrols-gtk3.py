"""GTK3 header bar controls, one header bar each next to an image button, run by hbcontrols.py: python3 -I hbcontrols-gtk3.py out.json [stay]"""
import json, os, sys, warnings
os.environ['GTK_CSS_DEBUG'] = '1'
warnings.simplefilter('ignore', DeprecationWarning)
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import GLib, Gtk

OUT = sys.argv[1]
I = lambda n: Gtk.Image.new_from_icon_name(n, Gtk.IconSize.BUTTON)

def controls():
    c = {}
    c['image-button'] = Gtk.Button.new_from_icon_name('document-new-symbolic', Gtk.IconSize.BUTTON)
    c['text-button'] = Gtk.Button(label='Cancel')
    t = Gtk.ToggleButton(); t.add(I('edit-find-symbolic')); c['toggle'] = t
    m = Gtk.MenuButton(); m.add(I('open-menu-symbolic')); c['menubutton'] = m
    mt = Gtk.MenuButton(); bx = Gtk.Box(spacing=4); bx.add(Gtk.Label(label='Open')); bx.add(I('pan-down-symbolic')); mt.add(bx); c['menubutton-text'] = mt
    lk = Gtk.Box(); lk.get_style_context().add_class('linked')
    for n in ('go-previous-symbolic', 'go-next-symbolic'): lk.add(Gtk.Button.new_from_icon_name(n, Gtk.IconSize.BUTTON))
    c['linked'] = lk
    ss = Gtk.StackSwitcher(); st = Gtk.Stack(); st.add_titled(Gtk.Label(), 'a', 'One'); st.add_titled(Gtk.Label(), 'b', 'Two'); ss.set_stack(st); c['stackswitcher'] = ss
    c['entry'] = Gtk.Entry(text='entry', width_chars=6)
    # Evince's EvZoomAction: a vertical GtkBox around an entry with a secondary icon
    zb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL); ze = Gtk.Entry(text='100%', width_chars=5, xalign=1.0)
    ze.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, 'pan-down-symbolic'); zb.add(ze); c['evince-zoom'] = zb
    c['searchentry'] = Gtk.SearchEntry(width_chars=6)
    c['spinbutton'] = Gtk.SpinButton.new_with_range(0, 100, 1)
    cb = Gtk.ComboBoxText(); cb.append_text('Combo'); cb.set_active(0); c['combobox'] = cb
    ce = Gtk.ComboBoxText.new_with_entry(); ce.append_text('Ce'); ce.set_active(0); c['combo-entry'] = ce
    return c

win = Gtk.Window(default_width=500, default_height=700)
title = Gtk.HeaderBar(show_close_button=True, title='t'); win.set_titlebar(title)
# the window's own titlebar as Evince's: open button, sidebar toggle | zoom entry, search, menu
ev_ref = Gtk.Button.new_from_icon_name('document-open-symbolic', Gtk.IconSize.BUTTON); title.pack_start(ev_ref)
ev_zb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL); ev_ze = Gtk.Entry(text='100%', width_chars=5, xalign=1.0)
ev_ze.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, 'pan-down-symbolic'); ev_zb.add(ev_ze)
ev_s = Gtk.ToggleButton(); ev_s.add(I('edit-find-symbolic'))
ev_m = Gtk.MenuButton(); ev_m.add(I('open-menu-symbolic'))
title.pack_end(ev_m); title.pack_end(ev_s); title.pack_end(ev_zb)
grid = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
scroll = Gtk.ScrolledWindow(); scroll.add(grid); win.add(scroll)
bars = {}
for name, w in controls().items():
    hb = Gtk.HeaderBar(); hb.get_style_context().add_class('titlebar')
    ref = Gtk.Button.new_from_icon_name('document-new-symbolic', Gtk.IconSize.BUTTON)
    hb.pack_start(ref); hb.pack_start(w)
    grid.add(hb); bars[name] = (hb, ref, w)

def kids(w):
    out = []
    if isinstance(w, Gtk.Container):
        w.forall(out.append)
    for c in list(out): out += kids(c)
    return out

def sides(b): return [b.top, b.right, b.bottom, b.left]

def frame(w):
    a = w.get_allocation(); ctx = w.get_style_context(); st = ctx.get_state(); m = ctx.get_margin(st)
    txt = ctx.to_string(Gtk.StyleContextPrintFlags.SHOW_STYLE)
    return {'cls': type(w).__name__, 'node': ctx.get_path().to_string().split(' ')[-1],
            'y': a.y + m.top, 'h': a.height - m.top - m.bottom, 'w': a.width - m.left - m.right,
            'margin': sides(m), 'padding': sides(ctx.get_padding(st)), 'border': sides(ctx.get_border(st)),
            'style': [l.strip() for l in txt.splitlines() if l.strip().startswith(('min-height', 'padding-top', 'padding-bottom', 'margin-top', 'margin-bottom', 'border-top-width'))]}

def outer(w):
    """the outermost frame-drawing widget: the control itself, or its first button/entry"""
    for c in [w] + kids(w):
        if isinstance(c, (Gtk.Button, Gtk.Entry, Gtk.StackSwitcher, Gtk.ComboBox)) and c.get_visible():
            if isinstance(c, Gtk.ComboBox):
                continue
            return c
    return w

def done():
    out = {}
    for name, (hb, ref, w) in bars.items():
        o = outer(w) if not isinstance(w, Gtk.StackSwitcher) else w
        out[name] = {'bar_h': hb.get_allocation().height, 'ref': frame(ref), 'control': frame(o),
                     'frames': [frame(c) for c in [w] + kids(w) if isinstance(c, (Gtk.Button, Gtk.Entry))]}
    out['evince-titlebar'] = {'bar_h': title.get_allocation().height, 'ref': frame(ev_ref), 'control': frame(ev_ze),
                              'frames': [frame(ev_ze), frame(ev_s)]}
    json.dump(out, open(OUT, 'w'), indent=1)
    if 'stay' not in sys.argv: Gtk.main_quit()
    return False

win.connect('destroy', Gtk.main_quit)
win.show_all()
GLib.timeout_add(1200, done)
Gtk.main()
