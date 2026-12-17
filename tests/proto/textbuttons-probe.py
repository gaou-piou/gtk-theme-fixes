"""Text buttons of a libadwaita header bar (Apostrophe: Open menubutton, Save split button) and a few
common others, with the gap around the text. Run by textbuttons.py inside a test session.
python3 -I textbuttons-probe.py <out.json> [hover]"""
import json, os, sys, warnings
os.environ['GTK_CSS_DEBUG'] = '1'
warnings.simplefilter('ignore', DeprecationWarning)
import gi
gi.require_version('Gtk', '4.0'); gi.require_version('Adw', '1')
from gi.repository import Adw, GLib, Gtk

OUT = sys.argv[1]
HOVER = 'hover' in sys.argv[2:]
PROPS = ('margin', 'padding', 'border', 'min-width', 'min-height', 'font-size', 'border-radius')

def style_text(w):
    txt = w.get_style_context().to_string(Gtk.StyleContextPrintFlags.SHOW_STYLE)
    return [l.strip() for l in txt.splitlines() if l.strip().startswith(PROPS)]

def desc(w):
    c = w.get_first_child()
    while c:
        yield c
        yield from desc(c)
        c = c.get_next_sibling()

def rect(w, win):
    ok, r = w.compute_bounds(win)
    return [round(r.get_x(), 1), round(r.get_y(), 1), round(r.get_width(), 1), round(r.get_height(), 1)]

def sides(b):
    return [b.top, b.right, b.bottom, b.left]

def node(w, win):
    ctx = w.get_style_context()
    return {'css': w.get_css_name(), 'classes': w.get_css_classes(), 'rect': rect(w, win),
            'padding': sides(ctx.get_padding()), 'border': sides(ctx.get_border()),
            'margin': sides(ctx.get_margin()), 'style': style_text(w)}

def measure(name, top, win):
    """every button node under `top`, with the content (label/image/arrow) inset"""
    out = []
    nodes = [top] + list(desc(top))
    for b in (n for n in nodes if n.get_css_name() == 'button'):
        d = node(b, win)
        content = [c for c in desc(b) if c.get_css_name() in ('label', 'image', 'arrow') and c.get_visible()]
        if content:
            xs = [rect(c, win) for c in content]
            x0 = min(r[0] for r in xs); y0 = min(r[1] for r in xs)
            x1 = max(r[0] + r[2] for r in xs); y1 = max(r[1] + r[3] for r in xs)
            bx, by, bw, bh = d['rect']
            d['content'] = [x0, y0, x1 - x0, y1 - y0]
            d['inset'] = {'top': round(y0 - by, 1), 'bottom': round(by + bh - y1, 1),
                          'left': round(x0 - bx, 1), 'right': round(bx + bw - x1, 1)}
            labels = [c for c in content if c.get_css_name() == 'label']
            if labels:
                d['label'] = labels[0].get_text()
                # ink of the text: font ascent/descent as pango lays it out
                lay = labels[0].get_layout()
                ink, logical = lay.get_pixel_extents()
                d['text_ink_h'] = ink.height
                d['text_logical_h'] = logical.height
        out.append(d)
    return {'widget': name, 'buttons': out}

def build(app):
    win = Adw.ApplicationWindow(application=app, default_width=1000, default_height=400)
    tv = Adw.ToolbarView()
    hb = Adw.HeaderBar()
    hb.add_css_class('titlebar')
    new = Gtk.Button(icon_name='document-new-symbolic')
    opn = Gtk.MenuButton(label='_Open', use_underline=True, can_shrink=True, popover=Gtk.Popover())
    save = Adw.SplitButton(label='_Save', use_underline=True, can_shrink=True, menu_model=Gio.Menu())
    cancel = Gtk.Button(label='Cancel')
    done = Gtk.Button(label='Done'); done.add_css_class('suggested-action')
    for w in (new, opn, save, cancel):
        hb.pack_start(w)
    menu = Gtk.MenuButton(icon_name='open-menu-symbolic'); menu.add_css_class('image-button')
    search = Gtk.ToggleButton(icon_name='system-search-symbolic')
    hb.pack_end(menu); hb.pack_end(done); hb.pack_end(search)
    tv.add_top_bar(hb)
    body = Gtk.Box(spacing=12, margin_top=24, margin_start=24, valign=Gtk.Align.START)
    bt = Gtk.Button(label='Body button')
    bsplit = Adw.SplitButton(label='Body split', menu_model=Gio.Menu())
    body.append(bt); body.append(bsplit)
    tv.set_content(body)
    win.set_content(tv)
    widgets = {'new': new, 'open': opn, 'save': save, 'cancel': cancel, 'done': done, 'menu': menu,
               'search': search, 'body-button': bt, 'body-split': bsplit}
    if HOVER:
        for w in (opn, save, cancel, done, bt, bsplit):
            for b in [w] + list(desc(w)):
                if b.get_css_name() == 'button':
                    b.set_state_flags(Gtk.StateFlags.PRELIGHT, False)
                    break
    win.present()

    def done_cb():
        out = {'headerbar': node(hb, win), 'widgets': [measure(k, w, win) for k, w in widgets.items()]}
        for k, w in widgets.items():
            out['widgets'][list(widgets).index(k)]['outer'] = node(w, win)
        json.dump(out, open(OUT, 'w'), indent=1)
        if not HOVER:
            app.quit()
        return False
    GLib.timeout_add(800, done_cb)

from gi.repository import Gio
app = Adw.Application(application_id='org.themetest.TextButtons', flags=Gio.ApplicationFlags.NON_UNIQUE)
app.connect('activate', build)
app.run([])
