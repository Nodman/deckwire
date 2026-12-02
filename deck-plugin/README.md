# deckwire Deck plugin

> **Fork of [Deck as Controller](https://github.com/jmedina21/deck-as-controller) 0.6.8 by jmedina21,
> at commit `95ac7b9` (`95ac7b91f32f240f198140e6eb48dec9b093c340`), MIT licence.**
> Upstream's `LICENSE` and copyright notice are kept unchanged in this folder; the changes are under
> the same licence. What changed is listed below.

A [Decky Loader](https://decky.xyz) plugin that makes the Steam Deck one end of a single USB-C cable to
an Apple Silicon Mac: the Deck's port becomes one composite USB device with

- a **CDC-NCM network** interface, with the Mac's address handed out by a built-in DHCP server;
- the **DualSense** controller that Deck as Controller already presents;
- a **mouse and keyboard** on one HID interface, with the **trackpads usable as a mouse**.

**Since 0.2.0 the plugin is the control panel of the cable service.** The cable runs as the
system unit `deckwire-cable.service`; the panel turns it on and off, sets the mode and shows its
real state. Nothing runs while the cable is off. See [The panel and the cable service](#the-panel-and-the-cable-service).
Levels: the unit and the gadget are device-verified (run by hand, `scripts/deckwire-service.py`);
the plugin is unit-tested and type-checked, the real-kernel test for the unit is written. 0.4.0
runs on the owner's Deck; the 0.5.0 Mac card has only been rendered in a browser so far. Test list: [Panel test list](#panel-test-list).

Quick links: [Panel](#the-panel-and-the-cable-service) · [Install](#installing-on-a-deck) · [Which mode for which step](#which-mode-for-which-step)
· [Starting and leaving a stream](#starting-and-leaving-a-stream) · [CLI](#cli-bindeckwire-gadget)

## The panel and the cable service

One engine: `deckwire-cable.service` runs `deckwire-gadget up $DECKWIRE_UP_ARGS` from a
root-owned copy of `bin/` and `py_modules/` in `/var/lib/deckwire/app`; the arguments are in
`/etc/deckwire/cable.env`. The plugin's backend (`main.py`, root through Decky's `root` flag)
only starts, stops, enables and reads it (`py_modules/sdcd/service.py`). The cable never runs
inside Decky, so it survives a Decky reload and the Desktop/Game Mode switch.

The unit stops with `down --keep-plugin --only-pid $MAINPID`. systemd runs that also after `up`
has exited on its own (for example, refused because a console `up` owns the cable); with
`--only-pid` it then stops nobody else's cable and only cleans up what is free.

| Panel | What it does to the system |
|---|---|
| **Cable to the Mac** on | Writes the unit, the config (if missing) and the code copy when they differ, then `systemctl start`. Refused, with the reason, while USB mode is off, another gadget holds the port, or a cable started outside the plugin runs. |
| **Cable to the Mac** off | `systemctl disable --now`, then checks: no process of ours, no gadget, no lock, no firewall record (zone undone), no NetworkManager file, no status file. The DHCP server lives in the process, so it is gone with it. Remains of a crash are removed with `deckwire-gadget down`. Anything left is listed with a **Clean up** button. |
| **Start with the Deck** | Saved in `cable.env` (`DECKWIRE_START_WITH_DECK`). The unit is enabled only while the cable is on **and** this is on; the panel says so ("Starts with the Deck only while the switch above is on"). Off means off: a switched-off cable stays off after a restart. Default off. |
| **Controller** | **Network only (controller over the stream)**, default: `--functions ncm`; the Punktfunk client forwards the pad as a virtual DualSense Edge (host with the HID virtual device entitlement). **USB controller shared with Steam**: `--functions ncm,dualsense --shared`, the fallback for a host without it. Changing it while on restarts the cable (asks first). |
| **Keep the back buttons for Steam** | Shared mode only: adds `--mask l4,r4,l5,r5`. |
| **Large packets** | Adds `--mtu 7986` (see [Large packets](#large-packets)). Works with every mode: a mode pick keeps it, the switch keeps the mode. Changing it while on restarts the cable (asks first). Default off. |
| **Details** | A button under the switch, closed by default. Opens: cable plugged in or not, USB speed, Mac address leased, firewall opened, the active MTU (with Large packets on; a warning if the kernel kept another), the controller mode the running process really got (`/proc/<pid>/cmdline`), Mbit/s on the cable (both ways) and received on Wi-Fi, and **Check the cable**. |
| **Check the cable** | In Details, while on. On click only: pings the Mac's leased address with don't-fragment, first at 1500 (shows the round trip), then at the active MTU if Large packets is on. Says in words what failed, e.g. "Large packets do not pass" when the Mac lost its MTU setting. A Mac firewall in stealth mode (off by default) drops pings: the check then says "No answer" even if the link works. |
| Warnings | The daemon's hints from `/run/deckwire/link.json` ("Allow accessory", "replug", USB 2 cable, no DHCP request), why a start fails (last journal line), Deck as Controller or another gadget on the port, a cable started by hand or by the old `deckwire-gadget.service` (with a **Stop it** button), and "Wi-Fi busy, cable idle" while a cable is up (STATUS item 15). New warnings also come as toasts while the panel is closed. |
| Mac card | First in the panel while the cable is set up by the Mac. Battery icon with percent and time left, CPU, GPU and heat bars, the link bar, a lid-closed play badge ([The Mac card](#the-mac-card)). One quiet line instead when the status can't be read. Toasts for low Mac battery, heat and lid-closed play, also while the panel is closed. |
| **Update waiting** | The running cable uses older code than the plugin. **Restart the cable** brings the copy up to date. A running unit's files are never changed. |

Everything shown is read from `systemctl show`, `/proc`, sysfs and `/run/deckwire`, never from
what the panel last asked for. The panel polls every 2 s, only while it is open.

### Large packets

The switch runs the cable at MTU 7986 instead of 1500: fewer, bigger packets. Device-verified
2 December 2026.

- **One-time setup on the Mac.** The Mac ignores the MTU in DHCP (option 26). Find the cable's
  interface: the one with address 10.77.90.2 (`ifconfig | grep -B4 10.77.90.2`, e.g. `en7`).
  Then run `sudo networksetup -setMTU <cable interface> 7986`. macOS keeps it across replugs.
- **Measured** (Punktfunk; it sends jumbo shards from the second session on): send time p50
  4.0 → 2.2 ms (with `PUNKTFUNK_DELIVERY=burst` on the host), p99 11.2 → 4.2 ms, no loss.
- **Switch off, Mac still at 7986:** harmless. The Mac falls back to 1500 by itself.

### Mac status

Needs the patched host with patch 20 (`mac-host/`); an older host shows "not available".

- **Source:** `GET http://<Mac address>:47970/deckwire/v1/status`, a read-only JSON answer.
  The address is the one the Mac leased on the cable. Code: `py_modules/sdcd/macstatus.py`.
- **When:** only while the Mac holds the lease. Panel open: at most every 2 s. Panel closed:
  every 10 s. Timeout 1 s. Cable off or no lease: no request.
- **Toasts, once per crossing:** Mac battery at 30% and 10% while on battery (again after 5
  points up, or after plugging in); "The Mac is hot and may slow down" (again after the heat is
  back to normal); lid-closed play refused or stopping, with the reason; "The Mac went silent
  after: …" when the Mac stops answering right after a stop.
- A value the Mac can't read shows "n/a".

### The Mac card

Top of the panel, above the cable switch, so one look after ⋯ gives the Mac's state. Code:
`src/card.tsx` (drawing), `src/levels.ts` (levels and texts, tested by `pnpm test:ui`).

| Part | Shows | Colours |
|---|---|---|
| Battery | Own SVG in the Deck's style: outline, nub, fill by charge, a bolt while charging. Percent, then "2 h 10 min left", "Charging", "On power" or "On battery". | Fill: white normal and on power; green charging; yellow at 30% or less on battery; red at 10% or less on battery (the toast thresholds). |
| CPU, GPU | Percent and a thin bar. | Green under 70%, yellow 70 to 89%, red 90% and up. |
| Heat | Chip °C and a bar from 30 to 105 °C. | From the Mac's thermal state: green nominal, yellow fair, red serious or critical. |
| Link | ↓ received and ↑ sent Mbit/s on the cable, the negotiated USB speed, a bar of the busier direction against that speed. | Blue; yellow when the link is USB 2 (under 5 Gbit/s). |
| Lid badge | Only when the setting is on and the state is not "off": "Lid-closed play" (green), "refused" (yellow), "stopping" (red), "no helper" (grey); the reason in a line below. | |

- One quiet line instead of the card: "waiting for the Mac to take its address", or "not
  available: the host is not running or too old". Nothing when the cable is off or not set up.
- Rates come from `/sys/class/net/<cable>/statistics/{rx,tx}_bytes`, read on each panel poll
  only (every 2 s, panel open). The full scale is the USB signalling rate (10 Gbit/s): a 600 Mbit/s
  stream fills about 6% of the bar.
- No animation, no timers besides the 2 s poll. Colours are written as `var(--gpColor-…, fallback)`.
  The Deck's Steam build (2 December 2026) defines none of these variables in its CSS, so the
  fixed fallbacks are what shows. Steam draws its own battery icon in JS; its colours per state are
  not checked yet, so the battery colours above are this plugin's choice.
- Render it outside Steam: `node tests/ui/harness/render.mjs out.html` (six states), then open
  the file or screenshot it with a headless browser.

**Taking over an install by `scripts/deckwire-service.py`:** the panel shows it as it is (on,
started at boot, its mode, "update waiting" if its copy is older). Nothing is stopped or rewritten
until a click; the first start or restart from the panel writes the plugin's unit.

**Decky hooks** (checked in decky-loader `main` at a1bb3f7, `backend/decky_loader/`):

| Event | Decky calls | The plugin |
|---|---|---|
| Load, Decky start | `_main` | Restores the cable after an update (below); updates the files of a unit that is stopped **and** not enabled (at boot Decky can load before systemd starts an enabled unit); starts nothing else. |
| Decky reload or restart, plugin disabled | `_unload` | Leaves the cable alone. |
| Update (store, or a zip named `deckwire.zip`) | `_unload`, `_uninstall`, deletes the folder, installs, `_main` | `_uninstall` stops and disables the cable, notes its state in `/run/deckwire/handover.json` and removes the unit, the copy and `/etc/deckwire`. The new version's `_main` reads the note (if under 2 minutes old) and starts the cable again with the same mode and boot setting. **The link drops once per update.** |
| Uninstall | `_unload`, `_uninstall`, deletes the folder | As above; nothing is started again. Only the note in `/run` stays, gone at the next boot. |

Limits Decky sets:

- `_unload` and `_uninstall` together get 5 s, then SIGKILL. `_uninstall` keeps to 4 s. If the
  unit has not stopped by then, it is already disabled and keeps stopping; its files stay in
  place (on a real uninstall they stay, inert: disabled, and the start condition fails).
- Decky can't tell an update from an uninstall; hence the note in `/run`.
  So an uninstall followed by a new install within 2 minutes counts as an update: the cable comes
  back as it was.
- Decky sends the uninstall flag and SIGTERM close together; if the flag comes late, `_uninstall`
  is skipped. Guard: the unit has `ConditionPathExists=<plugin folder>/plugin.json`, so after an
  uninstall it never starts again, even if it is still enabled. A cable running at that moment
  runs until it is turned off or the Deck restarts.
- A zip with another file name is unpacked over the old folder with `_unload` only. The plugin
  then shows **Update waiting** while the cable runs.

**Removed from the panel** (the code stays where the CLI, the service or the hardware test kit
use it):

| Removed | Why |
|---|---|
| Bluetooth connection, pairing, device list, controller type | The product is a cable. |
| Taking the whole controller ("grab"), **Use as controller**, hold ⋯ to release | The pad goes over the stream; the fallback shares it with Steam. Still in the CLI (`up --grab`). |
| Trackpad mouse, its options, "Type on the computer" | macOS ignores the mouse beside the controller identity (STATUS item 9); the Punktfunk client sends the trackpad as a mouse. |
| USB speed, identity, "Give the computer an address" | Fixed: fastest speed, Sony identity, DHCP always on. CLI only. |
| Screen off, the blanker, Keep the Deck awake | The Deck is the display, and Steam sees the Deck's input in both modes. |
| The old daemon supervision, `--restore` at load (restarted bluetoothd) | The plugin runs no cable of its own. |

## What differs from upstream

| Area | Upstream 0.6.8 | deckwire |
|---|---|---|
| Identity | Plugin "Deck as Controller", gadget `deck_as_controller`, `/run/sd-controller*`, `/run/sdcd-debug` | Plugin "deckwire", gadget `deckwire`, `/run/deckwire-bt*`, `/run/deckwire-debug`, own sleep-timer backup key and Decky component name. Both plugins can be installed side by side; don't run both at once (deckwire refuses to bind while upstream's gadget holds the port). One deckwire process owns the cable at a time (`/run/deckwire/owner.json`): the plugin and `deckwire-gadget` refuse to start, and clean-up leaves the gadget alone, while the other is running. |
| USB gadget | One HID function `hid.usb0`, `/dev/hidg0` assumed, `max_speed` high-speed | Composite: `ncm.usb0`, `hid.dualsense`, `hid.mousekbd`, any subset; speed and identity selectable; `/dev/hidgN` resolved per function; generic teardown (`py_modules/sdcd/gadget.py`) |
| Network | none | NCM interface kept away from NetworkManager, fixed address, single-lease DHCP server in pure Python (`net.py`, `dhcp.py`, `wired.py`) |
| Trackpads | DualSense touchpad only | Also a mouse: right pad pointer, left pad scroll, clicks as buttons; switch at runtime with ⋯ + R1 or in the panel (`pointer.py`, `mousekbd.py`) |
| Keyboard | none | Keyboard reports (modifiers + 6 keys, LED output report read back); "Type on the computer" box in the panel |
| CLI | none | `bin/deckwire-gadget up/down/status` for Desktop Mode, without Decky |
| Default connection | Bluetooth | USB cable (Bluetooth mode still works as upstream) |
| Deck screen while connected | Blanked by default (`screen_off` on: the Deck is only a controller) | Left on by default (`screen_off` off: the Deck is the display). The option and the short-⋯ toggle remain |
| Taking the controller | As soon as a host connects | Option `controller_grab`: "When the computer connects" (default, as upstream) or "Manually" (the cable carries network, mouse and keyboard until **Use as controller** is switched on in the panel). Over the cable, holding ⋯ 2 s gives the controller back to Steam **and keeps the cable up**; the panel switch takes it again. Option `controller_access` "shared": Steam keeps the controller and the plugin reads sticks and buttons beside it ([details](#sharing-the-controller-with-steam)) |
| Panel | Bluetooth controller settings | The cable service's control panel ([details](#the-panel-and-the-cable-service)); "About" shows the version only (upstream's update check asks jmedina21's releases, so it is left out) |
| Removed from the copy | | `.github/` (upstream's release workflow and issue templates), `docs/` (demo video), build output |

Unchanged on purpose: the USB-mode (DRD) switch and all its checks and UEFI-variable backup
(`usb.py` above the gadget part is byte-for-byte upstream), the controller grab and its release on
unplug, exit and crash (`--restore` at plugin load), the **hold ⋯ for 2 s** escape (over the cable it now keeps the cable up, see the table), the DualSense
encoding, rumble, haptics and every Bluetooth path. No new UEFI offsets were added.

## Layout

| Path | What |
|---|---|
| `main.py` | Decky backend: the panel's calls, toasts for new warnings |
| `py_modules/sdcd/service.py` | The cable unit: install, start, stop, boot, mode, off check, update and uninstall |
| `py_modules/sdcd/daemon.py` | The controller daemon (system Python, root), run by `up --shared` or `--grab`. Wired mode wiring is in `_start_usb`, `_usb_loop`, `_read_deck` |
| `py_modules/sdcd/gadget.py` | Composite gadget builder (configfs), UDC helpers, MAC derivation. All paths injectable |
| `py_modules/sdcd/mousekbd.py` | Mouse/keyboard report descriptor, report encoders, writer, LED reader, US-layout typing |
| `py_modules/sdcd/pointer.py` | Trackpad-as-mouse logic, mode router and toggle chord. Pure, no I/O |
| `py_modules/sdcd/net.py` | Address and NetworkManager handling of the NCM interface |
| `py_modules/sdcd/dhcp.py` | DHCP packet build/parse, single-lease server logic, socket service |
| `py_modules/sdcd/macstatus.py` | The Mac's status over the cable: fetch, parse, toast edges, cache |
| `py_modules/sdcd/wired.py` | Gadget + network + DHCP as one unit, status, state file; shared by the daemon and the CLI |
| `py_modules/sdcd/options.py` | Options, defaults and which ones apply live / at restart / at next start |
| `bin/deckwire-gadget` | Standalone CLI |
| `src/` | Panel (TypeScript/React) |
| `scripts/deckwire-service.py` | The boot service without the plugin |
| `tests/` | pytest suite (fake configfs, HID descriptor parser) |

## The USB gadget

One gadget (`/sys/kernel/config/usb_gadget/deckwire`), one configuration `c.1`, built when wired mode
starts and kept until it stops. Rebuilding it re-enumerates the device and drops the network, so
nothing that changes while connected touches it: the trackpad mode and mouse settings are handled
in userspace. Function set, speed and identity are saved when changed and apply at the next start.

| Function | configfs | What |
|---|---|---|
| `dualsense` | `functions/hid.dualsense` | Upstream's DualSense USB HID: report 0x01 in (64 bytes), 0x02 out, feature reports 0x05 (calibration), 0x09 (pairing info) and 0x20 (firmware info) preloaded via `GADGET_HID_WRITE_GET_REPORT` (Linux 6.12+) **right after binding**, by `deckwire-gadget up` as well as the plugin: a host asks for them while enumerating, and f_hid answers an ID nobody loaded with zeros after 2.5 s, which Linux's hid-playstation rejects (seen with dummy_hcd before this was fixed). `report_length` 64, 1 ms interval. Interface 0, as upstream. |
| `mousekbd` | `functions/hid.mousekbd` | Report 0x10 mouse (10 bytes: 5 buttons, 16-bit X/Y, 16-bit wheel, 16-bit AC Pan), report 0x11 keyboard (9 bytes: modifiers, reserved, 6 keys), output report 0x11 LEDs (2 bytes). The IDs avoid every DualSense report ID (0x01 in, 0x02 out, ...): under the Sony identity this interface has the DualSense's VID/PID too, so a driver that opens all of its interfaces can't mistake mouse reports for controller input, and its rumble reports are never read as LEDs. `report_length` 10, 1 ms. `no_out_endpoint` 1 where the kernel has it, so LEDs arrive as SET_REPORT on endpoint 0 (one endpoint saved); without it the interface simply gets an OUT endpoint. Both paths reach `read()`. |
| `ncm` | `functions/ncm.usb0` | CDC-NCM. `host_addr` (the Mac's end) and `dev_addr` (the Deck's) derived from the Deck's DMI serial number: SHA-256 of `deckwire:ncm:<role>:<serial>`, first 6 bytes, locally administered unicast. Stable across boots, so the Mac keeps one network service. |

- **Identity** (`usb_identity`): `sony` uses the profile's DualSense / DualSense Edge VID:PID and strings
  (as upstream); `neutral` uses `1d6b:0104` (Linux Foundation, Multifunction Composite Gadget). Neutral
  exists to test whether macOS rejects "DualSense + network + extra HID"; with it, games and Steam
  will probably not treat the controller as a DualSense.
  **Found on a Linux host:** under the Sony identity, Linux's `hid-playstation` claims *every* HID
  interface of a 054c:0ce6/0df2 device, fails on the mouse/keyboard one (it is no DualSense), and
  `hid-generic` then leaves it alone: **on a Linux host the trackpad mouse and the keyboard do nothing
  with the Sony identity**; with `neutral` they work. What macOS does with that interface is unknown
  and is now the first mouse item on the [device checklist](#device-test-checklist).
- **Function set** (`usb_functions`): any subset of `ncm,dualsense,mousekbd`; `dualsense` alone builds
  what upstream builds (plus `max_speed` from the speed option; choose `high-speed` for an exact
  match).
- **Speed** (`usb_speed`): `super-speed-plus` (default), `super-speed`, `high-speed`, written to
  `max_speed`. The plugin also writes a matching `bcdUSB`, but the kernel (composite.c) replaces it
  with what the link really is: on a SuperSpeed-capable controller (dwc3, dummy_hcd) the host sees
  0x0320 at SuperSpeed and 0x0210 at high speed (checked with dummy_hcd).
  **The Deck's dwc3 trains at SuperSpeed in device mode:** 5 and 10 Gbit/s on the owner's Deck
  (30 November 2026, read on the Mac, with a 10 Gbit/s cable). The status shows `current_speed`
  (what was negotiated) and `maximum_speed` (what the controller claims) from
  `/sys/class/udc/<udc>/`.
  **Slow link warning:** when the host has configured the gadget at `high-speed` or slower although
  SuperSpeed or faster was asked for and the controller can do it, `speed_warning` says "The link is
  USB 2 (480 Mbit/s); the cable is probably USB 2 only." Three of the owner's four USB-C cables
  gave 480 Mbit/s. The panel and `deckwire-gadget status` show it.
- **Enumeration watch** (found on the Deck: once in three tries the Mac never enumerated the gadget,
  the UDC stayed in `default`, dwc3 logged "wait for SETUP phase timed out", only a replug helped).
  While the gadget is bound, `poll()` reads the UDC state. If it stays `attached`, `powered` or
  `default` (a host is there but hasn't addressed the gadget):
  - after 3 s, `enumeration.hint` says to click Allow if the Mac asks "Allow accessory to
    connect?" (gone once the state moves on; not a lasting warning);
  - after 45 s the Deck writes `disconnect`, then `connect` to `/sys/class/udc/<udc>/soft_connect`
    (1 s apart). The first wait is long so a reconnect doesn't withdraw that prompt while the user
    reads it; a second reconnect follows 15 s later;
  - then it stops and `enumeration.warning` asks for a replug.
  If `connect` fails after `disconnect` worked, the port is off and a replug can't help: every poll
  tries `connect` again and `enumeration.warning` says to turn the cable off and on in the plugin.
  The count starts over once the state is `configured` or `not attached` for 5 s. `configured`,
  `addressed` (a host that deconfigured the gadget, e.g. asleep), `suspended` and `not attached`
  are never touched. Unbinding and rebinding the UDC is not used: it recreates `/dev/hidgN` and
  `usb0`. **Not verified on the Deck, timings included** (what the Deck sees while macOS shows its
  prompt is unknown); dummy_hcd can't test it (its soft-disconnect leaves the host unable to
  enumerate again).
- With `ncm` in the set the device descriptor says Miscellaneous / Common Class / IAD (0xEF/0x02/0x01),
  since NCM uses an interface association. Without it, class stays 0 as upstream.
- `/dev/hidgN` for each HID function comes from the function's `dev` attribute (major:minor) via
  `/sys/dev/char/<major:minor>/uevent`, falling back to `hidg<minor>`. Nothing assumes `hidg0`.
- Teardown walks the gadget: unbind, unlink every link in every configuration, remove configuration
  strings and configurations, every function, gadget strings, `os_desc` links, then the gadget.
- If another gadget holds the UDC (for example upstream's), binding fails with a clear message.
- f_hid allows only **four HID functions in the whole kernel** (`HIDG_MINORS`; creating a fifth fails
  with ENODEV, seen with dummy_hcd). deckwire uses two, so even a leftover Deck as Controller gadget
  (one) leaves room.

## Trackpads as a mouse

Two modes, switchable while connected without touching the gadget:

- **touchpad** (default, upstream behaviour): the pads are the DualSense touchpad.
- **mouse**: the pads drive the mouse function; the DualSense reports no touches, no pad positions
  and no touchpad click.

| Mouse mode | Does |
|---|---|
| Right pad | Moves the pointer |
| Right pad click | Left button (hold and move = drag) |
| Left pad | Scrolls (up/down and left/right) |
| Left pad click | Right button (hold it and move on the right pad = right-drag, e.g. a game camera); scrolling pauses while it's held |
| Everything else, including L4 / R4 / L5 / R5 | Still the DualSense |

With the option `mouse_back_buttons` (off by default, so the paddles stay controller buttons):
L4 / R4 are back / forward (buttons 4 / 5) and L5 / R5 the middle button, and the DualSense no
longer sees those four. Without it there is no middle button.

**Switching:** hold **⋯** and press **R1** (option `toggle_chord`: R1, L1, R3, L3, View, Menu or off),
or use the panel. The chord button is hidden from the Mac until released, the ⋯ press that made the
chord does not toggle the screen, and **holding ⋯ for 2 s still gives the controller back to Steam**. Feedback: two
haptic ticks for mouse, one for touchpad. Wired only; Bluetooth keeps upstream's ⋯ behaviour exactly.

Motion (all in `pointer.py`, defaults in `PadSettings`):

- relative motion from the change in absolute position; every touch-down re-anchors and the first
  2 reports only settle, so landing a finger never moves the pointer;
- jitter deadzone of 40 pad units (of 65536) around the anchor; slow motion still passes in steps;
- a jump over 12000 units in one report (a missed lift) re-anchors instead of flinging;
- motion is ignored for 60 ms around a pad click press or release (pressing moves the finger);
- sub-count remainders accumulate, and are dropped on lift; at the pad edge the position saturates,
  so motion just stops;
- `pointer_speed` 1.0 = the pad's width is 1024 counts (roughly an 800 CPI mouse moved 32 mm);
- `pointer_accel` 0.5 = up to +50 % gain, ramping linearly from 0.5 to 4 pad widths per second.
  Kept mild because macOS adds its own pointer acceleration;
- `scroll_speed` 1.0 = the pad's height is 16 wheel detents; each step keeps to its main axis
  (|dy| ≥ 2|dx| scrolls only vertically, and the reverse) so vertical scrolling doesn't pan;
- finger up = wheel up, finger right = pan right. macOS's default "natural scrolling" flips both,
  which feels like its own trackpad. `scroll_invert` flips them here as well.

Haptics: the click tick from upstream (`pad_haptics`) also plays for mouse clicks.

Not implemented (later): tap-to-click, momentum scrolling, a Resolution Multiplier for smooth
high-resolution scrolling (the 16-bit wheel and pan fields leave room for it), haptic ticks while
scrolling, keys mapped to controller buttons.

## USB network

- Subnet `10.77.90.0/30`: the Deck is `10.77.90.1`, the Mac `10.77.90.2`. Chosen to stay out of
  192.168/16 and 172.16/12 (home routers, hotspots, Docker's default pools) and the common 10.0.x,
  10.1.x and 10.10.x; a /30 overlaps as little as possible, and a Mac VPN that routes all of 10/8
  still loses to this directly connected, more specific route.
- NetworkManager is kept off the interface before it exists: a runtime-only file
  `/run/NetworkManager/conf.d/90-deckwire-usb.conf` with `unmanaged-devices+=mac:<dev_addr>`, then
  `nmcli general reload conf`; once the interface exists, `nmcli device set <if> managed no`. Both are
  best effort. Then `ip addr flush`, `ip addr add 10.77.90.1/30`, `ip link set up`.
  Seen with NetworkManager 1.58 (dummy_hcd VM): NetworkManager's own udev rules already mark USB
  gadget interfaces unmanaged (`DEVTYPE=gadget` → `NM_UNMANAGED=1`), so on a stock setup usb0 is
  left alone with or without deckwire; with that rule overridden, deckwire's mechanism alone keeps it
  unmanaged (and without deckwire NetworkManager takes it). Caveat: a file in
  `/etc/NetworkManager/conf.d` that sets `unmanaged-devices=` with a plain `=` replaces deckwire's
  `+=` entry (`/etc` is read after `/run`); `nmcli device set … managed no` still applies then.
- **Firewall** (`firewall.py`). Found on the Deck: SteamOS runs firewalld, whose input chain ends in
  `reject with icmpx admin-prohibited`, so the Mac's DHCP DISCOVER never reached the server. Once
  the address is set, deckwire runs `firewall-cmd --zone=trusted --change-interface=usb0` (runtime
  only; the command checked on the Deck). The whole interface is trusted: it is a cable to the
  user's own computer, and the stream needs more than DHCP. The earlier zone (or none) is written
  to `/run/deckwire/firewall.json` first; `down`, stop, a failed start and `--restore` put it back
  (`--change-interface` to the earlier zone, or `--remove-interface`), also after a crash. firewalld
  keeps the binding by name while `usb0` is gone, so this works after the gadget is removed.
  Without firewalld (not installed: exit 127; not running: exit 252) nothing is done. Any other
  failure (a timeout, a D-Bus error) is an error, not "not running": the link still comes up,
  `net.firewall.error` and `net.warning` say why, and on clean-up the record is kept for the next
  try. Output is read from its last line, since warnings on stderr come first. A record left for
  another interface is undone before a new one is written, never overwritten. If something else
  moved the interface meanwhile, deckwire leaves it.
- **No DHCP request** (`net.warning`): the link has been up for 20 s, nothing is leased and not one
  DHCP request has reached the server. That is what a rejecting firewall looks like from the Deck.
  At that moment deckwire checks the zone once per connection: `firewall-cmd --reload` drops
  runtime bindings, so if `usb0` left the trusted zone it is put back, logged, and the warning says
  so. The warning always names the firewall, and the Mac's network service settings when the zone
  is fine. The daemon rewrites `link.json` on its 2 s tick when the status changed, so `status`
  shows this time-based warning in plugin mode too.
- DHCP server (`dhcp.py`): UDP 67 on the NCM interface only (`SO_BINDTODEVICE`, plus an `IP_PKTINFO`
  check per packet). One lease, 24 h, renewal at 12 h. It sends only the subnet mask and lease times:
  **no router and no DNS server**, so the Mac keeps its own internet connection. The first client gets
  the lease; another is ignored or NAKed while it is held; the link going down (carrier lost) starts
  over. Not on carrier up: the poll runs every 0.5 s, and a fast client's lease (INIT-REBOOT) could
  be granted first and then erased. Requests for other addresses are NAKed so a Mac remembering an old address starts over
  immediately; requests naming another server are left alone.
- Clean-up: on stop the DHCP server ends, then the gadget (and with it the interface and its
  address) is removed, and only then is the firewall zone put back and the NetworkManager file
  removed and NM reloaded, so NM never
  sees a usb0 it may manage. Each process undoes only what it set up itself. Unplugging the cable keeps
  everything in place; the interface just loses carrier, and the next connect starts a new lease.

## Status

The cable's status (`WiredStack.status()`):

```json
{"gadget": {"functions": ["ncm", "dualsense", "mousekbd"], "speed": "super-speed-plus",
            "identity": "sony", "vendor_id": "054c", "product_id": "0df2",
            "host_mac": "…", "dev_mac": "…"},
 "udc": "dwc3.1.auto", "udc_state": "configured",
 "speed": "high-speed", "udc_max_speed": "super-speed-plus",
 "speed_warning": "The link is USB 2 (480 Mbit/s); the cable is probably USB 2 only. …",
 "enumeration": {"reconnects": 0, "hint": null, "warning": null},
 "net": {"ifname": "usb0", "up": true, "deck_ip": "10.77.90.1", "mac_ip": "10.77.90.2",
         "prefix": 30, "carrier": true, "operstate": "up", "leased": true, "client_mac": "…",
         "firewall": {"firewalld": "running", "zone": "trusted", "opened": true, "error": null},
         "warning": null},
 "warnings": ["The link is USB 2 (480 Mbit/s); the cable is probably USB 2 only. …"]}
```

- `warnings` collects `enumeration.hint`, `enumeration.warning`, `speed_warning` and `net.warning`; the panel shows
  each one under **USB link**.
- `net.firewall.firewalld` is `running`, `not running` or `not installed`; `opened` is true when
  deckwire moved the interface (false when it already was trusted).

The process that owns the cable (`/run/deckwire/owner.json`) writes the same status, with its
pid, to `/run/deckwire/link.json`. The panel and `deckwire-gadget status` read it from there
(`wired.link_status()`).

## CLI: `bin/deckwire-gadget`

Runs as root in **Desktop Mode** (Konsole) without Decky, with the system Python. It needs your
`deck` user's sudo password (SteamOS has none until you set one with `passwd`). The hardware test
kit calls exactly these names. If the file lost its executable bit on the way (Decky's zip install
does not keep it), run it as `sudo python3 bin/deckwire-gadget …`.

```sh
sudo bin/deckwire-gadget up [--functions ncm,dualsense,mousekbd] \
     [--speed high-speed|super-speed|super-speed-plus] [--identity sony|neutral] \
     [--net | --no-net] [--grab | --shared [--mask l4,r4,l5,r5]] [--pad-mode touchpad|mouse] \
     [--profile dualsense|dualsense_edge] [--mtu N]
sudo bin/deckwire-gadget status [--json]
sudo bin/deckwire-gadget down
sudo bin/deckwire-gadget usb-mode [status|on|off] [--backup-dir DIR]
```

- `up` builds and binds the gadget, preloads the DualSense's feature reports, and with `--net`
  (default) configures the interface and serves DHCP. It prints the status as JSON (again on every
  change), stays in the foreground until Ctrl-C, SIGTERM, SIGHUP (Konsole closed, ssh dropped) or
  `down`, and removes everything when it ends, including after a failed start. It refuses to start
  while the plugin (or another `up`) owns the cable. Exit codes: 0 ok, 1 failed, 2 bad arguments.
- Without `--grab` the Deck's controller is never touched, so `up --functions ncm --no-net` is a pure
  enumeration / link-speed test. With `--grab` it runs the full daemon (needs the system Python's
  `dbus` and `gi`, as the plugin does); hold ⋯ for 2 s to stop it.
- `--shared` also runs the full daemon, but shares the controller with Steam (see
  [Sharing the controller with Steam](#sharing-the-controller-with-steam)). ⋯ is SteamOS's
  then, so stop it with `down`. `--pad-mode` does nothing with it. `--mask l4,r4` keeps the
  named buttons from the Mac (with `--shared` only).
- `--mtu N` (1280-7986), device-verified 2 December 2026 (the panel's **Large packets** uses 7986).
  Without it nothing changes (MTU
  1500). With it, `up` writes `max_segment_size` = N + 14 to the NCM function before it is linked
  (Linux 6.8+ f_ncm; the kernel caps it at 8000 and refuses it later), sets `usb0` to MTU N, and
  sends N to the Mac as DHCP option 26 (macOS ignores it). If the kernel lacks or refuses the
  attribute, it logs one warning and the link runs at 1500. `status --json` shows `net.mtu_asked`
  and `net.mtu` (active). The Mac's MTU range then goes up to N; set it once with `networksetup`
  (see [Large packets](#large-packets)).
- **Known gap:** `up --grab` killed with SIGKILL (or by the out-of-memory killer) can't clean up: the
  Deck's controls stay away from Steam and the gadget stays bound (checked with dummy_hcd). Recover
  with `sudo bin/deckwire-gadget down` (or a plugin reload, or a reboot).
- `down` stops the cable's owner (a running `up`, or the plugin's daemon), waits until it has
  **exited**, then gives the controller back to usbhid and removes anything a crashed owner left
  behind. If the owner doesn't stop within 10 s it leaves its gadget alone and exits 1.
- `status` reads sysfs live, the owner, lease, firewall and enumeration watch from the files
  below, and prints each warning on a `WARNING:` line.
- `usb-mode on|off` is the plugin's USB mode switch from a console (Deck OLED BIOS F7G0114 only);
  restart the Deck after it. The original `AmdSetup` variable is copied once, before the first
  change, to the plugin's Decky settings dir (`~deck/homebrew/settings/deckwire/AmdSetup.original`,
  the same place the plugin uses; `/var/lib/deckwire` where there is no `/home/deck`). It used to go
  to `/tmp/deckwire`, which the needed restart deletes. `up` without USB mode names this command.

**As a boot service without the plugin:** `sudo python3 scripts/deckwire-service.py install`
writes the same unit the plugin writes (without the plugin start condition), copies `bin/` and
`py_modules/` to `/var/lib/deckwire/app` (root-owned), writes `/etc/deckwire/cable.env`
(`DECKWIRE_UP_ARGS=--functions ncm`, `DECKWIRE_START_WITH_DECK=1`), enables and starts it. Run it
again after a `git pull` to update the copy. Remove with `sudo python3
scripts/deckwire-service.py uninstall [--purge]`. With the plugin installed, use the panel
instead: it takes such an install over as it is.

Ownership: one process owns the cable at a time. It holds an exclusive `flock` on
`/run/deckwire/owner.json.lock` for its lifetime (the kernel drops it when the process dies, however
it dies); `owner.json` next to it only says who that is. Clean-up after a crash (`down`, the
plugin's `--restore`) takes the same lock, so it never removes a new owner's files.

## Which mode for which step

| Step | Where |
|---|---|
| Phase 0 test 3, the CLI (`deckwire-gadget up/status/down`), `deck_snapshot.sh`, `nettest.py` | **Desktop Mode**, Konsole, with sudo |
| Simplest first stream over the cable | **Desktop Mode**: `sudo bin/deckwire-gadget up --functions ncm`, then the desktop Punktfunk app on the Deck, connecting to the Mac at its cable address (`status` shows it once leased: 10.77.90.2) |
| Installing and using the plugin | **Gaming Mode**, from the Quick Access Menu (⋯ → Decky → deckwire). The cable keeps running in Desktop Mode. |

## Starting and leaving a stream

Network only (default):

1. In deckwire turn on **Cable to the Mac** and plug in the Mac. Click Allow on the Mac if it
   asks. The panel shows "Connected" and "10.77.90.2 given to the Mac".
2. Start the stream from the Punktfunk client, to the host at 10.77.90.2, with **Forward
   controllers** on. The Mac card's **Link** row shows the stream's Mbit/s on the cable.
3. Leave with the client's own leave chord or menu. The cable stays up until you turn it off.

USB controller shared with Steam: see [Sharing the controller with
Steam](#sharing-the-controller-with-steam) for the client settings it needs.

The rest of this section is about the CLI's `up --grab`, which the panel no longer offers.

Double input: while the plugin has the controller the Punktfunk client gets no buttons (no doubled
pad input), but **touches on the Deck's screen still reach the Mac through the Punktfunk client**. To
have all input go over the gadget only, set this Deck to view-only on the Mac host:
`punktfunk-host ctl clients` lists the paired devices with their fingerprints, then
`punktfunk-host ctl access <fingerprint> view` (presets `full | controller | view`; read from the
pinned Punktfunk source, `crates/host/punktfunk-host/src/ctl.rs`, not yet run on a Mac).

## Sharing the controller with Steam

Panel: **Controller → USB controller shared with Steam**; CLI: `up --shared`. `shared`:

| Control | Goes to |
|---|---|
| Sticks, triggers, buttons, d-pad, L4/R4/L5/R5, motion sensors | The Mac, as the USB DualSense |
| Trackpads (touch and click) | SteamOS only. Steam Input can give them to the Punktfunk client as a mouse |
| STEAM, ⋯ | SteamOS only. While either is held the Mac gets a neutral pad (Steam shortcuts) |

How: the daemon opens the controller's `hidraw` node (gamepad interface `1.2` of `28de:1205`)
beside Steam and reads the same reports Steam gets. It unbinds nothing and sends no settings
(lizard mode, IMU, watchdog stay Steam's). It writes only rumble, as a hidraw feature report.
No ⋯ chord, tap or hold, no trackpad haptics from the plugin. Stop it with the panel's switch or `down`.

Needed on the Deck, once (otherwise the Punktfunk client also sends the Deck's pad over the
stream):

1. Punktfunk client: **Settings → Controllers → Forward controllers: off**. In Punktfunk
   0.48.0 this setting (`gamepad_forwarding`) makes the client never open the pad (no SDL
   HIDAPI on the hidraw node) and send no controller to the host
   (`pf-client-core/src/settings.rs`, `gamepad/worker.rs` `on_forwarding`).
   The same in the file, with the client closed: `"gamepad_forwarding": false` in
   `~/.var/app/io.unom.punktfunk/config/punktfunk/client-gtk-settings.json`. A host-side
   alternative: the host's API takes a grants mask without the gamepad bit (`0x1FE`) for
   this client; `punktfunk-host ctl access` offers only the presets, so not from there.
2. Steam Input layout of the Punktfunk shortcut: trackpads as mouse; every other control a
   gamepad output or unbound, never a key or mouse button (those would reach the Mac through
   the client). "Gamepad with Mouse Trackpad" is such a template.

Known limits (not checked on a Deck):

- Buttons pressed while a Steam menu or the Quick Access Menu is open also reach the Mac.
  Only presses made while STEAM or ⋯ is held are hidden.
- With forwarding off, the client's pad shortcuts do nothing (it opens no pad). Its keyboard
  shortcuts and touch gestures still work; see below.

**Client functions without its pad shortcuts.** Punktfunk 0.48.0, Linux client defaults
(`pf-client-core/src/shortcuts/defaults.rs:52-62`). The client handles them itself; the last
key never reaches the Mac (`pf-presenter/src/run/shortcuts.rs:111`).

| Key | Does |
|---|---|
| Ctrl+Alt+Shift+S | Statistics overlay |
| Ctrl+Alt+Shift+O | Client menu (the ring) |
| Ctrl+Alt+Shift+D | End the stream |
| Ctrl+Alt+Shift+Q | Release mouse and keyboard |
| Ctrl+Alt+Shift+M | Mouse mode |
| Touch: three-finger tap | Statistics overlay (cycles its levels) |
| Touch: two-finger twist (30°) | Client menu |

The letter must go down after the three modifiers (a modifier never completes a chord).
Bind these to the back paddles in Steam Input, and keep the paddles from the Mac with
`up --shared --mask l4,r4,l5,r5` (panel: **Keep the back buttons for Steam**).

Phase 3 idea, not built: listen passively for a chord while Steam owns the controller, so a stream
can be entered and left without the touchscreen.

## Beside Deck as Controller

deckwire is a fork of Deck as Controller; both can be installed. Use one at a time.

- deckwire never asks to remove or disable it and never touches its files or settings.
- While deckwire's switch is off it holds nothing: no gadget, no USB port, no hidraw, no
  controller interface unbound, nothing in configfs.
- deckwire refuses to start, and says why, while Deck as Controller is in use: its USB gadget
  exists, or its daemon runs.
- `deckwire-gadget down` (also the unit's stop) leaves the Deck's controller alone while Deck as
  Controller is in use; otherwise it hands the controller back to usbhid as before.

Shared names, checked:

| Thing | Deck as Controller | deckwire | Clash? |
|---|---|---|---|
| Decky plugin name / folder / settings | "Deck as Controller" / `deck-as-controller` | "deckwire" / `deckwire` | no |
| configfs gadget | `deck_as_controller` | `deckwire` | no |
| Run files | `/run/sd-controller*`, `/run/sdcd-debug` | `/run/deckwire*`, `/run/deckwire-bt*`, `/run/deckwire-debug` | no |
| Bluetooth drop-in | its own | `deckwire-bt.conf` (only in the CLI's Bluetooth mode) | no |
| Python package in `py_modules` | `sdcd` | `sdcd` | **yes, by name.** Each Decky plugin runs in its own process with its own path, so imports don't mix. Where it mattered: a process scan for `python3 -m sdcd` would find its daemon. deckwire now counts only `deckwire-gadget` processes as its own and recognises the other by its folder. |
| USB mode (BIOS DRD) switch | same UEFI variable | same UEFI variable | Shared setting, not a clash: both see and set the same value. Each keeps its own backup. |

## Installing on a Deck

Prerequisites: [Decky Loader](https://decky.xyz) installed. Deck as Controller can stay installed
(see [Beside Deck as Controller](#beside-deck-as-controller)).

**Download (no build needed):** every push to `main` that touches the plugin runs the `deckwire
gadget` workflow (`.github/workflows/deckwire-gadget.yml`). **Actions** → **deckwire gadget** → the
latest successful run → **Artifacts** → **deckwire-plugin** (kept 90 days; needs a GitHub login).
The download is a zip that contains `deckwire.zip`: unzip it once and copy `deckwire.zip` to the
Deck, e.g. to `~/Downloads`. **Keep the file name `deckwire.zip`** (see below).

On the Deck, Gaming Mode. Menu names from the decky-loader source (`main`, a1bb3f7), not yet
followed on this Deck:

1. **⋯ → Decky (plug icon) → ⚙ → General → Other → Developer mode**: on.
2. **⚙ → Developer → Third-Party Plugins → Install Plugin from ZIP File → Browse**, pick
   `deckwire.zip`, confirm the install prompt.
3. Open **⋯ → deckwire**. The switch is off after a fresh install, and nothing runs. If the boot
   service from `scripts/deckwire-service.py` is installed, the panel shows it running: that is
   the take-over, nothing to do.
4. If the panel says USB mode is off, turn it on there (Deck OLED BIOS F7G0114; the Deck restarts).
5. Turn on **Cable to the Mac** and plug in the Mac.

Updating: install the new `deckwire.zip` the same way. Decky then removes the old version first
(`_uninstall`); the cable drops once and comes back as it was. A zip with any other name is
unpacked over the old folder instead (Decky checks the file name, not `plugin.json`): stale files
can stay, and a running cable keeps its old code until **Restart the cable**.

Uninstalling: Decky → ⚙ → Plugins → deckwire → Uninstall. The cable stops, is disabled, and the
unit, `/var/lib/deckwire` and `/etc/deckwire` are removed. Decky keeps
`~/homebrew/settings/deckwire` (the USB mode backup is there).

**Build it yourself instead:** on any machine with Node 22 and pnpm 11.0.8 (`package.json`'s
`packageManager`; `corepack enable` provides it), plus `rsync` and `zip`:
`pnpm install --frozen-lockfile && scripts/package.sh` → `out/deckwire.zip`. Or, for testing in
Desktop Mode only, copy this folder to the Deck and run `sudo python3 bin/deckwire-gadget …`.

Logs: the panel's actions in Decky's plugin log (`~/homebrew/logs/deckwire/`); the cable in
`journalctl -u deckwire-cable`. For more, `sudo touch /run/deckwire-debug`, then restart the cable.

## Verified against a real kernel (dummy_hcd)

`tests/integration/` runs the plugin's own code against a real Linux kernel: `dummy_hcd`, the
kernel's loopback USB controller, provides a device controller (where the gadget binds, as on the
Deck's dwc3) and a host controller whose bus is enumerated by the same kernel's host drivers
(usbhid, hid-playstation, hid-generic, cdc_ncm). It runs in a throwaway Arch Linux VM (stock kernel
7.2.11, systemd 262, NetworkManager 1.58, dhcpcd 10.5, Python 3.14; all pinned to the Arch Linux
Archive of 1 Nov 2026), under KVM in CI. A second dummy controller carries a stand-in for the
Deck's controller (28de:1205) so `--grab` runs too. All 59 tests pass (first green run:
[actions run 46176594321](https://github.com/Nodman/macos-on-ios-public/actions/runs/46176594321),
evidence in its `deckwire-gadget-evidence` artifact: lsusb output, status JSON, DHCP leases,
dmesg per test). What it showed:

- **Gadget:** configfs accepts every attribute in the plugin's order; it binds; for each function
  set (`dualsense`, `ncm,dualsense`, `ncm,dualsense,mousekbd`, `ncm`), identity and speed the host
  enumerates the expected VID/PID, strings, device class (0xEF/02/01 only with NCM), one IAD
  covering exactly the two NCM interfaces, interface order (DualSense 0), endpoint types, sizes and
  1 ms intervals, `no_out_endpoint` (mouse/keyboard: one IN endpoint), at high speed and SuperSpeed;
  `status`/`status --json` report the negotiated speed, functions, addresses and owner;
  `down`, SIGTERM, SIGHUP and SIGINT leave nothing behind; a second instance is refused; a build
  failing half way (UDC taken; a value configfs refuses) is undone.
- **DualSense:** Linux's hid-playstation accepts the emulation (gamepad, motion sensors, touchpad),
  reads the preloaded calibration, pairing and firmware reports byte for byte without f_hid's 2.5 s
  wait, sees buttons and sticks from the plugin's encoder, and its rumble reaches the plugin's
  rumble parser through the OUT endpoint.
- **Mouse/keyboard** (neutral identity): the descriptor parses into a 5-button mouse with wheel and
  horizontal wheel and a keyboard with LEDs; the writer's reports arrive as the right evdev events;
  Caps/Num/Scroll Lock come back through SET_REPORT with the report ID first; GET_REPORT on it is
  answered at once. Under the Sony identity Linux leaves this interface unbound (see above).
- **f_hid semantics:** one report in flight, then EAGAIN and `select()` not writable while the host
  doesn't poll; the slot frees when it polls again (the report held there, stale by then, is what
  it gets first: the writer's motion ageing can't recall it); a report or two can still go through
  right after usbhid lets go; ESHUTDOWN (not EAGAIN) while the host has the device deconfigured
  (the UDC's sysfs state still says "configured" then); meanwhile `read()` fails and `poll()` says
  readable, so the LED reader now waits instead of ending; stale motion is dropped; an owed key-up
  goes out once the host polls again and the key ends up released; a button stays pressed on the
  host after `close()` unless released first; removing the gadget with `/dev/hidgN` open is fine;
  f_hid allows four HID functions in the whole kernel.
- **Network:** `usb0` keeps its name (the host end is renamed by udev, e.g. `enu1i2`); with the host
  end in its own network namespace, dhcpcd and systemd-networkd both get 10.77.90.2/30 with no
  router (dhcpcd's lease dump: no DNS server either; lease 24 h, renewal 12 h) and renew it;
  dhcpcd gets it again after the host lets go of the
  device and takes it again (the Deck sees the link go down and up; a real cable pull can't be
  simulated: dummy_hcd's soft-disconnect leaves the host unable to enumerate again), and ping and
  `phase0/test3-gadget/nettest.py` work across the link (dummy_hcd's throughput means nothing).
  NetworkManager: see [USB network](#usb-network) for what keeps it off `usb0`, checked with a
  control case.
- **Controller grab:** `up --grab` unbinds usbhid from the controller's three interfaces, holds the
  gamepad interface through usbfs (usbhid can't bind it meanwhile), sends its settings commands,
  turns its reports into DualSense and (in mouse mode) pointer events on the host, and on SIGTERM,
  SIGHUP or a 2 s ⋯ hold gives all three interfaces back to usbhid. After SIGKILL nothing rebinds
  them until `down` (the gap above).
- **Phase 0 Deck scripts:** `deck_snapshot.sh` records the live gadget correctly (after three
  fixes: it failed with `HOME` unset, wrote report descriptors as raw bytes into its text files,
  and needed `deckwire-gadget` to be executable, which a Decky zip install doesn't keep);
  `deck_power_log.sh` runs and summarises (with a fake power-supply tree: the VM has no battery;
  it had the same `HOME` problem).

**Added since, not yet run in CI:** three firewall tests (`test_firewalld_*` in `test_it_net.py`).
The VM image now has firewalld (not enabled at boot); the tests start it, check that `up` puts
`usb0` in the trusted zone and dhcpcd gets its lease, run the control (usb0 taken out again: no
lease until deckwire notices after 20 s, puts usb0 back and says so in `status`; then a lease),
and check that `down` after a killed `up` puts back the zone `usb0` had before.

What dummy_hcd **cannot** tell us, still for the Deck and the Mac: the Deck's dwc3 controller in
device mode (its endpoint and FIFO budget for this composite, cable and port behaviour, DRD
switching; SuperSpeed training is now known to work on the Deck, see [The USB gadget](#the-usb-gadget)); real throughput; macOS's USB, HID, game-controller and NCM/DHCP
stacks (does it accept the composite, the DualSense with extra interfaces, the mouse/keyboard under
the Sony identity, the "Allow accessory" prompt); the real Deck controller's firmware (lizard mode,
haptics, report timing); SteamOS's own NetworkManager configuration and its older kernel (6.16 /
6.18 in SteamOS 3.8; the tests ran on 7.2).

## Development

```sh
pytest                      # in this folder; Python 3.11+, no device, no root
pnpm install --frozen-lockfile && pnpm typecheck && pnpm build
```

The unit tests run the gadget builder against a fake configfs that enforces configfs rules
(attributes only where the kernel makes them, no rmdir while linked or bound, `/dev/hidgN` appearing
after binding), parse both HID report descriptors and decode the reports the code writes, model
f_hid's one-report back-pressure, and cover the trackpad logic, the DHCP exchange, the network
commands, cable ownership between processes, the CLI and the daemon (with D-Bus and GLib stubbed).
The fakes follow what the real-kernel tests showed.

Real-kernel integration tests (Linux host with KVM preferred; root for the image build):

```sh
sudo apt-get install qemu-system-x86 qemu-utils zstd e2fsprogs     # or your distro's
sudo tests/integration/vm/build-rootfs.sh /tmp/deckwire-it-image     # ~1 min, ~600 MB download
tests/integration/vm/run-vm.sh /tmp/deckwire-it-image /tmp/deckwire-it-results [pytest args]
```

`run-vm.sh` boots the VM (no network card; the repository is shared read-only), runs
`pytest tests/integration` inside it and leaves `guest.log`, `junit.xml`, `dmesg.txt`, the journal
and per-test evidence (lsusb output, status JSON, DHCP leases) in the results directory. Without KVM
it falls back to emulation, which works but is several times slower. The tests skip themselves
outside that VM: they reconfigure USB and networking, so they run only as root with `DECKWIRE_IT=1`,
inside the VM (or with `DECKWIRE_IT_ALLOW_HOST=1`), with dummy_hcd's two controllers as the only
UDCs, and, unless allowed, with no real USB device attached.

## Panel test list

For the owner, on the Deck, in this order. Write pass or fail after each line. Commands are
read-only and run as `deck` (in Desktop Mode or over ssh). `S` is
`systemctl show deckwire-cable -p ActiveState,UnitFileState,MainPID`.

**Take-over and install**

1. Before installing: `S` shows active, enabled (the script's install). ___
2. Install `deckwire.zip`. The panel opens. Switch **on**, "Start with the Deck" **on**, mode
   "Network only", "Update waiting" shown. `S` unchanged (same MainPID). ___
3. **Restart the cable** → confirm. Link back within about 10 s; "Update waiting" gone;
   `grep Condition /etc/systemd/system/deckwire-cable.service` names the plugin's plugin.json. ___

**Off means off**

4. Switch off. Headline "Off", no "Left over" rows. Then all of these print nothing or "no":
   `S` → inactive, disabled · `pgrep -af deckwire-gadget` · `ls /sys/kernel/config/usb_gadget` ·
   `ls /run/deckwire` (only `owner.json.lock` may stay) ·
   `firewall-cmd --get-zone-of-interface=usb0` → "no zone" · `ss -uln sport = :67`. ___
5. Restart the Deck. The cable stays off; `S` inactive, disabled. ___

**On, status, warnings**

6. Switch on, plug in the Mac. Status: Cable "Plugged in, set up by the Mac", USB speed
   "USB 3 (10 Gbit/s)", Mac address "10.77.90.2 given to the Mac", Firewall "Opened for the
   cable", Controller "Network only". ___
7. Stream from Punktfunk to 10.77.90.2: the card's **Link** row shows hundreds of Mbit/s ↓. ___
8. Connect Punktfunk to the Mac's Wi-Fi address instead: the "Stream path" warning appears. ___
9. Replug with a USB 2 cable: the USB 2 warning shows in the panel and as a toast. ___
10. If the Mac asks "Allow accessory to connect?": the panel and a toast say to click Allow. ___

**Mode and boot**

11. Mode → "USB controller shared with Steam", confirm. Link back; Controller shows the new mode;
    `cat /etc/deckwire/cable.env` matches. Back buttons toggle: same with `--mask l4,r4,l5,r5`. ___
12. "Start with the Deck" on, restart the Deck: cable on after boot without opening the panel. ___
13. "Start with the Deck" off (cable on): `S` disabled, still active. ___

**Survive**

14. Desktop Mode and back to Game Mode during a stream: the link stays (MainPID unchanged). ___
15. Sleep and wake with the cable on: note what the Mac and the panel show after wake. ___
16. Restart Decky (`sudo systemctl restart plugin_loader`): MainPID unchanged. ___
17. Install the same `deckwire.zip` again (an update): link drops once and comes back; mode and
    "Start with the Deck" kept. ___
18. Start `sudo python3 bin/deckwire-gadget up --functions ncm` in Konsole with the switch off:
    the panel shows "Started outside the plugin"; the switch refuses with a message; **Stop it** ends it. ___
19. Uninstall: `S` → not-found or inactive/disabled; `ls /etc/deckwire /var/lib/deckwire` → missing;
    `pgrep -af deckwire-gadget` → nothing. ___

**Large packets** (the Mac set once to 7986, see [Large packets](#large-packets))

20. Cable on, **Large packets** on, confirm. Link back; Status shows "Large packets: MTU 7986";
    `cat /etc/deckwire/cable.env` ends with `--mtu 7986`; mode unchanged. ___
21. With it on, switch the mode to "USB controller shared with Steam" and back: `--mtu 7986`
    stays in `cable.env`; the mode never shows "Custom". ___
22. **Large packets** off: link back at 1500 (`ip link show usb0`); the Mac falls back to 1500
    and the stream works. ___
23. **Check the cable** with Large packets on: "Link works (… ms). Large packets work (7986)." ___
24. On the Mac `sudo networksetup -setMTU <cable interface> 1500`, then **Check the cable**:
    "Large packets do not pass …". Set it back to 7986: the check passes again. ___

**Mac status** (host with patch 20)

25. Cable on, Mac leased, open ⋯ → deckwire: the **Mac card** is the first thing, above the
    cable switch; the switch has the focus. Battery, CPU, GPU, heat and chip °C change with load
    (start the game). ___
26. Quit the host on the Mac: within a few seconds (panel open) the card becomes one line "Mac status not
    available …", with no toast. Start it again: the card returns. ___
27. Mac on battery, panel closed, below 30%: one "Mac battery …" toast, not repeated. ___
28. Card look next to the Deck's own battery in the QAM header: same style, readable, nothing
    cut off at the panel's width. Note any colour that looks wrong. ___
29. Battery states: plug the Mac in (green fill and a bolt, "Charging"), unplug (white fill,
    time left). Below 30% on battery: yellow fill. ___
30. During a stream the Link row shows hundreds of Mbit/s ↓ and "10 Gbit/s"; with a USB 2 cable
    the bar is yellow and the scale says "480 Mbit/s". ___
31. **Details** opens and closes; Check the cable works from there. No fps drop in the game's
    overlay while the panel stays open for a minute. ___

## Device test checklist

For the owner, on the real Deck and Mac. Nothing below has been observed on them yet; the items
dummy_hcd already answered on Linux are left out (see above). **Enumeration, link speed and
throughput are Phase 0 test 3:** run them from the run book, `../phase0/README.md` ("Test 3"),
which uses this CLI, `deck_snapshot.sh` and `nettest.py`; they are not repeated here.

**macOS and the gadget** (after Phase 0 test 3)

- [ ] `--functions dualsense --speed high-speed`: behaves exactly like Deck as Controller (games and
      Steam see a DualSense Edge; rumble works).
- [ ] Default (all three, sony): the Mac still treats the DualSense as a game controller
      (GameController-based game, Steam).
- [ ] **Sony identity, mouse and keyboard:** do the trackpad mouse and "Type on the computer" work
      on the Mac? (Linux leaves that interface unbound under the DualSense's VID/PID.) If not, note
      it and retry with `--identity neutral`.
- [ ] Same with `--identity neutral`: is the controller still usable? Note which.
- [ ] macOS "Allow accessory to connect?" prompt appears and accepting it is remembered.
- [ ] Keyboard Setup Assistant: macOS will most likely open it on first connect, since the
      gadget has a keyboard it doesn't know. Close it or finish it once; note whether it comes back.
- [ ] With the Sony identity: Steam / SDL / games don't treat the mouse/keyboard interface as a
      second controller, and rumble still works.
- [ ] `down` removes everything (`ls /sys/kernel/config/usb_gadget` empty) and the Deck's controls
      work again in Steam.

**Network on the Mac** (`sudo bin/deckwire-gadget up`)

- [ ] A new network service appears on the Mac and gets 10.77.90.2 by DHCP with no configuration
      and **without** the manual `firewall-cmd` command; `status` shows `firewall: usb0 in zone
      trusted (opened by deckwire)`; after `down`, `sudo firewall-cmd --get-zone-of-interface=usb0`
      says `no zone`.
- [ ] With a USB 2 only cable: `status` and the panel show the slow link warning; with the USB 3
      cable they don't.
- [ ] If the Mac doesn't enumerate after `up` (UDC `default`): `status` shows the "Allow accessory"
      hint after a few seconds; the log shows "reconnecting from the Deck" after 45 s, and either the
      Mac enumerates or the replug message appears. Note what UDC state the Deck shows while macOS's
      "Allow accessory to connect?" prompt is open.
- [ ] The Mac's default route and DNS stay on Wi-Fi/Ethernet (`route get default`, `scutil --dns`).
- [ ] NetworkManager on SteamOS leaves `usb0` alone (`nmcli device` shows it unmanaged; no "Wired
      connection").
- [ ] Unplug and replug: the Mac gets the same address again; `status` shows link down then up.
- [ ] The MAC addresses (and the Mac's network service) stay the same after a Deck reboot.

**Trackpads and keyboard** (CLI only: `up --grab --pad-mode mouse`)

- [ ] Mouse mode: pointer moves smoothly, no drift with a resting finger, no jump when landing.
- [ ] Right click on the left pad, drag with the right pad click held, right-drag (WoW camera).
- [ ] Scrolling direction and speed feel right with macOS natural scrolling on and off; horizontal
      scrolling works.
- [ ] With "Back buttons as mouse buttons" on: back/forward/middle on L4/R4/L5/R5; off (default): the paddles stay DualSense Edge paddles in mouse mode.
- [ ] Close Konsole (or drop ssh) during `up --grab`: the Deck's controls come back to Steam and
      `status` shows no gadget.
- [ ] Start the plugin while `deckwire-gadget up` runs (and the other way round): the second one
      refuses with a message and the first keeps working.
- [ ] ⋯ + R1 switches modes (double/single tick); the DualSense touchpad stops reporting touches in
      mouse mode; R1 doesn't reach the game.
- [ ] Plugin: hold ⋯ 2 s gives the controls back to Steam while the stream keeps running; **Use as
      controller** takes them again. CLI `up --grab`: hold ⋯ 2 s stops it.
- [ ] "Take the controller: Manually": Steam keeps the controls after plugging in until the switch.
- [ ] Touchscreen edge swipes open the Quick Access Menu (right) and the Steam menu (left) while the
      plugin holds the controls.
- [ ] Caps Lock on the Mac: `keyboard_leds` in the plugin log/state follows it.
- [ ] "Type on the computer" types text (US layout) into a Mac text field.
- [ ] Haptic tick on pad clicks in mouse mode.

**Shared controller** (`up --shared`, Game Mode, Punktfunk "Forward controllers" off)

- [ ] Sticks, buttons and triggers reach the Mac (`gc_list`, a game); trackpads still move the
      Mac pointer through the stream.
- [ ] STEAM and ⋯ open SteamOS's menus; the Mac sees no PS button and no ⋯.
- [ ] Host log: no gamepad arrival from the Deck while streaming.
- [ ] Rumble from a Mac game reaches the Deck.
- [ ] `down`: Steam still has the controller (it never lost it).

**Safety**

- [ ] Unplug mid-session, stop from the panel, kill the daemon: the controller always returns to Steam.
- [ ] Plugin reload after a crash (`--restore`) removes a leftover gadget and NM file.
- [ ] Turning USB mode off and on from the plugin still works exactly as upstream.
- [ ] `sudo bin/deckwire-gadget usb-mode on` from Konsole, restart: USB mode is on, and
      `AmdSetup.original` is still in `~/homebrew/settings/deckwire` after the restart.

## Licence

MIT, see `LICENSE` (Copyright (c) 2026 jmedina21). deckwire's changes are under the same licence.
Steam and Steam Deck are trademarks of Valve Corporation; PlayStation and DualSense of Sony
Interactive Entertainment; Mac of Apple. Not affiliated with or endorsed by any of them.
