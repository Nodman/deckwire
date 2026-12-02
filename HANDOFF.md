# Handoff: state on 2 December 2026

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

## State on 2 December, afternoon (read this first)

Written while the owner is away, in the middle of a test round. Levels: **device** = the owner saw
it work on the Deck and Mac; **CI**; **unit** = tests on the build Mac only; **none**.

### What works on the device today

- **Stream:** 1280x800 at 90 Hz, PyroWave 4:4:4 SDR at about 600 Mbit/s over the cable. Client
  presets on the Deck: "Cable" and "Cable Elite" (`client-presets.json`; the second adds
  `"gamepad":"xboxelite"`, because the client's picker has no Elite entry).
- **Controller:** virtual pad over the stream. Patches 15, 16, 17 are device-verified: a Steam Deck
  or DualSense choice gives a DualSense Edge, the Elite preset gives an Xbox Elite; four back
  buttons and rumble work in WoW with both.
- **Decky plugin 0.3.0** is installed on the Deck and owns the cable service (`deckwire-cable`,
  flags in `/etc/deckwire/cable.env`, now `--functions ncm --mtu 7986`). "Start with the Deck" is
  off by the owner's choice. Device-verified: install, take-over of the old script install, off
  leaves nothing, on restores the link, the "Large packets" switch, the "Check the cable" button.
  The original "Deck as Controller" plugin stays installed and untouched.
- **Improvements kept (all device-verified, numbers in `STATUS.md`):**
  - Client frame hold off: `flatpak override --user --env=PUNKTFUNK_VRR_PACE=0 io.unom.punktfunk`
    on the Deck. Owner: more direct, no stutter.
  - Jumbo frames: cable MTU 7986 on both ends. Deck: the plugin's "Large packets" switch. Mac: one
    `sudo networksetup -setMTU <cable interface> 7986`, done; macOS keeps it across replugs and
    falls back to 1500 by itself when the gadget offers 1500.
  - `PUNKTFUNK_DELIVERY=burst` in `~/.config/punktfunk/host.env` on the Mac.
  - Patch 19: the first session after a host start already uses jumbo packets (`welcome+45`).
  - Result: host send time p50 4.0 -> 2.2 ms, p99 11.2 -> 4.2 ms; packets per 2 s 102,000 -> 18,900.
- **Tried and dropped:** macOS Game Mode off (no difference, measured).
- **Lid closed on battery:** works by hand with `sudo pmset -a disablesleep 1` (one short run; the
  owner set it back to 0). The helper below automates this.

### What is installed where, right now

- **Mac, `~/Applications/deckwire-dev/Punktfunk Host.app`:** patches 1 to 21 (unsigned binary sha256
  starts `2a6b987c`, branch commit 6efd05f, plus the new web console payload). Installed at about 13:10 UTC on 2 December and
  **not started yet**: the owner left before starting it. Nothing of patches 20 and 21 has run in
  the installed host. The lid-closed setting is off; `pmset -g | grep SleepDisabled` is 0.
- **Mac, helper:** **not installed.**
- **Deck:** plugin 0.3.0 running. The plugin 0.4.0 zip is in `~/Downloads/deckwire.zip` (sha256
  starts `b42d05a4`), **not installed**.
- **Durable local copies (not in git):** `~/deckwire-phase0/host-builds/`: `punktfunk-host-21c`
  (the installed binary), `web-21/` (web console payload), `punktfunk-host-19`,
  `backup-patch19.app` (the previous working app), `signing/host.ent` and `signing/bun.ent`,
  `design-lid-status.md` (design report for the two features below). Plugin zips:
  `~/deckwire-phase0/plugin/` (`v030/`, `v040/`).
- **To go back to the previous host:** quit the host, replace the app with `backup-patch19.app`.

### In work: Mac status in the panel, and lid-closed play

Design report: `~/deckwire-phase0/host-builds/design-lid-status.md`. Four parts. None is merged
to `main`; `patch-21`, `lid-awake` and `mac-status` are pushed as branches.

| Part | Branch (worktree) | Commit | Level |
|---|---|---|---|
| Patch 20: read-only Mac status, `GET /deckwire/v1/status` on port 47970, cable peers only | inside `patch-21` (`~/repos/deckwire-patch21`) | 6efd05f | unit; the reader ran on this Mac |
| Plugin 0.4.0: "Mac" section, toasts at 30% and 10% Mac battery, heat, lid-awake states | `mac-status` (`~/repos/deckwire-macstatus`) | ee901dc | unit; CI green (run 46881107937) |
| Helper `deckwire-lidawake`: root LaunchDaemon in `mac-host/lidawake/` | `lid-awake` (`~/repos/deckwire-lidawake`) | b985e04 | unit 87, e2e 30 with a fake `pmset`; nothing ran as root |
| Patch 21: the host holds the helper during a native session; toggle in the web console (Settings, System); real `lid_awake` state in the status JSON | `patch-21` | 6efd05f | unit; the client ran against the helper's test build |

- **Owner's decisions:** Deck toasts at 30% and 10% Mac battery. The helper stops at 5% battery
  (20 s warning first) and at thermal "serious" (at "critical" at once). The switch is a toggle in
  the host's settings page, off by default. Nothing on the Deck may change the Mac.
- **Reviews:** an independent agent reviewed the helper (4 should-fix, all fixed in b985e04) and
  patch 21 (3 should-fix: a wedged stream thread kept the hold, toggle off mid-session, a Sleep
  race; all fixed in 2a04ce5). A re-check of those fixes confirmed them and found that GameStream
  (Moonlight) sessions still took a hold with no wedge protection; fixed in 6efd05f: only native
  and browser sessions hold. That last commit (4 small changes) is unit-tested and not re-reviewed.
  The reviewer's verdict for 2a04ce5: safe for a supervised test with the native client.
- **Fail-safe summary:** sleep is allowed again at stream end and at host quit or crash (at once),
  host hang (30 s), Deck gone (about 8 s, QUIC idle), helper crash or reboot (on restart). Known
  residual risks are listed in `mac-host/lidawake/README.md`.
- **Checked by the lead on 2 December:** `install.sh` and `uninstall.sh` read in full; the
  helper's `./test.sh` re-run (all pass); the three branches scanned for personal details (none).

### The test round that was interrupted (do these in order)

1. **Start the host** on the Mac. Expect in `~/.config/punktfunk/logs/host.log` (UTC):
   `deckwire status endpoint on (cable only) port=47970`, and about 15 s later
   `deckwire status sampler: CPU time per tick`. macOS should not ask for permissions again.
2. **Status page checks** (the lead can run these over SSH): from the Deck over the cable,
   `curl -s http://10.77.90.2:47970/deckwire/v1/status` gives one JSON line with `"patches":21`.
   The same against the Mac's Wi-Fi address, and against `127.0.0.1` on the Mac, gives no answer.
3. **Plugin 0.4.0:** the owner installs `~/Downloads/deckwire.zip` in Decky (Developer, Install
   Plugin from ZIP File). The panel shows a "Mac" section. Then a stream: the values move, fps as
   before (`new_fps` 87-90). Unknown: whether toasts show over a running stream.
4. **Helper, supervised, lid open:** `cd ~/repos/deckwire-lidawake/mac-host/lidawake`,
   `sudo ./install.sh`, type `yes`. Then the manual tests in that folder's README: value 0 after
   install; a `nc -U` hold gives 1; closing gives 0; `kill -9` of the helper while held gives 0
   after the restart; peer test 11. Later: the reboot test and the battery floor test.
5. **Lid-closed play:** toggle on in the web console, stream with
   the lid open: log `lid-awake: state state=on`, `SleepDisabled` 1, status JSON `"state":"on"`.
   End the stream: 0 at once. `kill -9` the host mid-stream: 0 at once. Toggle off mid-stream: 0
   within 10 s. "Sleep host" from the Deck during a stream: the Mac sleeps. Pull the cable with
   the lid closed: time until 0 (expect 8 to 10 s) and confirm the Mac really sleeps. Watch the
   log for "stream thread wedged after stop".
6. **After the device tests pass:** merge `patch-21`, `lid-awake` and `mac-status` into `main`
   (`patch-21` already contains patch 20), push, let the three CI workflows run, and record every
   result in `STATUS.md` with its level.

### Product direction for the helper (owner, 2 December)

- The terminal install (`sudo ./install.sh`) is accepted **for testing only**.
- The finished product must not need a terminal. Turning the toggle on the first time should show
  the warning and the normal macOS password dialog, and the host installs the helper itself.
  **Not built.** Candidates: `SMAppService.daemon` with the helper inside the app bundle, or the
  host running the installer through an authorization prompt. The design report explains why the
  script came first (the app is re-signed often during development).
- The owner's picture (2 December): toggle in the host, password once, then the helper acts only
  around a stream. They asked why the helper runs from boot. Answer given: `disablesleep` is
  stored on disk, so after a hard power loss during a stream it stays 1; something with root must
  set 0 at boot. Proposed and awaiting the owner's answer: make the helper on-demand (launchd
  starts it at boot for a moment to set 0, and when the host connects; it exits when idle), built
  together with the host-installs-the-helper step. First device tests use today's always-running
  version.
- The same wish applies to the Mac's cable MTU (`STATUS.md` product item 17) and to the
  lid-closed switch (item 18): handled by the host, not by commands.

### Other open items

- Punktfunk's production `HID Virtual Device` entitlement request at Apple: submitted, pending.
- Not yet run from the plugin's panel test list: boot, sleep, dock, shared-controller mode from
  the panel, update, uninstall; items 21, 22, 24 (Large packets off again, a mode change keeps
  it, the Mac set back to 1500).
- Busy scenes at 4:4:4 dip to 68-81 new frames per second: the encoder queues behind the game on
  the GPU. Game Mode is not the cause. The owner does not notice it. No fix known.
- One missed click on 1 December: patch 18 logs `mouse button edge swallowed` (needs
  `pf_inject=debug`, which is set in `host.env`). Not seen since.
- Old places, delete only with the owner's yes: branch `claude/festive-brown-b3qf7x` in
  `Nodman/macos-on-ios-public`, `~/repos/deckwire-src`, the Deck's `~/deckwire-src`. The Deck's
  `~/deckwire` clone is on the merged branch `cable-mtu`; switch it to `main` when convenient.
- Worktrees on the Mac: `~/repos/deckwire` (keep it on `main`), `-patch21`, `-patch20`,
  `-lidawake`, `-macstatus`, and the merged `-mtu` and `-plugin` (can be removed).
- **CI:** `deckwire mac-host` green for patches 1 to 19 (run 46877037339); `deckwire gadget` green
  on `main` with plugin 0.3.0 (run 46874659771); `deckwire mac tools` green (run 46757733927).
  GitHub's macOS runners are sometimes missing; a cancelled run with zero steps means that.
- **Signing the host:** copy the app, put in the new `punktfunk-host` (and `Resources/web/.output/`
  `server` and `public` when the web console changed), then sign
  `Frameworks/libPunktfunkHostUI.dylib`, `Helpers/bun` (with `bun.ent`), then the app (with
  `host.ent`), all with the Apple Development identity and `--options runtime --timestamp=none`.
  The entitlement files hold the team id and bundle id and are not in git. Grants (Screen
  Recording, Accessibility) survive such a rebuild.
- **Working method:** code goes to Opus sub-agents with a narrow brief and the owner's writing
  rule. Anything that runs as root or touches power gets an independent review agent. Branch work
  happens in git worktrees, never by switching `~/repos/deckwire` away from `main`.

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
- Lid-closed handling on the Mac. Depends on test 2.
- Phase 4 items in `docs/plan.md`: trackpad feel, supersampling, 120 Hz, 4:4:4, frame pacing.

## Starting the next session

Paste this as the first message:

> Read `HANDOFF.md`, then `README.md` and `STATUS.md`, in `~/repos/deckwire` (`Nodman/deckwire`,
> branch `main`). I'm at my Mac with the Steam Deck on the USB 3 cable. Continue from "The test
> round that was interrupted" in the handoff, at step 1. First check what is really installed and
> running on both devices. Tell me exactly what to do on each device, one step at a time, and
> record results in `STATUS.md` as we go.

In a session running on the Mac itself (Claude Code started in `~/repos/deckwire`), the session can
run the Mac-side commands directly. A cloud session can only read pasted output.
