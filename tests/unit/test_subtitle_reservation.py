"""generic/fixes-3.0.scss: a GTK3 header bar with has-subtitle (gedit, Marker) reserves the height of
a title and a subtitle even while it shows none. It measures the subtitle on a label outside the
widget tree, so `.titlebar .subtitle { font-size: smaller }` never reached it: Fluent's bar was 46px
instead of 44px, the window buttons 18px from the top and 17px from the side (2026-12-27)."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

FIXES = Path(__file__).resolve().parents[2] / 'generic' / 'fixes-3.0.scss'
SASSC = shutil.which('sassc')
pytestmark = pytest.mark.skipif(not SASSC, reason='sassc missing')


def test_the_subtitle_is_small_outside_a_header_bar_too():
    r = subprocess.run([SASSC, '--stdin'], input=FIXES.read_text(), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    css = re.sub(r'/\*.*?\*/', '', r.stdout, flags=re.S)
    rules = {sel.strip(): body for sel, body in re.findall(r'([^{}]+)\{([^}]*)\}', css)}
    # no ancestor in the selector: the label that is measured has none
    assert 'font-size: smaller' in rules.get('label.subtitle', '')
