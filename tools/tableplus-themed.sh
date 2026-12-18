#!/bin/sh
# TablePlus with the GTK theme's window buttons (2026-10-29).
#
# TablePlus' stylesheet (resource /com/tableplus/TablePlus/gtk-style.css, added at USER priority)
# restyles every button, the window buttons too: `button:not(.flat):not(...) { background-image:
# none; background-color: ... }` and `button { border: none; border-radius: 6px }` took away the
# circles of the themes that paint them as a background (MacTahoe, the relic themes), so the
# buttons were empty space. The theme loads below it, and ~/.config/gtk-3.0/gtk.css does not help:
# same priority, added before TablePlus' providers. So the stylesheet is replaced, through
# G_RESOURCE_OVERLAYS, by itself plus the current theme's window-button painting with a higher
# specificity (gtk3-titlebuttons-user.py --boost). TablePlus' own rules stay as they are: adding
# `:not(.titlebutton)` to them raised their specificity and restyled its colour swatches.
# The buttons' places are the app's too: its header bars are 54px (8px padding around a 38px row), it
# spaces their children 8px apart and gives its own buttons a 26px square, so the theme's sizes and the
# fixes' margins (close button as far from the side as from the top, buttons the theme's distance apart,
# the last as far from the next widget) are written for that bar. gtk-theme-fixes compiles them into the
# theme's gtk.css (generic/fixes-3.0.scss, `app-override:tableplus` block, from the theme's measured
# $gtk3-window-buttons), under a class no window has; this copies the block, drops the class.
# Rebuilt at every start, from the installed TablePlus and the current theme; on any failure
# TablePlus starts as it is.

bin=/opt/tableplus/tableplus
# installed as copies, so it works without the packaging disk: this file as ~/.local/bin/tableplus,
# gtk3-titlebuttons-user.py next to it, ~/.local/share/applications/tableplus.desktop pointing here.
# The tool next to it, else the one in the packaging tree; without either TablePlus starts as it is
tool="$(dirname "$(readlink -f "$0")")/gtk3-titlebuttons-user.py"
[ -f "$tool" ] || tool=/mnt/SSD/packaging/gtk-theme-fixes/tools/gtk3-titlebuttons-user.py
dir="${XDG_RUNTIME_DIR:-/tmp}/tableplus-overlay"

theme=$(gsettings get org.gnome.desktop.interface gtk-theme 2>/dev/null | tr -d "'")
case "$(sed -n 's/^gtk-application-prefer-dark-theme *= *//p' "${XDG_CONFIG_HOME:-$HOME/.config}/gtk-3.0/settings.ini" 2>/dev/null)" in
    1|true) dark=--dark ;;
    *) dark= ;;
esac

# the installed theme's stylesheet, as GTK3 picks it (gtk-dark.css with the dark preference)
css=
for d in "${XDG_DATA_HOME:-$HOME/.local/share}/themes" "$HOME/.themes" /usr/share/themes; do
    for f in ${dark:+gtk-dark.css} gtk.css; do
        [ -f "$d/$theme/gtk-3.0/$f" ] && { css="$d/$theme/gtk-3.0/$f"; break 2; }
    done
done

if [ -n "$theme" ] && [ -n "$css" ] && mkdir -p "$dir" &&
        gresource extract "$bin" /com/tableplus/TablePlus/gtk-style.css > "$dir/gtk-style.css.new" &&
        python3 -I "$tool" "$theme" $dark --boost 8 >> "$dir/gtk-style.css.new" 2>/dev/null &&
        sed -n '/app-override:tableplus begin/,/app-override:tableplus end/p' "$css" |
            sed 's/\.app-override-tableplus //' >> "$dir/gtk-style.css.new" &&
        mv "$dir/gtk-style.css.new" "$dir/gtk-style.css"; then
    G_RESOURCE_OVERLAYS="/com/tableplus/TablePlus=$dir${G_RESOURCE_OVERLAYS:+:$G_RESOURCE_OVERLAYS}"
    export G_RESOURCE_OVERLAYS
fi
exec "$bin" "$@"
