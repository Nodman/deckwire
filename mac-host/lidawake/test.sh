#!/bin/bash
# Runs every test unprivileged: unit, end-to-end with a fake pmset, install with a fake prefix,
# a real launchd job in the user's own domain, release-build checks.
# LIDAWAKE_REQUIRE_LAUNCHD=1 turns a skipped launchd test into a failure.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
[ "$(id -u)" -ne 0 ] || { echo "Run test.sh without sudo."; exit 1; }
out=$(mktemp -d "${TMPDIR:-/tmp}/lidawake-test.XXXXXX")
trap 'rm -rf "$out"' EXIT
sc() { swiftc -swift-version 5 -parse-as-library -module-cache-path "$out/mc" "$@"; }

echo "== build"
sc -D LIDAWAKE_UNIT "$here/lidawake.swift" "$here/tests/CoreTests.swift" -o "$out/unit"
sc -D LIDAWAKE_TEST_HOOKS "$here/lidawake.swift" -o "$out/lidawake-test"
sc -O "$here/lidawake.swift" -o "$out/lidawake-release"

echo "== unit"
"$out/unit"

echo "== end-to-end (test build, fake pmset)"
python3 -I "$here/tests/e2e.py" "$out/lidawake-test"

echo "== install and uninstall (test build, fake prefix, fake launchctl)"
python3 -I "$here/tests/install_test.py" "$out/lidawake-test" "$out/lidawake-release"

echo "== launchd job in the user domain (test build, fake pmset)"
fail=0
set +e
python3 -I "$here/tests/launchd_test.py" "$out/lidawake-test"; rc=$?
set -e
if [ "$rc" -eq 3 ] && [ "${LIDAWAKE_REQUIRE_LAUNCHD:-0}" != 1 ]; then :
elif [ "$rc" -ne 0 ]; then fail=1; fi

echo "== release build"
if grep -q LIDAWAKE_TEST "$out/lidawake-release"; then echo "FAIL release build contains test hooks"; fail=1
else echo "ok   release build has no test hooks"; fi
if grep -q LIDAWAKE_TEST "$out/lidawake-test"; then echo "ok   test build has them (check is real)"
else echo "FAIL test build lacks hooks; the check above proves nothing"; fail=1; fi
set +e
msg=$("$out/lidawake-release" --uid "$(id -u)" --socket "$out/never.sock" 2>&1); rc=$?
set -e
if [ "$rc" -eq 1 ] && [[ "$msg" == *"must run as root"* ]] && [ ! -e "$out/never.sock" ]; then
  echo "ok   release build refuses to run without root"
else echo "FAIL release build without root: rc=$rc $msg"; fail=1; fi
[ "$fail" -eq 0 ] && echo "release: all passed"
exit "$fail"
