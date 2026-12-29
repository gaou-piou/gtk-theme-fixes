"""How to build one theme variant of each package from its PKGBUILD and our dev fixes.

A recipe names the package dir; build.py runs the PKGBUILD's own prepare() (and build(), if any)
on pinned sources with the dev files in place of the source-array files, then the package's
install.sh with the arguments that produce just the variants below (the package() arguments,
narrowed). Representatives: one Dark theme per family (themes not named here have no recipe). Layan was
dropped on 2026-10-22 (uninstalled); its recipe stays, `--theme Layan-Dark` still builds it.
"""
from dataclasses import dataclass, field
from pathlib import Path

# tests/ lives in gtk-theme-fixes/, next to the packages (/mnt/SSD/packaging on one machine,
# /run/media/.../packaging on the other)
FIXES_REPO = Path(__file__).resolve().parents[2]
PACKAGING = FIXES_REPO.parent
FIXES = FIXES_REPO / 'generic'
RELIC = PACKAGING / 'relic'
RELIC_FIXES = FIXES_REPO / 'relic'


@dataclass(frozen=True)
class Recipe:
    package: str                  # dir under /mnt/SSD/packaging (relic: relic/aur/<package>)
    install_cwd: str              # where install.sh runs, relative to srcdir ({repo} = upstream dir)
    themes: dict = field(default_factory=dict, hash=False)   # theme name -> install.sh args ({dest})
    env: dict = field(default_factory=dict, hash=False)
    relic: bool = False
    fixes: tuple = ()             # theme dirs of gtk-theme-fixes besides generic/ (non-relic)
    built_as: dict = field(default_factory=dict, hash=False)   # theme name -> the dir install.sh makes, when it differs
    # theme name -> {file relative to install_cwd: line appended before install.sh}: what the PKGBUILD's
    # package() does for an option that is not an install.sh argument (Lavanda's $mac_buttons)
    append: dict = field(default_factory=dict, hash=False)

    @property
    def pkgdir(self):
        return RELIC / 'aur' / self.package if self.relic else PACKAGING / self.package

    @property
    def pkgbuild(self):
        return self.pkgdir / 'PKGBUILD'

    def dev_files(self):
        """file the PKGBUILD's prepare() reads, relative to srcdir (relic: to the fixes tarball's
        dir) -> the dev file it comes from: the gtk-theme-fixes working tree, else the package dir"""
        if self.relic:
            files = {f'generic/{n}': FIXES / n for n in ('fixes-3.0.scss', 'fixes-4.0.scss')}
            files.update({f'relic/{p.name}': p for p in sorted(RELIC_FIXES.glob('*.scss'))})
            return files
        from .build import pkgbuild_sources
        files = {f'gtk-theme-fixes/generic/{n}': FIXES / n for n in ('fixes-3.0.scss', 'fixes-4.0.scss')}
        for d in self.fixes:
            files.update({f'gtk-theme-fixes/{d}/{p.name}': p for p in sorted((FIXES_REPO / d).iterdir())
                          if p.is_file()})
        files.update({name: self.pkgdir / name for name in pkgbuild_sources(self)
                      if '::' not in name and '://' not in name})
        return files


def _vince(package, repo, themes, env=None, fixes=(), built_as=None, append=None):
    return Recipe(package, repo, themes, env or {}, fixes=fixes, built_as=built_as or {}, append=append or {})


RECIPES = {r.package: r for r in [
    _vince('colloid-gtk-theme-fixed-git', 'colloid-gtk-theme', {
        'Colloid-Dark': ['-t', 'default', '-c', 'dark', '--tweaks', 'float', 'rimless', '-d', '{dest}']}, fixes=('colloid',)),
    _vince('fluent-gtk-theme-fixed-git', 'fluent-gtk-theme', {
        'Fluent-round-Dark': ['-t', 'default', '-c', 'dark', '-i', 'default', '-s', 'standard',
                              '--tweaks', 'solid', 'round', 'float', 'noborder', '-d', '{dest}'],
        # the PKGBUILD's mac_buttons=true build: package() appends $mac_buttons to _tweaks.scss
        'Fluent-round-Mac-Dark': ['-t', 'default', '-c', 'dark', '-i', 'default', '-s', 'standard',
                                  '--tweaks', 'solid', 'round', 'float', 'noborder', '-d', '{dest}']},
        fixes=('fluent',), built_as={'Fluent-round-Mac-Dark': 'Fluent-round-Dark'},
        append={'Fluent-round-Mac-Dark': {'src/_sass/_tweaks.scss': "$mac_buttons: 'true';"}}),
    _vince('graphite-gtk-theme-fixed-git', 'graphite-gtk-theme', {
        'Graphite-Dark': ['-t', 'default', '-c', 'dark', '--tweaks', 'normal', 'rimless', 'float', 'colorful',
                          '--round', '14px', '-d', '{dest}'],
        'Graphite-purple-Dark': ['-t', 'purple', '-c', 'dark', '--tweaks', 'normal', 'rimless', 'float', 'colorful',
                                 '--round', '14px', '-d', '{dest}'],
        # the PKGBUILD's mac_buttons=true build: package() appends $mac_buttons to _tweaks.scss
        'Graphite-Mac-Dark': ['-t', 'default', '-c', 'dark', '--tweaks', 'normal', 'rimless', 'float', 'colorful',
                              '--round', '14px', '-d', '{dest}']},
        env={'DESTDIR': '{tmp}'}, fixes=('graphite',), built_as={'Graphite-Mac-Dark': 'Graphite-Dark'},
        append={'Graphite-Mac-Dark': {'src/sass/_tweaks.scss': "$mac_buttons: 'true';"}}),
    _vince('jasper-gtk-theme-fixed-git', 'jasper-gtk-theme', {
        'Jasper-Dark-Dracula': ['-t', 'default', '-c', 'dark', '--tweaks', 'dracula', '-d', '{dest}'],
        # the PKGBUILD's mac_buttons=true build; install.sh names both builds alike (and ignores -n)
        'Jasper-Mac-Dark-Dracula': ['-t', 'default', '-c', 'dark', '--tweaks', 'dracula', 'macos', '-d', '{dest}']},
        fixes=('jasper',), built_as={'Jasper-Mac-Dark-Dracula': 'Jasper-Dark-Dracula'}),
    _vince('lavanda-gtk-theme-fixed-git', 'lavanda-gtk-theme', {
        'Lavanda-Dark': ['-c', 'dark', '-s', 'standard', '-d', '{dest}'],
        # the PKGBUILD's mac_buttons=true build: package() appends $mac_buttons to _options.scss; the
        # theme names do not change
        'Lavanda-Mac-Dark': ['-c', 'dark', '-s', 'standard', '-d', '{dest}']},
        fixes=('lavanda',), built_as={'Lavanda-Mac-Dark': 'Lavanda-Dark'},
        append={'Lavanda-Mac-Dark': {'src/sass/_options.scss': "$mac_buttons: 'true';"}}),
    _vince('layan-gtk-theme-fixed-git', 'layan-gtk-theme', {
        'Layan-Dark': ['-c', 'dark', '-d', '{dest}']}, fixes=('layan',)),
    # the AUR package: its own fixes are in gtk-theme-fixes/mactahoe/
    _vince('mactahoe-gtk-theme-fixed-git', 'mactahoe-gtk-theme', {
        'MacTahoe-Dark-solid-alt': ['-o', 'solid', '-t', 'default', '-c', 'dark', '-a', 'alt', '--shell',
                                    '-smallerfont', '--roundedmaxwindow', '-d', '{dest}']},
        # prepare() drops install.sh's gnome-theme-switcher install; DESTDIR in case it comes back
        env={'DESTDIR': '{tmp}'}, fixes=('mactahoe',)),
    _vince('magnetic-gtk-theme-fixed-git', 'magnetic-gtk-theme', {
        'Magnetic-Dark': ['-t', 'default', '-c', 'dark', '-s', 'standard', '--tweaks', 'float', '-d', '{dest}'],
        # the PKGBUILD's mac_buttons=true build: package() appends $mac_buttons to _tweaks.scss
        'Magnetic-Mac-Dark': ['-t', 'default', '-c', 'dark', '-s', 'standard', '--tweaks', 'float', '-d', '{dest}']},
        fixes=('magnetic',), built_as={'Magnetic-Mac-Dark': 'Magnetic-Dark'},
        append={'Magnetic-Mac-Dark': {'src/sass/_tweaks.scss': "$mac_buttons: 'true';"}}),
    _vince('orchis-theme-fixed-git', 'orchis-theme', {
        'Orchis-Dark-Dracula': ['-t', 'default', '-c', 'dark', '--tweaks', 'dracula', '--round', '12px',
                                '-d', '{dest}'],
        # the PKGBUILD's mac_buttons=true build; install.sh names both builds alike
        'Orchis-Mac-Dark-Dracula': ['-t', 'default', '-c', 'dark', '--tweaks', 'dracula', 'macos',
                                    '--round', '12px', '-d', '{dest}']},
        fixes=('orchis',), built_as={'Orchis-Mac-Dark-Dracula': 'Orchis-Dark-Dracula'}),
    _vince('orianin-gtk-theme-fixed-git', 'orianin-gtk-theme', {
        'Orianin-Dark-Nord': ['-t', 'default', '-c', 'dark', '-i', 'default', '-s', 'standard',
                              '--tweaks', 'solid', 'nord', 'primary', 'dock', '-d', '{dest}']}, fixes=('orianin',)),
    Recipe('relic-catppuccin-gtk-theme', '{repo}/themes', {
        'Catppuccin-Rosewater-Dark-MB': ['--dest', '{dest}', '-a', 'rosewater', '--mode', 'dark',
                                         '--size', 'standard', '--tweaks', 'macos']},
        env={'BATCH_MODE': 'true'}, relic=True),
    Recipe('relic-vague-gtk-theme', '{repo}/themes', {
        'Vague-Blue-Dark-MB': ['--dest', '{dest}', '-a', 'blue', '--mode', 'dark', '--size', 'standard',
                               '--tweaks', 'macos']},
        env={'BATCH_MODE': 'true'}, relic=True),
    *[Recipe(f'relic-{p}-gtk-theme', '{repo}/themes', {
        f'{n}-Dark': ['--dest', '{dest}', '--theme', 'default', '--color', 'dark', '--tweaks', 'macos']},
        relic=True)
      for p, n in (('everforest', 'Everforest'), ('gruvbox', 'Gruvbox'), ('kanagawa', 'Kanagawa'),
                   ('material', 'Material'), ('nightfox', 'Nightfox'), ('osaka', 'Osaka'),
                   ('rosepine', 'Rosepine'), ('tokyonight', 'Tokyonight'))],
]}

REPRESENTATIVES = [
    'Catppuccin-Rosewater-Dark-MB', 'Colloid-Dark', 'Everforest-Dark', 'Fluent-round-Dark', 'Graphite-Dark',
    'Gruvbox-Dark', 'Jasper-Dark-Dracula', 'Jasper-Mac-Dark-Dracula', 'Kanagawa-Dark', 'Lavanda-Dark', 'Lavanda-Mac-Dark',
    'MacTahoe-Dark-solid-alt', 'Magnetic-Dark', 'Material-Dark', 'Nightfox-Dark', 'Orchis-Dark-Dracula',
    'Orchis-Mac-Dark-Dracula',
    'Orianin-Dark-Nord', 'Osaka-Dark', 'Rosepine-Dark', 'Tokyonight-Dark', 'Vague-Blue-Dark-MB',
]


def family_of(theme):
    """the package family a theme is built by ('relic' for all the relic themes, one fixes set);
    the theme itself when no recipe names it"""
    for r in RECIPES.values():
        if theme in r.themes:
            return 'relic' if r.relic else r.package
    return theme
