# lidawake: lid-closed play, fail-safe

A small root helper. While a Deck stream holds it, the MacBook stays awake with the lid closed
(`pmset -a disablesleep 1`). Everything else sets it back to 0.

**State: written and unit-tested.** Nothing here has run as root yet. See "Not verified".

- One Swift file, `lidawake.swift`. No dependencies. Built with `swiftc` from the Command Line Tools.
- Runs as a LaunchDaemon: `/Library/PrivilegedHelperTools/deckwire-lidawake`, label
  `io.github.deckwire.lidawake`.
- Listens only on a Unix socket, `/var/run/deckwire/lidawake.sock`. Never on the network.
- **The daemon owns the `disablesleep` setting.** If you set it yourself with `pmset`, the daemon
  sets it back within 10 s.

## Fail-safe

`disablesleep 1` only while at least one connection holds it, pings, and no safety stop is active.

| Event | Result | When |
|---|---|---|
| Daemon starts (boot, restart after crash, install; also with bad arguments) | Sets 0 | At start |
| Last holder closes the socket (stream ends, host quits or crashes) | Sets 0 | At once |
| A holder sends no `ping` for 30 s (host hangs) | Drops that hold, closes it | 30 s |
| SIGTERM, SIGINT, SIGHUP (shutdown, `launchctl bootout`) | Sets 0, then exits | At once |
| Daemon killed with `kill -9` or crashes | launchd restarts it; start sets 0 | Up to ~10 s (launchd throttle) |
| Battery: charge ≤ 5%, on battery or on AC | `stopping battery 20`, then 0 | Checked every 10 s and at `hold`; 20 s grace |
| Thermal serious (`ProcessInfo.thermalState`) | `stopping thermal 20`, then 0 | Same |
| Thermal critical | `off thermal critical` at once, no grace | Checked every 10 s and at `hold` |
| On battery and the percent is unreadable | Treated as below the floor | Same as battery |
| `pmset` fails or the state does not read back as wanted | On: stop with `off error`. Off: retry every second, log loudly | At once |
| State read back differs from what the daemon set (someone else ran `pmset`) | Held: stop with `off error readback`. Not held: set 0 again | Within 10 s |
| `pmset` hangs | Killed after 5 s, counted as a failure | 5 s |
| Ctrl-Z on a foreground run | Ignored (SIGTSTP, SIGTTIN, SIGTTOU) | — |
| Uninstall | `uninstall.sh` sets 0 first | At uninstall |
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

## Install

Needs the Command Line Tools (`xcode-select --install`).

```sh
cd ~/repos/deckwire/mac-host/lidawake
./test.sh                 # unprivileged; all tests must pass
sudo ./install.sh         # shows the warning; type yes
```

- Run it again to update. It stops the old daemon (which sets 0), replaces the binary and plist,
  and starts the new one.
- macOS may show "Background Items Added". Leave the item allowed in System Settings › General ›
  Login Items & Extensions, or the boot reset does not run.

## Check

```sh
pmset -g | grep SleepDisabled                                   # 0 unless a stream holds it
ls -l /var/run/deckwire/lidawake.sock                           # owned by you, srw-------
sudo launchctl print system/io.github.deckwire.lidawake | grep -E 'state|pid'
/usr/bin/log show --last 10m --predicate 'subsystem == "io.github.deckwire.lidawake"'
```

(`/usr/bin/log`, because `log` is a zsh builtin.) The log has one line per state change: `hold`, `refused`, `power on`, `power off`,
`stopping in 20s: battery 5% floor 5%`, `stopped`, `timeout`. Failures are logged as faults.

## Uninstall

```sh
sudo ~/repos/deckwire/mac-host/lidawake/uninstall.sh
```

Sets `disablesleep 0`, stops the daemon, removes the binary, the plist and `/var/run/deckwire`.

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
- Release build: has no test hooks, and refuses to run without root.

Test hooks:

- Exist only when compiled with `-D LIDAWAKE_TEST_HOOKS`: the fake `pmset` path, a state file for
  read-back, a sensor file, a lid file, a sleep-clock offset, and short timings (`LIDAWAKE_TEST_*`
  environment variables).
- The test build refuses to run as root, and refuses to start without a fake `pmset`.
- `install.sh` builds a copy of the source without the flag, prints its sha256, and refuses to
  install a binary that contains a `LIDAWAKE_TEST` string. `test.sh` runs the same check.
- `--socket` exists only in the test build. The release daemon always uses
  `/var/run/deckwire/lidawake.sock`.
- The one option in the release build is `--battery-floor N`. It can only raise the floor above
  5%. The installer does not set it.

## Manual tests on the Mac (owner, after install)

Terminal A holds, terminal B checks. Run the steps in order.

1. After install: `pmset -g | grep SleepDisabled` → 0. Socket owned by you, `srw-------`.
2. Hold. A: `(echo hold; while sleep 5; do echo ping; done) | nc -U /var/run/deckwire/lidawake.sock`
   prints `on` every 5 s. B: `pmset -g | grep SleepDisabled` → 1.
3. Close. Ctrl-C in A. B → 0 at once.
4. Kill the client. Start A again (→ 1). B: `pkill -9 -x nc` → 0 at once.
5. Ping timeout. A: `(echo hold; sleep 45) | nc -U /var/run/deckwire/lidawake.sock` → `on`, then
   after 30 s `off timeout no ping`. B → 0.
6. Daemon killed while held. Start A (→ 1). B: `sudo pkill -9 -x deckwire-lidawake`. A ends.
   Within ~10 s: `sudo launchctl print system/io.github.deckwire.lidawake | grep pid` shows a new
   pid, and `pmset -g | grep SleepDisabled` → 0. Note how long it stayed 1.
7. Reboot while held. Start A (→ 1), then `sudo reboot`. After boot → 0 (the SIGTERM path).
8. Boot reset without SIGTERM:
   `sudo launchctl bootout system/io.github.deckwire.lidawake; sudo pmset -a disablesleep 1; sudo reboot`.
   After boot → 0 and the daemon runs.
9. Battery floor, with a raised test floor. The floor applies on AC too.
   - `sudo launchctl bootout system/io.github.deckwire.lidawake`
   - Read the charge: `pmset -g batt` (say NN%).
   - C: `sudo /Library/PrivilegedHelperTools/deckwire-lidawake --uid "$(id -u)" --battery-floor 100`
     (foreground; it logs to the terminal). A → `refused battery NN% floor 100%`, on AC as well.
     B → 0. Ctrl-C in C.
   - C again with `--battery-floor <NN-1>`. Unplug power. A → `on`. Use the Mac until `pmset -g batt`
     shows one percent less (a few minutes). Within 10 s A shows `stopping battery 20 …`, after
     20 s `off battery …`. B → 0.
   - Plug in. A second terminal holds → `refused battery …` while the first A is still open.
   - Ctrl-C in C → 0. Then
     `sudo launchctl bootstrap system /Library/LaunchDaemons/io.github.deckwire.lidawake.plist`.
10. Lid. Hold in A, on battery, close the lid for 2 minutes, open: A printed all the time
    (`pmset -g log | grep -iE 'sleep|wake'` shows no sleep).
11. Lid sleep, with no third-party power tool running (quit AlDente and the like). Must pass both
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
13. Uninstall: `sudo ./uninstall.sh` → 0, files gone.

## Not verified

Everything that needs root. Checked only by tests with the fake `pmset`:

- Real `pmset -a disablesleep 1/0` from the daemon, and that IORegistry `SleepDisabled` changes
  within the 2 s read-back window. If it lags longer, every hold fails safe with
  `off error power-on-failed`.
- launchd: RunAtLoad and KeepAlive restart, its restart delay, bootstrap after bootout, and the
  "Background Items" approval.
- Socket in `/var/run/deckwire` with `chown` to the user; peer-uid refusal for another user.
- `ProcessInfo.thermalState` inside a root daemon under real heat. Never forced.
- Battery percent from IOPS on battery power, and the 5% stop on a real drain. Never test by
  draining to 0.
- What macOS does with `SleepDisabled = 1` at critical battery or thermal "sleeping" level. Unknown;
  that is why the daemon stops first.
- Lid-closed play with `disablesleep 1` set by hand worked on 2 December 2026 (one short run). Not yet
  through this daemon.
- `pmset sleepnow` from the root daemon while other apps hold idle-sleep assertions. Expected to
  sleep (it is a forced request, not idle sleep), not yet seen.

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
- A `pmset` child stuck in the kernel that survives SIGKILL. The daemon waits 1 s, logs it, leaves
  it, and goes on; the next attempt spawns a new child.
