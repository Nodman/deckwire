#!/bin/sh
# Test stand-in for /bin/launchctl. Records calls; files in $LIDAWAKE_FAKE_DIR select states and failures.
d=${LIDAWAKE_FAKE_DIR:?}
echo "$*" >> "$d/launchctl.calls"
case "$1" in
  print)
    [ -e "$d/print-fail" ] && exit 5
    [ -e "$d/print-hang" ] && exec sleep 15
    [ -e "$d/loaded" ] || exit 113
    if [ -e "$d/running" ]; then printf '\tstate = running\n\tpid = 4242\n'
    elif [ -e "$d/running-nopid" ]; then printf '\tstate = running\n'
    elif [ -e "$d/garbled" ]; then printf 'some new format\n'
    else printf '\tstate = not running\n'; fi
    exit 0 ;;
  enable) exit 0 ;;
  bootout)
    [ -e "$d/stuck" ] && exit 0
    rm -f "$d/loaded"; exit 0 ;;
  bootstrap)
    [ -e "$d/fail-bootstrap" ] && exit 5
    touch "$d/loaded"
    [ -e "$d/no-socket" ] && exit 0
    # launchd makes the socket at load; mode from the plist.
    /usr/bin/python3 -I -c 'import os, plistlib, socket, sys
p = plistlib.load(open(sys.argv[1], "rb"))["Sockets"]["Listeners"]
s = socket.socket(socket.AF_UNIX)
s.bind(p["SockPathName"])
os.chmod(p["SockPathName"], int(os.environ.get("LIDAWAKE_FAKE_SOCK_MODE", p["SockPathMode"])))' "$3" || exit 5
    exit 0 ;;
esac
exit 2
