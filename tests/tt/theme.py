"""A GTK theme under test: installed, built by themetest, or taken from a makepkg pkg/ tree."""
from dataclasses import dataclass
from pathlib import Path

THEMES = Path('/usr/share/themes')


@dataclass(frozen=True)
class ThemeRef:
    name: str
    gtk3_dir: Path | None
    gtk4_dir: Path | None
    origin: str                      # 'installed' | 'build' | 'pkg'

    @classmethod
    def from_dir(cls, path, name=None, origin='pkg'):
        path = Path(path)
        g3, g4 = path / 'gtk-3.0', path / 'gtk-4.0'
        if not (g3 / 'gtk.css').is_file() and not (g4 / 'gtk.css').is_file():
            raise FileNotFoundError(f'no gtk-3.0/gtk.css or gtk-4.0/gtk.css in {path}')
        return cls(name or path.name, g3 if g3.is_dir() else None, g4 if g4.is_dir() else None, origin)

    @classmethod
    def installed(cls, name):
        return cls.from_dir(THEMES / name, name, 'installed')

    @classmethod
    def from_build(cls, name, outdir):
        return cls.from_dir(outdir, name, 'build')

    @property
    def dark(self):
        return 'dark' in self.name.lower()

    def css(self, gtk):
        d = self.gtk4_dir if gtk == 4 else self.gtk3_dir
        return d / 'gtk.css' if d else None
