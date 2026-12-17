import sys, time, gi
gi.require_version('Gio','2.0')
from gi.repository import Gio, GLib
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
bus.call_sync('org.freedesktop.DBus','/org/freedesktop/DBus','org.freedesktop.DBus','RequestName',
  GLib.Variant('(su)',('org.freedesktop.impl.portal.desktop.gnome',2|4)),None,0,-1,None)
ctx=GLib.MainContext.default()
for _ in range(20):
    ctx.iteration(False); time.sleep(0.05)
bus.call_sync('org.gnome.Shell.Screenshot','/org/gnome/Shell/Screenshot','org.gnome.Shell.Screenshot','Screenshot',
  GLib.Variant('(bbs)',(False,False,sys.argv[1])),None,0,-1,None)
