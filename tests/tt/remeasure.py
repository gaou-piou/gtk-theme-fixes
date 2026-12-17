"""Measure a run's stored screenshots again with the current detector and app list (a detector or
nbuttons change needs no new screenshots)."""
import multiprocessing as mp
import os
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

from PIL import Image

from .apps import by_name
from .detect import measure, window_rect_from_pixels
from .measure_app import refine_backdrop
from .results import RunResult, ThemeResult
from .session import APP_RECT

# runs without stored rects: windows that took the Place are at APP_RECT; the pixel rect of a
# window with a CSD shadow (GTK3) is off by a few px
SNAP = 4
PLACED = (APP_RECT[0], APP_RECT[1], APP_RECT[0] + APP_RECT[2], APP_RECT[1] + APP_RECT[3])


def _rect_for_old_shot(img):
    r = window_rect_from_pixels(img)
    if r and all(abs(a - b) <= SNAP for a, b in zip(r, PLACED)):
        return PLACED
    return r


def _placed_rect(shots, load=lambda p: Image.open(p).convert('RGB')):
    """PLACED when the app's focused window took the Place (its pixel rect within SNAP), for all its
    views: in :backdrop the shadow and the helper window move the pixel rect more than that"""
    shot = shots.get('active-left') or next(iter(shots.values()), None)
    if shot is None:
        return None
    try:
        r = window_rect_from_pixels(load(shot))
    except OSError:
        return None
    return PLACED if r and all(abs(a - b) <= SNAP for a, b in zip(r, PLACED)) else None


def _one(job):
    shot, rect, corner, n = job
    try:
        img = Image.open(shot).convert('RGB')
    except OSError:
        return None
    return measure(img, rect or _rect_for_old_shot(img), corner, n)


def remeasure(run, skip_themes=(), workers=None):
    new = RunResult(time.strftime('%Y%m%d-%H%M%S') + '-re', dict(run.env, remeasured_from=run.run_id),
                    {}, list(run.warnings))
    jobs = []
    for theme, tr in run.themes.items():
        if theme in skip_themes:
            continue
        for name, res in tr.apps.items():
            placed = None if res.rects else _placed_rect(res.shots)
            for view, shot in res.shots.items():
                jobs.append((theme, name, view, (shot, res.rects.get(view) or placed, view.split('-')[1],
                                                 by_name(name).nbuttons)))
    if workers == 1 or len(jobs) < 8:
        done = [_one(j[3]) for j in jobs]
    else:
        with ProcessPoolExecutor(max_workers=workers or os.cpu_count(), mp_context=mp.get_context('fork')) as pool:
            done = list(pool.map(_one, [j[3] for j in jobs], chunksize=4))
    measured = {(t, a, v): m for (t, a, v, _), m in zip(jobs, done) if m is not None}
    for theme, tr in run.themes.items():
        if theme in skip_themes:
            continue
        apps = {}
        for name, res in tr.apps.items():
            views = {v: measured.get((theme, name, v), m) for v, m in res.views.items()}
            apps[name] = replace(res, views=views, notes=list(res.notes))
            refine_backdrop(apps[name], by_name(name).nbuttons)
        new.themes[theme] = ThemeResult(tr.probe, apps, tr.origin)
    return new
