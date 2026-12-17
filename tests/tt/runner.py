"""Run the selected jobs: one headless session per theme (and one with Xwayland when an X11 app is
in the job), `jobs_n` themes at a time. An app whose probe nodes are the same in two themes (the
relic themes share their fixes: 8 "classic" alike, 2 "batch" alike) is measured in the first one
only; the others get that result, noted."""
import copy
import hashlib
import json
import os
import platform
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

from .detect import Measurement
from .env import CACHE, Settings
from .measure_app import VIEWS, AppResult, measure_app
from .probe import app_kinds_of_node
from .recipes import family_of
from .results import RunResult, ThemeResult
from .session import Session

RUNS = CACHE / 'runs'


def default_jobs():
    try:
        avail = int(open('/proc/meminfo').read().split('MemAvailable:')[1].split()[0]) // (1 << 20)
    except (OSError, IndexError, ValueError):
        avail = 0
    return 3 if (os.cpu_count() or 1) >= 16 and avail > 12 else 1


def env_record(settings):
    def out(cmd):
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            return ''
    return {'settings': settings.as_env_record(), 'machine': platform.node(),
            'versions': {'gnome-shell': out(['gnome-shell', '--version']), 'mutter': out(['pacman', '-Q', 'mutter']),
                         'gtk4': out(['pacman', '-Q', 'gtk4']), 'gtk3': out(['pacman', '-Q', 'gtk3']),
                         'libadwaita': out(['pacman', '-Q', 'libadwaita'])}}


def _failed(app, err):
    try:
        version = app.version()
    except Exception:            # noqa: BLE001 - the version is only informative here
        version = '?'
    return AppResult(app.name, version, {v: Measurement('unmeasured', f'{type(err).__name__}: {err}') for v in VIEWS})


def _run_job(job, outdir, settings):
    apps = {}
    if not job.apps:
        return ThemeResult(job.probe or {}, apps, getattr(job.ref, 'origin', ''))
    for x11 in (False, True):
        group = [a for a in job.apps if a.x11 == x11]
        if not group:
            continue
        try:
            with Session(job.ref, x11=x11, settings=settings) as s:
                for app in group:
                    try:
                        apps[app.name] = measure_app(s, app, outdir / job.theme)
                    except Exception as e:     # noqa: BLE001 - one app failing must not stop the run
                        apps[app.name] = _failed(app, e)
        except Exception as e:                 # noqa: BLE001 - nor one theme's session
            for app in group:
                apps.setdefault(app.name, _failed(app, e))
    return ThemeResult(job.probe or {}, apps, getattr(job.ref, 'origin', ''))


SIGNATURE_FIELDS = ('margin', 'border', 'padding', 'min', 'bounds')


def signature(probe, app):
    """the computed box model of every node the app's kind reads (rule locations left out: the same
    values sit on other lines in another theme); None without a probe"""
    nodes = (probe or {}).get('nodes', {})
    keys = sorted(k for k in nodes if app.kind in app_kinds_of_node(k))
    if not keys:
        return None
    data = [(k, {f: nodes[k].get(f) for f in SIGNATURE_FIELDS}) for k in keys]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def run(jobs, jobs_n=None, settings=None):
    settings = settings or Settings()
    run_id = time.strftime('%Y%m%d-%H%M%S')
    outdir = RUNS / run_id
    result = RunResult(run_id, env_record(settings))
    owner, reuse, own_jobs = {}, {}, []
    for job in jobs:
        mine = []
        for app in job.apps:
            # only within a family: the signature is the box model, the paint (circles, borders)
            # can differ between families with the same boxes
            sig = signature(job.probe, app)
            key = (family_of(job.theme), app.name, sig)
            if sig and key in owner:
                reuse[(job.theme, app.name)] = owner[key]
            else:
                if sig:
                    owner[key] = job.theme
                mine.append(app)
        own_jobs.append(copy.copy(job))
        own_jobs[-1].apps = mine
    with ThreadPoolExecutor(max_workers=jobs_n or default_jobs()) as pool:
        futures = {job.theme: pool.submit(_run_job, job, outdir, settings) for job in own_jobs}
        for theme, f in futures.items():
            result.themes[theme] = f.result()
    for (theme, app), source in reuse.items():
        res = copy.deepcopy(result.themes[source].apps[app])
        res.notes.append(f'same probe as {source}: not measured again')
        result.themes[theme].apps[app] = res
    return result
