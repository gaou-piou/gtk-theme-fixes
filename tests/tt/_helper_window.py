"""A small GTK4 window the session focuses to put the app under test into :backdrop."""
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk  # noqa: E402


def activate(app):
    w = Gtk.ApplicationWindow(application=app, title='themetest-helper', default_width=200, default_height=100)
    w.present()


app = Gtk.Application(application_id='org.themetest.HelperWindow')
app.connect('activate', activate)
app.run([])
