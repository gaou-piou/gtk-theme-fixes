#!/usr/bin/env python3
"""The GTK3 window buttons' painting, for apps that restyle every button:
gtk3-titlebuttons-user.py THEME [--dark] [--boost N] [-o FILE]
gtk3-titlebuttons-user.py THEME [--dark] --measure

GTK3 loads the theme by name at THEME priority (200), below the CSS an app ships (APPLICATION, 600).
An app that restyles every button paints over the theme's window buttons: TablePlus'
`button:not(.flat):not(...) { background-image: none; background-color: ... }` and `border: none`
took away MacTahoe's circles (background-image) and the relic ones (background-color), leaving
empty space (2026-10-29). ~/.config/gtk-3.0/gtk.css (USER, 800) is not enough for TablePlus: it adds
its providers at USER priority too, after the user's, so they win. tableplus-themed.sh appends this
output, with --boost, to TablePlus' own stylesheet through G_RESOURCE_OVERLAYS instead: in the same
provider, the rules win on specificity. Editing TablePlus' selectors (`:not(.titlebutton)`) raised
their specificity over its other rules and changed its colour swatches and combo boxes.

From the theme's GTK3 stylesheet (gtk-dark.css with --dark, as GTK3 picks it with
gtk-application-prefer-dark-theme, else gtk.css) this keeps the rules whose selectors name a
window button (`titlebutton`, not inside :not()), only those selectors, and only the painting
properties: no margin, padding, size or border width, so nothing moves and the cascade among the
window-button rules stays the theme's. Relative url()s become absolute file:// URIs. --boost N appends N
`:not(.tt-boostK)`, true of every node, to every selector: N classes more specific, the theme's
order kept. THEME is a name under ~/.themes, ~/.local/share/themes or /usr/share/themes, or a
theme directory (searched as GTK does: ~/.themes, $XDG_DATA_HOME and $XDG_DATA_DIRS /themes).

Measuring (--measure): prints the theme's window buttons as the SCSS map `$gtk3-window-buttons`
(per side and kind: margin, padding, min size, box height), read from a real GtkHeaderBar with the
theme loaded, GTK itself and not a CSS parse. It goes into the theme's fixes-variables.scss (once per
button style); generic/fixes-3.0.scss compiles from it the geometry TablePlus' wrapper copies (close
button as far from the side as from the top, the theme's distance between buttons, the last one as far
from the next widget), so nothing is measured when the app starts.
"""
import argparse
import os
import re
import sys
from pathlib import Path

PAINT = re.compile(r'^(background(-[a-z]+)?|box-shadow|border-radius|border-(top|bottom)-(left|right)-radius|'
                   r'border-image(-[a-z]+)?|(border(-(top|right|bottom|left))?-color)|color|opacity|'
                   r'-gtk-icon-[a-z]+|-gtk-outline-[a-z-]+|outline-color|text-shadow)$')


def theme_dir(name):
    p = Path(name)
    if p.is_dir():
        return p
    data = os.environ.get('XDG_DATA_HOME') or str(Path.home() / '.local/share')
    dirs = (os.environ.get('XDG_DATA_DIRS') or '/usr/local/share:/usr/share').split(':')
    for root in [Path.home() / '.themes'] + [Path(d) / 'themes' for d in [data] + dirs if d]:
        if (root / name / 'gtk-3.0').is_dir():
            return root / name
    sys.exit(f'{name}: no gtk-3.0 theme found')


def strip_comments(css):
    return re.sub(r'/\*.*?\*/', '', css, flags=re.S)


def split_top(s, sep=','):
    """split on `sep` outside parentheses"""
    out, depth, cur = [], 0, ''
    for ch in s:
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        if ch == sep and depth == 0:
            out.append(cur)
            cur = ''
        else:
            cur += ch
    out.append(cur)
    return [x.strip() for x in out if x.strip()]


def names_titlebutton(selector):
    return 'titlebutton' in re.sub(r':not\([^()]*\)', '', selector)


def rules(css, base, seen):
    """(selectors, body) of every rule, @import of local files followed"""
    css = strip_comments(css)
    pos = 0
    while pos < len(css):
        m = re.compile(r'\s*@import\s+(?:url\()?\s*["\']?([^"\')]+)["\']?\s*\)?\s*;').match(css, pos)
        if m:
            target = m.group(1)
            if target.startswith('resource://'):
                print(f'warning: {target}: in a gresource, not followed', file=sys.stderr)
            else:
                f = (base / target.removeprefix('file://')).resolve()
                if f.is_file() and f not in seen:
                    seen.add(f)
                    yield from rules(f.read_text(), f.parent, seen)
            pos = m.end()
            continue
        m = re.compile(r'\s*@[a-z-]+[^;{]*;').match(css, pos)          # @define-color and the like
        if m:
            pos = m.end()
            continue
        start = css.find('{', pos)
        if start < 0:
            break
        end = css.find('}', start)
        yield css[pos:start].strip(), css[start + 1:end], base
        pos = end + 1


def absolute_urls(value, base):
    def fix(m):
        u = m.group(2)
        if re.match(r'^[a-z]+:', u) or u.startswith('/'):
            return m.group(0)
        # file:// URIs: a bare absolute path resolves against the stylesheet's own location, which
        # is resource:///com/tableplus/TablePlus/ for the overlay (the images loaded empty)
        return f'url("{(base / u).resolve().as_uri()}")'
    return re.sub(r'url\(\s*(["\']?)([^"\')]+)\1\s*\)', fix, value)


def boost(selector, n):
    return selector + ''.join(f':not(.tt-boost{k})' for k in range(n))


def extract(css_file, n_boost=0):
    out = []
    for selectors, body, base in rules(css_file.read_text(), css_file.parent, {css_file.resolve()}):
        sel = [boost(s, n_boost) for s in split_top(selectors) if names_titlebutton(s)]
        if not sel:
            continue
        decls = []
        for d in split_top(body, ';'):
            if ':' not in d:
                continue
            prop, value = (x.strip() for x in d.split(':', 1))
            if PAINT.match(prop):
                decls.append(f'  {prop}: {absolute_urls(value, base)};')
        if decls:
            out.append(',\n'.join(sel) + ' {\n' + '\n'.join(decls) + '\n}\n')
    return out


def measure_buttons(theme, dark, layout):
    """{side: [(kind, margin(t,r,b,l), padding, min(w,h), box height)]} of a real GtkHeaderBar's window
    buttons with the theme loaded, in layout order (GTK, not a CSS parse: the cascade is the theme's)"""
    # GTK finds a theme by name in its own search path, so an installed theme of the same name (or none: the
    # default theme) would be measured instead of this directory: link it under a name of its own
    import atexit
    import shutil
    import tempfile
    link = Path(tempfile.mkdtemp(prefix='tt-measure-')) / 'themes'
    link.mkdir()
    (link / 'tt-measure').symlink_to(theme.resolve())
    atexit.register(shutil.rmtree, link.parent, ignore_errors=True)
    os.environ['XDG_DATA_HOME'] = str(link.parent)           # before GLib reads it
    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk
    st = Gtk.Settings.get_default()
    st.set_property('gtk-theme-name', 'tt-measure')
    st.set_property('gtk-application-prefer-dark-theme', dark)
    st.set_property('gtk-decoration-layout', layout)
    win = Gtk.Window()
    bar = Gtk.HeaderBar()
    bar.set_show_close_button(True)
    win.set_titlebar(bar)
    ctx = win.get_style_context()
    ctx.remove_class('solid-csd')       # no compositor (a test session): GTK would not call it .csd
    ctx.add_class('csd')
    win.realize()
    found = {}

    def walk(w):
        c = w.get_style_context()
        classes = c.list_classes()
        if isinstance(w, Gtk.Button) and 'titlebutton' in classes:
            kind = next(k for k in ('close', 'minimize', 'maximize') if k in classes)
            f = w.get_state_flags()
            m, p, b = c.get_margin(f), c.get_padding(f), c.get_border(f)
            found[kind] = ((m.top, m.right, m.bottom, m.left), (p.top, p.right, p.bottom, p.left),
                           (c.get_property('min-width', f), c.get_property('min-height', f)),
                           w.get_preferred_size()[1].height - m.top - m.bottom)
        if isinstance(w, Gtk.Container):
            w.forall(walk)
    win.forall(walk)
    win.destroy()
    out = {}
    for side, names in zip(('left', 'right'), (layout.split(':') + [''])[:2]):
        out[side] = [(k, *found[k]) for k in (n.strip() for n in names.split(',')) if k in found]
    return out


def measure_scss(theme, dark):
    """the theme's window buttons as the SCSS map generic/fixes-3.0.scss reads ($gtk3-window-buttons): per
    side and kind the margin (top right bottom left), padding, min-width/height and the box height
    (preferred height without the margins), measured once with the theme loaded, for fixes-variables.scss"""
    px = lambda v: ' '.join(f'{x}px' if x else '0' for x in v)
    lines = []
    for side, layout in (('left', 'close,minimize,maximize:'), ('right', ':minimize,maximize,close')):
        kinds = measure_buttons(theme, dark, layout)[side]
        body = ',\n'.join(
            f'\t\t{k}: (margin: {px(m)}, padding: {px(p)}, min: {px(mn)}, height: {b}px)'
            for k, m, p, mn, b in kinds)
        lines.append(f'\t{side}: (\n{body}\n\t)')
    return '$gtk3-window-buttons: (\n' + ',\n'.join(lines) + '\n);\n'


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('theme')
    ap.add_argument('--dark', action='store_true')
    ap.add_argument('--boost', type=int, default=0)
    ap.add_argument('-o', '--output')
    ap.add_argument('--measure', action='store_true',
                    help='print the window buttons\' measured geometry as SCSS variables for fixes-variables.scss')
    a = ap.parse_args()
    d = theme_dir(a.theme) / 'gtk-3.0'
    css = d / 'gtk-dark.css' if a.dark and (d / 'gtk-dark.css').is_file() else d / 'gtk.css'
    td = theme_dir(a.theme)
    if a.measure:
        sys.stdout.write(measure_scss(td, a.dark))
        return
    body = extract(css, a.boost)
    text = (f'\n/* generated by gtk3-titlebuttons-user.py from {css}: the window buttons\' painting, over\n'
            f'   apps that restyle every button (TablePlus) */\n\n' + '\n'.join(body))
    if a.output:
        Path(a.output).write_text(text)
    else:
        sys.stdout.write(text)
    print(f'{len(body)} rules from {css}', file=sys.stderr)


if __name__ == '__main__':
    main()
