#!/bin/bash
# run1.sh <theme|dir> <out.png> <wait-s> <cmd...>
# One app in a headless gnome-shell with an isolated config (copy of the user's dconf, solid
# #ff00ff background, only dash-to-panel: it hides the startup overview, no banners), screenshot after <wait-s> seconds.
# theme: an installed theme name, or a dir with gtk-3.0/gtk.css and/or gtk-4.0/gtk.css
theme=$1; out=$2; wait=$3; shift 3
B=$(dirname $(readlink -f $0))
cfg=$(mktemp -d /tmp/claude-1000/-home-gaoupiou/2a3ad35f-8c5f-4b92-bd39-07e25b705b46/scratchpad/cfg.XXXX)
mkdir -p $cfg/dconf $cfg/gtk-3.0 $cfg/gtk-4.0
cp ~/.config/dconf/user $cfg/dconf/user
if [ -d "$theme" ]; then name=Adwaita; src=$theme; else name=$theme; src=/usr/share/themes/$theme; fi
sed "s/^gtk-theme-name=.*/gtk-theme-name=$name/" ~/.config/gtk-3.0/settings.ini > $cfg/gtk-3.0/settings.ini
[ -d "$theme" ] && [ -f $src/gtk-3.0/gtk.css ] && cp $src/gtk-3.0/gtk.css $cfg/gtk-3.0/gtk.css
for f in gtk.css gtk-dark.css assets; do [ -e $src/gtk-4.0/$f ] && ln -s $(readlink -f $src/gtk-4.0/$f) $cfg/gtk-4.0/$f; done
cp ~/.config/gtk-4.0/settings.ini $cfg/gtk-4.0/
cp ~/.config/*-flags.conf ~/.config/flags*.conf $cfg/ 2>/dev/null
rm -f "$out"
XDG_CONFIG_HOME=$cfg dbus-run-session -- $B/session.sh "$name" "$out" "$wait" "$@" 3>&2 >/dev/null 2>&1
rm -rf $cfg
[ -f "$out" ] || { echo "no screenshot: $out" >&2; exit 1; }
