"""A themetest run on disk: ~/.cache/themetest/runs/<id>/results.json"""
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .detect import Measurement
from .env import CACHE
from .measure_app import AppResult

RUNS = CACHE / 'runs'


@dataclass
class ThemeResult:
    probe: dict
    apps: dict = field(default_factory=dict)      # app name -> AppResult
    origin: str = ''


@dataclass
class RunResult:
    run_id: str
    env: dict                                     # settings, versions, machine
    themes: dict = field(default_factory=dict)    # theme -> ThemeResult
    warnings: list = field(default_factory=list)


def _app_to(a):
    return {'app': a.app, 'version': a.version, 'notes': a.notes,
            'views': {v: asdict(m) for v, m in a.views.items()}, 'shots': {v: str(p) for v, p in a.shots.items()},
            'rects': {v: list(r) for v, r in a.rects.items()}, 'hover': {b: list(v) for b, v in a.hover.items()}}


def _app_from(d):
    views = {}
    for v, m in d['views'].items():
        m = dict(m)
        m['size'] = tuple(m['size'])
        m['buttons'] = [tuple(b) for b in m['buttons']]
        views[v] = Measurement(**m)
    return AppResult(d['app'], d['version'], views, {v: Path(p) for v, p in d['shots'].items()}, d.get('notes', []),
                     {v: tuple(r) for v, r in d.get('rects', {}).items()},
                     {b: tuple(v) for b, v in d.get('hover', {}).items()})


def save(run, root=None):
    d = (root or RUNS) / run.run_id
    d.mkdir(parents=True, exist_ok=True)
    data = {'run_id': run.run_id, 'env': run.env, 'warnings': run.warnings,
            'themes': {t: {'probe': r.probe, 'origin': r.origin, 'apps': {n: _app_to(a) for n, a in r.apps.items()}}
                       for t, r in run.themes.items()}}
    p = d / 'results.json'
    p.write_text(json.dumps(data, indent=1))
    if root is None:
        last = RUNS / 'last'
        last.unlink(missing_ok=True)
        last.symlink_to(d.name)
    return p


def load(path):
    data = json.loads(Path(path).read_text())
    return RunResult(data['run_id'], data['env'],
                     {t: ThemeResult(r['probe'], {n: _app_from(a) for n, a in r['apps'].items()}, r.get('origin', ''))
                      for t, r in data['themes'].items()}, data.get('warnings', []))


def load_last():
    return load(RUNS / 'last' / 'results.json')
