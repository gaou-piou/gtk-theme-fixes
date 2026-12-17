"""One app, four views: focused and in :backdrop, with the window buttons on the left and on the
right. Apps that do not follow a live button-layout change are relaunched with the new layout."""
import os
import json
from dataclasses import dataclass, field
from pathlib import Path

from .detect import Measurement, measure

VIEWS = ('active-left', 'backdrop-left', 'active-right', 'backdrop-right')
BROWSER_PREFS = {'extensions': {'theme': {'id': '', 'system_theme': 1}}}


@dataclass
class AppResult:
    app: str
    version: str
    views: dict = field(default_factory=dict)      # view -> Measurement
    shots: dict = field(default_factory=dict)      # view -> Path
    notes: list = field(default_factory=list)
    rects: dict = field(default_factory=dict)      # view -> window frame rect (x0, y0, x1, y1) from the shell
    hover: dict = field(default_factory=dict)      # button -> (ok, detail), themetest --hover (tt/hovercheck.py)


def gtk_version_of(argv):
    """The --gtk-version Chromium/Electron use: the last one on the command line, None if absent."""
    v = None
    for a in (tok for arg in argv for tok in arg.split()):
        if a.startswith('--gtk-version='):
            v = int(a.split('=', 1)[1])
    return v


def _window_cmdline(session, win):
    pid = next((w['pid'] for w in session.windows() if w['id'] == win.id), None)
    try:
        return open(f'/proc/{pid}/cmdline', 'rb').read().decode(errors='replace').split('\0')
    except (OSError, TypeError):
        return []


def _check_gtk_version(session, app, win, result):
    """Chromium-based apps: the window's own process must run with the requested GTK."""
    if not app.kind.startswith(('browser', 'electron')):
        return True
    got = gtk_version_of(_window_cmdline(session, win))
    if got != app.gtk:
        result.notes.append(f'window process runs --gtk-version={got}, wanted {app.gtk}')
        return False
    return True


def _launch(session, app):
    profile = session.run.root / f'profile-{app.name.replace("@", "-")}'
    if app.kind.startswith('browser'):
        (profile / 'Default').mkdir(parents=True, exist_ok=True)
        (profile / 'Default/Preferences').write_text(json.dumps(BROWSER_PREFS))
    if app.seed:
        app.seed(session.run.root / 'home')
    argv = app.argv(profile=str(profile), work=str(session.run.root / 'tmp/work'))
    win = session.launch(argv, env=app.env, x11=app.x11, wait=app.wait, settle=app.settle, wm_class=app.wm_class)
    if app.after:
        app.after(session, win)
    elif os.environ.get('TT_HOVER'):
        # any app: leave the pointer at TT_HOVER (a window button, 2026-11-30)
        from .apps import _hover
        _hover(session, win)
    return win


def _measure(session, app, win, view, outdir, result):
    path = Path(outdir) / f'{app.name}-{view}.png'
    img, rect = session.shot(win, path)
    m = measure(img, rect, view.split('-')[1], app.nbuttons)
    result.views[view] = m
    result.shots[view] = path
    result.rects[view] = tuple(rect)
    return m


def measure_app(session, app, outdir):
    """Measure `app` in a fresh window of `session` (button layout on the left at the start)."""
    Path(outdir).mkdir(parents=True, exist_ok=True)
    result = AppResult(app.name, app.version())
    if session.layout != 'left':
        session.set_layout('left')
    win = _launch(session, app)
    try:
        if not _check_gtk_version(session, app, win, result):
            return _complete(result)
        _measure(session, app, win, 'active-left', outdir, result)
        session.backdrop(True)
        session.assert_focus(win, False)
        _measure(session, app, win, 'backdrop-left', outdir, result)
        if app.x11:
            # mutter-x11-frames reads the layout once (settings.ini, no XSETTINGS daemon here) and
            # mutter does not start it again: the right layout needs a session started with it
            session.close(win)
            session.backdrop(False)
            _x11_right(session, app, outdir, result)
            refine_backdrop(result, app.nbuttons)
            return _complete(result)
        else:
            session.set_layout('right', wins=[win])
            m = _measure(session, app, win, 'backdrop-right', outdir, result)
        if m is None or m.status != 'measured' and result.views['backdrop-left'].status == 'measured':
            # the layout change did not reach the app: start it again with the buttons on the right
            result.notes.append('relaunched for the right layout')
            if m is not None:
                session.close(win)
            session.backdrop(False)
            win = _launch(session, app)
            session.backdrop(True)
            session.assert_focus(win, False)
            _measure(session, app, win, 'backdrop-right', outdir, result)
        session.backdrop(False, app=win)
        session.assert_focus(win, True)
        if os.environ.get('TT_HOVER') and not app.after:
            from .apps import _hover        # the layout change reset the hover of Chromium's own buttons
            _hover(session, win)
        m = _measure(session, app, win, 'active-right', outdir, result)
        if os.environ.get('TT_HOVER_CHECK') and m is not None and m.status == 'measured':
            from .hovercheck import check_hover
            result.hover = check_hover(session, win, m, Path(outdir), app.name.replace('@', '-'))
    finally:
        session.close(win)
        session.backdrop(False)
        if session.layout != 'left':
            session.set_layout('left')
    refine_backdrop(result, app.nbuttons)
    return _complete(result)


def _inconsistent(active, backdrop):
    if backdrop.status != 'measured':
        return True
    return abs(backdrop.side - active.side) > 4 or any(abs(a - b) > 2 for a, b in zip(backdrop.size, active.size))


def refine_backdrop(result, n):
    """a :backdrop view unmeasured or far from the focused one is measured again around the focused
    buttons (they do not move when the window loses focus; faint backdrop buttons do not show in the
    corner search)"""
    from PIL import Image
    from .detect import window_rect_from_pixels
    for side in ('left', 'right'):
        a, b = result.views.get(f'active-{side}'), result.views.get(f'backdrop-{side}')
        shot = result.shots.get(f'backdrop-{side}')
        if not (a and b and shot) or a.status != 'measured' or not _inconsistent(a, b):
            continue
        try:
            img = Image.open(shot).convert('RGB')
        except OSError:
            continue
        rect = result.rects.get(f'backdrop-{side}') or window_rect_from_pixels(img)
        m = measure(img, rect, side, n, hint=a.buttons)
        if m.status == 'measured':
            result.views[f'backdrop-{side}'] = m
            result.notes.append(f'backdrop-{side} measured around the focused buttons')


def _complete(result):
    reason = result.notes[-1] if result.notes and not result.views else 'not reached'
    result.views = {v: result.views.get(v, Measurement('unmeasured', reason)) for v in VIEWS}
    return result


def _x11_right(session, app, outdir, result):
    from .session import Session
    with Session(session.theme, x11=True, layout='right', settings=session.run.settings) as right:
        win = _launch(right, app)
        try:
            _measure(right, app, win, 'active-right', outdir, result)
            right.backdrop(True)
            right.assert_focus(win, False)
            _measure(right, app, win, 'backdrop-right', outdir, result)
        finally:
            right.close(win)
            right.backdrop(False)
