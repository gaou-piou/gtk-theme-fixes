#!/bin/bash
# session.sh <theme-name> <out.png> <wait-s> <cmd...> : runs inside dbus-run-session
B=$(dirname $(readlink -f $0)); name=$1; out=$2; wait=$3; shift 3
$B/session-setup.sh "$name"
disp=wl-t$$
gnome-shell --headless --wayland --no-x11 --virtual-monitor 1400x900 --wayland-display=$disp >/dev/null 2>&1 & sp=$!
sleep 6
WAYLAND_DISPLAY=$disp "$@" >/dev/null 2>&1 &
sleep $wait
python3 -I $B/shot.py "$out" >/dev/null 2>&1 || echo "screenshot failed" >&3
kill $sp; sleep 1
