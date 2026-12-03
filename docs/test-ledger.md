> Raw history: the dated verification ledger as it was kept until 4 December 2026.
> Lightly edited on 4 December 2026: product names of a game and of a third-party tool removed.
> The short current summary is [`STATUS.md`](../STATUS.md). Paths, file names and "README section" references here are those of the day each entry was written.

# Verification ledger

Entries before 2 December 2026 were made in the project's earlier repository: their
paths are relative to its `deckwire/` folder (now this repository's root) and their CI run numbers are
that repository's.

Levels, weakest first:

- **written**: code exists.
- **unit-tested**: pure logic tested off-device.
- **type-checked**: compiles or type-checks for the target, not run.
- **CI-run**: built and run on a hosted machine that is not the owner's hardware: a GitHub macOS 26
  runner (an M1 virtual machine with a paravirtual GPU) or a Linux virtual machine with a real kernel
  and a simulated USB controller (`dummy_hcd`).
- **device-verified**: run on the real Mac and the real Steam Deck.

The test Mac is an M4 Pro MacBook Pro (16 GPU cores) on macOS 27.2; earlier documents say M5. CI ran on
macOS 26, so macOS 27 behaviour is known only from the runs recorded below.

The bitstream and Mac host rows are device-verified, each only as far as its note says. The hardware results are in the Phase 0 table. On the Steam
Deck the stock Punktfunk client, the test 3 gadget and upstream's PyroWave decoder have run.
Timings from the hosted runners say nothing about the real Mac.

| Component | Level | Notes |
|---|---|---|
| Phase 0 test kit | CI-run | Every macOS tool builds without warnings on macOS 26, with full Xcode and with the Command Line Tools alone, and runs on the hosted Mac; the Deck scripts run against a live gadget in the Linux VM. A read-through found 16 defects and the first real runs found 10 more (wrong measurements, false passes and fails, a restore that could be cut short), all fixed. The lid, the gadget on macOS, a battery and a real GPU cannot be tested there. |
| Deck plugin: composite gadget | CI-run (Linux 7.2, `dummy_hcd`) | Builds, enumerates and tears down for every function set, both identities and three speeds; Linux's `hid-playstation` accepts the DualSense; HID back-pressure and host-absent behaviour checked. Two reviews and the first kernel runs found defects (among them: feature reports never preloaded, the LED reader dying, `down` hanging, a stuck key), all fixed except one documented gap: `up --grab` killed with SIGKILL cannot clean up, and `down` recovers it. The Deck's own USB controller, USB 3 speed in device mode and macOS acceptance not run. |
| Deck plugin: trackpad mouse and controller grab | CI-run (stand-in controller) | Grab, hand-back, hold-⋯ and report flow checked with a simulated Deck controller. Feel not tried. **Open risk:** under the Sony identity Linux leaves the mouse/keyboard interface unbound; what macOS does is unknown. |
| Deck plugin: USB network bring-up | CI-run (Linux hosts) | `dhcpcd` and `systemd-networkd` lease 10.77.90.2 with no router and no DNS; renewal, re-plug, ping and `nettest.py` work across the link. macOS DHCP and SteamOS's own NetworkManager configuration not run. |
| Deck plugin: panel and Decky backend | unit-tested, type-checked | Since 0.2.0 (branch `plugin-panel`) the panel drives `deckwire-cable.service` (`sdcd/service.py`). Unit tests with a fake systemd, `/run`, configfs, sysfs and `/proc`: off means off in 16 combinations (mode, mask, boot, crash), take-over of the script's install, update and uninstall through Decky's hooks (`main.py` with a fake `decky`). Real-kernel test with real systemd and firewalld written (`tests/integration/test_it_service.py`), not run yet. Type check and build pass locally. Not loaded in Decky. |
| Deck plugin: packaging | CI-built | `deckwire.zip` is a workflow artifact. Not installed on a Deck; Decky's menu names are from its documentation. |
| Mac host: PyroWave Metal encoder backend | device-verified (runs, 2026-12-01) | 9-patch series in `mac-host/`. Compiles, links, passes tests, lint and Punktfunk's own gates natively. Encodes on the hosted Mac only with a CI-only relaxation of the GPU-family check (the shipped build refuses that GPU cleanly); upstream's Metal decoder reads the output back at 35.7 dB or better. On the owner's M4 Pro it encodes a live session at about 1 ms GPU time per frame (see "Patched host, first live stream"). |
| Mac host: whole streaming path | device-verified over the cable (2026-12-01) | The bundled host, on the hosted Mac, created a 1280×800 virtual display, captured it, encoded PyroWave and streamed to Punktfunk's reference client on the same machine: 818 frames, 0 mismatched, 600 decoded. At 60 Hz, with permissions the runner image pre-grants. On the real Mac it streams 1280×800@90 PyroWave to the Deck's stock client over Wi-Fi. Over the cable with the game: 85 fps received and presented, 184 Mbit/s, no loss (see "The stream over the cable"). |
| Mac host: app bundle | device-verified (opens, 2026-12-01) | Ad-hoc signed, not notarised, downloadable as a workflow artifact. Opens on macOS 27.2 after the quarantine flag is cleared; grants work. Coexistence with the stock host is fragile: product item 12. |
| Mac host: cable address in the mDNS advert (patch 9) | unit-tested | With the Deck's Wi-Fi on, the stock client may still dial the Wi-Fi address. |
| Bitstream compatibility, Mac encoder to Deck decoder | device-verified (file decode, 2026-12-01) | Streams encoded by the Metal encoder decode with upstream's Vulkan decoder on Mesa 26.3's software driver, at the same quality as upstream's own Vulkan encode to within 0.01 dB, at five bitrates. Patched and unpatched encoders code identical blocks, so the byte-budget guard never fires. On the Deck's GPU (RADV) the owner's Mac streams decode at the reference quality at all five bitrates: Phase 0 test 4. Not yet as a live stream through the Punktfunk client. |
| Negotiation with the Deck's stock client | device-verified (2026-12-01) | PyroWave is already in the pinned protocol and the stock Linux client prefers it. True only while the Deck's client matches host version 0.48.0; the Flatpak updates itself unless masked. |
| Lid-closed handling, auto-launch on plug-in (Phase 3) | not started | Waits for the Phase 0 results. |

## Phase 0 results (fill in from the real hardware)

| Test | Result | Date | Notes |
|---|---|---|---|
| 1. Virtual display at 90 Hz | PARTIAL at 90 Hz (display passes; capture and received just under the limit); 120 Hz not requestable (owner: the Deck panel is not overclocked to 120) | 2026-11-30 | Stock Punktfunk over Wi-Fi, HEVC 10-bit HDR, the game on the virtual display, macOS 27.2. **Virtual display, 1280×800:** nominal 90 Hz, NSScreen max 90, CADisplayLink 90.00 Hz with link rate 90.00 and 0 late, CVDisplayLink 90.00 Hz. So a virtual display really runs at 90 Hz on macOS 27. **Probe capture:** 75.4 complete frames/s (limit 88); 804 complete and 94 idle frames, median interval 11.1 ms, 156 double intervals. Not known whether the probe's own window or the capture path lost them; what the game was drawing during the run is not recorded. **Deck overlay (one photo, game world):** `1280×800@90`, received 87 fps, decoded 87, presented 82, lost 0.0%, skipped 5.7%, host 6.8 ms, decode 2.2 ms, 2.3 Mb/s. **Deck overlay (53 s video, 13 readings 4 s apart, read from 480×360 frames):** received 82 to 91, median 86, with one reading of 6 at 0.0 Mb/s (cause unknown); lost 0.0% throughout. So received sits just under the 88 limit, not near 60. Presented was far lower than in the photo: 37, 37, 5, 5 in the first 16 s, then 53 to 72; skipped 20% to 64%, qdrop 16 to 58. The Deck client is discarding received frames before display; cause not investigated. The probe's NOTE (callbacks slower than the link rate) appeared for the built-in panel only: 90 callbacks/s on a 120 Hz link while the virtual display was main. **Baseline, 2026-11-29:** built-in panel alone, 3024×1964: 120.00 Hz display link, 0 late; ScreenCaptureKit 111.4 complete frames/s (92 of 1188 late). |
| 2. Lid closed | PASS, with two short freezes not attributed | 2026-11-30 | `disablesleep` variant, no external display or dummy plug, stock Punktfunk over Wi-Fi at 1280×800@90, the game in its world. Lid closed 22:49:10 to 23:05:53 (16.7 min), on AC. 0 Sleep or DarkWake lines in the window. Punktfunk virtual display online in all 100 lid-closed samples. Thermal pressure 0 (nominal) in every sample and in all 117 `powermetrics` readings. Battery 48% to 55%. Deck overlay, lid still closed (owner's note): received 86, decoded 86, presented 85, lost 0, picture kept updating. Lid-open received earlier the same evening: 82 to 91, median 86, so within 3 fps. Owner saw 2 freezes and believes one also happened with the lid open; they suspect the Wi-Fi link. Not measured. `SleepDisabled` restored to 0, running and on disk. The beep was not heard. Evidence: `~/deckwire-phase0/test2/20261130-224813-disablesleep/`. |
| 3. Network + controller on one gadget, link speed | link, network and throughput pass; **controller and USB mouse do not work under one identity**; power not run | 2026-12-01 | Sony identity (`054c:0df2`), USB 3 cable verified at 10 Gbit/s with an SSD. Link speed read from the Mac's `UsbLinkSpeed`. **Row 1 `ctrl-high`:** 480 Mbit/s, DualSense in the GameController framework. **Row 2 `ctrl-ss`:** 5 Gbit/s, DualSense seen; first attempt hung until a replug (product item 3). **Row 3 `ctrl-ssp`:** 10 Gbit/s, DualSense seen. So the Deck's port trains at SuperSpeed+ in device mode. **Row 5 `ncm-best`** (network + DualSense at 10 Gbit/s): DualSense still seen; Mac got 10.77.90.2 from 10.77.90.1 only after `usb0` was put in the firewall's trusted zone (product item 2); ping 10/10, 1.05 ms. `nettest.py`: TCP Mac→Deck 2021 Mbit/s, Deck→Mac 5704; UDP clean (0.000% loss) at 150, 300, 500 and 1000 Mbit/s in both directions, smooth and frames patterns, jitter under 0.03 ms; no end near 100% CPU in the Mac→Deck UDP rows. Limit for a pass was 300. **Row 6 `all-best`** (network + DualSense + mouse/keyboard at 10 Gbit/s, Sony identity): macOS created both HID interfaces (gamepad; mouse, pointer and keyboard), the DualSense is still recognised, the Mac got 10.77.90.2, ping 10/10. So macOS does not lose the mouse/keyboard interface under the Sony identity as Linux does; the neutral identity (row 7) is not needed. `gc_list` does not list the gadget under mice; whether the pointer moves is the grab check. **Grab, Sony identity** (`--grab --pad-mode mouse`): sticks and buttons work on the Mac; the trackpad does not move the pointer although macOS lists the mouse interface and the Deck was in mouse mode with a lease. ⋯ + R1 and hold-⋯ behaved as designed. **Grab, neutral identity** (`1d6b:0104`): the trackpad moves the pointer and `gc_list` lists the gadget under mice, but macOS shows no game controller. So macOS takes the whole `054c:0df2` device as a controller and ignores its mouse, and does not treat the same descriptors as a controller under another id. Row 7 is answered: neutral fixes the mouse and loses the controller. Row 4 (USB 2 throughput) skipped for now. The Mac's `en12` shows address `02:00:00:00:00:00` in `ifconfig` while the port's hardware address is the gadget's `host_mac`; cause unknown, no effect seen. Evidence: `~/deckwire-phase0/test3/` on the Mac and on the Deck. |
| 4. PyroWave Metal round trip and timing | **PASS** (Mac half 2026-11-29, Deck half 2026-12-01) | 2026-12-01 | Owner's Mac (reported by the local run as an M4 Pro). No frame over budget in any run; structure check OK at 150 Mbit/s. **With the game running** (the deciding run), paced at 90 fps, 150 Mbit/s: total median 1.20 ms, p99 2.07 ms (limit 5 ms), max 3.1 ms, GPU median 0.55 ms; worst frame at any bitrate 5.6 ms. **GPU otherwise idle** (three runs): paced total median about 2.0 ms, p99 5.96 to 6.15 ms, GPU median about 1.05 ms; back to back 0.45 ms total, 0.25 ms GPU. The encoder is slower on an idle GPU than on a busy one, so the idle figure is recorded for information and no longer decides the test. Self-decode PSNR equals the hosted Mac's to two decimals at every bitrate. At 300 and 400 Mbit/s one block per frame is larger than a 1400-byte packet; Punktfunk's framing carries such a block as a fragment chain, so this is expected, not a fault. **Deck half, 2026-12-01:** the Mac's streams (checksums equal on both machines; the idle and the game sets are byte-identical) decoded with upstream `pyrowave-decode` at the pinned commit on the Deck's GPU: `AMD Custom GPU 0932 (RADV VANGOGH)`, SteamOS 3.9.5, kernel 7.2.7-valve2. All five bitrates: decode ok, 90 of 90 frames, structure check OK, weighted PSNR equal to the Vulkan reference encoded on the Deck (difference under 0.01 dB; worst frame also): 29.00, 32.31, 34.23, 38.34, 42.40 dB at 100, 150, 200, 300, 400 Mbit/s. Decoder GPU time per frame: iDWT 0.22 ms and dequant 0.25 ms at every bitrate. Frame 45 at 150 Mbit/s looked at beside the source: text, colours, line patterns and chroma right, no misplaced blocks. The decoder was shown to use RADV, not the software driver also present: with only RADV loaded the output is byte-identical to the default run (0.2 s); with only llvmpipe it differs and takes 5.4 s. **Limits:** the Mesa is the build container's (Ubuntu 24.04, Mesa 25.2.8), not SteamOS's own or the Punktfunk Flatpak's; a file decode, not a live stream. Evidence: `~/deckwire-test4/` on the Deck, `~/deckwire-phase0/test4/deck/` on the Mac. |

Built overnight on 2026-12-01, after the hardware run, by sub-agents with an independent review (9
findings, all fixed): items 1, 2, 3 and 5 above, and a fix for a lease race. Level: unit-tested and
CI-run on a real Linux kernel (run 46536784322: unit tests 274 passed on Python 3.11 to 3.14; real-kernel
suite 61 passed, 1 failed on a log-text check unrelated to the change; with that check loosened, run
46538500130 is fully green: 62 passed). None of it has run on a Deck.
`docs/research-notes/input_split.md` answers item 9 from the Punktfunk source: recommended is a uinput
mouse on the Deck fed by the plugin, with the Sony identity and the grab kept.

Checked on 2026-12-01 (owner, stock host 0.48.0 on macOS 27.2): the web console's Encoder list offers
PyroWave (and NVENC and VA-API, which a Mac cannot run). With PyroWave selected, the Deck's overlay still
says HEVC. So the stock Mac host does not stream PyroWave, as the source says; the patched host is needed.

**Patched host, first live stream, 2026-12-01** (README section C; Wi-Fi, CI build d958863 on macOS 27.2,
stock client on the Deck). Level: device-verified that it streams; rate and picture quality not judged.
- Host log: `video codec negotiated codec=PyroWave`, `host_codecs=0x0b` (stock: `0x03`), mode 1280×800@90,
  8-bit, 4:2:0, full range, BT.709. Deck overlay: `1280x800@90 PyroWave 8-bit`, `4:4:4 -> 4:2:0`.
- Encoder on the M4 Pro, 152 two-second reports: GPU compute 0.83 to 1.32 ms per frame, median 0.98.
  Encode step p50 about 2.3 ms; p99 median 4.7 ms, worst 21.8 ms (one report).
- The app built on macOS 26 opens and runs on macOS 27.2; Screen Recording and Accessibility granted.
- Wi-Fi: 184 Mbit/s requested, loss up to 11% in a window, adaptive bitrate settled at 46 to 86 Mbit/s.
  Mac send drops 0.
- Deck overlay (owner): received 23 to 75 fps, floating; host 8.1 ms, decode 2.6 ms, display 0.6 ms,
  lost 0, skipped 4.2%, rtt 12 ms. The screen was mostly still (host: median 1 new frame/s, 27 repeats/s,
  the game not running), so these fps say nothing about a game.
- Virtual DualSense refused (no entitlement), as expected. Input injector ready (`CgEvent`); the web
  console says keyboard and mouse work. Not tried: pointer from the Deck, colours not yet reported.
- The login agent restarted the **stock** host once after a permission prompt, because Start at Login
  was still on (product item 12).

**The stream over the cable, 2026-12-01** (README section D; first proof of the whole idea). Gadget
`up --functions ncm` at 10 Gbit/s, Mac 10.77.90.2, patched host d958863, stock client added by address,
The game in its world on the virtual display. Level: device-verified for a 6-minute session.
- Path: host log `handshake complete — streaming peer=10.77.90.1`.
- Deck overlay (photo): `1280×800@90 · PyroWave 8-bit · 4:4:4→4:2:0`, received 85 fps, decoded 86,
  presented 85, 156.1 Mb/s, target 184 (auto); host 9.9 ms (min 5.4, max 18.3), decode 1.9 ms,
  display 4.5 ms; lost 0.0%, skipped 0.0%, rtt 2.8 ms; audio buffer 23 ms, a/v +35 ms.
- Host log: in the game world 77 to 86 new frames/s, typical 82 to 85. Bitrate held at 184 Mbit/s the whole
  session, no backoff; egress 172 Mbit/s; loss 0.00% in every one-minute report; Mac send drops 0.
  The same evening over Wi-Fi: loss up to 11%, bitrate 46 to 86 Mbit/s.
- Encoder with the game running: GPU compute median 0.98 ms (max 1.88). Wait for the bitstream: p50 median
  2.0 ms, p99 median 5.4 ms, worst 19.6 ms. The spikes are not explained.
- Owner: picture and frame rate clearly more stable than Wi-Fi HEVC; picture quality not clearly better.
- No sound on the Deck: the host captured and sent audio (peak about -14 dB, 6000 packets per 30 s); the
  client's stream was playing into the Deck's speaker sink, which was muted at 0% volume. Not a fault.
- After an unplug and replug the same `up` gave the lease again with 0 reconnects, nothing retyped.
- **Not proven in this run** (proven later, see below): the firewall code. `usb0` was still in the trusted zone from the manual command
  (`"opened": false`); needs a Deck restart. Controller input was not part of this run.
- **Pointer from the Deck works** (owner, same session): input from the stock client moves the Mac's
  pointer through the patched host's injector. So mouse and keyboard can go over the stream; which
  Deck control drove it (touchscreen or trackpad) is not recorded.
- **Quality ceiling:** 184 Mbit/s is the stock client's maximum for an 8-bit 4:2:0 session (2.0 bits per
  pixel, `BPP_MAX`; its settings show 344 Mbit/s, the same 2.0 for the 4:4:4 HDR it asks for). Patch 10
  (0df45d3, device-verified, see below) lets `PUNKTFUNK_PYROWAVE_BPP` in `host.env` go to 4.0. The link
  carried 1000 Mbit/s in test 3. The patched host refuses 4:4:4, 10-bit and HDR for PyroWave (patch 6).

**Quality override in Game Mode, 2026-12-01** (round 1: patches 10 and 11 in a local build). Host is
`~/Applications/deckwire-next`, built on this Mac from the series at 45cf69c and ad-hoc signed, because
CI `deckwire mac-host` was cancelled three times with no steps (GitHub: no hosted macOS arm64 runner).
So patches 10 and 11 have no CI run yet. Client is the stock Flatpak, started from Steam in Game Mode.

- **Patch 10 works: device-verified.** Log: "PyroWave quality from PUNKTFUNK_PYROWAVE_BPP, not the
  client's pyrowave_bpp=4.0 client_bpp=Some(2.0)", `resolved_kbps=368640`. Sent: 345 Mbit/s.
- `peer=10.77.90.1`, 84 to 85 new fps, loss 0.00%, `send_dropped_total=0`. Format still 8-bit 4:2:0 BT.709.
- Encoder GPU 1.28 ms per frame. Wait p99 about 6 ms, worst seen 7.3 ms in the lines read.
- **Firewall code proven** after a Deck restart: "usb0 moved to the trusted zone (was no zone)",
  `"opened": true`, DHCP lease given, no manual command.
- **Gadget as a system service works:** `sudo systemd-run --unit=deckwire-gadget ... up --functions ncm`
  kept the link through the switch from Desktop to Game Mode (item 14).
- **Sound works in Game Mode** (owner). The silence before was the muted speaker in Desktop Mode.
- **Controller does not work, as expected.** Over the stream the Deck sends it (`controller uplink`,
  no loss) but the host cannot make the virtual pad: "needs the HID virtual device entitlement". Over
  USB the gadget ran with `ncm` only. Sticks and buttons over USB with trackpads left to Steam: not built.
- **Shared controller mode works: device-verified** (6fc3fdb, later the same evening). `up --functions
  ncm,dualsense --shared` as a systemd unit in Game Mode: "controller shared with Steam", 250 reports/s,
  macOS lists "DualSense Edge Wireless Controller" (DualSense profile), owner played the game with sticks
  and buttons, client's "Forward controllers" off. Not checked one by one: trackpad pointer, STEAM and
  QAM, rumble, motion. Found there: items 15 and 16.
- **Patch 13 (capture interval) works: device-verified.** Host `~/Applications/deckwire-13` (13 patches,
  local build, ad-hoc). Cable session, HDR 10-bit 4:2:0: `new_fps` 89 to 90 with `repeat_fps` 0 for 28 s
  in a row, 181 encodes per 2 s. Before: 84 to 85. Loss 0.00%. Wait p99 1.1 to 1.7 ms, GPU 0.33 ms.
  The first 35 s of that session were lower (6 to 70); the owner was not yet in the game world then (not confirmed).
- **Patch 12 (4:4:4 SDR) works: device-verified.** Same host and cable, client HDR off, Full chroma on.
  Log: encoder open `bit_depth=8 chroma="4:4:4" colour="BT.709"`, `resolved_kbps=599040`, sent up to
  594 Mbit/s, loss 0.00% over two full minutes, no warnings. Owner: "this looks the best so far".
  - `new_fps` 87 to 90 for long runs, with stretches at 75 to 84 and two short dips; cause of the
    stretches not known (game load or the host).
  - **Cost on the Mac:** the BGRA to Y'CbCr pass with its CPU wait takes 0.6 ms on an idle GPU and
    3.5 to 4.6 ms with the game running (`submit_us` p50 3.6 to 4.8 ms, p99 6.8 ms). It fits the 11.1 ms
    frame but adds delay. Open: run it without the wait.
  - Deck-side decode time and presented fps at this rate: not read yet.
- **Patch 14 (no CPU wait in the 4:4:4 conversion) runs: device-verified, gain smaller than hoped.**
  Host `~/Applications/deckwire-14`, cable, 4:4:4 at 599 Mbit/s, loss 0.00%, sent 578 to 585 Mbit/s.
  - `submit_us` p50 0.23 to 0.25 ms (patch 12: 3.6 to 4.8 ms). Conversion `cpu_us` about 0.2 ms.
  - The delay moved to the GPU queue: `wait_us` p50 1.8 to 4.9 ms (patch 12: 0.6 ms), p99 7 to 9 ms.
    Typical encode total about 2.3 to 5 ms against 4.3 to 5.4 ms before. Worst cases unchanged.
  - **Busy scenes at 4:4:4 lose frames:** `new_fps` 71 to 79 while `wait_us` p50 is 7 to 8 ms and p99
    16 ms (over the 11.1 ms frame); our own GPU work is 0.9 to 1.4 ms, the rest is queueing behind the
    game. Calm scenes hold 89 to 90. Owner while playing: "it honestly felt pretty good".
  - `new_fps` 86 to 90 with the game showing 90 fps. Lower values (46 to 81) early in the session went
    away by themselves; taken as the game, not proven.
- **Why 4:4:4 waits in busy scenes (bench on the Mac, synthetic GPU load; not a Deck run):** GPU
  time-sharing with the game, not our pipeline. Conversion end to encode start is 0.1 ms. Under a
  saturating compute load the encode buffer spans 6.5 ms at 4:2:0 and 12 to 15 ms at 4:4:4 (twice the
  samples); bitrate hardly matters. No public Metal API sets GPU priority (SDK 27.2 headers checked).
  macOS Game Mode gives a full-screen game GPU priority: The game windowed or Game Mode off is untested.
  Code options gain 1 to 2 ms at most. The lever is GPU headroom in the game.
- **Development-signed host with the virtual-gamepad entitlement: built, starts; pad not yet tried.**
  Apple gives `HID Virtual Device (development)` to the account without a request; it must be ticked
  on the App ID's Capabilities tab, and the profile regenerated, or the profile lacks the key (seen).
  `~/Applications/deckwire-dev`: patch-14 binary, the owner's own bundle id, embedded development
  profile for this Mac, signed with the Apple Development certificate, entitlements from upstream's
  `packaging/macos/host.entitlements`. `punktfunk-host --version` runs (macOS accepts the signature).
  The production request (`HID Virtual Device`) is submitted. Bundle id and team id stay out of git.
- **Virtual gamepad over the stream works: device-verified (creation and data flow).** Host
  `~/Applications/deckwire-dev`, cable, 4:4:4. Log: "virtual DualSense created (IOHIDUserDevice)
  index=0 edge=false", no entitlement error, `controller uplink pad=0 … lost=0`. Gadget ran `ncm`
  only, client "Forward controllers" on. The client asked for `steamdeck`; the host fell back to a
  plain DualSense, so the four back buttons have no place to go (the host offers the Edge only on
  Linux and Windows, `native/gamepad.rs`). The owner's verdict on play: not yet given.
- **Patch 15 (Steam Deck pad gets a virtual DualSense Edge) works: device-verified.** Log:
  `gamepad="dualsenseedge"`, "virtual DualSense created (IOHIDUserDevice) index=0 edge=true", uplink
  `lost=0`. **The four back buttons work in the game** (owner bound them in the game: "working perfectly").
  Apple's GameController lists the virtual Edge with the plain DualSense's 34 buttons and no paddles
  (`gc_list`), so the game must read them another way; games that use only GameController will not see them.
- **Grants survive a rebuild with the real signature: device-verified once.** `deckwire-dev` was
  rebuilt with patch 15 and signed with the same Apple Development certificate and bundle id; macOS
  did not ask for Screen Recording or Accessibility again (owner). Item 12 is solved by this build.
- **CI is green in this repository for patches 1 to 15** (d662d73): `deckwire mac-host` run
  46744614126 (jobs native, host, gates), `deckwire mac tools` and `deckwire gadget` (unit, package,
  VM integration). First hosted macOS run since patch 9; the repository move did not break the workflows.
- **CI is green for patches 16 to 18** (fe519fd): `deckwire mac-host` run 46802004334, jobs native,
  host, gates. The run before failed in gates only: patch 16's commit subject was 76 characters,
  upstream's limit is 72. Subject shortened; code unchanged. `deckwire mac tools` green (run 46757733927).
- **Client frame hold off: kept (2 December, device-verified by feel).** `flatpak override --user
  --env=PUNKTFUNK_VRR_PACE=0 io.unom.punktfunk` on the Deck; the client process has the variable.
  Owner: "feels more direct, no stutter". No overlay number read. Undo: `--unset-env=PUNKTFUNK_VRR_PACE`.
- **Jumbo frames, read-only check (2 December):** Mac `networksetup -listValidMTURange` on the cable
  interface: 1280-1500. Deck `usb0`: maxmtu 15412; the gadget's NCM function has `max_segment_size`
  = 1514. So the Mac's limit comes from what the gadget advertises. Next: set it in the gadget, look again.
- **Jumbo frames on the cable work (2 December, device-verified).** Branch `cable-mtu` (1570f4c),
  run by hand: `deckwire-gadget up --functions ncm --mtu 7986`. The Deck's kernel took
  `max_segment_size` 8000; the Mac's valid range became 1280-7986. The Mac ignores DHCP option 26
  and stays at 1500 until `sudo ifconfig <cable if> mtu 7986` (lost on replug). Ping with
  don't-fragment, 7958 bytes: passes both ways; 7959 is refused. Punktfunk: second session starts at
  `shard_payload=7912` (was 1408). Per 2 s window at 4:4:4, about 600 Mbit/s: packets 102,000 → 18,900,
  `sock_ms` 797 → 385-440, `pace_us_p99` 11.2 → 4.3 ms, `pace_us_p50` 4.0 → 3.6 ms (the pacing clock
  now runs: 177 of 181 frames "paced"). Dropped sends 0.
- **The Mac keeps a stored cable MTU across a replug (2 December, device-verified).**
  `sudo networksetup -setMTU <cable if> 7986` once; after unplug and plug the port came back at 7986
  with no command, and 7958-byte don't-fragment pings pass both ways. With the gadget back at 1500
  (plugin panel) the Mac shows "Active MTU: 1500 (Current Setting: 7986)" and the link works: a
  stored value is harmless.
- **Mac status and lid-closed play on the device (2 December, evening).** Host with patches 1 to
  21, plugin 0.4.0 and helper `deckwire-lidawake` (b985e04) installed. Branches `patch-21`,
  `lid-awake`, `mac-status`, not merged yet.
  - **Patch 20, device-verified:** status page answers the Deck over the cable (`"patches":21`);
    no answer on the Mac's Wi-Fi address or on `127.0.0.1`. Sampler cost about 3 ms CPU per 5 s
    tick. Stream unchanged: send time p50 2.3 ms, p99 4.6 ms, zero drops.
  - **Plugin 0.4.0, device-verified:** installs over 0.3.0 (link drops about 10 s and returns),
    the "Mac" section shows the numbers (owner). Toasts: not seen yet, none was due.
  - **Helper, device-verified:** manual tests 1 to 6 and 11 pass (0 after install, hold gives 1,
    close and client kill give 0 within 1 s, 30 s ping timeout, daemon `kill -9` while held gives
    0 on restart, other user gets `refused not-allowed`). Open: reboot (7, 8), battery floor (9),
    uninstall (12).
  - **Patch 21, device-verified:** hold at session start; lid closed on battery for 11 minutes,
    no sleep, 84 to 90 new frames per second, chip 63 C, thermal nominal; stream end releases in
    0.2 s; toggle off mid-stream releases after 4 s; host `kill -9` releases at once; the toggle
    survives a host restart; cable pulled with the lid closed releases after 7.9 s; "Sleep host"
    from the Deck releases at once (whether the Mac then slept is not confirmed).
  - **Bug found on the device:** after the release with the lid already closed the Mac does **not**
    sleep (4.5 minutes awake, `SleepDisabled` 0, `AppleClamshellState` Yes). macOS does not
    re-check the lid. Earlier runs slept only because a third-party battery tool on this Mac
    issued a software sleep. Fix in work: the helper requests sleep itself when it lets go and
    the lid is closed. Lid-closed play is not safe to use before that fix is on the device.
  - **Measured:** battery 80% to 69% in about 12 minutes of play with the lid closed.
  - **Fix rounds (unit level, reviewed, not device-verified):** helper `lid-awake` cbf67cc
    requests sleep 5 s after a release when the lid is closed and the stream did not start in a
    desk setup. 239847b ran on the device on AC and did **not** request sleep: macOS reports
    `AppleClamshellCausesSleep` No once the lid is closed and the Mac is awake on AC (Yes on
    battery, Yes with the lid open, also during a stream). So the helper now samples the flag at
    power on. Installed on the Mac: 239847b. Open: `sleepnow` accepted but ignored is silent.
  - **Test trap:** a third-party battery tool on this Mac sleeps it about 30 s after the lid
    closes; lid-sleep tests must run with that tool quit.
  - **Plugin 0.5.0, device-verified:** Mac card on top of the panel (battery icon, CPU, GPU,
    heat and link bars); owner: "panel looks really good." Fixed colours, Steam's colour
    variables do not exist on this Steam build.
  - **Plugin 0.5.1, unit level:** controller modes removed from the panel, cable always network
    only, stored modes migrated on load. Not on the Deck. Planned 0.6.0: remove the inherited
    controller, mouse and Bluetooth code (about 5,200 lines), keep the USB identity.
  - **Built overnight on 3 December (reviewed, CI green, not on a device):** helper 344a7e7
    (follow-up after an accepted `sleepnow`, one retry, then a fault); host patch 22 (lid-closed
    switch in the menu bar panel, mac-host run 46988216513); plugin 0.6.0 (controller, mouse and
    Bluetooth code removed, -7,891 lines, USB identity pinned by a test, gadget run 46989588317
    with 30 kernel tests). Patches 20 and 21 passed CI for the first time (run 46984231621).
  - **Device-verified on 3 December, evening (host patches 23 to 25, helper v2 a75d703):**
    - Host build `app-25` installed (patches 1 to 25, helper inside the app). Status page shows
      `"patches":25`.
    - Update from the menu bar: the macOS password dialog appears in the signed host on
      macOS 27 (`env -i` form works). v1 helper stopped, set `disablesleep 0`, v2 started.
      Installed file equals the one in the app.
    - Helper on demand: launchd starts it at the first stream; `power on` at hold; `power off`
      when the stream ends; `idle exit after 30s`, exit code 0; socket stays.
    - Lid closed about 20 s during a stream: stream kept running, no sleep event.
    - "Remove helper…": file, plist, launchd job and `/var/run/deckwire` gone, setting off,
      `SleepDisabled 0`. Fresh install from the switch: socket `srw-------` owned by the
      user, `/var/run/deckwire` 755, `/Library/PrivilegedHelperTools` keeps `drwxr-xr-t`.
    - During a stream the panel shows no Update or Remove (by design). The installer's own
      refusal (exit 75) was not reached on the device; unit and install tests only.
    - Reboot: `SleepDisabled 0`, socket and folder back, helper ran once at load and left
      after 30 s.
    - Patch 25: Deck with the default gamepad setting asks `steamdeck`, host serves an Xbox
      Elite (`045E:0B05`). Back buttons and rumble work in the game (owner).
    - Not run: Cancel in the password dialog (owner gave no report), wrong password, battery
      floor, desk check, launchd test with `LIDAWAKE_REQUIRE_LAUNCHD=1` on the Mac.
    - Plugin 0.6.1: on the Deck since 14:56 (folder birth time). One folder, name "Deckwire",
      USB-C icon, one entry in Decky (owner), `usb0` up at MTU 7986, status page reachable.
      The uninstall-then-install path for the rename was not observed.
  - **Device-verified on 3 December, afternoon (helper 344a7e7, patch 22, plugin 0.6.0):**
    - Helper lid-sleep fix, a battery charge-limit tool quit. On AC: stream end 14:14:09, `lid closed: requesting
      sleep` 14:14:14, `Clamshell Sleep` 14:14:14. On battery: stream end 14:19:57, request
      14:20:02, `Software Sleep` 14:20:07 (pid of a short-lived process, taken to be our
      `pmset sleepnow`; not proven by name). No second request, no fault. Streams were short
      (20 s and 76 s).
    - Patch 22: host started with no new permission prompt; menu switch off and on (confirm
      box) logged as two settings updates; hold taken at the next stream, status page
      `"state":"on"`. Flaw: the status page still says `"patches":21` (constant not raised).
    - Plugin 0.6.0 installed over 0.5.0: cable back by itself, the Mac did not ask "Allow
      accessory", one network service as before, Mac MTU 7986 kept, gadget 054c:0df2 bcdDevice
      0x0100 with only `ncm.usb0`, unit shows `down --keep-plugin --only-pid $MAINPID`,
      `cable.env` unchanged. No stream run on 0.6.0 yet when this was written.
    - `patch-22`, `lid-awake`, `plugin-060` merged to `main`.
  - **4:4:4 frame dips, measured on 3 December (patch 23 counters, device):** in a busy place at
    4:4:4 the Mac's GPU is at 93%; `new_fps` median 83 to 87 with 10 to 37% of 2 s windows under
    80. `replaced` 0: our loop loses nothing. About 70% of the missed refreshes are `idle` (nothing
    new on the virtual display), the rest had no callback. Our encode is about 1.0 ms of GPU per
    frame at 4:4:4 (0.25 ms at 4:2:0), the conversion 0.1 to 0.2 ms. BPP 3 (450 Mbit/s) against
    BPP 4 in the same place: no gain (median 87 both). A 4:2:0 run held 89 to 90, but in another
    place at 69% GPU, so that comparison is not clean. The owner rejects 4:2:0 (picture clearly
    worse). Open: GPU headroom from the game side (target under about 80%), not yet tried.
  - **Seen:** after a cable pull the Deck client probes the host over Wi-Fi every 10 s (no
    session, no hold); one short dark wake of the Mac followed. For 8 s the host sent jumbo
    packets on the Wi-Fi path ("Message too long"), then the session ended.
- **Plugin 0.3.0 runs on the Deck (2 December, device-verified):** "Large packets" switch on wrote
  `--mtu 7986` to `cable.env`; `usb0` and the Mac's cable port both at 7986 with no hand step.
  "Check the cable" showed "Link works (0.71 ms). Large packets work (7986)." (owner's photo). Streams
  after it start at `shard_payload=7912`; the host had not been restarted, so the first one did too.
  Not run: test list items 21, 22 and 24 (switch off again, mode change keeps it, Mac set back to 1500).
- **Lid closed on battery works with `sudo pmset -a disablesleep 1` (2 December, device-verified,
  one short run).** Same session went on through closing the lid; owner saw no slowdown. Log, last
  minute: `new_fps` mostly 87-90, encoder wait p50 4.7 ms, dropped sends 0, no thermal or
  performance warning in `pmset -g therm`, energy mode 0 (automatic). Not measured: battery drain,
  heat over a long session. The setting is system-wide and stays until set back to 0.
- **Patch 19 (first session starts jumbo): device-verified 2 December.** Host restarted, one stream:
  `wire MTU: session starts at the jumbo shard — this connection's MTU discovery reached the jumbo
  size before the session began … shard_payload=7912 live_udp_mtu=7958`; bringup `welcome+45` (was
  +7), total 532 ms. Dropped sends 0, `pace_us_p50` about 1.7-2.3 ms. macOS asked for no grant again.
  Unit-tested (23 `wire_mtu` tests); CI for the 19-patch series follows this push.
- **`PUNKTFUNK_DELIVERY=burst` with jumbo: kept (2 December, device-verified).** In `host.env` on the
  Mac. All frames "immediate"; `pace_us_p50` 3.6 → 2.2 ms, p99 about 4.2 ms; `new_fps` 87-90; dropped
  sends 0. Against the start of the day: typical send time 4.0 → 2.2 ms, worst 1% 11.2 → 4.2 ms.
- **macOS Game Mode off: no difference (2 December, measured).** Two sessions off (about 6 min)
  against three on (about 11 min), same preset: `new_fps` median 88 vs 88-89, windows under 85 fps
  29-37% vs 23-43%, encoder wait p50 4.5-4.7 ms vs 4.3-5.1 ms, p99 6.4-7.2 vs 7.1-7.5 ms. So Game
  Mode is not what makes the encoder wait. The pad not reacting at first was a one-time lag (owner);
  it worked in the next session.
- **Decky plugin 0.2.0 runs on the Deck (2 December, device-verified, partly):** installed from
  `deckwire.zip` in Decky developer mode. Take-over: after "Restart the cable" the unit has
  `ConditionPathExists=…/plugins/deckwire/plugin.json` and `down --only-pid`. Switch off: unit
  inactive and disabled, no process, no gadget in configfs, no `usb0`, firewall zone undone, UDC
  "not attached". Switch on: link, lease and firewall back; a stream played over the cable. "Deck as
  Controller" untouched. Not run: boot, sleep, dock, shared mode from the panel, update, uninstall.
- **Patch 16 (pad choice on macOS): device-verified 2 December.** Client set to "DualSense": back
  buttons work in the game (owner). Before that: unit-tested, built, CI-run.
- **A virtual Xbox Elite can carry four paddles in GameController: measured on the Mac** with a signed
  probe (`phase0/test5-elite`, output in `~/deckwire-phase0/elite-probe.txt`). Six variants; only
  045E:0B05 v0408 with the 39-byte report gave `paddleButton1…4` present and 4 of 4 reacting. The
  host's current Elite (0B22, 16 bytes) and the 20-byte forms gave 0 of 4. The gapped button layout
  is right in all.
- **Patch 17 (macOS Xbox Elite with paddles): built, installed, checked on the Mac; not on the Deck.**
  Signed probe with the host's own descriptor (variant 8): paddle slots present, 4 of 4 react, View
  arrives as AC Back, rumble reaches the pad (35 output reports). Default Xbox pad 0B13 (variant 7):
  10 of 10 buttons, Options ok. Mapping R4, R5, L4, L5 to `paddleButton1…4`. Still to show: the Deck's
  real back buttons through a stream with the client set to "Xbox Elite".
- **Patch 17 runs on the Deck (2 December, device-verified):** host log `honoring client gamepad
  request gamepad="xboxelite"`, `virtual Xbox pad created identity=045E:0B05`; in the game the four back
  buttons bind and rumble works (owner). The client's picker has no Xbox Elite entry; the type is set
  by a client preset "Cable Elite" with `"gamepad":"xboxelite"` in `client-presets.json`, written
  with the client closed. The client accepted it.
- **Where the host's 4 ms "pace" goes (from the Mac's host log of 1 to 2 December, not in git):** over
  200 two-second windows at 4:4:4 with 560 to 599 Mbit/s sent: about 101,400 packets per window (563 per
  frame), 7.6 µs per packet in the socket call, 774 ms of each 2 s spent sending, `pace_us` p50 4.0 ms;
  193 of 200 windows sent "immediate", not paced. So the time is the packet count, not a pacing delay.
  Ideas and tests: `docs/research-notes/improvements.md`. Nothing from that list is applied yet.
- **Boot service installed and running: device-verified as "installs and starts"** (135e98c).
  `deckwire-cable` enabled and active, code root-owned in `/var/lib/deckwire/app`, flags in
  `/etc/deckwire/cable.env`, the manual unit stopped, link and lease back with no replug. **Not yet
  checked:** start at boot, charging, dock, sleep and wake, a SteamOS update.
- "Cable" preset written by hand to the client's `client-presets.json`; not yet shown to load.
- **Seen once, cause unknown:** the first plug-in stayed in USB state `default` (attached, not set up)
  with no Mac prompt. A replug fixed it.
- **Seen, cause unknown:** the host logs "client connected" from the Deck every 10 s during the stream.
- Picture (owner): clearly better than before; still not fully sharp. 4:2:0 colour is the likely cause.
- **Patch 11 (HDR) runs: device-verified as "negotiates and streams", colour not right yet** (round 2,
  same build). Log: `bit_depth: 10, hdr: true`, encoder open `colour="BT.2020 PQ"`, "sent HDR10 static
  metadata", virtual display `hdr=true`, `resolved_kbps=423935`, loss 0.00%. Encoder GPU 0.45 to 0.84 ms.
  - Owner: **colours look a bit washed out**; no colour fringes on text. Cause open: SDR game shown
    inside an HDR desktop, or a fault in the patch's colour path. Not yet told apart.
  - Later, same day: the owner turned on HDR output in the game with an addon; the picture "looks better
    now". So the flat look came from an SDR game inside an HDR desktop. The colour path has still not
    been checked against a known HDR reference.
  - New frames from the Mac: median 56 fps, best 84 over the first 100 s (includes menus). Deck's
    Steam overlay showed 70 to 85 fps. Round 1 held 84 to 85. Neither round reached 90; cause open.

## Found on the real hardware: the product must handle these

Each item stopped or misled a manual run. A user of the finished plugin must never hit them by hand.
Add to this list as soon as a workaround is typed into a console.

| # | Found | What happened | What the product must do | State |
|---|---|---|---|---|
| 1 | 2026-11-30, test 3 | USB device mode (BIOS "USB Dual Role Device") was off, although Deck as Controller had been used over USB before. `up` refused to start. Fixed by `sdcd --drd on` and a restart. | Check the mode on every start. If off, say so in the panel, offer the switch and the restart, and confirm it after the restart. Keep the `AmdSetup` backup somewhere that survives a reboot (the default `/tmp/deckwire` does not). | built 2026-12-01 (a89bc39): `deckwire-gadget usb-mode`, the `up` error gives the console command, backup in the Decky settings folder. Unit-tested. Not run on a Deck; the panel's first-run flow is not done |
| 2 | 2026-11-30, test 3 | SteamOS's firewall (firewalld rules in `nft`, input chain ends in `reject ... admin-prohibited`) rejected the Mac's DHCP DISCOVER on `usb0`. The Mac stayed on a 169.254 address with "no server". It would also block any port the Deck listens on over the cable. CI did not catch it: the test VMs have no firewall. Manual workaround: `firewall-cmd --zone=trusted --change-interface=usb0` (runtime only). | Open the cable interface in the firewall when the link comes up and undo it on `down` and restore. Detect a rejected DHCP request and report it instead of waiting. Add a firewall to the real-kernel CI tests. | built 2026-12-01 (a89bc39): `firewall.py` opens the interface on link-up and undoes it on stop, `down`, restore and after a crash; `status` warns when no DHCP request arrives in 20 s. CI-run: 3 real-kernel tests with firewalld pass. Not run on a Deck |
| 3 | 2026-11-30, test 3 | After changing the gadget's speed with the cable left in, the Mac did not enumerate the new gadget once out of three times: Deck `host: default`, kernel `dwc3: wait for SETUP phase timed out`. Unplug and replug fixed it. | After binding, wait for `configured`; if it does not come, force a disconnect and reconnect from the Deck side, then tell the user to replug only if that fails. | built 2026-12-01 (a89bc39): soft reconnect from the Deck after 45 s, then 15 s, at most twice, with a hint to click Allow first. Unit-tested only (the simulated controller cannot do it). **Timings are guesses:** what the Deck sees while macOS shows its prompt is unknown |
| 4 | 2026-11-30, test 3 | macOS asked "Allow accessory to connect?" for the first gadget and again when the network function was added. Unanswered, nothing enumerates. | Keep one fixed function set and identity so macOS asks once. Say in the setup guide that the prompt comes and must be allowed. | not done |
| 5 | 2026-11-30, test 3 | Three of the owner's four USB-C cables carry only USB 2 (480 Mbit/s), measured with a USB 3 SSD. They look the same as the good one. | Show the negotiated link speed in the panel and warn when it is 480 Mbit/s. Say in the guide how to check a cable. | built 2026-12-01 (a89bc39): warning in `status`, the state data and the panel. Unit-tested. Not run on a Deck |
| 6 | 2026-11-30, test 3 | `mac_usb_check.sh` read macOS's `USBSpeed` with the wrong numbering and would have called a 480 Mbit/s link SuperSpeed. | Fixed: it prints all three speed fields and trusts the bit rate. | fixed, 363ddf8 |
| 7 | 2026-11-30, test 3 | SteamOS has no `tcpdump`. | Diagnostics must use only what SteamOS ships (Python, `ss`, `nft`, `nstat`). `deck_dhcp_debug.py` does. | done for this tool |
| 8 | 2026-11-30, test 1 | With the stock client the Deck presented about 60 of 87 received frames for most of a minute (skipped 20% to 64%), then 82 to 85 in other readings. | Find the cause before judging smoothness; check the Deck's refresh setting and the client's present mode. | not investigated |
| 9 | 2026-12-01, test 3 | One USB device cannot be both on macOS: as `054c:0df2` the controller works and the mouse is ignored; as `1d6b:0104` the mouse works and there is no controller. | Decide the input split before Phase 3. Candidates: Sony identity for the controller and Punktfunk's own mouse from the trackpads (needs the patched host to accept it and a grab that leaves the trackpads to the client); or a Mac-side helper that turns DualSense touchpad data into pointer events; or another controller identity macOS accepts beside a mouse. | open; design decision |
| 10 | 2026-12-01, test 4 | `archive.ubuntu.com` and `security.ubuntu.com` time out from the owner's network (Mac and Deck). The distrobox setup failed with "Unable to locate package tzdata". `de.archive.ubuntu.com` works. | Nothing the user installs may need a compiler or a package mirror on the Deck: ship built binaries. For the test kit: create the container with a `--pre-init-hooks` line that switches the mirror. | worked around by hand; README not updated |
| 11 | 2026-12-01, test 4 | `sudo deck_snapshot.sh` (test 3) left `~/deckwire-phase0` owned by root, so test 4 could not write there as `deck`. Test 4 ran in `~/deckwire-test4`. | Anything run as root must hand its files and folders back to the user. | fixed in `deck_snapshot.sh` (not re-run on the Deck); the existing folder still needs `sudo chown deck ~/deckwire-phase0` |
| 12 | 2026-12-01, section C | With the stock host's Start at Login still on, "Quit & Reopen" after a permission grant started the stock app, not the patched one. Nothing on screen shows which copy runs. | The product's host must not share the stock app's bundle id and login agent, or must take the agent over and say so. Show the build (PyroWave yes or no) in the UI. | open |
| 13 | 2026-12-01, section D | With the cable up and the Deck's Wi-Fi also on, the client's settings say "PyroWave needs a wired link; this device is on Wi-Fi". The stream still ran over the cable at the full rate. In the pinned source the text is a warning only (`pyrowave.rs` `link_shortfall`, used for captions); it does not change the rate. | The client must see the cable as its link: make the cable the route the client reports, or turn Wi-Fi off while the cable is up. Check what the client reports with Wi-Fi off. | open; cosmetic so far |
| 14 | 2026-12-01, round 1 | `deckwire-gadget up` stays in the foreground of Konsole. Switching to Game Mode ends the desktop session and takes the gadget down. Workaround: start it with `sudo systemd-run`. | The gadget must run as a system service, not in a user's terminal, and survive the Desktop/Game Mode switch. | boot service device-verified (135e98c); the plugin now drives that unit instead of running its own daemon (plugin-panel, unit-tested only) |
| 15 | 2026-12-01, shared controller | With cable and Wi-Fi both up, a reconnect from the client's host list went to the Mac over Wi-Fi (`peer=` was the Deck's Wi-Fi address, loss up to 15.9%, rate cut to about 150 Mbit/s). The cable was healthy the whole time. Nothing on screen says which path is in use. | The product must pin the stream to the cable address (10.77.90.2) and show the path; never fall back to Wi-Fi without saying so. | open |
| 16 | 2026-12-01, shared controller | With "Forward controllers" off (needed for the shared controller mode) the client's own pad shortcuts are gone: no statistics overlay, no leave chord. | The product needs its own way to reach the client's overlay and to leave the stream (Steam Input key bindings, or the plugin). | open |
| 17 | 2026-12-02 | Jumbo frames need two hand steps: `--mtu 7986` on the gadget (not in the panel) and `sudo ifconfig <cable if> mtu 7986` on the Mac after every plug; the Mac ignores DHCP option 26. | The panel offers the MTU; the Mac side sets its cable MTU by itself (host app or a one-time `networksetup -setMTU`), or the product documents the one-time step. |
| 18 | 2026-12-02 | Playing with the MacBook's lid closed on battery needs `sudo pmset -a disablesleep 1` by hand, and `0` afterwards; forgetting the second leaves the Mac awake in a bag. | A host option "stay awake with the lid closed while a client streams": on at session start, off at session end, host quit and crash. Needs a privileged helper. **Done, device level, 3 December:** patches 21, 22, 24 and helper v2; installed from the menu bar switch, no terminal. |
| 19 | 2026-12-02 | The lid-awake helper is installed with `sudo ./install.sh` in a terminal. The owner accepts that for testing only. | The host installs the helper itself: first toggle-on shows the warning and the macOS password dialog. No terminal step anywhere in the product. |
| 20 | 2026-12-02 | After lid-closed play ends with the lid still closed, the Mac stays awake: macOS does not re-check the lid when `disablesleep` goes back to 0. | The helper requests sleep itself on every release when the lid is closed and no external screen is attached. |
| 21 | 2026-12-03 | The owner's stream settings live in a hand-edited `~/.config/punktfunk/host.env`: `PUNKTFUNK_PYROWAVE_BPP=4` (about 600 Mbit/s at 4:4:4) and `PUNKTFUNK_DELIVERY=burst`. A new user has neither. | The host defaults to these on a cable session without a file. A visible quality choice, if ever needed, belongs in the client's bitrate setting or the web console. **Done, device level, 3 December (CI green at 0422f7a):** host patch 26 (cable defaults; a cable session needs both cable addresses and a /30 on the Mac's interface) and patch 27 (the web console's "PyroWave quality override" field, saved in `host-settings.json`). Device, build of 49f9c8d (/30 rule, empty Automatic field, no USB 2 cap), one run each: Automatic gives `bpp_from="cable default"`, burst, 599040 kbps at 90 Hz (399360 at 60 Hz), no loss; a saved 2.0 gives `bpp_from="setting"`, 299520 kbps; Reset removes the key. Installed now: build of 0422f7a (queued-save fix in the field, two log changes); that build started clean, no stream check yet. Not on a device: the /30 rule against a look-alike LAN, the start line for an old saved value, the queued-save fix. |
| 22 | 2026-12-03 | USB 2 cable (device, one cable, one run each). The Mac labels the cable interface `100baseTX`, link rate 100 Mbps (`2500Base-T` with a USB 3 cable). At 1280x800@90 4:4:4 and bpp 4 the stream starts at 599040 kbps, loses packets, then cycles between about 280 and 400 Mbit/s every 30 s. Run 1: the link-health line says `unrecovered=0` over 60 s. Run 2 (a second USB 2 session): `unrecovered_run=1` once, at the start. | No USB 2 handling in the host: the adaptive bitrate brings the rate down and nearly all loss is repaired. A host cap at 300 Mbit/s was built and dropped: the number came from one cable, the label lookup read 0 in the first real session, and the patch should stay small. For a calm USB 2 stream, save 2.0 in the console's "PyroWave quality override" (about 300 Mbit/s at 90 Hz). | open; no cap |
| 23 | 2026-12-03 | The Deck client's settings show PyroWave quality as about 300 Mbit/s (its own 2.0 bits per pixel at 1280x800@90 4:4:4) while a cable session runs at 4.0, about 600 Mbit/s. The caption is client text (`pf-client-core`, `pyrowave_quality_lines`); the host cannot change it. | The real value is in the host log (`session quality and delivery chosen`) and in the web console's live bitrate; after patch 27 it follows the host's "PyroWave quality override". The product must show one true number, in the plugin or a patched client caption. | open; client text unchanged |
| 24 | 2026-12-03 | Raw cable speed, USB 3 cable (10 Gbit/s link), no stream, Python socket test, one run of 6 to 8 s each: TCP Mac to Deck 5.6 Gbit/s, Deck to Mac 6.8 Gbit/s; UDP Mac to Deck with 7900-byte datagrams: 0.00% loss at 1, 2 and 3 Gbit/s, 0.56% at 4.9 Gbit/s unpaced. | None needed. The cable is not the limit for higher resolutions; the encoder and the Deck's decoder are unmeasured there. |
| 25 | 2026-12-03 | Game VSync on the virtual display (60 Hz mode): the host got exactly 30 new frames per second; with VSync off and a 60 fps limit, normal. Cause not proven. | Say it in the README: use a frame limit, not VSync. Done. |

## Where the CI evidence lives

Runs from 2 December 2026 on: this repository's Actions tab, branch `main`. The runs below are in the
old repository.

| Workflow | What it checks | First fully green run |
|---|---|---|
| `deckwire mac tools` | Phase 0 Mac tools, Metal bench, cross-decode on Linux | 46172020532 (earlier repository, not public here) |
| `deckwire mac-host` | Patch series, native build, smoke test, app bundle, loopback session | 46173271862 (earlier repository, not public here) |
| `deckwire gadget` | Plugin unit tests on Python 3.11 to 3.14, panel build and zip, 59 real-kernel tests | 46176594321 (earlier repository, not public here) |

`test_replug_gets_the_same_lease` failed once, in run 46177164175. Cause found on 2026-12-01: a product
race. The lease was reset when the 0.5 s poll noticed the link come up, which could be after a fast client
was already acknowledged. Fixed in a89bc39 (reset on link down). Not yet confirmed by repeated runs.
`test_systemd_networkd_gets_the_lease` failed in runs 46522158999 and 46536784322 on the exact log text
"T1 expires in 11h 59min"; the check now accepts about 12 h (cb876bc) and passed in run 46538500130.
The text networkd really printed in the failing runs was not captured. The `deckwire mac tools` run
46522159038 failed because GitHub gave its macOS jobs no runner; the re-run passed.
