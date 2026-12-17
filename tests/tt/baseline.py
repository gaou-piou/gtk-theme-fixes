"""Approved numbers per theme (baselines/measure/<theme>.json) and the probe they were taken with
(baselines/probe/<theme>.json). Only `accept` writes them."""
import json
import shutil
from pathlib import Path

from .apps import by_name
from .env import CACHE
from .icons import icon_checks
from .menu import menu_checks
from .probe import app_kinds_of_node
from .round import round_checks
from .rules import Check, check_rules

BASELINES = Path(__file__).resolve().parent.parent / 'baselines'
ACCEPTED = CACHE / 'accepted'
FIELDS = ('side', 'top', 'size', 'pitches')
# env keys that change geometry: a run with other values cannot update a baseline
ENV_KEYS = ('settings',)
# settings that cannot move a window button
IGNORED_SETTINGS = ('cursor_theme', 'cursor_size')


def _geometry_env(env):
    settings = {k: v for k, v in (env.get('settings') or {}).items() if k not in IGNORED_SETTINGS}
    return {'settings': settings}


class AcceptError(RuntimeError):
    pass


def _path(kind, theme):
    return BASELINES / kind / f'{theme}.json'


def load(theme):
    p = _path('measure', theme)
    return json.loads(p.read_text()) if p.exists() else {'env': {}, 'apps': {}}


def load_probe(theme):
    p = _path('probe', theme)
    return json.loads(p.read_text()) if p.exists() else {'nodes': {}}


def _write(kind, theme, data):
    p = _path(kind, theme)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=1, sort_keys=True) + '\n')


def _record(m):
    return {'side': m.side, 'top': m.top, 'size': list(m.size), 'pitches': list(m.pitches)}


def compare(theme, apps):
    base = load(theme)['apps']
    out = []
    for name, res in apps.items():
        for view, m in res.views.items():
            want = base.get(name, {}).get(view)
            if want is None:
                continue
            if m.status != 'measured':
                out.append(Check(theme, name, view, 'baseline', None, f'unmeasured: {m.reason}'))
                continue
            got = _record(m)
            diff = {f: (want[f], got[f]) for f in FIELDS if want[f] != got[f]}
            out.append(Check(theme, name, view, 'baseline', not diff,
                             ', '.join(f'{f} {a} -> {b}' for f, (a, b) in diff.items())))
    return out


def accept(run, themes=None, apps=None, force=False):
    """Write the measured apps of `run` as the baseline. Refuses unmeasured views always, rule
    failures unless force, and runs taken with other geometry settings than the baseline's; every
    theme is checked before any is written. A probe node is written only when every kind that reads
    it is accepted, the CSS hashes only when no app list narrows the accept: a node or hash left
    behind makes auto mode select those apps again, never the other way round."""
    chosen_by_theme = {}
    for theme, tr in run.themes.items():
        if themes and theme not in themes:
            continue
        chosen = {n: a for n, a in tr.apps.items() if not apps or n in apps}
        if not chosen:
            continue
        base = load(theme)
        env = {k: run.env.get(k) for k in ENV_KEYS}
        if base['apps'] and _geometry_env(base['env']) != _geometry_env(env):
            raise AcceptError(f'{theme}: run settings {env} differ from the baseline\'s {base["env"]}')
        for name, a in chosen.items():
            bad = [v for v, m in a.views.items() if m.status != 'measured']
            if bad:
                raise AcceptError(f'{theme}/{name}: unmeasured {bad}')
        failed = [c for c in check_rules(theme, tr.apps) if c.app in chosen and c.ok is False]
        failed += [c for c in round_checks(theme, {n: tr.apps[n] for n in chosen}, tr.probe) if c.ok is False]
        failed += [c for c in menu_checks(theme, {n: tr.apps[n] for n in chosen}, tr.probe) if c.ok is False]
        failed += [c for c in icon_checks(theme, {n: tr.apps[n] for n in chosen}, tr.probe) if c.ok is False]
        if failed and not force:
            raise AcceptError(f'{theme}: rule failures (use --force for decided exceptions): '
                              + '; '.join(f'{c.app} {c.view} {c.rule} {c.detail}' for c in failed[:8]))
        chosen_by_theme[theme] = (base, env, chosen)
    done = []
    for theme, (base, env, chosen) in chosen_by_theme.items():
        tr = run.themes[theme]
        base['env'] = dict(base.get('env', {}), **env, versions=run.env.get('versions', {}))
        for name, a in chosen.items():
            base['apps'][name] = {v: _record(m) for v, m in a.views.items()}
            base['apps'][name]['_version'] = a.version
            for v, shot in a.shots.items():
                if Path(shot).exists():
                    dst = ACCEPTED / theme / f'{name}-{v}.png'
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(shot, dst)
        _write('measure', theme, base)
        kinds = {by_name(n).kind for n in chosen}
        probe = load_probe(theme)
        for k, v in tr.probe.get('nodes', {}).items():
            if app_kinds_of_node(k) <= kinds:
                probe['nodes'][k] = v
        if not apps:
            probe['css_sha256'] = tr.probe.get('css_sha256', probe.get('css_sha256'))
        _write('probe', theme, probe)
        done.append(theme)
    return done
