"""probe.py <gtk4.css> [path ...] : computed box of CSS node paths, built the way Chromium builds
them under GTK4 (ui/gtk/gtk_util.cc: a GtkBox per node with css-name, classes and state, each
the child of the previous one). A path is nodes separated by ' > ', e.g.
  'window.background.csd > headerbar.header-bar.titlebar > windowcontrols > button.titlebutton.close'
The theme is loaded at USER priority, as ~/.config/gtk-4.0/gtk.css is. Prints JSON per path:
margin, border, padding (t r b l) and min size of the last node."""
import sys, json, warnings, gi
warnings.simplefilter("ignore", DeprecationWarning)
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, Gdk

CHROMIUM = {
    'browser.header': 'window.background.csd > headerbar.header-bar.titlebar',
    'browser.close': 'window.background.csd > headerbar.header-bar.titlebar > windowcontrols > button.titlebutton.close',
    'browser.minimize': 'window.background.csd > headerbar.header-bar.titlebar > windowcontrols > button.titlebutton.minimize',
    'browser.close.image': 'window.background.csd > headerbar.header-bar.titlebar > windowcontrols > button.titlebutton.close > image',
    'electron.header': 'window.background.csd > headerbar.default-decoration.titlebar',
    'electron.close': 'window.background.csd > headerbar.default-decoration.titlebar > windowcontrols > button.titlebutton.close',
    'electron.minimize': 'window.background.csd > headerbar.default-decoration.titlebar > windowcontrols > button.titlebutton.minimize',
    'electron.close.image': 'window.background.csd > headerbar.default-decoration.titlebar > windowcontrols > button.titlebutton.close > image',
}
STATES = {'backdrop': Gtk.StateFlags.BACKDROP, 'hover': Gtk.StateFlags.PRELIGHT, 'active': Gtk.StateFlags.ACTIVE}

CHROMIUM_CLASS = True   # gtk_util.cc adds "chromium" to every node it builds

def node(parent, spec):
    name, *rest = spec.split(':')
    obj, *classes = name.split('.')
    if CHROMIUM_CLASS and 'chromium' not in classes: classes.append('chromium')
    w = Gtk.Box(css_name=obj) if obj else Gtk.Box()
    w.set_css_classes(classes)
    for st in rest: w.set_state_flags(STATES[st], False)
    if parent is not None: w.set_parent(parent)
    return w

def sides(b): return [b.top, b.right, b.bottom, b.left]

def probe(path):
    w = None; keep = []
    for spec in path.split(' > '):
        w = node(w, spec.strip()); keep.append(w)
    ctx = w.get_style_context()
    mh = w.measure(Gtk.Orientation.VERTICAL, -1)[0]
    mw = w.measure(Gtk.Orientation.HORIZONTAL, -1)[0]
    return dict(margin=sides(ctx.get_margin()), border=sides(ctx.get_border()),
                padding=sides(ctx.get_padding()), min=[mw, mh])



def content_min(w):
    """GetMinimumContentSize (gtk_util.cc, GTK4): measure minus margin, border, padding."""
    ctx = w.get_style_context()
    mw = w.measure(Gtk.Orientation.HORIZONTAL, -1)[0]; mh = w.measure(Gtk.Orientation.VERTICAL, -1)[0]
    m, b, p = ctx.get_margin(), ctx.get_border(), ctx.get_padding()
    mw -= m.left + m.right + b.left + b.right + p.left + p.right
    mh -= m.top + m.bottom + b.top + b.bottom + p.top + p.bottom
    return max(0, mw), max(0, mh)

def min_widget_size(content, content_ctx, w):
    """GetMinimumWidgetSize (nav_button_provider_gtk.cc)"""
    cw, ch = content
    if content_ctx is not None:
        m = content_ctx.get_margin(); cw += m.left + m.right; ch += m.top + m.bottom
    mw, mh = content_min(w)
    cw, ch = max(cw, mw), max(ch, mh)
    ctx = w.get_style_context(); p, b = ctx.get_padding(), ctx.get_border()
    return cw + p.left + p.right + b.left + b.right, ch + p.top + p.bottom + b.top + b.bottom

def chromium_buttons(header_path, top_area, icon=16):
    """Chromium's window button geometry for a header node path (RedrawImages): the header padding,
    each button's size and margin, the scale when they do not fit top_area, the visible image
    box (the image background GTK4 themes may style) inside each button."""
    hdr = None; keep = []   # the root owns the chain: keep every node alive
    for spec in header_path.split(' > '): hdr = node(hdr, spec.strip()); keep.append(hdr)
    hp = hdr.get_style_context().get_padding()
    wc = node(hdr, 'windowcontrols')
    res = dict(header_padding=[hp.top, hp.right, hp.bottom, hp.left], buttons={})
    scale = 1.0
    for t in ('minimize', 'maximize', 'close'):
        btn = node(wc, 'button.titlebutton.' + t); img = node(btn, 'image')
        isz = min_widget_size((icon, icon), None, img)
        bsz = min_widget_size(isz, img.get_style_context(), btn)
        bm = btn.get_style_context().get_margin()
        need = hp.top + bsz[1] + bm.top + bm.bottom + hp.bottom
        if need > top_area: scale = min(scale, top_area / need)
        res['buttons'][t] = dict(size=list(bsz), margin=[bm.top, bm.right, bm.bottom, bm.left], image=list(isz))
        btn.unparent()
    res['scale'] = round(scale, 3)
    res['spacing'] = round(scale * 6)
    return res


if __name__ == '__main__':
    Gtk.init()
    # no theme of its own: Adwaita (the built-in default) below the user CSS, as in the real session
    Gtk.Settings.get_default().set_property('gtk-theme-name', 'Adwaita')
    prov = Gtk.CssProvider(); prov.load_from_path(sys.argv[1])
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    if sys.argv[2:3] == ['--chromium']:
        top = int(sys.argv[3]) if len(sys.argv) > 3 else 40
        print(json.dumps({k: chromium_buttons(CHROMIUM[k], top) for k in ('browser.header', 'electron.header')}, indent=1))
        sys.exit()
    args = sys.argv[2:]
    if args[:1] == ['--native']: CHROMIUM_CLASS = False; args = args[1:]
    paths = args or list(CHROMIUM)
    out = {p: probe(CHROMIUM.get(p, p)) for p in paths}
    print(json.dumps(out, indent=1))
