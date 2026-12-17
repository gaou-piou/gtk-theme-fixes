"""Build theme variants from pinned upstream sources and the dev fixes, without makepkg.

For a theme: copy the pinned sources into a fresh srcdir (prepare() edits them in place and is
not idempotent), put the dev files where the PKGBUILD's source array would put them, run the
PKGBUILD's prepare() (and build()) in bash, then the package's install.sh for just that variant.
HOME and XDG dirs point into the build dir, so install.sh never touches the real ones.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path

from .env import CACHE
from .recipes import RECIPES, RELIC_FIXES, FIXES, FIXES_REPO
from .theme import ThemeRef

TESTS = Path(__file__).resolve().parent.parent
SOURCES = TESTS / 'baselines' / 'sources.json'
SRC_CACHE = CACHE / 'src'
THEME_CACHE = CACHE / 'themes'


class BuildError(RuntimeError):
    pass


def recipe_for_theme(name):
    for r in RECIPES.values():
        if name in r.themes:
            return r
    raise KeyError(f'no recipe builds {name}; known: {sorted(t for r in RECIPES.values() for t in r.themes)}')


def _bash(recipe, script, env=None, cwd=None):
    base = {k: os.environ[k] for k in ('PATH', 'LANG') if k in os.environ}
    base.update(env or {})
    r = subprocess.run(['bash', '-c', script, 'tt', str(recipe.pkgbuild)], env=base, cwd=cwd,
                       capture_output=True, text=True)
    if r.returncode:
        raise BuildError(f'{recipe.package}: bash failed ({r.returncode}):\n{r.stderr[-3000:]}')
    return r.stdout


def pkgbuild_vars(recipe, *names):
    script = 'source "$1" >/dev/null 2>&1; ' + '; '.join(f'printf "%s\\0" "${{{n}}}"' for n in names)
    return dict(zip(names, _bash(recipe, script, {'HOME': tempfile.gettempdir()}).split('\0')))


def pkgbuild_sources(recipe):
    out = _bash(recipe, 'source "$1" >/dev/null 2>&1; printf "%s\\0" "${source[@]}"', {'HOME': tempfile.gettempdir()})
    return [s for s in out.split('\0') if s]


def git_sources(recipe):
    """[(dir name, url, branch or None)] of the PKGBUILD's git sources, in order"""
    out = []
    for s in pkgbuild_sources(recipe):
        name, _, url = s.rpartition('::') if '::' in s else ('', '', s)
        # the fixes come from the dev tree (dev_files), not from a pinned clone
        if not url.startswith('git+') or name == 'gtk-theme-fixes':
            continue
        url, _, frag = url[4:].partition('#')
        branch = frag.split('=', 1)[1] if frag.startswith('branch=') else None
        out.append((name or Path(url).name.removesuffix('.git'), url, branch))
    return out


def _git_source(recipe):
    s = git_sources(recipe)
    return s[0][:2] if s else (None, None)


# -- pins ------------------------------------------------------------------------------------------

def load_pins():
    return json.loads(SOURCES.read_text()) if SOURCES.exists() else {}


def save_pins(pins):
    SOURCES.parent.mkdir(parents=True, exist_ok=True)
    SOURCES.write_text(json.dumps(pins, indent=1, sort_keys=True) + '\n')


def _installed_version(pkg):
    r = subprocess.run(['pacman', '-Q', pkg], capture_output=True, text=True)
    return r.stdout.split()[1].rsplit('-', 1)[0] if r.returncode == 0 else None


def _repo_cache(recipe, source=None):
    """bare clone of a git source (default: the first one)"""
    first = git_sources(recipe)[0]
    name, url, _ = source or first
    repo = SRC_CACHE / recipe.package / ('repo.git' if (source or first) == first else f'{name}.git')
    if not repo.exists():
        repo.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(['git', 'clone', '--quiet', '--bare', '--filter=blob:none', url, str(repo)], check=True)
    return repo


def _rev(repo, ref):
    return subprocess.run(['git', '-C', str(repo), 'rev-parse', ref], capture_output=True, text=True,
                          check=True).stdout.strip()


def _extra_pins(recipe):
    """the other git sources (Fluent: its Wallpaper branch) at their branch head"""
    return {name: _rev(_repo_cache(recipe, (name, url, branch)), branch or 'HEAD')
            for name, url, branch in git_sources(recipe)[1:]}


def initial_pin(recipe):
    """The commit the installed package was built from where its pkgver says so (r3.gfe11342,
    r121.ec9f301, 2023052345g745bf9a), else the last commit before the pkgver date (Graphite:
    2026.08.24.1514 is that commit's date), else upstream HEAD; relic: the PKGBUILD's _commit."""
    if recipe.relic:
        v = pkgbuild_vars(recipe, '_repo', '_commit')
        return {'commit': v['_commit'], 'repo': v['_repo'], 'note': 'relic PKGBUILD _commit'}
    repo = _repo_cache(recipe)
    ver = _installed_version(recipe.package) or pkgbuild_vars(recipe, 'pkgver')['pkgver']
    # the gtk-theme-fixes commit at the end (mactahoe-gtk-theme-fixed-git: <theme>.f<count>.<hash>)
    ver = re.sub(r'\.f\d+\.[0-9a-f]{7,40}$', '', ver)
    m = re.search(r'(?:\.g|\.|g)([0-9a-f]{7,40})$', ver)
    if m:
        commit = subprocess.run(['git', '-C', str(repo), 'rev-parse', m.group(1)], capture_output=True,
                                text=True, check=True).stdout.strip()
        return {'commit': commit, 'note': f'installed pkgver {ver}'}
    m = re.match(r'(\d{4})\.(\d{2})\.(\d{2})(?:\.(\d{2})(\d{2}))?', ver)
    if m:
        y, mo, d, hh, mm = m.groups()
        until = f'{y}-{mo}-{d} {hh or "23"}:{mm or "59"}:59 +0000'
        commit = subprocess.run(['git', '-C', str(repo), 'log', '-1', '--format=%H', f'--until={until}', 'HEAD'],
                                capture_output=True, text=True, check=True).stdout.strip()
        if commit:
            return {'commit': commit, 'note': f'last commit until {until} (installed pkgver {ver})'}
        # a pkgver that is no commit date (Orianin: a fixed "2025.04.25.3"): the latest commit
    commit = subprocess.run(['git', '-C', str(repo), 'rev-parse', 'HEAD'], capture_output=True, text=True,
                            check=True).stdout.strip()
    return {'commit': commit, 'note': 'upstream HEAD at first fetch'}


def pin_for(recipe):
    pins = load_pins()
    pin = pins.get(recipe.package)
    if pin is None or (not recipe.relic and 'extra' not in pin):
        pin = dict(pin or initial_pin(recipe))
        if not recipe.relic:
            pin['extra'] = _extra_pins(recipe)
        pins[recipe.package] = pin
        save_pins(pins)
    return pin


def sources_update(package=None):
    pins, changed = load_pins(), []
    for r in RECIPES.values():
        if package and r.package != package or r.relic:
            continue
        repo = _repo_cache(r)
        subprocess.run(['git', '-C', str(repo), 'fetch', '--quiet', 'origin', '+HEAD:HEAD'], check=True)
        head = subprocess.run(['git', '-C', str(repo), 'rev-parse', 'HEAD'], capture_output=True, text=True,
                              check=True).stdout.strip()
        if pins.get(r.package, {}).get('commit') != head:
            pins[r.package] = {'commit': head, 'note': f'themetest sources --update {time.strftime("%Y-%m-%d")}'}
            changed.append(r.package)
    save_pins(pins)
    return changed


# -- sources ---------------------------------------------------------------------------------------

def _pristine(recipe):
    """the pinned upstream tree, extracted once: <cache>/src/<pkg>/<commit>/"""
    pin = pin_for(recipe)
    extra = pin.get('extra') or {}
    tag = pin['commit'] + (('-' + hashlib.sha256(json.dumps(extra, sort_keys=True).encode()).hexdigest()[:8])
                           if extra else '')
    dst = SRC_CACHE / recipe.package / tag
    if dst.exists():
        return dst
    tmp = dst.with_name(dst.name + '.tmp')
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    if recipe.relic:
        url = next(s.split('::', 1)[1] for s in pkgbuild_sources(recipe) if pin['commit'] in s)
        tgz = SRC_CACHE / recipe.package / f'{pin["commit"]}.tar.gz'
        if not tgz.exists():
            urllib.request.urlretrieve(url, tgz)
        with tarfile.open(tgz) as t:
            t.extractall(tmp, filter='data')
    else:
        for i, src in enumerate(git_sources(recipe)):
            repo = _repo_cache(recipe, src)
            commit = pin['commit'] if i == 0 else pin['extra'][src[0]]
            (tmp / src[0]).mkdir()
            archive = subprocess.run(['git', '-C', str(repo), 'archive', commit], capture_output=True, check=True)
            subprocess.run(['tar', '-x', '-C', str(tmp / src[0])], input=archive.stdout, check=True)
    tmp.rename(dst)
    return dst


def _dev_files(recipe, overrides=None):
    files = recipe.dev_files()
    for k in list(files):
        base = k.split('/')[-1]
        if overrides and base in overrides:
            files[k] = Path(overrides[base])
    return files


def cache_key(recipe, theme, overrides=None):
    h = hashlib.sha256()
    for k, p in sorted(_dev_files(recipe, overrides).items()):
        h.update(k.encode() + b'\0' + Path(p).read_bytes())
    h.update(recipe.pkgbuild.read_bytes())
    h.update((Path(__file__).parent / 'recipes.py').read_bytes())
    h.update(json.dumps(recipe.themes[theme]).encode())
    h.update(json.dumps(pin_for(recipe), sort_keys=True).encode())
    h.update(subprocess.run(['sassc', '--version'], capture_output=True, text=True).stdout.encode())
    return h.hexdigest()[:16]


def build(theme, overrides=None, fresh=False, keep=False):
    """ThemeRef of `theme` compiled from the dev fixes (overrides: dev file name -> other file;
    keep: leave the build dir for debugging)."""
    recipe = recipe_for_theme(theme)
    key = cache_key(recipe, theme, overrides)
    out = THEME_CACHE / key / theme
    if out.exists() and not fresh:
        return ThemeRef.from_build(theme, out)
    work = Path(tempfile.mkdtemp(prefix=f'tt-build-{recipe.package}-', dir=CACHE))
    try:
        src = work / 'src'
        shutil.copytree(_pristine(recipe), src, symlinks=True)
        if recipe.relic:
            fixes_dir = src / 'gtk-theme-fixes'
        else:
            fixes_dir = src
        for name, path in _dev_files(recipe, overrides).items():
            (fixes_dir / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(path, fixes_dir / name)
        home = work / 'home'
        for d in ('.config', '.cache', '.local/share'):
            (home / d).mkdir(parents=True)
        # TERM: some install.sh draw a spinner with tput, which fails without one
        env = {'TERM': 'xterm-256color', 'HOME': str(home), 'XDG_CONFIG_HOME': str(home / '.config'), 'XDG_DATA_HOME': str(home / '.local/share'),
               'XDG_CACHE_HOME': str(home / '.cache'), 'srcdir': str(src), 'pkgdir': str(work / 'pkg')}
        _bash(recipe, 'set -e; source "$1"; cd "$srcdir"; if declare -F prepare >/dev/null; then prepare; fi; '
                      'cd "$srcdir"; if declare -F build >/dev/null; then build; fi', env, cwd=src)
        dest = work / 'themes'
        dest.mkdir()
        repo = pkgbuild_vars(recipe, '_repo', '_commit') if recipe.relic else {}
        cwd = src / recipe.install_cwd.format(repo=f'{repo.get("_repo")}-{repo.get("_commit")}')
        args = [a.format(dest=dest) for a in recipe.themes[theme]]
        for rel, line in recipe.append.get(theme, {}).items():
            with open(cwd / rel, 'a') as f:
                f.write('\n' + line + '\n')
        ienv = dict(env, **{k: v.format(tmp=work / 'destdir') for k, v in recipe.env.items()})
        r = subprocess.run(['bash', './install.sh', *args], cwd=cwd, env={**{k: os.environ[k] for k in ('PATH', 'LANG')
                                                                           if k in os.environ}, **ienv},
                           capture_output=True, text=True)
        built = dest / recipe.built_as.get(theme, theme)
        if r.returncode or not (built / 'gtk-4.0/gtk.css').is_file():
            have = sorted(p.name for p in dest.iterdir())
            raise BuildError(f'{theme}: install.sh rc={r.returncode}, themes made: {have}\n'
                             f'{r.stdout[-1500:]}\n{r.stderr[-1500:]}')
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp_out = out.with_name(out.name + '.tmp')
        shutil.rmtree(tmp_out, ignore_errors=True)
        tmp_out.mkdir()
        for gtk in ('gtk-3.0', 'gtk-4.0'):
            if (built / gtk).is_dir():
                shutil.copytree(built / gtk, tmp_out / gtk, symlinks=True)
        shutil.rmtree(out, ignore_errors=True)
        tmp_out.rename(out)
        return ThemeRef.from_build(theme, out)
    finally:
        if keep:
            print(f'build dir kept: {work}')
        else:
            shutil.rmtree(work, ignore_errors=True)


# -- checks ----------------------------------------------------------------------------------------

def _build_date(pkg):
    out = subprocess.run(['pacman', '-Qi', pkg], capture_output=True, text=True, env={'LANG': 'C'}).stdout
    m = re.search(r'^Build Date\s*:\s*(.+)$', out, re.M)
    if not m:
        return None
    return time.mktime(time.strptime(m.group(1).strip(), '%a %d %b %Y %I:%M:%S %p %Z')) if 'M ' in m.group(1) \
        else time.mktime(time.strptime(m.group(1).strip(), '%a %b %d %H:%M:%S %Y'))


def oracle_css(theme):
    """{3: css, 4: css} of the installed theme when it is a build of this recipe's package newer
    than every dev file, else None (an older build, or another package such as the pre-relic
    everforest-gtk-theme-git). A relic package is built from a gtk-theme-fixes commit, not from the
    dev files: while the dev files differ from that commit, its installed themes are not an oracle
    for the dev build either."""
    recipe = recipe_for_theme(theme)
    if recipe.relic and check_relic_sync(recipe.package):
        return None
    t = Path('/usr/share/themes') / theme
    if not (t / 'gtk-4.0/gtk.css').exists():
        return None
    owner = subprocess.run(['pacman', '-Qqo', str(t / 'gtk-4.0/gtk.css')], capture_output=True, text=True).stdout.strip()
    if owner != recipe.package:
        return None
    built = _build_date(owner)
    newest = max(Path(p).stat().st_mtime for p in recipe.dev_files().values())
    if built is None or built < newest:
        return None
    return {3: (t / 'gtk-3.0/gtk.css').read_text(), 4: (t / 'gtk-4.0/gtk.css').read_text()}


def check_relic_sync(package):
    """dev files that differ from the gtk-theme-fixes commit the installed `package` was built
    from (its pkgver ends in r<count>.<commit>); everything when it is not installed or older"""
    v = subprocess.run(['pacman', '-Q', package], capture_output=True, text=True).stdout.split()
    m = re.search(r'\.r\d+\.([0-9a-f]{7,})-\d+$', v[1]) if len(v) == 2 else None
    files = [FIXES / n for n in ('fixes-3.0.scss', 'fixes-4.0.scss')] + sorted(RELIC_FIXES.glob('*.scss'))
    if not m:
        return [str(p) for p in files]
    out = []
    for p in files:
        rel = p.relative_to(FIXES_REPO).as_posix()
        r = subprocess.run(['git', '-C', str(FIXES_REPO), 'show', f'{m[1]}:{rel}'], capture_output=True)
        if r.returncode or r.stdout != p.read_bytes():
            out.append(f'{m[1]}:{rel}')
    return out


def fixes_unpublished():
    """what the theme packages do not get yet: changes in gtk-theme-fixes not committed, or
    committed and not on origin/main (the branch every package builds)"""
    git = lambda *a: subprocess.run(['git', '-C', str(FIXES_REPO), *a], capture_output=True, text=True).stdout
    out = [f'not committed: {l[3:]}' for l in git('status', '--porcelain', '--', 'generic', 'relic').splitlines()]
    ahead = git('rev-list', '--count', 'origin/main..HEAD').strip()
    if ahead and ahead != '0':
        out.append(f'{ahead} commit(s) not pushed to origin/main')
    return out
