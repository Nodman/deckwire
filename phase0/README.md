# Phase 0: the first hardware tests

Five small tests that decided whether the idea would hold, before and while the product was
built. They ran between 29 November and 2 December 2026 on a MacBook Pro (M4 Pro, macOS 27.2) and
a Steam Deck OLED. The scripts stay because they are useful for a new Mac, a new Deck or a new
cable.

- Results in detail: [`docs/test-ledger.md`](../docs/test-ledger.md), "Phase 0 results".
- The original step-by-step run book, with every prompt and fallback:
  [`docs/phase0-runbook.md`](../docs/phase0-runbook.md).
- CI (`deckwire mac tools`) builds and runs the Mac tools on a hosted macOS VM on every change
  here. A VM has no lid, no gadget and no real GPU; its numbers are not results.

## What they decided

| Test | Question | Result | Decision |
|---|---|---|---|
| 1 | Does a macOS virtual display really run at 90 Hz? | The display does: 90.00 Hz. Capture 75 frames/s in the probe, 82 to 91 received on the Deck. 120 Hz could not be requested. (30 Nov) | Stream Punktfunk's virtual display at 90 Hz. Host patch 13 later raised the host's own rate from 84–85 to 89–90 new frames per second. |
| 2 | Does the Mac keep streaming with the lid closed and no real display? | Yes, with `pmset disablesleep`: 16.7 minutes, no sleep, virtual display online, thermal pressure nominal. (30 Nov) | Lid-closed play is possible without a dummy plug. It needs a root helper: [`mac-host/lidawake/`](../mac-host/lidawake/). |
| 3 | Can one USB gadget carry network and controller, and how fast? | The port runs as a device at 10 Gbit/s. Network works; UDP clean at 1000 Mbit/s both ways. macOS takes one device as a controller or as a mouse, not both. Power not measured. (1 Dec) | The cable carries the network only. Pad and mouse go over the stream. |
| 4 | Does the Metal PyroWave encoder produce streams the Deck decodes, and how fast is it? | Yes. With a game running: median 1.20 ms, slowest 1% 2.07 ms per frame at 150 Mbit/s. The Deck's GPU decodes all five bitrates at the Vulkan reference quality. (29 Nov, 1 Dec) | The encoder backend in `mac-host/` stands. |
| 5 | Can a virtual Xbox Elite show its four paddles to Apple's GameController? | Only as `045E:0B05` with the 39-byte report. (2 Dec) | Host patches 17 and 25. See [`test5-elite/README.md`](test5-elite/README.md). |

## Files

| Path | Runs on | What |
|---|---|---|
| `test1-display/display_probe.swift` | Mac | Lists displays; measures the real vsync rate and what ScreenCaptureKit delivers |
| `test1-display/ci_virtual_display.m` | Mac | Makes one virtual display so the probe can be tried without Punktfunk |
| `test2-lid/lid_closed_test.sh` | Mac | Sets `disablesleep` after you type yes, logs while the lid is closed, always restores |
| `test3-gadget/mac_usb_check.sh`, `gc_list.swift` | Mac | What macOS sees of the gadget: link speed, HID, network, game controllers |
| `test3-gadget/nettest.py` | Mac + Deck | TCP and UDP throughput, loss and jitter, each direction |
| `test3-gadget/deck_snapshot.sh`, `deck_power_log.sh`, `deck_dhcp_debug.py` | Deck | Gadget and network state, battery log, DHCP traffic without `tcpdump` |
| `test4-pyrowave/mac/` | Mac | Metal encode bench: PWV1 files, self-decode PSNR, per-frame and GPU timing |
| `test4-pyrowave/deck/build_pyrowave.sh` | Deck (distrobox) | Builds upstream's Vulkan encode and decode tools at the pinned commit |
| `test4-pyrowave/gen_frames.py`, `pwv1_tool.py` | Mac + Deck | Test clip; structure check, PSNR, snapshot, Metal against Vulkan comparison |
| `test5-elite/` | Mac | The Xbox Elite probe (needs a signing identity and a profile) |
| `ci/check.py` | CI | Assertions on the tools' output |

## Running them

From the repository root. The Mac needs the Xcode Command Line Tools; the Deck needs a sudo
password (`passwd`) and Desktop Mode. Results go to `~/deckwire-phase0/` on each machine.

```sh
scripts/fetch-upstream.sh        # test 4 compiles .upstream/pyrowave/metal
swiftc -O -target arm64-apple-macos14 phase0/test1-display/display_probe.swift -o phase0/test1-display/display_probe
swiftc -O -target arm64-apple-macos14 phase0/test3-gadget/gc_list.swift -o phase0/test3-gadget/gc_list
phase0/test4-pyrowave/mac/build.sh
```

Build with `swiftc` and that target; script mode (`swift file.swift`) fails.

### Test 1: display

Start a stream to the Deck at 1280×800, 90 Hz, with a game drawing on the virtual display.

```sh
phase0/test1-display/display_probe all --json ~/deckwire-phase0/test1/stream-90.json
```

- `capture` and `all` need Screen Recording for the terminal app.
- Pass: the virtual display's CADisplayLink is at 89 Hz or more, capture gives 88 complete
  frames per second or more, and the Deck's overlay shows 88 received or more for a minute.

**Reading CADisplayLink.** The probe prints a callback rate and a link rate. They can differ:
on a hosted VM a 90 Hz virtual display beside a 60 Hz main display gave a link rate of 90 Hz
and callbacks at 60. If the probe prints its NOTE, take the link rate, and write both down. On
the test Mac the note appeared only for the built-in panel.

### Test 2: lid

```sh
sudo phase0/test2-lid/lid_closed_test.sh
```

- With a stream running, on the charger, on a hard surface. Read the plan it prints, type `yes`,
  close the lid for 15 minutes, watch the Deck, open the lid.
- It restores the setting on every exit it can catch. Check afterwards:
  `pmset -g | grep SleepDisabled` shows 0. If not: `sudo pmset -a disablesleep 0`.
- Pass: no sleep, the virtual display online in every sample, the picture kept updating.

The product does this with the helper now. The script is for a Mac the helper has not run on.

### Test 3: gadget

The original matrix used controller and mouse functions that plugin 0.6.0 removed. To repeat it
as it was, check out commit `7a065a1` and follow the run book. What still runs on the current
tree is the network part:

```sh
# Deck, Desktop Mode (not while the plugin's cable is on)
sudo deck-plugin/bin/deckwire-gadget up
python3 phase0/test3-gadget/nettest.py server
# Mac
phase0/test3-gadget/mac_usb_check.sh cable --deck-ip 10.77.90.1
python3 phase0/test3-gadget/nettest.py client 10.77.90.1 --client-name mac --server-name deck
```

- `mac_usb_check.sh` prints the link speed. 480 Mbit/s means a USB 2 cable.
- Pass limit used: UDP from Mac to Deck clean (under 0.1% loss) at 300 Mbit/s or more.

### Test 4: PyroWave round trip

Mac half:

```sh
python3 phase0/test4-pyrowave/gen_frames.py -o ~/deckwire-phase0/test4/clip.y4m --sha256
phase0/test4-pyrowave/mac/pw_metal_bench ~/deckwire-phase0/test4/clip.y4m --out ~/deckwire-phase0/test4/metal --label run
python3 phase0/test4-pyrowave/pwv1_tool.py inspect ~/deckwire-phase0/test4/metal/metal_150mbps.pwv1 --budget 208332 --deep
```

- Clip hash for the defaults: `93f2a025464cd08d656a42bf4ce6419a438312fff4ffbb8e44131a55756a5e5c`.
- Run the bench once with a game running. That run decides: at most 5 ms in the `total ms` p99
  column, `paced` row, 150 Mbit/s. On an idle GPU the encoder was slower (p99 about 6 ms).

Deck half, in a distrobox (SteamOS has no compiler):

```sh
distrobox create --name pwbuild --image docker.io/library/ubuntu:24.04
distrobox enter pwbuild
sudo apt-get update && sudo apt-get install -y build-essential cmake ninja-build git python3 mesa-vulkan-drivers libvulkan1 vulkan-tools
phase0/test4-pyrowave/deck/build_pyrowave.sh ~/deckwire-phase0/pyrowave-build
```

Copy the Mac's `metal` folder to the Deck, make the same clip there (same hash), then:

```sh
python3 phase0/test4-pyrowave/pwv1_tool.py compare --source ~/deckwire-phase0/test4/clip.y4m \
    --metal ~/deckwire-phase0/test4/metal --bin ~/deckwire-phase0/pyrowave-build/build \
    --out ~/deckwire-phase0/test4/compare
```

- Pass: every bitrate decodes, and the weighted PSNR is no more than 0.5 dB below upstream's
  Vulkan encode of the same clip.

### Test 5: Xbox Elite paddles

See [`test5-elite/README.md`](test5-elite/README.md).
