"""The fast check: computed CSS of the nodes every kind of app reads, without running the apps.

probe4.py / probe3.py run inside a test session (the theme loaded as in the apps, nothing of the
real session); this side merges them and models Chromium's window-button layout from the
Chromium/Electron nodes (ui/gtk/nav_button_provider_gtk.cc).
"""
import hashlib
import json
from pathlib import Path

from .parity import css_parity
from .session import Session

HERE = Path(__file__).resolve().parent
NAV_ICON = 16          # kNavButtonIconSize
HEADER_SPACING = 6     # kHeaderSpacing
TOP_AREA = {'browser': 40, 'electron': 44, 'browser-gtk3': 40, 'electron-gtk3': 44}


class ProbeError(RuntimeError):
    pass


# probe node kinds read by more than one kind of app: Electron draws its buttons from the GTK3
# default-decoration nodes even with --gtk-version=4; FreeTube (Electron 42) also centres its glyphs
# in the GTK3 browser button box and adds the GTK3 browser header padding to its own
NODE_APP_KINDS = {'gtk4-plain': {'gtk4'}, 'electron': {'electron', 'electron-legacy'},
                  'electron-gtk3': {'electron-gtk3', 'electron', 'electron-legacy'},
                  'browser-gtk3': {'browser-gtk3', 'electron-legacy', 'electron-gtk3'}}


def node_kind(key):
    """'browser/close:backdrop' -> 'browser'"""
    return key.split('/', 1)[0]


def app_kinds_of_node(key):
    k = node_kind(key)
    return NODE_APP_KINDS.get(k, {k})


def probe(theme, extra_css=None, settings=None):
    out = {'nodes': {}, 'css_sha256': {}}
    for gtk in (3, 4):
        css = theme.css(gtk)
        if css and css.is_file():
            out['css_sha256'][f'gtk{gtk}'] = hashlib.sha256(css.read_bytes()).hexdigest()
    css4 = theme.css(4)
    if css4 and css4.is_file():
        out['parity'] = css_parity(css4.read_text())
    if extra_css:
        out['extra_css_sha256'] = hashlib.sha256(Path(extra_css).read_bytes()).hexdigest()
    with Session(theme, settings=settings) as s:
        for script, mode in (('probe4', 'chromium'), ('probe4', 'adw'), ('probe3', None)):
            dst = s.run.tmp / f'{script}-{mode}.json'
            argv = ['python3', '-I', str(HERE / f'{script}.py'), str(dst)] + ([mode] if mode else []) \
                + ([str(extra_css)] if extra_css else [])
            r = s.call('run', argv=argv, env={'GDK_BACKEND': 'wayland'}, timeout=120)
            if r['rc'] != 0 or not dst.exists():
                raise ProbeError(f'{script} {mode or ""} failed ({r["rc"]}): {r["stderr"][-1500:]}')
            data = json.loads(dst.read_text())
            out['gtk3' if script == 'probe3' else 'gtk4'] = data['gtk']
            out['nodes'].update(data['nodes'])
    return out


def _box(n):
    return n['margin'], n['border'], n['padding'], n['min']


def chromium_model(p, kind, top_area=None, suffix=''):
    """Chromium's RedrawImages for one frame kind: sizes and margins of the three buttons, the
    scale when they do not fit the top area, and the predicted close-button offset and pitch."""
    top_area = top_area or TOP_AREA[kind]
    nodes = p['nodes']
    hdr = nodes[f'{kind}/header{suffix}']
    hp = hdr['padding']
    res = {'top_area': top_area, 'header_padding': hp, 'buttons': {}}
    scale = 1.0
    for t in ('minimize', 'maximize', 'close'):
        bm, bb, bp, bmin = _box(nodes[f'{kind}/{t}{suffix}'])
        im, ib, ip, imin = _box(nodes[f'{kind}/{t}/image{suffix}'])
        # GetMinimumWidgetSize(icon, nullptr, image) then (image, image, button)
        iw = max(NAV_ICON, imin[0]) + ip[1] + ip[3] + ib[1] + ib[3]
        ih = max(NAV_ICON, imin[1]) + ip[0] + ip[2] + ib[0] + ib[2]
        bw = max(iw + im[1] + im[3], bmin[0]) + bp[1] + bp[3] + bb[1] + bb[3]
        bh = max(ih + im[0] + im[2], bmin[1]) + bp[0] + bp[2] + bb[0] + bb[2]
        need = hp[0] + bh + bm[0] + bm[2] + hp[2]
        if need > top_area:
            scale = min(scale, top_area / need)
        res['buttons'][t] = {'size': [bw, bh], 'margin': bm, 'image': [iw, ih]}
    close, mini = res['buttons']['close'], res['buttons']['minimize']
    spacing = round(scale * HEADER_SPACING)
    res.update(scale=round(scale, 3), spacing=spacing, pred={
        'side_offset': round(scale * hp[3]) + round(scale * close['margin'][3]),
        'size': [round(scale * close['size'][0]), round(scale * close['size'][1])],
        'pitch': round(scale * close['size'][0]) + spacing + round(scale * close['margin'][1])
                 + round(scale * mini['margin'][3]),
    })
    return res


def diff(a, b, keys=('margin', 'border', 'padding', 'min', 'bounds')):
    """node keys whose box model differs between two probes (missing on one side counts)"""
    na, nb = a['nodes'], b['nodes']
    out = []
    for k in sorted(set(na) | set(nb)):
        if k not in na or k not in nb or any(na[k].get(f) != nb[k].get(f) for f in keys):
            out.append(k)
    return out
