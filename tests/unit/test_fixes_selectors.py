"""The Chromium/Electron sections of the fixes may only select Chromium's own nodes: every
selector between the `themetest:chromium-gtk4 begin/end` markers carries `.chromium` (Chromium adds
that class to every node it builds; native GTK windows never have it)."""
import re
from pathlib import Path

import pytest

FIXES = Path(__file__).resolve().parents[2] / 'generic'


def section(path):
    text = path.read_text()
    m = re.search(r'// themetest:chromium-gtk4 begin(.*?)// themetest:chromium-gtk4 end', text, re.S)
    return m.group(1) if m else None


def selectors(scss):
    """the selector lists of every rule block (comments and @if/@include lines dropped)"""
    scss = re.sub(r'//[^\n]*', '', scss)
    scss = re.sub(r'#\{[^}]*\}', 'X', scss)          # Sass interpolation is not a block
    out = []
    for m in re.finditer(r'([^{};]+)\{', scss):
        sel = ' '.join(m.group(1).split())
        if sel and not sel.startswith(('@', '$')):
            out.append(sel)
    return out


@pytest.mark.parametrize('name', ['fixes-4.0.scss', 'fixes-3.0.scss'])
def test_section_exists(name):
    assert section(FIXES / name) is not None


@pytest.mark.parametrize('name', ['fixes-4.0.scss', 'fixes-3.0.scss'])
def test_every_selector_is_chromium_only(name):
    top = [s for s in selectors(section(FIXES / name) or '') if not s.startswith(('&', '>'))]
    assert top, 'no selectors'
    bad = [s for s in top if '.chromium' not in s]
    assert not bad, bad
