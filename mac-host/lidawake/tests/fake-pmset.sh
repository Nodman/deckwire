#!/bin/sh
# Test stand-in for /usr/bin/pmset. Records calls; files in $LIDAWAKE_FAKE_DIR select failures.
d=${LIDAWAKE_FAKE_DIR:?}
echo "$*" >> "$d/calls"
if [ "$1 $2" = "-a disablesleep" ]; then
  [ -e "$d/fail$3" ] && exit 1
  [ -e "$d/lie$3" ] && exit 0
  if [ -e "$d/garble$3" ]; then echo '?' > "$d/state"; exit 0; fi
  if [ -e "$d/hang$3" ]; then echo "$3" > "$d/state"; exec sleep 30; fi
  case $3 in 0|1) echo "$3" > "$d/state"; exit 0 ;; esac
fi
if [ "$1" = sleepnow ]; then
  [ -e "$d/failsleep" ] && exit 1
  [ -e "$d/hangsleep" ] && exec sleep 30
  exit 0
fi
exit 2
