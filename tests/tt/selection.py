"""What a run measures.

- nothing given: automatic. Probe each theme and compare with the probe of its baseline; the kinds
  whose nodes changed run their primary apps. So do apps whose version changed since the
  baseline, and every primary app of a theme without a baseline or whose CSS changed where the
  probe does not look.
- tags: OR within a category, AND across. App tags are kinds (primary apps of that kind), app
  names, and gtk-version-3; rule tags (close-gap, spacing, size, match-native) only narrow which
  rules are reported.
- all_: every app on every theme.
Chromium-based apps are compared with Nautilus, so any job with one of them includes nautilus.
"""
from dataclasses import dataclass, field
from pathlib import Path

from . import baseline
from .apps import APPS, by_name
from .probe import app_kinds_of_node, diff as probe_diff
from .recipes import REPRESENTATIVES, family_of
from .rules import CHROMIUM_KINDS, REFERENCE, RULES
from .theme import ThemeRef

USER_GTK4 = Path.home() / '.config/gtk-4.0/gtk.css'


@dataclass
class Job:
    theme: str
    apps: list
    reasons: list = field(default_factory=list)
    rules: set = field(default_factory=lambda: set(RULES))
    ref: object = None
    probe: dict | None = None


def primaries():
    return [a for a in APPS if a.primary]


def active_theme():
    try:
        return Path(USER_GTK4).resolve().parent.parent.name
    except OSError:
        return None


def themes_for(themes=None, families=None, source='build'):
    if themes:
        return list(themes)
    if families:
        out = []
        for f in families:
            match = [t for t in REPRESENTATIVES if t.split('-')[0].lower() == f.lower()]
            if not match:
                raise KeyError(f'no representative theme for family {f}')
            out += match
        return out
    out = list(REPRESENTATIVES)
    a = active_theme()
    # building needs a recipe (family_of gives a theme none names back as itself)
    if a and a not in out and (source != 'build' or family_of(a) != a):
        out.append(a)
    return out


# indirections the tests replace
def _theme_ref(theme, source):
    if source == 'installed':
        return ThemeRef.installed(theme)
    if source.startswith('pkg:'):
        root = Path(source[4:])
        hits = list(root.glob(f'**/usr/share/themes/{theme}')) or list(root.glob(f'**/{theme}'))
        if not hits:
            raise FileNotFoundError(f'{theme} not in {root}')
        return ThemeRef.from_dir(hits[0], theme, 'pkg')
    from .build import build
    return build(theme)


def _probe(ref):
    from .probe import probe
    return probe(ref)


def _version(app):
    return app.version()


def _with_reference(apps):
    if any(a.kind in CHROMIUM_KINDS for a in apps) and not any(a.name == REFERENCE for a in apps):
        apps = [by_name(REFERENCE)] + apps
    return apps


def _apps_for_tags(tags, names):
    app_tags = {t for t in tags if t not in RULES}
    chosen = []
    for a in APPS:
        if a.name in names:
            chosen.append(a)
        elif app_tags and a.primary and (a.kind in app_tags or 'gtk-version-3' in app_tags and a.gtk == 3
                                         and a.kind.endswith('-gtk3')):
            chosen.append(a)
        elif app_tags and (a.name in app_tags or app_tags & a.extra_tags):
            chosen.append(a)
    if not chosen and not app_tags and not names:
        chosen = primaries()
    return chosen


def _installed(chosen, warnings):
    """chosen minus the apps that are not installed; a missing primary app is replaced by another
    installed app of its kind"""
    out = []
    for a in chosen:
        if a.installed():
            out.append(a)
            continue
        if a.primary:
            stand_in = next((b for b in APPS if b.kind == a.kind and b is not a and b.installed()
                             and b not in chosen and b not in out), None)
            if stand_in:
                warnings.append(f'{a.name} not installed: {stand_in.name} stands in for {a.kind}')
                out.append(stand_in)
                continue
            if not any(b.kind == a.kind and b.installed() for b in out):
                warnings.append(f'{a.name} not installed and no installed app of kind {a.kind}: not checked')
                continue
        warnings.append(f'{a.name} not installed: skipped')
    return out


def _dedup_warnings(warnings):
    seen, out = set(), []
    for w in warnings:
        if w not in seen:
            seen.add(w)
            out.append(w)
    return out


def select(themes=None, families=None, tags=None, apps=None, all_=False, source='build'):
    jobs, warnings = _select(themes, families, tags, apps, all_, source)
    for j in jobs:
        j.apps = _installed(j.apps, warnings)
        if j.apps:
            j.apps = _with_reference(j.apps)
    return [j for j in jobs if j.apps], _dedup_warnings(warnings)


def _select(themes=None, families=None, tags=None, apps=None, all_=False, source='build'):
    tags, apps = set(tags or ()), set(apps or ())
    rules = {t for t in tags if t in RULES} or set(RULES)
    jobs, warnings = [], []
    selected = themes_for(themes, families, source)
    active = active_theme()
    if not themes and not families and active and active not in selected:
        warnings.append(f'active theme {active}: no recipe builds it, not checked (--source installed does)')
    for theme in selected:
        ref = _theme_ref(theme, source)
        if all_:
            jobs.append(Job(theme, list(APPS), ['--all'], rules, ref))
            continue
        if tags or apps:
            chosen = _apps_for_tags(tags, apps)
            jobs.append(Job(theme, chosen, ['selected'], rules, ref))
            continue
        new = _probe(ref)
        base_probe = baseline.load_probe(theme)
        base = baseline.load(theme)
        reasons, kinds = [], set()
        if not base['apps']:
            chosen = primaries()
            reasons.append('no baseline')
        else:
            # only kinds with a baseline are compared; the others are reported once
            based = {by_name(a).kind for a in base['apps'] if not a.startswith('_')}
            missing = sorted({a.kind for a in primaries()} - based)
            if missing:
                warnings.append(f'no baseline for {", ".join(missing)} (run --tag <kind>, then accept)')
            changed = [k for k in probe_diff(base_probe, new) if app_kinds_of_node(k) & based]
            for k in changed:
                kinds |= app_kinds_of_node(k) & based
            if changed:
                reasons.append(f'probe changed: {", ".join(changed[:6])}{" …" if len(changed) > 6 else ""}')
            if not changed and new.get('css_sha256') != base_probe.get('css_sha256'):
                warnings.append(f'{theme}: CSS changed, not probed: running every primary app with a baseline')
                kinds = set(based)
            chosen = [a for a in primaries() if a.kind in kinds]
            for a in primaries():
                known = base['apps'].get(a.name, {}).get('_version') if a.name in base['apps'] else None
                if known and known != _version(a) and a not in chosen:
                    chosen.append(a)
                    reasons.append(f'{a.name} version changed')
        if chosen:
            jobs.append(Job(theme, chosen, reasons, rules, ref, new))
    return jobs, warnings
