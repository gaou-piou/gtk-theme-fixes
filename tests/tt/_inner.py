"""Runs inside `dbus-run-session` (started by session.py): owns the headless gnome-shell and
answers the host over a Unix socket, one JSON request per line.

Self-contained (run as `python3 -I`, so no tt imports). Its environment is already the isolated
one from env.RunDir, plus the private session bus.

argv: <socket> <dconf keyfile> <wayland display name> <x11: 0|1>
"""
import json
import os
import signal
import socket
import subprocess
import sys
import time

import gi
gi.require_version('Gio', '2.0')
from gi.repository import Gio, GLib  # noqa: E402

SOCK, KEYFILE, DISPLAY, X11 = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] == '1'
HELPER = ('org.themetest.Helper', '/org/themetest/Helper', 'org.themetest.Helper')
procs = {}
shell = None


def helper(method, args=None, rtype=None, timeout=10000):
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    r = bus.call_sync(*HELPER, method, args, GLib.VariantType(rtype) if rtype else None,
                      Gio.DBusCallFlags.NONE, timeout, None)
    return r.unpack() if r is not None else None


def start_shell():
    subprocess.run(['dconf', 'load', '/'], stdin=open(KEYFILE), check=True)
    cmd = ['gnome-shell', '--headless', '--wayland', '--virtual-monitor', '1400x900',
           f'--wayland-display={DISPLAY}']
    if not X11:
        cmd.insert(3, '--no-x11')
    log = open(os.path.join(os.environ['TMPDIR'], 'gnome-shell.log'), 'w')
    shell = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    deadline = time.time() + 40
    while time.time() < deadline:
        if shell.poll() is not None:
            raise RuntimeError(f'gnome-shell exited with {shell.returncode}')
        try:
            if helper('Ready', rtype='(b)', timeout=2000)[0]:
                return shell
        except GLib.Error:
            pass
        time.sleep(0.2)
    raise RuntimeError('gnome-shell not ready after 40 s')


def launch(req):
    env = dict(os.environ)
    env.update(req.get('env') or {})
    if req.get('x11'):
        env.pop('WAYLAND_DISPLAY', None)
        x11 = json.loads(helper('X11Env', rtype='(s)')[0])
        if not x11['DISPLAY']:
            raise RuntimeError('no Xwayland in this session')
        env.update({k: v for k, v in x11.items() if v})
    else:
        env['WAYLAND_DISPLAY'] = DISPLAY
        env.pop('DISPLAY', None)
    log = open(os.path.join(os.environ['TMPDIR'], f'app-{len(procs)}.log'), 'w')
    p = subprocess.Popen(req['argv'], env=env, cwd=req.get('cwd') or os.environ['TMPDIR'],
                         stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    procs[p.pid] = p
    return p.pid


def kill(pid):
    # only what this session started and has not reaped yet: a reaped pid may name another process
    # group by now, the real session's too (no PID namespace)
    p = procs.pop(pid, None)
    if p is None:
        return
    try:
        os.killpg(pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        p.wait(5)
    except subprocess.TimeoutExpired:
        os.killpg(pid, signal.SIGKILL)


def handle(req):
    op = req['op']
    if op == 'ping':
        return True
    if op == 'windows':
        return json.loads(helper('Windows', rtype='(s)')[0])
    if op == 'activate':
        return helper('Activate', GLib.Variant('(u)', (req['id'],)), '(b)')[0]
    if op == 'beginmove':
        return helper('BeginMove', GLib.Variant('(uii)', (req['id'], req['x'], req['y'])), '(b)')[0]
    if op == 'place':
        return helper('Place', GLib.Variant('(uiiii)', (req['id'], *req['rect'])), '(b)')[0]
    if op == 'key':
        for keyval in req['keys']:
            for pressed in (True, False):
                helper('Key', GLib.Variant('(ub)', (keyval, pressed)), '(b)')
        return True
    if op == 'keydown':
        return helper('Key', GLib.Variant('(ub)', (req['keyval'], req['pressed'])), '(b)')[0]
    if op == 'click':
        for pressed in (True, False):
            helper('Click', GLib.Variant('(ub)', (req.get('button', 272), pressed)), '(b)')
            time.sleep(0.15)
        return True
    if op == 'button':      # press or release alone (a drag of the window, 2026-11-30)
        return helper('Click', GLib.Variant('(ub)', (req.get('button', 272), req['pressed'])), '(b)')[0]
    if op == 'move':
        return helper('Move', GLib.Variant('(ii)', (req['x'], req['y'])), '(b)')[0]
    if op == 'scroll':
        return helper('Scroll', GLib.Variant('(dd)', (req.get('dx', 0.0), req['dy'])), '(b)')[0]
    if op == 'shot':
        return helper('Screenshot', GLib.Variant('(s)', (req['path'],)), '(b)', 30000)[0]
    if op == 'gsettings':
        subprocess.run(['gsettings', *(['--schemadir', req['schemadir']] if req.get('schemadir') else []),
                        'set', req['schema'], req['key'], req['value']], check=True)
        return True
    if op == 'launch':
        return launch(req)
    if op == 'kill':
        kill(req['pid'])
        return True
    if op == 'run':
        env = dict(os.environ)
        env.update(req.get('env') or {})
        env['WAYLAND_DISPLAY'] = DISPLAY
        env.pop('DISPLAY', None)
        r = subprocess.run(req['argv'], env=env, cwd=os.environ['TMPDIR'], capture_output=True, text=True,
                           timeout=req.get('timeout', 120))
        return {'rc': r.returncode, 'stderr': r.stderr[-4000:]}
    if op == 'children':
        out = subprocess.run(['pgrep', '-g', str(req['pid'])], capture_output=True, text=True, timeout=10).stdout
        return [int(x) for x in out.split()]
    raise ValueError(f'unknown op {op}')


def main():
    global shell
    shell = start_shell()
    srv = socket.socket(socket.AF_UNIX)
    srv.bind(SOCK)
    srv.listen(1)
    conn, _ = srv.accept()
    f = conn.makefile('rw')
    try:
        for line in f:
            req = json.loads(line)
            if req['op'] == 'quit':
                f.write(json.dumps({'ok': True}) + '\n')
                f.flush()
                break
            try:
                f.write(json.dumps({'ok': True, 'result': handle(req)}) + '\n')
            except Exception as e:      # noqa: BLE001 - reported to the host
                f.write(json.dumps({'ok': False, 'error': f'{type(e).__name__}: {e}'}) + '\n')
            f.flush()
    finally:
        for pid in list(procs):
            kill(pid)
        os.killpg(shell.pid, signal.SIGTERM)
        try:
            shell.wait(10)
        except subprocess.TimeoutExpired:
            os.killpg(shell.pid, signal.SIGKILL)


if __name__ == '__main__':
    main()
