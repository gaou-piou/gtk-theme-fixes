"""_inner.py helpers that need no session."""
import importlib.util
import sys
from pathlib import Path

INNER = Path(__file__).resolve().parent.parent / 'tt' / '_inner.py'


def load(monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['_inner.py', 'sock', 'keyfile', 'wl-test', '0'])
    spec = importlib.util.spec_from_file_location('_inner_under_test', INNER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_kill_leaves_unknown_pids_alone(monkeypatch):
    # a second close of the same window: its pid is reaped and may belong to another process
    # group by now, the real session's too (no PID namespace)
    inner = load(monkeypatch)
    sent = []
    monkeypatch.setattr(inner.os, 'killpg', lambda pid, sig: sent.append((pid, sig)))
    inner.kill(4242)
    assert sent == []
