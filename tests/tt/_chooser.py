"""Nautilus' file chooser as the portal opens it (`python3 -I _chooser.py <folder>`, themetest app
nautilus-chooser), inside a test session.

xdg-desktop-portal-gnome hands org.freedesktop.impl.portal.FileChooser.OpenFile to Nautilus
(Nautilus 47+): this starts Nautilus as a D-Bus service and makes the same call. The call blocks
while the dialog is open; killing this process group closes Nautilus and the dialog.

Self-contained (run as `python3 -I`, so no tt imports).
"""
import subprocess
import sys
import time

FOLDER = sys.argv[1]


def owned():
    r = subprocess.run(['gdbus', 'call', '--session', '-d', 'org.freedesktop.DBus', '-o', '/org/freedesktop/DBus',
                        '-m', 'org.freedesktop.DBus.NameHasOwner', 'org.gnome.Nautilus'],
                       capture_output=True, text=True)
    return r.stdout.startswith('(true')


service = subprocess.Popen(['nautilus', '--gapplication-service'])
deadline = time.time() + 15
while not owned():
    if time.time() > deadline or service.poll() is not None:
        sys.exit('Nautilus did not take org.gnome.Nautilus')
    time.sleep(0.1)
# current_folder is a NUL-terminated byte string (ay)
folder = '[' + ', '.join(f'byte {b}' for b in FOLDER.encode() + b'\0') + ']'
subprocess.run(['gdbus', 'call', '--session', '--timeout', '3600', '-d', 'org.gnome.Nautilus',
                '-o', '/org/freedesktop/portal/desktop', '-m', 'org.freedesktop.impl.portal.FileChooser.OpenFile',
                '/org/themetest/request/1', 'org.themetest.App', '', 'Open',
                '{"current_folder": <%s>}' % folder])
service.terminate()
