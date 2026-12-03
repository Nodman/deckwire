# lidawake: lid-closed play, fail-safe

A small root helper. While a Deck stream holds it, the MacBook stays awake with the lid closed
(`pmset -a disablesleep 1`). Everything else sets it back to 0.

**State:** version 2 (on demand, installed by the host app) runs on the test Mac, a MacBook Pro
on macOS 27.2, since 3 December 2026. Install and update from the menu bar, start on demand,
idle exit, removal and a reboot were checked there. Version 1 (script install, always running)
passed its device tests on 2 and 3 December. What is still open: "Not verified".

- One Swift file, `lidawake.swift`. No dependencies. Built with `swiftc` from the Command Line Tools.
- Runs as a LaunchDaemon: `/Library/PrivilegedHelperTools/deckwire-lidawake`, label
  `io.github.deckwire.lidawake`. Version 2 (`deckwire-lidawake --version`).
- **On demand.** launchd owns the Unix socket `/var/run/deckwire/lidawake.sock` and starts the
  helper at boot and when a client connects. The helper exits after 30 s with nothing to do.
  Never on the network.
- **The helper owns the `disablesleep` setting while it runs.** If you set it yourself with `pmset`,
  it sets it back within 10 s, or at its next start (boot or next stream) when it is not running.

## Fail-safe

`disablesleep 1` only while at least one connection holds it, pings, and no safety stop is active.

| Event | Result | When |
|---|---|---|
| Daemon starts (boot, a connect while it is not running, restart after crash, install; also with bad arguments) | Sets 0 | At start |
| Last holder closes the socket (stream ends, host quits or crashes) | Sets 0 | At once |
| A holder sends no `ping` for 30 s (host hangs) | Drops that hold, closes it | 30 s |
| SIGTERM, SIGINT, SIGHUP (shutdown, `launchctl bootout`) | Sets 0, then exits | At once |
| Daemon killed with `kill -9` or crashes | launchd restarts it (`KeepAlive` › `SuccessfulExit` false); start sets 0 | Up to ~10 s (launchd throttle) |
| Nothing held, open or pending for 30 s | Exits 0; launchd keeps the socket and starts it at the next connect | 30 s |
| Battery: charge ≤ 5%, on battery or on AC | `stopping battery 20`, then 0 | Checked every 10 s and at `hold`; 20 s grace |
| Thermal serious (`ProcessInfo.thermalState`) | `stopping thermal 20`, then 0 | Same |
| Thermal critical | `off thermal critical` at once, no grace | Checked every 10 s and at `hold` |
| On battery and the percent is unreadable | Treated as below the floor | Same as battery |
| `pmset` fails or the state does not read back as wanted | On: stop with `off error`. Off: retry every second, log loudly | At once |
| State read back differs from what the daemon set (someone else ran `pmset`) | Held: stop with `off error readback`. Not held: set 0 again | Within 10 s while it runs; else at its next start |
| `pmset` hangs | Killed after 5 s, counted as a failure | 5 s |
| Ctrl-Z on a foreground run (test build) | Ignored (SIGTSTP, SIGTTIN, SIGTTOU) | — |
| Uninstall | `--uninstall` sets 0 first and again at the end | At uninstall |
| Any `power off` above (not shutdown) while the lid is closed | `pmset sleepnow` | 5 s after off; 15 s at start, only if it was on |

- The floor also applies on AC. A weak USB-C charger reports AC while the battery drains. Cost: on
  AC at 5% or less, a hold is refused until the battery reaches 6%.
- On AC with an unreadable percent (a Mac without a battery): no battery stop.

After a safety stop the daemon does not turn on again until every hold that was live at the stop
has closed and a new `hold` arrives. No flapping.

Lid sleep:

- macOS does not re-check a closed lid when `disablesleep` goes back to 0 (seen on the device,
  2 December 2026). Without help the Mac stays awake with the lid closed after the stream.
- So 5 s after every `power off` (last hold gone, ping timeout, battery or thermal stop, error)
  the daemon reads `AppleClamshellState` and `AppleClamshellCausesSleep`.
- At daemon start it reads `SleepDisabled` before the reset. It checks the lid only if that was 1
  (a crash or power loss left it on) or unreadable (counted as 1: the Mac may be in a bag), and
  only after 15 s, above the host's 5 s reconnect. So a normal boot never requests sleep, and a
  host that reconnects after a helper restart mid-stream cancels it. If the start reset fails, the
  first later off uses this rule, unless power was turned on in between (then it is an ordinary
  off).
- `AppleClamshellCausesSleep` is not trustworthy after the lid closed under our hold: on AC it
  reads No and stays No, with no external display (macOS shows a placeholder display while awake
  with the lid closed). With the lid open it is right. So the daemon samples it at power on:
  - At each power on (before setting 1) it reads the lid. Desk mode = lid already closed (real
    clamshell mode: awake with the lid closed and `SleepDisabled` 0), or CausesSleep No (external
    display on AC). Unreadable counts as not desk mode: the bag case matters more.
  - Later holds while power is on do not sample again. The next power on does.
  - A power on while a lid check is still pending (a re-hold inside the 5 s delay, or the host
    re-holding inside the 15 s start delay after a helper restart) does not read the lid: the lid
    may have closed under the last hold. It keeps the pending check's value; a pending start check
    gives "not desk mode", and so does a pending sleep follow-up (below).
  - Narrow case: a `verify()` correction of an outside `disablesleep 1` also arms a 5 s check with
    no sample. A re-hold inside those 5 s counts as not desk mode.
- It runs `pmset sleepnow` (5 s timeout) only if: no hold is active again, `SleepDisabled` reads
  back 0, the lid is closed, and the power-on sample was not desk mode. The live CausesSleep is
  logged but not used.
- Start path (a crash left 1, no sample): it uses the live CausesSleep instead. A skip there with
  the lid closed and CausesSleep No is logged as a fault.
- The 5 s delay lets the Deck reconnect after a quick session restart without the Mac sleeping.
- Log: `desk mode <true|false> at power on (lid closed=… causesSleep=…)`, and
  `lid closed: requesting sleep (power off: <why>; deskMode=… causesSleep=…)`. Skips with the lid closed are logged;
  loudly (fault) when the lid state or `SleepDisabled` cannot be read. A `sleepnow` with no exit
  code (killed after 5 s, or not started) is a note only if the Mac slept meanwhile (monotonic
  clock ran over 1 s ahead of `CLOCK_UPTIME_RAW`); otherwise a fault. A hold active again at the
  check is a plain note; the lid is not read then.
- Follow-up: `pmset sleepnow` can return 0 and macOS still not sleep. After a request that returned
  0 or gave no exit code, the daemon checks once more 30 s later:
  - nothing if a hold is active, the lid is open, or the Mac slept since the request (monotonic
    minus `CLOCK_UPTIME_RAW` grew by over 1 s); a fault if the lid is unreadable;
  - otherwise a fault `sleepnow accepted but the Mac did not sleep; requesting once more`, and one
    more request, followed by one more check that only logs a fault (`… no more requests`).
  - At most two requests per release. A new hold or a new power off cancels the follow-up. The
    retry keeps the desk-mode decision of the first check. Later Power Nap dark wakes are never
    touched.
- Not on SIGTERM: a shutdown or `bootout` does not request sleep.
- A lid closed after the off needs nothing: with `disablesleep` 0 macOS sleeps on lid close.

On demand:

- The release build takes its listening socket from launchd (`launch_activate_socket("Listeners")`).
  It never binds, chowns or unlinks the socket; launchd makes it at load (owner = the user, 0600).
  The peer-uid check stays.
- It exits 0 only when all of these hold for 30 s: no connection is open (so never while held, and
  never during a stop countdown), the off was set and read back, no lid check and no sleep
  follow-up is pending, the start reset is done, and the phase is normal. A last non-blocking poll
  of the listener must find no waiting client. Log: `idle exit after 30s`.
- Exit 0 is not restarted; launchd starts it again at the next connect. Any other exit (crash,
  `kill -9`, bad arguments) is restarted after launchd's 10 s throttle, and the start sets 0.
- No launchd socket (run by hand, or launchd gave none): it keeps the start reset, logs a fault
  `no launchd socket …` and exits 0, so launchd does not restart it in a loop.
- Each start runs the start rule above, so every stream start costs one `pmset` reset. At boot
  (`RunAtLoad`) it resets, runs the start lid check if it found 1, and exits.
- Idle exit is on only with a launchd socket. The test build also turns it on with
  `LIDAWAKE_TEST_IDLE_EXIT_MS`.

## Command line (contract for the host)

| Command | Who | Does |
|---|---|---|
| `deckwire-lidawake --version` | anyone | Prints `deckwire-lidawake 2` and a newline to stdout, exit 0. Version 1 has no such flag: run as the user, it prints `must run as root` to stderr and exits 1. |
| `deckwire-lidawake --install --uid <uid> [--bundle-id <id>] [--battery-floor <pct>]` | root | Installs or updates the helper from its own binary (see below). |
| `deckwire-lidawake --uninstall` | root | Removes the helper (any version). |
| `deckwire-lidawake --uid <uid> [--battery-floor <pct>]` | launchd | The daemon. Not for people. |

- `--uid`: digits only, not 0. The socket owner, and the only non-root peer allowed.
- `--bundle-id`: the host app's bundle id, written as `AssociatedBundleIdentifiers` (macOS shows the
  app's name in Login Items). Letters, digits, `.` and `-`, at most 255. Optional; never in this repo.
- `--battery-floor`: 5 to 100, for the manual floor test. Optional.
- Arguments come in this order: the command first, then pairs.
- `--install` steps: refuse unless its own binary and the folder it sits in are owned by root and
  not writable by group or others (73); refuse during a stream (75); read its own binary; `bootout` the loaded helper
  and wait until it is gone (the old daemon sets 0 on SIGTERM); write the binary to
  `/Library/PrivilegedHelperTools/deckwire-lidawake` (root:wheel 755) and the plist to
  `/Library/LaunchDaemons/io.github.deckwire.lidawake.plist` (root:wheel 644), each through a
  `.new` file and a rename; delete a stale socket file; create `/var/run/deckwire` (root, mode 755
  whatever the caller's umask; it sets umask 022 and chmods that folder, and any folder it made;
  an existing shared folder such as `/Library/PrivilegedHelperTools` keeps its mode); `launchctl enable`,
  `launchctl bootstrap` (5 tries); wait up to 5 s for the socket with the right owner and mode 0600.
- If any step fails after a loaded helper was booted out, it sets `disablesleep 0` before it exits.
- Plist: `Label`, `ProgramArguments` (binary, `--uid`, uid, optional floor), `RunAtLoad` true,
  `KeepAlive` › `SuccessfulExit` false, `Sockets` › `Listeners` (`SockPathName`, `SockPathMode`
  384 = 0600, `SockPathOwner` uid), optional `AssociatedBundleIdentifiers`.
- `--uninstall` steps: refuse during a stream (75); `pmset -a disablesleep 0`; `bootout` and wait;
  delete the binary, the plist, `.new` leftovers, the socket file and `/var/run/deckwire`;
  `pmset -a disablesleep 0` again. Not installed: exit 0.
- "During a stream" means `SleepDisabled` reads 1 and the helper is running: `launchctl print`
  shows a `pid =` line or `state = running`. Only exit 113 (service not found) counts as "not
  loaded". Any other result (another exit code, a 10 s timeout, `launchctl` not starting) or a
  loaded job where neither line can be read (a new output format): a 1 also counts as a stream
  (fail closed). A 1 with a readable "not
  running" state is stale: uninstall sets 0, and the new daemon of an install resets it at load.
- Output: progress lines on stdout starting with `deckwire-lidawake: `; the last one is
  `deckwire-lidawake: installed deckwire-lidawake 2 for uid <uid>` or `deckwire-lidawake: removed`.
  On failure one line on stderr, `deckwire-lidawake: <reason>`.

Exit codes:

| Code | Meaning | Commands |
|---|---|---|
| 0 | Done. Daemon: also idle exit, a signal, or no launchd socket (fault logged) | all |
| 1 | Daemon: not root, or a fatal error (launchd restarts it). Test build: run as root | daemon |
| 2 | Daemon: bad arguments; it sets 0 first (launchd restarts it every 10 s) | daemon |
| 64 | Bad arguments | `--install`, `--uninstall` |
| 69 | Test build: it never installs or removes the real helper | `--install`, `--uninstall` |
| 70 | launchctl failed: bootout did not stop the helper in 10 s, bootstrap failed 5 times, or the socket did not appear (or has the wrong owner or mode) | `--install`, `--uninstall` (bootout only) |
| 71 | Removed, but the final `pmset -a disablesleep 0` failed; run it by hand | `--uninstall` |
| 73 | A file could not be read, written or removed; a folder is not root-owned; something that is not a socket sits at the socket path; or (install) its own binary or folder is not root-owned or is writable by group or others | `--install`, `--uninstall` |
| 75 | A stream holds the Mac awake (`SleepDisabled` 1 and the helper running, or its state unreadable); try again after it ends. Nothing was changed | `--install`, `--uninstall` |
| 77 | Not root | `--install`, `--uninstall` |

## Install

The host app installs the helper itself (a password dialog, then a root command runs the bundled,
signature-checked copy with `--install`). For development, with the Command Line Tools
(`xcode-select --install`):

```sh
cd mac-host/lidawake
./test.sh                 # unprivileged; all tests must pass
./install.sh              # as yourself: warning, type yes, build, then sudo asks for your password
```

- `install.sh` builds the helper, copies it into a root-owned folder under
  `/Library/PrivilegedHelperTools/` and runs that copy with `--install --uid <you>`, the same steps
  as the host. Extra arguments go to `--install` (e.g. `--battery-floor 90`).
- Run it again to update, also over version 1. Not during a stream (exit 75).
- macOS may show "Background Items Added". Leave the item allowed in System Settings › General ›
  Login Items & Extensions, or the helper does not start.

## Check

```sh
pmset -g | grep SleepDisabled                                   # 0 unless a stream holds it
ls -l /var/run/deckwire/lidawake.sock                           # owned by you, srw-------
sudo launchctl print system/io.github.deckwire.lidawake | grep -E 'state|pid'   # not running when idle
/usr/bin/log show --last 10m --predicate 'subsystem == "io.github.deckwire.lidawake"'
```

(`/usr/bin/log`, because `log` is a zsh builtin.) The log has one line per state change: `hold`, `refused`, `power on`, `power off`,
`stopping in 20s: battery 5% floor 5%`, `stopped`, `timeout`, `socket from launchd`, `idle exit after 30s`.
Failures are logged as faults.

## Uninstall

```sh
mac-host/lidawake/uninstall.sh    # as yourself; sudo asks for your password
```

Builds the helper and runs it as root with `--uninstall`: sets `disablesleep 0`, stops the daemon,
removes the binary, the plist, the socket and `/var/run/deckwire`, sets 0 again. It also removes
version 1.

## Client protocol

For the host patch (`lid_awake.rs`) and for manual tests with `nc -U`.

- Transport: Unix stream socket `/var/run/deckwire/lidawake.sock`. Only the installing user's uid
  and root may connect (file mode 0600 and a peer-uid check). Others get `refused not-allowed`.
- Lines are ASCII and end with `\n`. A client line may be at most 128 bytes, or the daemon closes the
  connection. Case and surrounding spaces are ignored.
- Client → daemon:
  - `hold`: keep the Mac awake while this connection lives. On a connection that already holds, it
    acts as `ping`.
  - `ping`: keep-alive and state query. After `hold`, send it at least every 10 s.
  - Any connection with no `hold` or `ping` for 30 s gets `off timeout no ping` and is closed.
  - Anything else: answered `refused bad-command`; it does not count as a ping.
- Daemon → client: exactly one state line per client line, plus unsolicited lines when the state
  changes (`stopping`, `off`). Do not match replies to requests; keep the last line as the state.
  Thermal critical and errors send `off` with no `stopping` first.
- State line grammar: `<state> <reason> [<seconds>] [detail…]`, split on spaces.

  | Line | Meaning |
  |---|---|
  | `on` | Held. `disablesleep` is 1 and was read back. |
  | `refused <reason> [detail]` | Hold not granted. Nothing changed. |
  | `stopping <reason> <seconds> [detail]` | Safety stop. Off in `<seconds>`. Still held until then. |
  | `off <reason> [detail]` | Not held by this connection. |

- Reasons: `idle` (this connection never held), `battery`, `thermal`, `timeout`, `shutdown`,
  `error`, `bad-command`, `busy` (more than 16 connections), `not-allowed`.
  Detail is free text for logs, e.g. `battery 4% floor 5%`, `thermal serious`,
  `error power-on-failed`, `error readback`, `timeout no ping`.
- Release: close the connection. That is the only release.
- After `refused`: the client may send `hold` again later on the same connection (at most once per
  10 s), e.g. once the Mac is on AC.
- After `off <reason>` on a connection that held: that connection is done. `hold` on it answers the
  same `off`. Keep it open (and pinging) until the session ends, or close it. While it is open, new
  holds on other connections are refused with the same reason. Do not reconnect to hold again in
  the same session.
- After `off timeout`: the daemon closes the connection.
- After `off shutdown`, or EOF with no `off` (daemon stopped or crashed): the hold is gone. The
  client may reconnect after 5 s and send `hold` again; the daemon checks battery and thermal
  again at `hold`.
- An unknown state word means off.

Example:

```
→ hold
← on
→ ping
← on
                      (battery reaches 5%)
← stopping battery 20 5% floor 5%
→ ping
← stopping battery 12 5% floor 5%
← off battery 5% floor 5%
→ ping
← off battery 5% floor 5%
```

## Tests

`./test.sh` runs everything without root and without the real `pmset`:

- Unit (`tests/CoreTests.swift`): the decision logic as pure functions. Hold, refcount, ping timeout,
  battery and thermal at `hold` and while held, grace, no re-on, immediate stop on errors, bad
  input. Also reads the real `SleepDisabled` from IORegistry (must match `ioreg`) and the real
  sensors, and checks the command timeout.
- End-to-end (`tests/e2e.py`): the real daemon binary in its test build, a temp socket, and
  `tests/fake-pmset.sh`, which records calls and can fail, lie, garble or hang on request.
  Covers: start sets 0; hold → 1; EOF → 0; ping timeout → 0; two holds, one leaves → still 1;
  floor at hold → refused, never 1; floor on AC (weak charger); raised floor, and a floor below 5%
  is ignored; floor while held → stopping, then 0 after the grace; no re-on after a stop; thermal
  serious with grace, critical without; SIGTERM, SIGINT, SIGHUP → 0; `kill -9` then restart → 0;
  `pmset` failure, a readback mismatch, and `pmset` hanging after setting 1 → `off error` and 0
  (after the 5 s timeout); off failure → retried; off with unreadable read-back → accepted once;
  outside changes corrected; bad and long lines; a line split across writes; a client that does
  not read is dropped; an accept flood does not stop the checks; connection limit; socket mode 0600;
  lid sleep: lid open at power on, closed at the check → `sleepnow` only after 0, also when the live
  flag reads No (the AC case); lid closed at power on → none; external display at power on → none;
  lid unreadable at power on → sleep; a new power on samples again, a later hold does not; start
  path uses the live flag; lid open, or opened during the delay → none; lid unreadable → none, loud; new hold within the delay → none; a hold
  that comes and goes → one sleep; a refused hold does not block it; battery stop, thermal stop
  and ping timeout → sleep; SIGTERM → none; no read-back 0 → none, loud; `sleepnow` failure loud,
  `sleepnow` hang without a sleep loud; follow-up: ignored request → fault, one retry, final fault,
  slept (faked clock gap) → quiet, hold or lid opened before it → nothing, lid unreadable → loud; hold active again → note only; failed start reset, then a
  real stream → ordinary off rule; start: was 0 → none, was 1 or unreadable → sleep after the start
  delay, host reconnect inside it → none.
- Unit tests also pin the defaults (10 s check, 20 s grace, 30 s ping timeout, 5 s `pmset` timeout,
  5 s lid-sleep delay, 15 s at start, 5% floor), cover the lid-sleep decision, read the real lid state (must
  match `ioreg`), check that the release parser refuses `--socket`, and check that `pmset` runs with
  default signal actions.
- Idle exit (`tests/e2e.py`, with `LIDAWAKE_TEST_IDLE_EXIT_MS`): exits when idle; not while held;
  not with a dead hold open or during the stop countdown; not while a lid check or a follow-up is
  pending; not before the start reset; not while the off is unverified; not while the start lid
  check is pending. `--version`. Unit tests cover the idle rule as a pure function.
- Install (`tests/install_test.py`): the test build with `--install`/`--uninstall` against a fake
  prefix, `tests/fake-launchctl.sh` and the fake `pmset`: fresh install (binary, modes, plist keys,
  launchctl order, socket), bundle id and floor in the plist, update over a loaded helper (bootout
  first), refused during a stream (75, nothing changed), state 1 with no daemon loaded goes on,
  state 1 with the job loaded but not running goes on (install and uninstall), state 1 with
  `state = running` and no pid, or with unreadable `launchctl print` output, is refused (75; with
  0 it goes on), `launchctl print` failing with another code, timing out, or not starting with 1
  → 75, an existing shared folder keeps its sticky bit, install under umask
  077 and over a 0700 socket folder (folders 755), its own binary or folder writable by others (73),
  bootout stuck (70, sets 0), bootstrap fails 5 times (70), a failed update sets 0, a failed fresh
  install runs no `pmset`, socket missing or wrong mode (70), a non-socket
  in the way (73), bad arguments (64), uninstall (files and folder gone, 0 before and after),
  refused during a stream (75), not installed (0), pmset fails (71), the test build refuses an
  empty or `/` prefix and the real `launchctl` (69), the release build needs root (77) and answers
  `--version` without it.
- launchd (`tests/launchd_test.py`): the test build as a temporary job in your own launchd domain
  (`gui/<uid>`, else `user/<uid>`) with the fake `pmset`: `RunAtLoad` resets 1 to 0 and exits when
  idle, the socket stays; a connect starts it and `hold` is served; `kill -9` while held → launchd
  restarts it and the start sets 0; 16 connects (pings and holds) at gaps around the idle-exit
  moment are all served, across several idle exits; SIGTERM sets 0 and exits 0, and launchd does
  not restart it.
  The job is removed at the end. A session that cannot bootstrap a job (e.g. a background ssh
  session) prints `SKIPPED`; `LIDAWAKE_REQUIRE_LAUNCHD=1` makes that a failure.
- Release build: has no test hooks, and refuses to run without root.

Test hooks:

- Exist only when compiled with `-D LIDAWAKE_TEST_HOOKS`: the fake `pmset` path, a state file for
  read-back, a sensor file, a lid file, a sleep-clock offset, short timings, idle exit without
  launchd, and for `--install`/`--uninstall` a fake prefix and a fake `launchctl`
  (`LIDAWAKE_TEST_*` environment variables).
- The test build refuses to run as root, and refuses to start without a fake `pmset`. Its
  `--install`/`--uninstall` work only with a fake prefix (not empty, not `/`) and a fake `launchctl`
  (not `/bin/launchctl`); otherwise exit 69.
- The test build uses a launchd socket when it has one, else its own (`--socket`).
- `install.sh` and `uninstall.sh` refuse a build that contains a `LIDAWAKE_TEST` string. `test.sh`
  runs the same check.
- `--socket` exists only in the test build. The release daemon only takes the socket from launchd.
- The one daemon option in the release build is `--battery-floor N`. It can only raise the floor
  above 5%. The installer sets it only when asked (`--install … --battery-floor N`).

## Manual tests on the Mac (owner, after install)

Terminal A holds, terminal B checks. Run the steps in order.

1. After install: `pmset -g | grep SleepDisabled` → 0. Socket owned by you, `srw-------`.
   After about 30 s: `sudo launchctl print system/io.github.deckwire.lidawake | grep state` →
   `not running`. Steps 2 to 5 also show that a connect starts it.
2. Hold. A: `(echo hold; while sleep 5; do echo ping; done) | nc -U /var/run/deckwire/lidawake.sock`
   prints `on` every 5 s. B: `pmset -g | grep SleepDisabled` → 1.
3. Close. Ctrl-C in A. B → 0 at once.
4. Kill the client. Start A again (→ 1). B: `pkill -9 -x nc` → 0 at once.
5. Ping timeout. A: `(echo hold; sleep 45) | nc -U /var/run/deckwire/lidawake.sock` → `on`, then
   after 30 s `off timeout no ping`. B → 0.
6. Daemon killed while held. Start A (→ 1). B: `sudo pkill -9 -x deckwire-lidawake`. A ends.
   Within ~10 s: `sudo launchctl print system/io.github.deckwire.lidawake | grep pid` shows a new
   pid, and `pmset -g | grep SleepDisabled` → 0. Note how long it stayed 1.
7. Reboot while held. Start A (→ 1), then `sudo reboot`. After boot → 0 (the SIGTERM path). The
   socket exists again (launchd makes `/var/run/deckwire` at boot), and the helper is not running
   after a minute.
8. Boot reset without SIGTERM:
   `sudo launchctl bootout system/io.github.deckwire.lidawake; sudo pmset -a disablesleep 1; sudo reboot`.
   After boot → 0 (`RunAtLoad`), then the helper exits.
9. Battery floor, with a raised test floor. The floor applies on AC too. The helper no longer runs in
   the foreground; reinstall it with a floor and watch the log
   (`/usr/bin/log stream --predicate 'subsystem == "io.github.deckwire.lidawake"'`).
   - Read the charge: `pmset -g batt` (say NN%).
   - `./install.sh --battery-floor 100`. A → `refused battery NN% floor 100%`, on AC as well. B → 0.
     Close A.
   - `./install.sh --battery-floor <NN-1>`. Unplug power. A → `on`. Use the Mac until
     `pmset -g batt` shows one percent less (a few minutes). Within 10 s A shows
     `stopping battery 20 …`, after 20 s `off battery …`. B → 0.
   - Plug in. A second terminal holds → `refused battery …` while the first A is still open.
   - Close both. `./install.sh` again without a floor.
10. Lid. Hold in A, on battery, close the lid for 2 minutes, open: A printed all the time
    (`pmset -g log | grep -iE 'sleep|wake'` shows no sleep).
11. Lid sleep, with no third-party power tool running (a battery manager, for example, can put the Mac to sleep itself and hide a failure). Must pass both
    on AC and on battery:
    - Start the stream with the lid open and no external display. Close the lid. End the stream
      on the Deck.
    - The Mac sleeps within about 40 s. Check after wake:
      `pmset -g log | grep -E ' Sleep |Clamshell'` and the daemon log lines
      `desk mode false at power on` and `lid closed: requesting sleep`.
    - Desk check, on AC: external display attached and the lid closed before the stream starts.
      End the stream: the Mac stays awake, the log says `deskMode=true`.
12. Peer-uid check. File mode 0600 already blocks other users, so open the file first:
    - `sudo chmod 666 /var/run/deckwire/lidawake.sock`
    - `echo ping | sudo -u nobody nc -U /var/run/deckwire/lidawake.sock` → `refused not-allowed`
    - `sudo chmod 600 /var/run/deckwire/lidawake.sock`
13. Update and remove refused during a stream: hold in A (→ 1). `./install.sh` and
    `./uninstall.sh` stop with exit 75 and change nothing. Close A.
14. Uninstall: `./uninstall.sh` → 0; binary, plist, socket and `/var/run/deckwire` gone.

## Verified on the device

On the test Mac, 2 and 3 December 2026. Details: `docs/test-ledger.md` in this repository.

- Version 1: manual tests 1 to 6 and 12 (hold gives 1; close, client kill and ping timeout give
  0; daemon killed while held gives 0 on restart; another user is refused).
- Lid closed on battery for 11 minutes during a stream held through the daemon: no sleep.
- Lid sleep (manual test 11, first part): the Mac slept 5 s after the stream ended on power and
  10 s after on battery. No second request, no fault.
- Version 2, installed and updated by the host over version 1: password dialog, the old daemon
  stopped and set 0, the installed file equals the bundled one.
- Version 2 on demand: launchd starts it at the first stream, `power on` at hold, `power off` at
  stream end, `idle exit after 30s`, the socket stays.
- Removal from the host, then a fresh install: files, plist, job and `/var/run/deckwire` gone;
  afterwards the socket is `srw-------` and owned by the user.
- Reboot: `SleepDisabled` 0, socket and folder back, the helper ran once and left after 30 s.

## Not verified

Checked only by tests with the fake `pmset`, never on a device:

- Reboot while held, and the boot reset after a power loss (manual tests 7 and 8).
- The battery floor on a real drain (manual test 9). Never test by draining to 0.
- `ProcessInfo.thermalState` inside a root daemon under real heat. Never forced.
- What macOS does with `SleepDisabled = 1` at critical battery or thermal "sleeping" level.
  Unknown; that is why the daemon stops first.
- The desk check (manual test 11, last part): external display, lid closed before the stream.
- Update and remove refused during a stream (exit 75, manual test 13).
- `AssociatedBundleIdentifiers` in Login Items and the "Background Items" approval: not recorded.
- The launchd test with `LIDAWAKE_REQUIRE_LAUNCHD=1` on the test Mac.
- IORegistry `SleepDisabled` lagging more than the 2 s read-back window. If it does, every hold
  fails safe with `off error power-on-failed`.

## Residual risks

Paths where `disablesleep` could stay 1, or the Mac could stay awake with the lid closed, and why they are accepted:

- A local process of your own uid holds and pings forever (a stuck host that still pings, a
  forgotten `nc` loop). The daemon cannot tell it from a live stream. Battery and thermal stops still
  apply.
- The daemon is SIGKILLed and launchd does not restart it (it was disabled first). Needs root.
- The files are deleted by hand without `uninstall.sh` and the Mac then loses power while held.
  Use `uninstall.sh`.
- `pmset` keeps failing. The daemon retries every second and logs faults; nothing else can set 0.
- A hang inside a system call the daemon does not time out (IOKit reads). No watchdog.
- After the off the Mac stays awake with the lid closed if `pmset sleepnow` fails (fault, no
  retry), or is ignored twice (one retry, then a fault). A periodic lid check was left out: it
  would also cut short Power Nap dark wakes, where the lid is closed and the Mac is awake on purpose.
- The lid sleep is skipped when the lid state or `SleepDisabled` cannot be read (logged as a fault).
- SIGTERM or `bootout` while held with the lid closed (an update or uninstall mid-stream): the
  daemon sets 0 but requests no sleep, so the Mac stays awake until the lid is opened and closed
  again. Do not update or uninstall during a lid-closed stream.
- A Deck that reconnects later than 5 s after the off finds the Mac asleep. Intended.
- Desk mode is sampled once, at power on. Known cost: a desk user who closes the lid during a
  stream (external display, AC), or attaches a display mid-stream, gets a sleep at stream end.
- Start path on AC with no re-hold: no sample, so the live CausesSleep is used. On AC it may read
  No after the lid closed, and the Mac stays awake (logged as a fault). Accepted: a Mac on a
  charger is rarely in a bag.
- A re-hold after the lid check already ran, with the lid still closed and the Mac awake: it
  samples a closed lid, so desk mode, and that stream's end requests no sleep. Before the
  follow-up is due (30 s, or 60 s after a retry) it keeps "not desk mode" instead. After that,
  the reason is in the log: a skip at the check, a `sleepnow` fault, or the follow-up fault.
- Start path, what is left:
  - A crash or power loss left 1, then boot with the lid closed on a desk: if the external
    display is not up 15 s after the daemon starts, the Mac is put to sleep once.
  - A helper restart mid-stream with the lid closed, and the host reconnects later than 15 s:
    the Mac sleeps mid-stream.
  - A helper restart mid-stream and the host re-holds inside 15 s: "not desk mode" is kept, so a
    desk user in clamshell mode gets a sleep at that stream's end.
- An outside `pmset -a disablesleep 1` is not set back while the helper is not running (it runs
  only during and shortly after a stream, and at boot). It is set back at the next start. Accepted:
  the price of not running all the time.
- The installed helper started with no launchd socket resets, logs a fault and exits 0. launchd
  does not restart it, and a client gets no answer (same as the next item).
- launchd keeps the socket even when the helper cannot start (binary gone, item turned off in
  Login Items). A connect then succeeds and nothing answers. The host must time out (no state line
  5 s after `hold`) and report it.
- A connect within 10 s of the last start after a crash waits for launchd's throttle.
- A `pmset` child stuck in the kernel that survives SIGKILL. The daemon waits 1 s, logs it, leaves
  it, and goes on; the next attempt spawns a new child.
