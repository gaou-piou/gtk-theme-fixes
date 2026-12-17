// themetest helper: the only extension of the headless test sessions (tests/tt/session.py).
// Hides the startup overview and exposes org.themetest.Helper on the session bus, which is the
// test session's private bus: window list with focus and frame rects, activation, placement,
// screenshots (Shell.Screenshot directly, so no sender allowlist), and the Xwayland display/auth.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Graphene from 'gi://Graphene';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

Gio._promisify(Shell.Screenshot.prototype, 'screenshot');

const IFACE = `<node>
  <interface name="org.themetest.Helper">
    <method name="Ready"><arg type="b" direction="out"/></method>
    <method name="Windows"><arg type="s" direction="out"/></method>
    <method name="Activate"><arg type="u" direction="in"/><arg type="b" direction="out"/></method>
    <method name="BeginMove"><arg type="u" direction="in"/><arg type="i" direction="in"/><arg type="i" direction="in"/><arg type="b" direction="out"/></method>
    <method name="Place">
      <arg type="u" direction="in"/><arg type="i" direction="in"/><arg type="i" direction="in"/>
      <arg type="i" direction="in"/><arg type="i" direction="in"/><arg type="b" direction="out"/>
    </method>
    <method name="Screenshot"><arg type="s" direction="in"/><arg type="b" direction="out"/></method>
    <method name="Key"><arg type="u" direction="in"/><arg type="b" direction="in"/><arg type="b" direction="out"/></method>
    <method name="Click"><arg type="u" direction="in"/><arg type="b" direction="in"/><arg type="b" direction="out"/></method>
    <method name="Move"><arg type="i" direction="in"/><arg type="i" direction="in"/><arg type="b" direction="out"/></method>
    <method name="Scroll"><arg type="d" direction="in"/><arg type="d" direction="in"/><arg type="b" direction="out"/></method>
    <method name="X11Env"><arg type="s" direction="out"/></method>
  </interface>
</node>`;

export default class ThemetestHelper extends Extension {
    enable() {
        this._impl = Gio.DBusExportedObject.wrapJSObject(IFACE, this);
        this._impl.export(Gio.DBus.session, '/org/themetest/Helper');
        this._name = Gio.bus_own_name(Gio.BusType.SESSION, 'org.themetest.Helper',
            Gio.BusNameOwnerFlags.NONE, null, null, null);
        if (Main.layoutManager._startingUp)
            Main.layoutManager.connectObject('startup-complete', () => Main.overview.hide(), this);
        else
            Main.overview.hide();
    }

    disable() {
        Main.layoutManager.disconnectObject(this);
        this._impl?.unexport();
        this._impl = null;
        if (this._name)
            Gio.bus_unown_name(this._name);
        this._name = 0;
    }

    _windows() {
        return global.get_window_actors().map(a => a.meta_window).filter(w =>
            [Meta.WindowType.NORMAL, Meta.WindowType.DIALOG, Meta.WindowType.MODAL_DIALOG]
                .includes(w.get_window_type()));
    }

    _find(id) {
        return this._windows().find(w => w.get_id() === id) ?? null;
    }

    Ready() {
        return !Main.layoutManager._startingUp && !Main.overview.visible;
    }

    Windows() {
        return JSON.stringify(this._windows().map(w => {
            const r = w.get_frame_rect();
            return {
                id: w.get_id(), wm_class: w.get_wm_class() ?? '', pid: w.get_pid(),
                title: w.get_title() ?? '', focus: w.has_focus(),
                rect: [r.x, r.y, r.width, r.height],
                x11: w.get_client_type() === Meta.WindowClientType.X11,
            };
        }));
    }

    Activate(id) {
        const w = this._find(id);
        if (!w)
            return false;
        // the shell's own activation: a fresh timestamp and the workspace, so X11 windows (focus
        // stealing prevention) get the focus too
        Main.activateWindow(w);
        return true;
    }

    // start an interactive move of the window (the grab the wobbly effects listen to); the pointer
    // motion that follows (Move) drags it. For effects that react to a move (2026-11-30)
    BeginMove(id, x, y) {
        const w = this._find(id);
        if (!w)
            return false;
        w.begin_grab_op(Meta.GrabOp.MOVING, global.stage.context.get_backend().get_pointer_sprite(global.stage),
            global.get_current_time(), new Graphene.Point({x, y}));
        return true;
    }

    Place(id, x, y, width, height) {
        const w = this._find(id);
        if (!w)
            return false;
        if (w.get_maximize_flags?.() || w.is_maximized?.())
            w.unmaximize();
        w.move_resize_frame(true, x, y, width, height);
        return true;
    }

    async ScreenshotAsync(params, invocation) {
        const [path] = params;
        try {
            const file = Gio.File.new_for_path(path);
            const stream = file.replace(null, false, Gio.FileCreateFlags.NONE, null);
            await new Shell.Screenshot().screenshot(false, stream);
            stream.close(null);
            invocation.return_value(new GLib.Variant('(b)', [true]));
        } catch (e) {
            invocation.return_error_literal(Gio.IOErrorEnum, Gio.IOErrorEnum.FAILED, String(e));
        }
    }

    // virtual input (hover and keyboard states: Ctrl+L in Nautilus, a button under the pointer)
    _device(kind) {
        this._devices ??= {};
        return this._devices[kind] ??= global.stage.context.get_backend().get_default_seat().create_virtual_device(kind);
    }

    Key(keyval, pressed) {
        this._device(Clutter.InputDeviceType.KEYBOARD_DEVICE).notify_keyval(
            GLib.get_monotonic_time(), keyval, pressed ? Clutter.KeyState.PRESSED : Clutter.KeyState.RELEASED);
        return true;
    }

    Click(button, pressed) {
        this._device(Clutter.InputDeviceType.POINTER_DEVICE).notify_button(
            GLib.get_monotonic_time(), button, pressed ? Clutter.ButtonState.PRESSED : Clutter.ButtonState.RELEASED);
        return true;
    }

    Move(x, y) {
        this._device(Clutter.InputDeviceType.POINTER_DEVICE).notify_absolute_motion(GLib.get_monotonic_time(), x, y);
        return true;
    }

    // smooth wheel scroll by (dx, dy) pixels at the pointer
    Scroll(dx, dy) {
        this._device(Clutter.InputDeviceType.POINTER_DEVICE).notify_scroll_continuous(
            GLib.get_monotonic_time(), dx, dy, Clutter.ScrollSource.WHEEL, Clutter.ScrollFinishFlags.NONE);
        return true;
    }

    // the Xwayland display and the Xauthority file mutter wrote for it (JSON, empty values when
    // the session runs without X11)
    X11Env() {
        return JSON.stringify({DISPLAY: GLib.getenv('DISPLAY') ?? '', XAUTHORITY: GLib.getenv('XAUTHORITY') ?? ''});
    }
}
