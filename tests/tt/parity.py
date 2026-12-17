"""CSS parity: windows that must look alike get the same rules.

Nautilus' file chooser (the portal's Open/Save dialog, Nautilus 47+) is the Nautilus window with
the class nautilus-file-chooser instead of nautilus-window. Themes written before it style only
.nautilus-window, and so may our fixes (relic, 2026-10-22: a flat chooser with tighter sidebar rows).
Every selector with .nautilus-window needs the same selector with .nautilus-file-chooser and the
same declarations, read from the compiled gtk-4.0/gtk.css (the user CSS libadwaita apps load).
"""
import re

from .rules import Check

# (app the check is reported on, the class every rule needs, the class that must match it)
PAIRS = (('nautilus-chooser', '.nautilus-window', '.nautilus-file-chooser'),)


def _strip_comments(css):
    return re.sub(r'/\*.*?\*/', '', css, flags=re.S)


def _rules(css):
    """(selector text, declaration text) of the top-level style rules; at-rules are skipped"""
    out, i, n = [], 0, len(css)
    while (j := css.find('{', i)) >= 0:
        # a selector has no ';': what comes before the last one is statements (@define-color …;)
        head = css[i:j].rsplit(';', 1)[-1].strip()
        depth, k = 1, j + 1
        while k < n and depth:
            depth += {'{': 1, '}': -1}.get(css[k], 0)
            k += 1
        if not head.startswith('@'):
            out.append((head, css[j + 1:k - 1]))
        i = k
    return out


def _split_selectors(text):
    parts, depth, cur = [], 0, ''
    for ch in text:
        if ch in '([':
            depth += 1
        elif ch in ')]':
            depth -= 1
        if ch == ',' and depth == 0:
            parts.append(cur.strip())
            cur = ''
        else:
            cur += ch
    if cur.strip():
        parts.append(cur.strip())
    return [' '.join(p.split()) for p in parts]


def _declarations(text):
    out = {}
    for d in text.split(';'):
        if ':' in d:
            k, v = d.split(':', 1)
            out[k.strip()] = ' '.join(v.split())
    return out


def _token(cls):
    return re.compile(re.escape(cls) + r'(?![\w-])')


SIMPLE = re.compile(r'[.#]?[\w-]+|:[\w-]+(?:\([^()]*(?:\([^()]*\))*[^()]*\))?|\[[^\]]*\]|\*')
# what both windows are: Nautilus' window and its file chooser are both window.background.csd
SHARED = {'window', '.background', '.csd'}
# a rule without these states matches in them too
STATES = re.compile(r':(?:backdrop|hover|active|focus|focus-visible|focus-within|checked|selected|disabled|drop\(active\))(?![\w-])')


def _key(sel, cls):
    """the selector with the compound holding `cls` reduced to what tells the windows apart and
    sorted: Sass @extend writes `.csd.nautilus-file-chooser` for `window.background.csd.nautilus-window`
    and `.view.nautilus-file-chooser` for `.nautilus-window.view`"""
    out = []
    for part in re.split(r'(\s*[>+~]\s*|\s+)', sel):
        if cls in SIMPLE.findall(part):
            part = ''.join(sorted(p for p in SIMPLE.findall(part) if p not in SHARED))
        out.append(' ' if part.isspace() else part.strip())
    return ''.join(out)


def unmatched(css, cls, other):
    """'selector { prop: value; … }' for every selector with `cls` whose declarations the same
    selector with `other` does not have, with the declarations that are missing or different.
    Selectors with `cls` in a negation or with both classes say nothing about the pair: left out."""
    tok, tok_other = _token(cls), _token(other)
    # both sides keyed the same way, so each cascades as the window shows it: Magnetic's
    # `.nautilus-window .v` 6px is overridden by `.background.csd.nautilus-window .v` 0 for both
    mine, theirs, shown = {}, {}, {}
    for head, body in _rules(_strip_comments(css)):
        d = _declarations(body)
        for sel in _split_selectors(head):
            if tok_other.search(sel) and not tok.search(sel):
                theirs.setdefault(_key(sel, other), {}).update(d)
            elif tok.search(sel) and not tok_other.search(sel) and ':not(' + cls not in sel.replace(' ', ''):
                k = _key(sel, cls)
                mine.setdefault(k, {}).update(d)
                shown[k] = sel
    out = []
    for k, d in mine.items():
        sel = shown[k]
        twin_sel = tok.sub(other, sel)
        twin = dict(theirs.get(_key(STATES.sub('', twin_sel), other), {}))
        twin.update(theirs.get(_key(twin_sel, other), {}))
        diff = {k: v for k, v in d.items() if twin.get(k) != v}
        if d and diff:
            out.append(f'{sel} {{ ' + '; '.join(f'{k}: {v}' for k, v in diff.items()) + ' }')
    return out


def css_parity(css_text):
    return {other.lstrip('.'): unmatched(css_text, cls, other) for _, cls, other in PAIRS}


def parity_checks(theme, probe):
    """one check per pair, from the probe's `parity` (none for probes from before it existed)"""
    got = (probe or {}).get('parity')
    if got is None:
        return []
    out = []
    for app, cls, other in PAIRS:
        missing = got.get(other.lstrip('.'), [])
        detail = f'every {cls} rule also for {other}' if not missing else \
            f'{len(missing)} {cls} rule(s) not for {other}: ' + ' | '.join(missing[:4]) + (' …' if len(missing) > 4 else '')
        out.append(Check(theme, app, 'css', 'parity', not missing, detail))
    return out
