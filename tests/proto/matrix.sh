#!/bin/bash
# matrix.sh <theme|dir> <outdir> [app ...] : screenshot + measure every app of apps.tsv
B=$(dirname $(readlink -f $0)); theme=$1; out=$2; shift 2; mkdir -p $out
grep -v '^#' $B/apps.tsv | while IFS=$'\t' read name kind wait cmd; do
  [ $# -gt 0 ] && [[ " $* " != *" $name "* ]] && continue
  prof=$(mktemp -d /tmp/claude-1000/-home-gaoupiou/2a3ad35f-8c5f-4b92-bd39-07e25b705b46/scratchpad/prof.XXXX)
  # browsers: the GTK theme ("system_theme": 1), as in the user's profiles; new profiles of Brave
  # and Helium default to their own theme
  mkdir -p $prof/Default; echo '{"extensions":{"theme":{"id":"","system_theme":1}}}' > $prof/Default/Preferences
  $B/run1.sh "$theme" $out/$name.png $wait ${cmd//\{prof\}/$prof} </dev/null && \
    python3 -I $B/measure.py $out/$name.png > $out/$name.json
  rm -rf $prof
  printf "%-14s %-9s %s\n" $name $kind "$(cat $out/$name.json 2>/dev/null | python3 -I -c 'import json,sys; d=json.load(sys.stdin); print("side",d.get("side"),"top",d.get("top"),"size",d.get("size"),"gaps",d.get("gaps"))' 2>/dev/null)"
done
