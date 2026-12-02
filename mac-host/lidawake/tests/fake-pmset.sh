#!/bin/sh
# Test stand-in for /usr/bin/pmset. Records calls; files in $LIDAWAKE_FAKE_DIR select failures.
d=${LIDAWAKE_FAKE_DIR:?}
echo "$*" >> "$d/calls"
if [ "$1 $2" = "-a disablesleep" ]; then
  [ -e "$d/fail$3" ] && exit 1
  [ -e "$d/lie$3" ] && exit 0
  case $3 in 0|1) echo "$3" > "$d/state"; exit 0 ;; esac
fi
exit 2
