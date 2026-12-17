"""Terminal report and before/after contact sheet of a run."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .baseline import ACCEPTED
from .detect import window_rect_from_pixels
from .measure_app import VIEWS

MARK = {True: '✓', False: '✗', None: '?'}
FONT = '/usr/share/fonts/TTF/DejaVuSans.ttf'


def _cell(checks):
    bad = [c for c in checks if c.ok is False]
    if bad:
        return '✗ ' + ','.join(sorted({c.rule for c in bad}))
    if any(c.ok is None for c in checks):
        return '?'
    return '✓' if checks else '·'


def render(run, checks_by_theme):
    out = []
    for w in run.warnings:
        out.append(f'! {w}')
    if run.warnings:
        out.append('')
    width = max([len(a) for t in run.themes.values() for a in t.apps] + [12])
    for theme, tr in run.themes.items():
        checks = checks_by_theme.get(theme, [])
        out.append(f'== {theme}' + (f'  ({tr.origin})' if tr.origin else ''))
        out.append(f'{"":{width}}  ' + '  '.join(f'{v:<22}' for v in VIEWS))
        for app, res in tr.apps.items():
            cells = [_cell([c for c in checks if c.app == app and c.view == v]) for v in VIEWS]
            out.append(f'{app:{width}}  ' + '  '.join(f'{c:<22}' for c in cells))
        for app, res in tr.apps.items():
            same = [n for n in res.notes if n.startswith('same probe as ')]
            if same:
                out.append(f'   = {app}: {same[-1]}')
        details = [c for c in checks if c.ok is not True]
        for c in details:
            out.append(f'   {MARK[c.ok]} {c.app} {c.view} {c.rule}: {c.detail}')
        out.append('')
    n = [c for cs in checks_by_theme.values() for c in cs]
    out.append(f'{sum(c.ok is True for c in n)} ok, {sum(c.ok is False for c in n)} failed, '
               f'{sum(c.ok is None for c in n)} not measured')
    return '\n'.join(out)


def _corner(path, side='left', w=220, h=70, zoom=3):
    try:
        img = Image.open(path).convert('RGB')
    except OSError:
        return Image.new('RGB', (w * zoom, h * zoom), '#400')
    r = window_rect_from_pixels(img) or (0, 0, img.width, img.height)
    x0 = r[0] if side == 'left' else r[2] - w
    return img.crop((x0, r[1], x0 + w, r[1] + h)).resize((w * zoom, h * zoom), Image.NEAREST)


def sheet(run, checks_by_theme, dst):
    """for every failed / unmeasured cell: the accepted shot (if any) next to this run's"""
    font = ImageFont.truetype(FONT, 16) if Path(FONT).exists() else ImageFont.load_default()
    tiles = []
    for theme, checks in checks_by_theme.items():
        cells = sorted({(c.app, c.view) for c in checks if c.ok is not True})
        for app, view in cells:
            res = run.themes[theme].apps.get(app)
            if not res or view not in res.shots:
                continue
            side = view.split('-')[1]
            now = _corner(res.shots[view], side)
            before_p = ACCEPTED / theme / f'{app}-{view}.png'
            before = _corner(before_p, side) if before_p.exists() else Image.new('RGB', now.size, '#222')
            rules = ', '.join(sorted({c.rule for c in checks if c.app == app and c.view == view and c.ok is not True}))
            t = Image.new('RGB', (now.width * 2 + 10, now.height + 26), '#111')
            t.paste(before, (0, 26))
            t.paste(now, (now.width + 10, 26))
            ImageDraw.Draw(t).text((4, 4), f'{theme} / {app} / {view}: {rules}   (accepted | now)', fill='white',
                                   font=font)
            tiles.append(t)
    if not tiles:
        return None
    G = Image.new('RGB', (max(t.width for t in tiles), sum(t.height + 6 for t in tiles)), '#000')
    y = 0
    for t in tiles:
        G.paste(t, (0, y))
        y += t.height + 6
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    G.save(dst)
    return dst
