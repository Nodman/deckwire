# Handoff: state on 3 December 2026, afternoon

For a new session picking this project up with no memory of the earlier ones. Read this file, then
`README.md` (the ordered checklist) and `STATUS.md` (what is verified and how). `docs/plan.md` has the
phases and the ranked risks.

## What the owner wants

A Steam Deck used as a wired display and controller for a MacBook Pro over one USB-C cable, to play
World of Warcraft: the Mac renders, the Deck shows the picture and sends its controls back. Their words:
plug-and-play, "install something on the Deck, install software on the Mac, connect, play".

- Video is Punktfunk with the PyroWave codec. They dislike Sunshine and do not want it.
- It is a personal pet project, not a contribution to upstream Punktfunk. It may be released publicly
  later if it works. Use other projects' code where the licence allows and credit them.
- Wanted features: Deck trackpads usable as a mouse (their main complaint about Deck as Controller),
  the Mac running with its lid closed, a virtual display sized to the Deck, the Deck's refresh rate
  matched (90 Hz OLED), with supersampling and 120 Hz as later options.
- Working style they asked for: the lead session delegates code, tests and reviews to sub-agents
  (Opus-class, high effort), reviews their work, verifies claims against logs, and keeps `STATUS.md`
  honest. Several agents in parallel hit the usage limit once; pace accordingly.

## Where things are

| Thing | Where |
|---|---|
| Repository and branch | `Nodman/deckwire` (public), branch `main`. CI workflows in `.github/workflows/deckwire-*.yml`. Until 2 December 2026 the project was the `deckwire/` folder of another repository; history came along. |
| Owner's local clone on the Mac | `~/repos/deckwire`. Commands run from there. |
| Test results on the Mac | `~/deckwire-phase0/` (outside the clone). `mac-first-run.txt` there summarises the first session. |
| Mac app, built by CI | Actions → **deckwire mac-host** → newest green run → artifact `punktfunk-host-deckwire-<commit>` (first: run 46173271862). |
| Deck plugin zip, built by CI | Actions → **deckwire gadget** → newest green run → artifact `deckwire-plugin` (run 46176594321). |

The project moved to its own repository on 2 December 2026, at the owner's request.

## Rules that must carry over

- Push to `main`. No pull request unless the owner asks. Never force-push or rebase; on a rejected
  push, fetch and merge.
- The repository is public. Keep the owner's personal details out of it and out of any request to an
  outside service.
- `AGENTS.md` at the repository root applies: no game files, saves, certificates or build outputs in
  git; nothing that bypasses DRM or licence checks; verify on the device before calling anything fixed.
- deckjoy has no licence: ideas only, never its code. Keep every upstream copyright notice.
- A result counts only at the level it was actually checked. `STATUS.md` defines the levels. When an
  agent reports success, check the log or run it before recording it.
- A cloud session cannot run anything on the owner's Mac or Deck. Either the owner pastes output, or a
  local Claude Code session on the Mac runs the steps. That is how the first Mac session was done.

## The hardware

- **Mac:** MacBook Pro, **M4 Pro**, 16 GPU cores, **macOS 27.2**. Early documents say M5; that was
  wrong. CI runs on macOS 26, so macOS 27 behaviour is known only from the owner's own runs.
- **Deck:** Steam Deck OLED, BIOS `F7G0114`, panel not overclocked (90 Hz maximum). USB device mode
  (DRD) was off and was switched on with `sdcd --drd on` on 30 November; the `AmdSetup` backup is in
  `~/deckwire-backup` on the Deck. The repository is cloned on the Deck at `~/deckwire` (until 2 December: the old repository at
  `~/deckwire-src`).
- **Cables:** of the owner's four USB-C cables only one carries USB 3 (10 Gbit/s, checked with an
  SSD). Check a cable with an SSD and `system_profiler SPUSBHostDataType` before trusting it.
- The owner already runs the stock Punktfunk host on the Mac and the stock client on the Deck.

## What is built

1. **`mac-host/`**: nine patches against Punktfunk 0.48.0 that add a Metal PyroWave encoder to the
   macOS host. Builds natively in CI; the bundled host streamed PyroWave to Punktfunk's reference
   client on a hosted Mac (60 Hz, same machine). Patch 8 fixes the menu bar UI for the current Xcode;
   patch 9 advertises the cable address.
2. **`deck-plugin/`**: fork of Deck as Controller. One USB gadget with network, DualSense and
   mouse/keyboard; a built-in DHCP server (Deck 10.77.90.1, Mac 10.77.90.2); trackpad mouse
   (⋯ + R1 switches the pads between touchpad and mouse); the `bin/deckwire-gadget` command for
   Desktop Mode. 213 unit tests and 59 tests on a real Linux kernel with a simulated USB controller.
3. **`phase0/`**: the four hardware tests and their tools.
4. **Three CI workflows** that build and run all of the above on hosted machines.

Design decisions already made: Punktfunk is carried as a patch series, not copied in. All input goes
over the USB gadget, not the network, because a self-built host loses Punktfunk's virtual gamepads.
The Deck keeps the stock Punktfunk client.

## Results from the real hardware (29 November to 1 December)

Details and numbers are in `STATUS.md`, Phase 0 table.

- **Test 1: PARTIAL at 90 Hz.** The virtual display really runs at 90 Hz on macOS 27 (display link
  90.00 Hz). Probe capture 75.4 frames/s and Deck received 82 to 91 (median 86), both just under the
  88 limit. Nothing near 60. 120 Hz is not requestable.
- **Test 2: PASS.** Lid closed 16.7 minutes with no dummy plug: no sleep, virtual display online,
  thermal pressure nominal, Deck received 86. Two short freezes, not attributed (Wi-Fi suspected).
- **Test 3: link, network and throughput pass.** The Deck's port runs as a USB device at 10 Gbit/s.
  Network plus DualSense on one gadget work; the Mac gets 10.77.90.2; UDP is clean at 1000 Mbit/s
  both ways (pass limit 300). Power was not measured. Row 4 (USB 2 throughput) was skipped.
- **Test 3, input: one USB device cannot be both controller and mouse on macOS.** As Sony
  `054c:0df2` the controller works and the trackpad mouse is ignored. As neutral `1d6b:0104` the
  mouse works and there is no controller.
- **Test 4, Mac half: passes** (29 November). With WoW running, 150 Mbit/s at 90 fps: median 1.20 ms,
  slowest 1% 2.07 ms (limit 5 ms).
- **Test 4, Deck half: passes** (1 December). The Mac's streams decode on the Deck's GPU (RADV) at the
  reference quality at all five bitrates; decoder GPU time about 0.5 ms per frame. So test 4 is a PASS.
- **Stock host and PyroWave:** the stock host's web console lists PyroWave, but the Deck's overlay
  still says HEVC. The patched host is needed.

`STATUS.md` has a table "Found on the real hardware: the product must handle these" (11 items). The
owner asked that every console workaround found in testing is added there at once.

## Built overnight on 1 December (not run on a Deck)

- Plugin (a89bc39): firewall handling, enumeration recovery, USB 2 and "no DHCP request" warnings,
  `deckwire-gadget usb-mode`, lease reset on link down. Sub-agent work, independently reviewed (9
  findings, all fixed), unit-tested and CI-run on the real-kernel VM. See `STATUS.md`.
- The Deck's clone needs `git pull` to get it. With it, the manual `firewall-cmd` line below should
  no longer be needed: check that first, it is the quickest proof of the firewall code.
- To check on the Deck: the firewall opens and closes by itself (`status` has a `firewall:` line);
  what `status` shows while macOS asks "Allow accessory to connect?" (the recovery timing depends
  on it); the USB 2 warning with one of the slow cables.
- `docs/research-notes/input_split.md`: the answer to the input question, from the Punktfunk source.
  Recommended: keep the Sony identity and the grab, and let the plugin make a uinput mouse on the
  Deck that the Punktfunk client sends to the Mac. It lists a three-step hardware test.

## State on 3 December, 22:00 (read this first)

- **Passed on the device this evening:** host patches 23 to 25 and helper v2 (a75d703):
  install, update and remove from the menu bar with the password dialog, start on demand,
  idle exit after 30 s, lid test, reboot, Xbox Elite as the default pad. Details in
  `STATUS.md`, entry "Device-verified on 3 December, evening".
- **Merged to `main`:** `patch-25` (holds 23, 24, `helper-ondemand`), `plugin-061`.
- **Installed now:** Mac host = patches 1 to 25 (`app-25`; backups `backup-patch23.app` and
  older in `~/deckwire-phase0/host-builds/`); helper v2 installed by the host; Deck plugin
  0.6.1 ("Deckwire"). Toggle on. `host.env`: perf 1, bpp 4, burst.
- **Signing a host build:** sign `Frameworks/libPunktfunkHostUI.dylib`, `Helpers/bun`
  (`signing/bun.ent`), `Helpers/deckwire-lidawake` (`--identifier
  io.github.deckwire.lidawake`, no entitlements), then the app (`signing/host.ent`); all with
  `--options runtime --timestamp=none`. In zsh use a function, not a `$S` variable.
- **Next:**
  - 4:4:4 frame dips: owner tries GPU headroom or a 90 fps cap in WoW; then read the patch 23
    counters. See `STATUS.md`, "4:4:4 frame dips".
  - Later host patch: built-in bpp 4 and burst (item 21), web console hint for `no-helper`,
    Mac cable MTU (item 17).
- **Built after 22:00:** host patches 26 and 27 (branch `patch-26`). Device, one run on an
  earlier build: cable default and a saved 2.0 applied. The final build (/30 rule, empty
  Automatic field, no USB 2 cap) is not run on the device. CI: pending.
  - 26: bpp 4 and burst are the default on a cable session (both cable addresses and a /30 on
    the Mac's interface); `host.env` still wins. Burst applies to H.265 and AV1 too.
  - 27: the web console's "PyroWave quality override" (Host settings → Video) outranks the
    cable default and the client, on Wi-Fi too; empty = Automatic; Reset empties it. The host
    says so at start when a value is saved. Needs the new web payload.
  - USB 2 cable: no cap in the host (built, then dropped; `STATUS.md` item 22). Save 2.0 in
    the console for a calm stream.
  - Unsigned outputs in `~/deckwire-phase0/host-builds/`: `punktfunk-host-26`,
    `punktfunk-host-27`, `web-27/.output` (goes to `Contents/Resources/web/.output`). HostUI
    dylib and its bundle are unchanged from 25.
  - Device test: remove the bpp and delivery lines from `host.env`, stream, read the log line
    `session quality and delivery chosen`; then save a value in the console, start a new
    session, press Reset, start another.
- **Still open on the device:** Cancel and wrong password in the helper dialog, battery floor,
  desk check, "Sleep host" really sleeps, toasts over a stream.

## State on 3 December, 14:30 (history)

- **Passed on the device today:** helper 344a7e7 (the Mac sleeps 5 to 10 s after a lid-closed
  stream ends, on AC and on battery), host patch 22 (menu bar switch), plugin 0.6.0. Details in
  `STATUS.md`, entry "Device-verified on 3 December, afternoon".
- **Merged to `main`:** `patch-22`, `lid-awake`, `plugin-060`. The section below is history;
  its "one thing to do first" and "morning order" steps 1 to 4 are done.
- **Installed now:** Mac host = patches 1 to 22 (`backup-patch21.app` and `backup-patch19.app`
  in `~/deckwire-phase0/host-builds/`); helper 344a7e7; Deck plugin 0.6.0. Toggle on.
- **Next:** the host installs the helper itself (no terminal) and the helper starts on demand,
  with a new review. Small fix for the next host build: `PATCHES` constant still 21.
- **Still open on the device:** a stream on plugin 0.6.0; helper reboot tests, battery floor,
  uninstall, desk check; "Sleep host" really sleeps; toasts over a stream.

## State on 3 December, 00:20 (history)

Written when the owner went to sleep, in the middle of the helper's lid-sleep fix. Levels:
**device** = the owner saw it work on the Deck and Mac; **CI**; **unit** = tests on the build Mac
only (fakes); **none**. Times in this section are the Mac's local time (EET, UTC+2); the host log
is in UTC.

### The one thing to do first

The lid-sleep fix of the helper has never run on the device in its present form. Next step, with
the owner at the Mac:

1. No stream running. AlDente Pro **not** running (see "Why AlDente matters" below). Power plugged in.
2. Install the newest reviewed helper. It is already exported (a `git archive` of commit
   344a7e7, never install from the worktree while an agent may edit it):
   ```
   cd ~/deckwire-phase0/lidawake-344a7e7 && sudo ./install.sh   # the owner types the password and "yes"
   ```
   The printed source sha256 must start with `65180fcd`. The owner runs `sudo`; the session
   cannot.
3. Start a stream with the lid **open**. Close the lid. End the stream on the Deck. Wait one
   minute without touching the Mac. Open the lid.
4. Expected: the Mac sleeps 5 to 10 s after the stream ends. Check:
   - helper log: `/usr/bin/log show --last 10m --predicate 'subsystem == "io.github.deckwire.lidawake" AND process == "deckwire-lidawake"' --style compact`
     must show `desk mode false at power on (...)`, `power off (no hold)`, then
     `lid closed: requesting sleep (power off: no hold)`. (Without the `process ==` filter the
     log is full of lines from the test binaries `lidawake-test`.)
   - `pmset -g log | grep -E " Sleep  | Wake  "` must show a Sleep entry right after, and it must
     **not** say `Software Sleep pid=<AlDente helper>`.
5. Repeat on battery (unplug first). Both must pass.
6. If `pmset sleepnow` is accepted but the Mac does not sleep: 344a7e7 checks once after 30 s,
   logs `sleepnow accepted but the Mac did not sleep; requesting once more`, asks again, and
   logs a final fault. If the log shows that, the helper needs another way to request sleep
   (IOPMSleepSystem).

### Built overnight on 3 December (owner asleep; nothing installed, nothing merged)

All of it is reviewed and green in CI, and **none of it has run on a device**.

| What | Branch (worktree) | Head | Review | CI |
|---|---|---|---|---|
| Helper: follow-up after an accepted `sleepnow` | `lid-awake` | 344a7e7 | correct, nothing missing | helper has no CI job; `./test.sh` unit 113, e2e 64 |
| Patches 20 and 21 in CI for the first time | `patch-21` | 2e64a90 | (earlier) | mac-host run 46984231621 green |
| **Patch 22:** lid-closed switch in the host's menu bar panel | `patch-22` (`~/repos/deckwire-patch22`) | 9516ea5 | no must-fix; 4 points fixed | mac-host run 46988216513 green |
| Plugin 0.5.x: Node 22 fix for the panel tests | `mac-status` | 28e2e28 | | gadget run 46986779747 green |
| **Plugin 0.6.0:** inherited controller, mouse, Bluetooth code removed | `plugin-060` (`~/repos/deckwire-plugin060`) | cc345f2 | no must-fix, no should-fix | gadget run 46989588317 green (30 kernel tests) |

- **Patch 22** (the owner asked for it: the web console path is too long). A switch "Stay awake
  with the lid closed while streaming" under "Start at Login" in the status item's panel. On
  needs a confirm box with the warning; off is immediate. A line under it shows "Starts with the
  next stream", "Active: ...", "Refused: ...", "Stopped: ...", or that the helper is not
  installed (then the switch is greyed, off still works). Same setting and API call as the web
  console. `/api/v1/status` gained `lid_awake`, sent on the admin lane only.
  - Staged, signed app: `~/deckwire-phase0/host-builds/app-22/Punktfunk Host.app` (verify with
    `codesign --verify --strict --deep`). Loose files next to it: `punktfunk-host-22` (sha256
    starts `e2a776a6`), `libPunktfunkHostUI-22.dylib` (`1a33a092`),
    `PunktfunkHostUI_PunktfunkHostUI-22.bundle` (the new strings). Web payload unchanged.
  - Swap: the owner quits the host; copy `app-22/Punktfunk Host.app` over
    `~/Applications/deckwire-dev/Punktfunk Host.app` (keep `backup-patch19.app` and make a copy
    of the patch-21 app first); the owner starts it. Check the menu switch, the confirm box, sync
    with the web console, the state line during a stream.
- **Plugin 0.6.0.** 57 files, +623 / -7,891 lines. Kept: ncm gadget, DHCP, firewall, lock,
  restore, service, Mac status, panel, USB mode switch, the check for the original Deck as
  Controller plugin, the credit. The USB identity is pinned write by write
  (`tests/test_identity.py`; the reviewer re-ran the old builder and got the same log). Old
  controller flags in a stored `cable.env` are accepted and ignored; the unit has
  `RestartPreventExitStatus=2`; switching the cable on rewrites `cable.env` to network only.
  - Zip: `~/deckwire-phase0/plugin/v060/deckwire.zip`, sha256 starts `701b363e`. **Not on the
    Deck** (it was asleep). It can be installed directly over 0.5.0; 0.5.1 can be skipped.
  - Device tests: plugin README, panel tests 32 to 38. The important ones: the cable comes back
    by itself after the update; the Mac does not ask "Allow accessory" again and shows no new
    network service; `systemctl cat deckwire-cable` shows `down --only-pid $MAINPID`;
    `cable.env` reads `--functions ncm --mtu 7986`.

**Morning order with the owner:**
1. The helper lid test above (install 344a7e7, AlDente quit, AC then battery).
2. Host swap to patch 22; check the menu switch.
3. Copy the 0.6.0 zip to the Deck's `~/Downloads`, the owner installs it; tests 32 to 38.
4. When all pass: merge `patch-22` (contains 20 and 21), `lid-awake`, `plugin-060` (contains
   `mac-status`) into `main`, push, CI, record in `STATUS.md`.
5. Then the product step the owner deferred until after the tests: the host installs the helper
   itself (no terminal), with the helper started on demand.

### What happened on 2 December, evening (all device level unless said)

- **Host with patches 1 to 21** runs (`~/Applications/deckwire-dev/Punktfunk Host.app`, binary
  `punktfunk-host-21c`). Log lines at start: `deckwire status endpoint on (cable only)
  port=47970`, then `deckwire status sampler: CPU time per tick cost_us=2978`.
- **Patch 20 (status page):** from the Deck over the cable,
  `curl -s http://10.77.90.2:47970/deckwire/v1/status` gives the JSON with `"patches":21`. No
  answer on the Mac's Wi-Fi address and on `127.0.0.1` (curl exit 52). Stream unchanged: send time
  p50 2.3 ms, p99 4.6 ms, zero drops.
- **Plugin 0.4.0:** installed over 0.3.0 (link dropped about 10 s and came back); the "Mac"
  section showed the numbers. **Plugin 0.5.0** (Mac card on top) installed after it; owner:
  "panel looks really good." Toasts were never due, so "toasts over a running stream" is still
  unknown.
- **Helper b985e04, manual tests** (numbers as in that commit's README): 1, 2, 3, 4, 5 pass (run
  by the session, no root needed), 6 passes (daemon `kill -9` while held: new pid, `power off
  (start)`, value 0), peer-uid test passes (`refused not-allowed`). Open: reboot tests (7, 8),
  battery floor (9), uninstall.
- **Patch 21 (host holds the helper), toggle on in the web console:**
  - hold at session start: `lid-awake: state state="on"`, `SleepDisabled` 1, status JSON
    `"lid_awake":{"setting":true,"state":"on"}`;
  - lid closed on battery for 11 minutes: no sleep in `pmset -g log`, 84 to 90 new frames per
    second, chip 63 C, battery 36 C, thermal nominal;
  - stream end: released in 0.2 s;
  - toggle off mid-stream: released after 4 s (`reason="setting off"`), stream kept running;
  - host `kill -9` mid-stream: value 0 in under 0.1 s. The kill leaves two `Helpers/bun`
    companion processes (web console, plugin runner) behind; kill them before the next start;
  - the toggle survives a host restart;
  - cable pulled with the lid closed: released after 7.9 s;
  - "Sleep host" from the Deck: released at once (`host action accepted action="power.sleep"`),
    display went off; whether the Mac then really slept is **not confirmed** (the display came
    back 13 s later, the owner was not asked again).
- **Measured:** battery 80% to 69% in about 12 minutes of lid-closed play (about 1% per minute).
- **Seen:** after a cable pull the Deck client probes the host over Wi-Fi every 10 s (no session,
  no hold); one 45 s dark wake of the Mac followed. For 8 s after the pull the host sent jumbo
  packets on the Wi-Fi path (`Message too long (os error 40)`), then the session ended.

### The bug found, and the fix history (read before touching the helper)

**Bug (device):** after the hold is released with the lid already closed, the Mac does **not**
sleep. macOS checks the lid only when it closes; it does not re-check when `disablesleep` goes
back to 0. Measured: 4.5 minutes awake, `SleepDisabled` 0, `AppleClamshellState` Yes.

**Why AlDente matters:** the owner's Mac runs AlDente Pro. Its helper
(`/Library/PrivilegedHelperTools/com.apphousekitchen.aldente-pro.helper`) puts the Mac to sleep
about 30 s after it sees the lid closed and sleep allowed (`Software Sleep pid=<its pid>` in
`pmset -g log`). That hid the bug in the first runs ("slept after 31 s", "after 36 s"). Every
lid-sleep test must run with AlDente quit. **AlDente was quit for the tests and was not running
at 00:19; remind the owner to start it again.**

**Fix, in five commits on branch `lid-awake`** (worktree `~/repos/deckwire-lidawake`). Each round
was reviewed by the independent agent `lidawake-review`:

| Commit | What | Review |
|---|---|---|
| d04fa8d | After every power off, wait 5 s, then `pmset sleepnow` if no hold, read-back 0, lid closed, `AppleClamshellCausesSleep` Yes | 3 should-fix |
| 239847b | Start path arms the check only if `SleepDisabled` was 1 (15 s delay); unreadable lid is a fault; README risks | fixed; 2 small silent paths (A, B) |
| cbb8bcd | A: a real power-on ends the start rule. B: `sleepnow` with no exit code is a fault unless the clocks show the Mac slept | fixed |
| e84c26b | **New rule:** sample desk mode at power on (`lid closed || !causesSleep`); at release sleep if lid closed and not desk mode; the live flag is ignored | 1 must-fix (re-hold) |
| cbf67cc | A re-hold while a lid check is pending keeps that check's value; `desk` cleared at the top of `offDone`; `startWasOn` cleared before `set(true)`; start-path AC skip is a fault | all confirmed fixed; 1 open item |
| 344a7e7 | Follow-up 30 s after an accepted `sleepnow`: if still awake with the lid closed, fault and one more request, then a final fault; at most 2 requests | correct, nothing missing |

**Why the rule changed in e84c26b (device measurements, MacBook Pro M4 Pro, macOS 27.2):**
239847b was installed and tested on AC: the helper logged `lid closed, no sleep request:
causesSleep=false held=false readback=0` and the Mac stayed awake, with no external display.
`AppleClamshellCausesSleep` reads:
- on battery, lid closed after release: Yes;
- on AC, lid closed after release, no external display: **No**, and it stays No (macOS shows a
  1920x1080 placeholder display while awake with the lid closed);
- on AC, lid open, idle: Yes;
- on AC, lid open, stream running (host's virtual display present, `SleepDisabled` 1): Yes.
So the flag is trusted only while the lid is open; hence the sample at power on.

**State of 344a7e7 (head of `lid-awake`):** unit 113, e2e 64, release 3, all with a fake
`pmset`, a fake lid and a faked sleep clock. Reviewer's verdict: supervised device test yes;
unattended use yes **after** the device runs on AC and on battery pass; nothing else missing.
- **Known costs, written in the helper README:** a desk user (external display, AC) who closes
  the lid during a stream gets a sleep at stream end; after a helper restart mid-stream a re-hold
  within 15 s counts as "not desk mode"; a helper crash on AC with the lid closed and no re-hold
  leaves the Mac awake (logged as a fault); SIGTERM/bootout during a lid-closed stream leaves it
  awake (do not update or uninstall the helper mid-stream).

**Rule for the owner until the fixed helper passes on the device:** lid-closed play is **not
safe**. After playing with the lid closed, open the lid once, or keep AlDente running.

### What is installed where, at 00:19 on 3 December

- **Mac, host:** patches 1 to 21, running (started 23:06). `~/.config/punktfunk/host.env` as
  before (`PUNKTFUNK_DELIVERY=burst`, PyroWave bpp 4). **The lid-closed toggle is ON**
  (`~/.config/punktfunk/host-settings.json`, `"lid_awake": true`).
- **Mac, helper:** **239847b** (installed 23:41 from `~/deckwire-phase0/lidawake-239847b`). This
  is the version that does *not* sleep on AC. e84c26b and cbf67cc are not installed.
  `SleepDisabled` is 0. Uninstall: `sudo ./uninstall.sh` in any of the exported folders.
- **Mac, cable port:** stored MTU 7986 (`networksetup -getMTU en12`).
- **Mac, AlDente Pro:** quit. Start it again.
- **Deck:** plugin **0.5.0** installed, cable service active with `--functions ncm --mtu 7986`,
  "Start with the Deck" off. `~/Downloads` has `deckwire.zip` (0.4.0) and `deckwire-0.5.0.zip`.
  **The 0.5.1 zip is not on the Deck** (the Deck was asleep when the copy was tried). Flatpak
  override `PUNKTFUNK_VRR_PACE=0`; client presets "Cable" and "Cable Elite".
- **Durable local copies (not in git):** `~/deckwire-phase0/host-builds/` (`punktfunk-host-21c`
  = the installed binary, `web-21/`, `punktfunk-host-19`, `backup-patch19.app`, `signing/`,
  `design-lid-status.md`); `~/deckwire-phase0/plugin/{v030,v040,v050,v051}/deckwire.zip`
  (0.5.0 sha256 starts `72a4ba89`, 0.5.1 starts `3dd1e925`); `~/deckwire-phase0/lidawake-239847b`
  and `lidawake-e84c26b` (exported helper sources).
- **To go back to the previous host:** quit the host, replace the app with `backup-patch19.app`.

### Branches (all pushed, none merged to `main`)

| Branch | Worktree | Head | Holds | Level |
|---|---|---|---|---|
| `main` | `~/repos/deckwire` | f6342fe | ledger with the evening's results | |
| `patch-21` | `~/repos/deckwire-patch21` | 2e64a90 | patches 20 and 21 | device |
| `lid-awake` | `~/repos/deckwire-lidawake` | 344a7e7 | helper with the lid-sleep fix | unit; b985e04 and 239847b ran on the device |
| `mac-status` | `~/repos/deckwire-macstatus` | 071a7ea | plugin 0.4.0, 0.5.0, 0.5.1 | 0.5.0 device; 0.5.1 unit |

Merge order when the device tests pass: `patch-21`, `lid-awake`, `mac-status` into `main`, push,
let the three CI workflows run (`deckwire mac-host`, `deckwire gadget`, `deckwire mac tools`),
record every result in `STATUS.md`. CI so far: mac-host green for patches 1 to 19 (run
46877037339; patches 20 and 21 have **not** run in CI); gadget green on `mac-status` at 0.4.0
(run 46881107937), not run for 0.5.0 and 0.5.1.

### Plugin: what the owner asked for on 2 December

- **0.5.0 (device, liked):** Mac card first in the panel while the cable is up: battery icon in
  the Deck's style (white normal, green with a bolt charging, yellow at 30% and below on battery,
  red at 10% and below), CPU, GPU and heat as small coloured bars (green, yellow from 70%, red
  from 90%; heat follows the Mac's thermal state), link bar (live Mbit/s both ways against the
  USB speed), lid-closed badge only when active. Old text rows and "Check the cable" behind
  "Details". Preview: `~/deckwire-phase0/plugin/v050/mac-card-300.png`.
  - Steam's `--gpColor-*` variables do not exist on the Deck's Steam build; the card uses fixed
    fallback colours. The battery look is not compared with Steam's own icon (a photo from the
    owner was asked for, not received).
  - Open choice, not answered: the link bar scale is 10 Gbit/s, so a 600 Mbit/s stream fills 6%.
    A 1 Gbit/s scale is one constant. Kept at 10 Gbit/s.
- **0.5.1 (unit, not on the Deck):** the owner does not use the USB controller and mouse modes
  any more (the stream carries Punktfunk's own pad and mouse) and does not want to carry unused
  things; credits may stay. So: the mode selection and "Keep the back buttons" are gone from the
  panel, the cable is always network only, stored modes are rewritten to network only on load
  (Large packets and "Start with the Deck" kept), the footer shows only the version, the credit
  "Based on Deck as Controller by jmedina21 (MIT)" is one line in "Details". `LICENSE` and
  `NOTICE.md` unchanged. Next step: copy `~/deckwire-phase0/plugin/v051/deckwire.zip` to the
  Deck's `~/Downloads`, the owner installs it, check `cable.env` shows network only.
- **0.6.0 (planned, not started):** remove the inherited DualSense, mouse/keyboard, trackpad and
  Bluetooth code. The agent's count: about 5,200 lines deleted as whole files (code 2,500, unit
  tests 1,980, kernel tests 740), about 900 lines changed, about 300 README lines. Must stay: the
  ncm gadget, DHCP, firewall, the service, the Mac status, the USB mode switch, the check for the
  original Deck as Controller plugin, and **the USB identity the gadget shows today**
  (054c:0df2 and its strings; a change makes macOS ask "Allow accessory" again and loses the
  stored MTU). Keep the CLI accepting the old flags as ignored for one release. Order: 0.5.1 on
  the Deck first (migrates `cable.env`), then 0.6.0, then a green kernel CI run before the Deck.
  The owner was told this starts after the helper test; they did not object.

### Product direction for the helper (owner, 2 December)

- The terminal install (`sudo ./install.sh`) is accepted **for testing only**. The finished
  product must not need a terminal: the first toggle-on shows the warning and the macOS password
  dialog, and the host installs the helper itself. **Not built.** Candidates:
  `SMAppService.daemon` with the helper inside the app bundle, or the host running the installer
  through an authorization prompt.
- The owner asked why the helper runs from boot. Answer given: `disablesleep` is stored on disk,
  so after a hard power loss during a stream it stays 1; something with root must set 0 at boot.
- **Decided by the owner ("Yeah, let's do as you say. After the test, we will see."):** the first
  device tests use today's always-running helper. After they pass: make the helper on-demand
  (launchd starts it at boot for a moment to set 0, and when the host connects; it exits when
  idle), built together with the host-installs-the-helper step, with a new review.
- The same wish applies to the Mac's cable MTU (`STATUS.md` product item 17) and to the
  lid-closed switch (item 18): handled by the host, not by commands. New product item 20: the
  helper must request sleep itself after a release with the lid closed.

### Other open items

- `STATUS.md` has the same results in short form (entry "Mac status and lid-closed play on the
  device", product item 20).
- **30 s before sleep:** `pmset -g log` shows `Delays to Sleep notifications: [Agent timed
  out(30000 ms)]` on the sleeps of 2 December. Not ours as far as seen (the kernel log names a
  suspended process `AccessibilitySet`); the 30 s the owner saw was mostly AlDente's own delay.
  Not investigated further. Measure again once the helper requests the sleep itself.
- **Helper tests still to run on the device:** reboot while held, boot reset without SIGTERM,
  battery floor with a raised test floor, uninstall; the desk check (external display, lid
  closed before the stream: the Mac must stay awake). The list is in
  `mac-host/lidawake/README.md` on `lid-awake`.
- Punktfunk's production `HID Virtual Device` entitlement request at Apple: submitted, pending.
- Not yet run from the plugin's panel test list: boot, sleep, dock, update, uninstall; Large
  packets off again, the Mac set back to 1500.
- Busy scenes at 4:4:4 dip to 67-81 new frames per second: the encoder queues behind the game on
  the GPU. Game Mode is not the cause. The owner does not notice it. No fix known.
- One missed click on 1 December: patch 18 logs `mouse button edge swallowed` (needs
  `pf_inject=debug`, which is set in `host.env`). Not seen since.
- Old places, delete only with the owner's yes: branch `claude/festive-brown-b3qf7x` in
  `Nodman/macos-on-ios-public`, `~/repos/deckwire-src`, the Deck's `~/deckwire-src`. The Deck's
  `~/deckwire` clone is on the merged branch `cable-mtu`; switch it to `main` when convenient.
- Worktrees on the Mac: `~/repos/deckwire` (keep it on `main`), `-patch21`, `-patch20`,
  `-lidawake`, `-macstatus`, and the merged `-mtu` and `-plugin` (can be removed).
- GitHub's macOS runners are sometimes missing; a cancelled run with zero steps means that.
- **Signing the host:** copy the app, put in the new `punktfunk-host` (and `Resources/web/.output/`
  `server` and `public` when the web console changed), then sign
  `Frameworks/libPunktfunkHostUI.dylib`, `Helpers/bun` (with `bun.ent`), then the app (with
  `host.ent`), all with the Apple Development identity and `--options runtime --timestamp=none`.
  The entitlement files hold the team id and bundle id and are not in git. Grants (Screen
  Recording, Accessibility) survive such a rebuild.
- **Working method:** code goes to Opus sub-agents with a narrow brief and the owner's writing
  rule. Anything that runs as root or touches power gets an independent review agent, and a
  narrow re-check after each fix round. Branch work happens in git worktrees, never by switching
  `~/repos/deckwire` away from `main`. Install root code only from a `git archive` export of a
  reviewed commit. Sub-agents of the 2 December session, by role: `lidawake-helper` (writes the
  helper), `lidawake-review` (reviews it), `plugin-panel` (the Decky plugin), `host-pad` (host
  patches). A new session starts fresh agents and gives them this file and the branch.
- **Lessons of the evening:** a third-party tool can hide a missing behaviour (AlDente slept the
  Mac for us); a system flag can be right in one power state and wrong in another (measure on AC
  and on battery); the owner's "installed" may mean another step than the one asked for (check
  the file on disk before testing).

## Working on the Deck from the Mac (since 1 December)

- SSH is on: `ssh deck@<deck-address>` from the Mac, key login. Ask the owner for the address (DHCP);
  `sshd` was started, not enabled, so it is off after a restart of the Deck.
- `sudo` on the Deck needs the owner's password: the session cannot run root commands there.
- `~/deckwire-phase0` on the Deck is root-owned (product item 11); test 4 is in `~/deckwire-test4`.
- The `pwbuild` distrobox on the Deck has the compiler and upstream's PyroWave tools
  (`~/deckwire-test4/pyrowave-build/build`). Enter without a terminal: `distrobox enter -T pwbuild -- <cmd>`.
- `archive.ubuntu.com` is unreachable from the owner's network; use `de.archive.ubuntu.com` (item 10).

## Open problems

- **Input split on macOS** (above). The main design question now.
- **The new plugin code is untested on the Deck** (firewall, recovery, warnings). See above.
- **Deck presented far fewer frames than it received** for most of a minute with the stock client
  (about 60 of 87), then 82 to 85 later. Not investigated.
- **CI:** the replug failure was a real lease race, fixed in a89bc39; confirm with repeated runs.
  GitHub sometimes gives the macOS jobs no runner (cancelled after 15 minutes with no step run).
- **macOS 27.** The downloadable app was built and tested on macOS 26. Untested on 27.
- **The patched app shares the stock app's identity.** Quit the stock host and turn its Start at Login
  off first. Every new build needs its permissions granted again.
- **While the plugin holds the controls, only the touchscreen reaches SteamOS.** Hold ⋯ for 2 seconds
  to give them back; in console mode this also ends `up`.
- **The Mac's cable interface shows address `02:00:00:00:00:00`** in `ifconfig`. No effect seen.
- **Virtual gamepads in a self-built host** need Apple's `com.apple.developer.hid.virtual.device`
  entitlement. The owner asked why; whether the stock app's signed part can be reused is not checked.
- **Pushing from the Mac:** the clone's remote is `git@github.com:Nodman/deckwire.git` (SSH).
- **Commit trailers differ.** Sub-agents used their own co-author line; it was left as pushed.

## Not built yet

- Starting the stream automatically when the cable is plugged in, and entering or leaving a stream
  without the touchscreen. The Deck side does not depend on any test result and could be written now;
  the owner was offered this and has not answered.
- Lid-closed handling on the Mac: built, see the 3 December section. The helper's lid-sleep fix
  is not device-verified.
- Phase 4 items in `docs/plan.md`: trackpad feel, supersampling, 120 Hz, 4:4:4, frame pacing.

## Starting the next session

Paste this as the first message:

> Read `HANDOFF.md`, then `README.md` and `STATUS.md`, in `~/repos/deckwire` (`Nodman/deckwire`,
> branch `main`). I'm at my Mac with the Steam Deck on the USB 3 cable. Continue from "Next" in
> the handoff's "State on 3 December, 14:30" section. First check what is really installed
> and running on both devices. Tell me exactly what to do on each device, one step at a time, and
> record results in `STATUS.md` as we go.

In a session running on the Mac itself (Claude Code started in `~/repos/deckwire`), the session can
run the Mac-side commands directly. A cloud session can only read pasted output.
