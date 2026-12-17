"""Session.launch and Session.backdrop against a scripted shell (no gnome-shell)."""
import pytest

import tt.session as session_mod
from tt.session import Session


class FakeShell:
    """Answers Session.call: `polls` is the window list per 'windows' poll, the last one repeats."""

    def __init__(self, polls):
        self.polls = polls
        self.n = 0
        self.launched = []
        self.killed = []
        self.activated = []
        self.extra = []
        self.placed = {}          # id -> rect, from 'place'
        self.ignore_places = 0    # the app undoes this many places (restores its own size)

    def current(self):
        ws = self.polls[min(self.n, len(self.polls) - 1)] + self.extra
        return [dict(w, focus=w['id'] == (self.activated or [None])[-1],
                     rect=self.placed.get(w['id'], w['rect'])) for w in ws]

    def __call__(self, op, **kw):
        if op == 'windows':
            ws = self.current()
            self.n += 1
            return ws
        if op == 'launch':
            self.launched.append(kw['argv'])
            if kw['argv'][-1] == str(session_mod.HELPER_WINDOW):
                self.extra.append(win(9, 100 + len(self.launched), 200, 100, title='themetest-helper'))
            return 100 + len(self.launched)
        if op == 'children':
            return []
        if op == 'place':
            if self.ignore_places:
                self.ignore_places -= 1
            else:
                self.placed[kw['id']] = list(kw['rect'])
        if op == 'activate':
            self.activated.append(kw['id'])
        if op == 'kill':
            self.killed.append(kw['pid'])
            self.extra = [w for w in self.extra if w['pid'] != kw['pid']]
        return None


def win(id_, pid, w, h, title='app'):
    return {'id': id_, 'pid': pid, 'wm_class': 'App', 'title': title, 'rect': [0, 0, w, h]}


@pytest.fixture
def fake(monkeypatch, tmp_path):
    sleeps = []
    monkeypatch.setattr(session_mod.time, 'sleep', lambda s: sleeps.append(s))
    monkeypatch.setattr(session_mod.time, 'time', lambda: sum(sleeps))

    def make(polls):
        s = Session.__new__(Session)
        s.layout, s._helper = 'left', None
        s.run = type('R', (), {'root': tmp_path})()
        s.call = FakeShell(polls)
        s._settle = lambda w, timeout: None
        return s, s.call, sleeps
    return make


def test_launch_has_no_fixed_wait(fake):
    # apps used to get a flat 4-5 s before the first look for their window
    s, shell, sleeps = fake([[], [win(1, 101, 800, 600)]])
    w = s.launch(['app'], wait=5)
    assert w.id == 1 and max(sleeps) < 1


def test_launch_waits_for_the_windows_to_stop_changing(fake):
    # Electron and Chromium can show a small first window before the real one
    s, shell, _ = fake([[], [win(1, 101, 300, 200)], [win(1, 101, 300, 200), win(2, 101, 1000, 700)]])
    assert s.launch(['app']).id == 2


def test_helper_window_is_kept_between_backdrop_toggles(fake):
    s, shell, _ = fake([[], [win(1, 101, 800, 600)]])
    app = s.launch(['app'])
    s.backdrop(True)
    s.backdrop(False, app=app)
    s.backdrop(True)
    assert len(shell.launched) == 2 and not shell.killed
    assert shell.activated[-1] == 9 and 1 in shell.activated[:-1]


def test_launch_moves_on_from_a_splash_window(fake):
    # Vesktop shows a splash until Discord loads, then maps its main window and closes the splash
    s, shell, _ = fake([[], [win(1, 101, 300, 300)], [win(1, 101, 300, 300)], [win(2, 101, 1000, 700)]])
    assert s.launch(['app']).id == 2


def test_launch_takes_a_bigger_window_that_comes_after(fake):
    s, shell, _ = fake([[], [win(1, 101, 300, 300)], [win(1, 101, 300, 300)],
                        [win(1, 101, 300, 300), win(2, 101, 1000, 700)]])
    assert s.launch(['app']).id == 2


def test_launch_keeps_the_main_window_over_a_later_dialog(fake):
    s, shell, _ = fake([[], [win(1, 101, 1000, 700)], [win(1, 101, 1000, 700)],
                        [win(1, 101, 1000, 700), win(2, 101, 400, 200)]])
    assert s.launch(['app']).id == 1


def test_launch_places_the_window_again_when_the_app_undoes_it(fake):
    # Nautilus restores its own window size right after it maps: the first place is lost
    s, shell, _ = fake([[], [win(1, 101, 890, 550)]])
    shell.ignore_places = 1
    w = s.launch(['app'])
    assert w.rect == session_mod.APP_RECT
