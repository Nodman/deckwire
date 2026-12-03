# Status

What is verified, and how. State of 4 December 2026: host patches 1 to 27 on Punktfunk 0.48.0,
lid-awake helper version 2, Deck plugin 0.6.1.

- **device**: seen on the test machines, a MacBook Pro (M4 Pro, macOS 27.2) and a Steam Deck OLED
  (SteamOS 3.9.5, BIOS F7G0114). One Mac, one Deck. Many facts come from a single run.
- **CI**: built and run on GitHub's hosted machines: a macOS 26 VM with a paravirtual GPU, or a
  Linux VM with a real kernel and a simulated USB controller. Timings from there mean nothing.
- **unit**: tests with fakes only.
- **not tested**: written, never run where it matters.

The full dated history, with logs and numbers, is in [`docs/test-ledger.md`](docs/test-ledger.md).

## Cable and plugin

| Fact | Level | Date |
|---|---|---|
| The Deck's port runs as a USB device at 10 Gbit/s | device | 1 Dec |
| The Mac gets 10.77.90.2 by DHCP with no setup; the plugin opens the Deck's firewall itself | device | 1 Dec |
| Unplug and replug: the same address again, nothing retyped | device | 1 Dec |
| The cable service keeps the link through the Desktop / Game Mode switch | device | 1 Dec |
| Panel switch on and off; off leaves no process, gadget, address or firewall change | device | 2 Dec |
| Large packets (MTU 7986) from the panel; the Mac keeps its stored MTU across a replug | device | 2 Dec |
| "Check the cable" reports the link and the large-packet path | device | 2 Dec |
| Mac card in the panel: battery, CPU, GPU, heat, link | device | 2 Dec |
| Update to 0.6.0: the cable comes back by itself, macOS does not ask "Allow accessory" again | device | 3 Dec |
| 0.6.1 installed: one entry "Deckwire", link at MTU 7986, Mac status reachable | device | 3 Dec |
| The evening's host tests of 3 December streamed over this cable; not recorded as a plugin test | device | 3 Dec |
| Unit tests (Python 3.11 to 3.14), panel build, zip, 30 real-kernel tests of the gadget and network | CI | 3 Dec |
| Reconnect from the Deck when the Mac does not enumerate the gadget (timings are guesses); USB 2 warning in the panel | unit | |
| USB mode switch from the panel (the test Deck was switched from a console) | not tested | |
| Start with the Deck, sleep and wake, a dock, uninstall, an update with the same zip, toasts during a stream | not tested | |
| The one-time step from 0.6.0 to 0.6.1 (uninstall, then install) | not tested | |
| Steam Deck LCD, or a BIOS other than F7G0114 | not tested | |

## Stream and codec

| Fact | Level | Date |
|---|---|---|
| A virtual 1280×800 display really runs at 90 Hz on macOS 27 | device | 30 Nov |
| The Metal encoder's streams decode on the Deck's GPU at the reference quality, five bitrates (file decode) | device | 1 Dec |
| Live PyroWave stream, 1280×800 at 90 Hz, to the stock Flatpak client over the cable | device | 1 Dec |
| 4:4:4, 8-bit SDR at 599 Mbit/s with 0.00% loss (patches 12, 14) | device | 1 Dec |
| 89 to 90 new frames per second in calm scenes (patch 13) | device | 1 Dec |
| HDR, 10-bit 4:2:0 (patch 11): negotiates and streams. Colours not checked against a reference | device, partly | 1 Dec |
| Sound in Game Mode; the Mac's pointer moves from the Deck | device | 1 Dec |
| Large packets from the first session after a host start (patch 19) | device | 2 Dec |
| Mac status page answers on the cable only, not on Wi-Fi or localhost (patch 20) | device | 2 Dec |
| Series 1 to 27 applies, builds, passes tests, lint and Punktfunk's own gates; app bundle built | CI | 3 Dec |
| Loopback session on the hosted Mac: virtual display, capture, encoder, reference client (60 Hz) | CI | |
| Cable address in the mDNS advert (patch 9) | unit | |
| Other Macs, other macOS versions, higher resolutions | not tested | |

## Controller

| Fact | Level | Date |
|---|---|---|
| A Deck gets a virtual Xbox Elite (`045E:0B05`); back buttons and rumble work in the game (patch 25) | device | 3 Dec |
| Apple's GameController sees all four paddles of that pad (signed probe on the Mac, `phase0/test5-elite`) | device (Mac only) | 2 Dec |
| DualSense Edge identity: back buttons work in a game that reads the pad itself; GameController lists no paddles | device | 2 Dec |
| The virtual pad needs a build signed with Apple's HID Virtual Device entitlement; an ad-hoc build has no pad | device | 1 Dec |
| Gyro and touchpad through the DualSense Edge identity | not tested | |

## Lid-closed play and the helper

| Fact | Level | Date |
|---|---|---|
| The host holds the helper while a session runs; released 0.2 s after the stream ends | device | 2 Dec |
| Also released on: switch off mid-stream (4 s), host killed (at once), cable pulled (7.9 s) | device | 2 Dec |
| Lid closed on battery for 11 minutes: no sleep, 84 to 90 new frames per second, thermal state nominal | device | 2 Dec |
| The Mac sleeps 5 to 10 s after a lid-closed stream ends, on power and on battery | device | 3 Dec |
| Switch in the menu bar with a warning before it turns on (patch 22) | device | 3 Dec |
| The host installs, updates and removes helper version 2 after the macOS password dialog (patch 24) | device | 3 Dec |
| The helper starts on demand and exits after 30 s idle; after a reboot `SleepDisabled` is 0 | device | 3 Dec |
| Helper test suite (unit, end to end with a fake `pmset`, install, launchd) | CI | 3 Dec |
| Cancel or a wrong password in the dialog; battery floor (5%); thermal stop; the desk check (external display) | not tested | |
| Installer refusing during a stream (exit 75) | unit | |
| "Sleep host" from the Deck: the hold is released; whether the Mac then slept is not confirmed | device, partly | 2 Dec |

## Quality settings

| Fact | Level | Date |
|---|---|---|
| Cable session with nothing configured: 4.0 bits per pixel, burst delivery, 599 Mbit/s at 90 Hz, 399 at 60 Hz, no loss (patch 26) | device, one run each | 3 Dec |
| Web console "PyroWave quality override" 2.0 gives 300 Mbit/s; Reset returns to automatic (patch 27) | device, one run | 3 Dec |
| The last build (two log changes and a save fix in that field) started clean; no stream on it yet | device, partly | 3 Dec |
| The rule that only a /30 on the Mac's interface counts as the cable, against a look-alike LAN | not tested on a device | |
| USB 2 cable: starts at 599 Mbit/s, loses packets, then moves between about 280 and 400 Mbit/s. No cap in the host | device, one cable | 3 Dec |

## Measurements

All on the test machines. Read them as "what happened here".

| What | Value | Date |
|---|---|---|
| Encoder GPU time per frame on the Mac | about 1.0 ms at 4:4:4, 0.25 ms at 4:2:0 | 3 Dec |
| Decoder GPU time per frame on the Deck (file decode) | about 0.5 ms | 1 Dec |
| Host send time per frame, large packets and burst | typical 2.2 ms, worst 1% 4.2 ms (before: 4.0 and 11.2 ms) | 2 Dec |
| Stream start, connect to first frame on the wire | 532 ms and 377 ms, one run each | 2 and 3 Dec |
| Raw cable (USB 3, no stream) | TCP 5.6 Gbit/s to the Deck, 6.8 back; UDP to the Deck without loss up to 3 Gbit/s | 3 Dec |
| Battery of the Mac, lid-closed play | 80% to 69% in about 12 minutes | 2 Dec |
| Busy scene at 4:4:4, Mac GPU at 93% | median 83 to 87 new frames per second; 10 to 37% of 2 s windows under 80 | 3 Dec |
| macOS Game Mode on or off | no difference | 2 Dec |
| Game VSync on the virtual display (60 Hz mode) | exactly 30 new frames per second; cause not proven | 3 Dec |

## Open

- **Frame dips at 4:4:4 under GPU load.** The frames are missing before the encoder; our loop
  drops none. The lever is GPU headroom in the game. Not yet measured with a frame limit at 90 Hz.
- **Stream path.** With the Deck's Wi-Fi on, a reconnect from the client's host list once went
  over Wi-Fi while the cable was up. Nothing pins the stream to the cable address yet.
- **Client captions.** The client shows "about 300 Mbit/s" for PyroWave quality and may say the
  device is on Wi-Fi. Both are client text; the host sends what the tables above say.
- **No installer for the Mac.** The host is built and signed by hand. An ad-hoc build shares the
  stock app's bundle id and login agent; see [`mac-host/README.md`](mac-host/README.md).
- **No stream start on plug-in.** The stream is started from the Punktfunk client by hand.
- **HDR colours** are not checked against a reference.
- **Seen, cause unknown:** once the first plug-in stayed un-enumerated until a replug; the host
  logs "client connected" from the Deck every 10 s during a stream; on 30 November the Deck
  showed far fewer frames than it received for most of a minute (stock host).
