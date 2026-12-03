# deckwire Deck plugin

> **Fork of [Deck as Controller](https://github.com/jmedina21/deck-as-controller) 0.6.8 by jmedina21,
> at commit `95ac7b9` (`95ac7b91f32f240f198140e6eb48dec9b093c340`), MIT licence.**
> Upstream's `LICENSE` and copyright notice are kept unchanged in this folder; the changes are under
> the same licence. What changed is listed below.

A [Decky Loader](https://decky.xyz) plugin that makes the Steam Deck one end of a single USB-C cable to
an Apple Silicon Mac: the Deck's port becomes a USB **CDC-NCM network** device, with the Mac's
address handed out by a built-in DHCP server. The stream (Punktfunk) carries picture, sound, the
pad and the mouse over that link.

Since 0.6.0 the plugin has no controller of its own: the inherited DualSense, mouse/keyboard,
trackpad and Bluetooth code is removed. The USB identity the Mac knows stays unchanged.

**Since 0.2.0 the plugin is the control panel of the cable service.** The cable runs as the
system unit `deckwire-cable.service`; the panel turns it on and off, sets the mode and shows its
real state. Nothing runs while the cable is off. See [The panel and the cable service](#the-panel-and-the-cable-service).
Levels: the unit and the gadget are device-verified (run by hand, `scripts/deckwire-service.py`);
the plugin is unit-tested and type-checked; its real-kernel tests run in CI. 0.5.0 runs on the
owner's Deck. 0.6.0 (controller code removed) has not run on a Deck yet: panel tests 32 to 38.
0.6.1 (shown name "Deckwire", USB-C icon, zip file `Deckwire.zip`) has not run on a Deck yet.
Test list: [Panel test list](#panel-test-list).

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
| Cable mode | **Network only, always** (since 0.5.1): `--functions ncm`. The stream carries the pad and the mouse (Punktfunk's virtual DualSense Edge and pointer). The panel has no mode choice. At load, an older stored mode (USB controller shared with Steam, the back-button mask, custom flags) is rewritten to network only in `cable.env`, keeping Large packets and Start with the Deck. A cable already running an old mode keeps running; the panel says so and offers **Restart the cable**. An update through Decky restarts it network only by itself. Since 0.6.0 the controller code is gone; `deckwire-gadget up` accepts the old flags and ignores them (one log line), so an old `cable.env` never makes the unit fail. |
| **Large packets** | Adds `--mtu 7986` (see [Large packets](#large-packets)). Changing it while on restarts the cable (asks first). Default off. |
| **Details** | A button under the switch, closed by default. Opens: cable plugged in or not, USB speed, Mac address leased, firewall opened, the active MTU (with Large packets on; a warning if the kernel kept another), Mbit/s on the cable (both ways) and received on Wi-Fi, **Check the cable**, the code stamps (plugin and service copy), and the credit "Based on Deck as Controller by jmedina21 (MIT)". |
| Footer | The version only. |
| **Check the cable** | In Details, while on. On click only: pings the Mac's leased address with don't-fragment, first at 1500 (shows the round trip), then at the active MTU if Large packets is on. Says in words what failed, e.g. "Large packets do not pass" when the Mac lost its MTU setting. A Mac firewall in stealth mode (off by default) drops pings: the check then says "No answer" even if the link works. |
| Warnings | The cable's hints from `/run/deckwire/link.json` ("Allow accessory", "replug", USB 2 cable, no DHCP request), why a start fails (last journal line), Deck as Controller or another gadget on the port, a cable started by hand or by the old `deckwire-gadget.service` (with a **Stop it** button), and "Wi-Fi busy, cable idle" while a cable is up (STATUS item 15). New warnings also come as toasts while the panel is closed. |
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
| Update (store, or a zip named `Deckwire.zip`) | `_unload`, `_uninstall`, deletes the folder, installs, `_main` | `_uninstall` stops and disables the cable, notes its state in `/run/deckwire/handover.json` and removes the unit, the copy and `/etc/deckwire`. The new version's `_main` reads the note (if under 2 minutes old) and starts the cable again with the same mode and boot setting. **The link drops once per update.** |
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
- A zip whose file name is not the `name` in the installed `plugin.json` is unpacked over the old
  folder with `_unload` only. The plugin then shows **Update waiting** while the cable runs.

**Removed from the panel** (the code stays where the CLI, the service or the hardware test kit
use it):

| Removed | Why |
|---|---|
| Bluetooth connection, pairing, device list, controller type | The product is a cable. |
| Taking the whole controller ("grab"), **Use as controller**, hold ⋯ to release | The pad goes over the stream. Code removed in 0.6.0. |
| Trackpad mouse, its options, "Type on the computer" | macOS ignores the mouse beside the controller identity (STATUS item 9); the Punktfunk client sends the trackpad as a mouse. Code removed in 0.6.0. |
| USB controller shared with Steam (0.5.0 and older) | The host's virtual pad replaced it. Code removed in 0.6.0. |
| USB speed, identity, "Give the computer an address" | Fixed: fastest speed, Sony identity, DHCP always on. CLI only. |
| Screen off, the blanker, Keep the Deck awake | The Deck is the display, and Steam sees the Deck's input in both modes. |
| The old daemon supervision, `--restore` at load (restarted bluetoothd) | The plugin runs no cable of its own. |

## What differs from upstream

deckwire started as a fork of Deck as Controller 0.6.8. Since 0.6.0 only these parts derive from
it: the USB mode (DRD) switch in `usb.py` (byte-for-byte upstream, with its checks and UEFI
backup), the configfs gadget skeleton in `gadget.py`, and the gadget's USB identity (the DualSense
Edge VID:PID and strings, kept so the Mac keeps knowing the cable). Upstream's `LICENSE` and notice
stay.

| Area | Upstream 0.6.8 | deckwire 0.6.0 |
|---|---|---|
| What the port is | A DualSense (one HID function) | A network link (one CDC-NCM function), same identity |
| Plugin and gadget names | "Deck as Controller", gadget `deck_as_controller`, `/run/sd-controller*` | "Deckwire" (since 0.6.1; folder `deckwire`), gadget `deckwire`, `/run/deckwire*`. Both plugins can be installed; see [Beside Deck as Controller](#beside-deck-as-controller) |
| Network | none | NCM interface kept away from NetworkManager, fixed address, single-lease DHCP server in pure Python, firewall opened for the cable (`net.py`, `dhcp.py`, `firewall.py`, `wired.py`) |
| Running | A daemon inside the plugin | A system unit (`deckwire-cable.service`) the panel drives |
| CLI | none | `bin/deckwire-gadget up/down/status/usb-mode` |
| Panel | Bluetooth controller settings | The cable's control panel and the Mac card |
| Removed | | Bluetooth, the DualSense and mouse/keyboard functions, the controller grab, trackpad mouse, screen blanking, controller profiles; upstream's `.github/` and `docs/` |

## Layout

| Path | What |
|---|---|
| `main.py` | Decky backend: the panel's calls, toasts for new warnings |
| `py_modules/sdcd/service.py` | The cable unit: install, start, stop, boot, Large packets, off check, update and uninstall |
| `py_modules/sdcd/gadget.py` | Gadget builder (configfs, one NCM function), the fixed identity, UDC helpers, MAC derivation. All paths injectable |
| `py_modules/sdcd/wired.py` | Gadget + network + DHCP as one unit, ownership lock, status, state file, restore, the Deck as Controller check |
| `py_modules/sdcd/net.py` | Address and NetworkManager handling of the NCM interface |
| `py_modules/sdcd/firewall.py` | Opens the cable in firewalld and undoes it |
| `py_modules/sdcd/dhcp.py` | DHCP packet build/parse, single-lease server logic, socket service |
| `py_modules/sdcd/macstatus.py` | The Mac's status over the cable: fetch, parse, toast edges, cache |
| `py_modules/sdcd/usb.py` | USB mode (DRD) switch (upstream) and the gadget's serial number |
| `bin/deckwire-gadget` | The CLI the unit runs |
| `src/` | Panel (TypeScript/React) |
| `scripts/deckwire-service.py` | The boot service without the plugin |
| `tests/` | pytest suite (fake configfs, fake systemd); `tests/test_identity.py` pins the USB identity; `tests/ui/` panel logic under Node; `tests/integration/` real-kernel tests |

## The USB gadget

One gadget (`/sys/kernel/config/usb_gadget/deckwire`), one configuration `c.1`, one function
`functions/ncm.usb0` (CDC-NCM), built when the cable starts and kept until it stops. Rebuilding it
re-enumerates the device and drops the network, so speed and MTU apply at the next start.

- **Identity, fixed:** `054c:0df2`, manufacturer "Sony Interactive Entertainment", product
  "DualSense Edge Wireless Controller", `bcdDevice` 0x0100, serial number from the Deck's Bluetooth
  address. Kept from the DualSense Edge that Deck as Controller presented, because the Mac knows the
  cable by it: a change makes macOS ask "Allow accessory" again and create a new network service,
  which loses its one-time MTU setting. `tests/test_identity.py` pins every value written to
  configfs against what 0.5.1 wrote.
- **MACs:** `host_addr` (the Mac's end) and `dev_addr` (the Deck's) come from the Deck's DMI serial
  number: SHA-256 of `deckwire:ncm:<role>:<serial>`, first 6 bytes, locally administered unicast.
  Stable across boots, so the Mac keeps one network service.
- **Speed:** `super-speed-plus` (default), `super-speed`, `high-speed`, written to `max_speed`. The
  plugin also writes a matching `bcdUSB`, but the kernel (composite.c) replaces it with what the
  link really is: on a SuperSpeed-capable controller (dwc3, dummy_hcd) the host sees 0x0320 at
  SuperSpeed and 0x0210 at high speed (checked with dummy_hcd).
  **The Deck's dwc3 trains at SuperSpeed in device mode:** 5 and 10 Gbit/s on the owner's Deck
  (30 November 2026, read on the Mac, with a 10 Gbit/s cable). The status shows `current_speed`
  and `maximum_speed` from `/sys/class/udc/<udc>/`.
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
  are never touched. Unbinding and rebinding the UDC is not used: it recreates `usb0`. **Not
  verified on the Deck, timings included**; dummy_hcd can't test it (its soft-disconnect leaves the
  host unable to enumerate again).
- The device descriptor says Miscellaneous / Common Class / IAD (0xEF/0x02/0x01), since NCM uses an
  interface association.
- Teardown walks the gadget: unbind, unlink every link in every configuration, remove configuration
  strings and configurations, every function, gadget strings, `os_desc` links, then the gadget. So it
  also removes the HID functions a version before 0.6.0 may have left.
- If another gadget holds the UDC (for example Deck as Controller's), binding fails with a clear
  message.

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
  to `/run/deckwire/firewall.json` first; `down`, stop and a failed start put it back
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
  is fine. `up` rewrites `link.json` when the status changed (checked every 0.5 s), so `status`
  and the panel show this time-based warning too.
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
{"gadget": {"functions": ["ncm"], "speed": "super-speed-plus",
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
  each one, and new ones come as toasts.
- `net.firewall.firewalld` is `running`, `not running` or `not installed`; `opened` is true when
  deckwire moved the interface (false when it already was trusted).

The process that owns the cable (`/run/deckwire/owner.json`) writes the same status, with its
pid, to `/run/deckwire/link.json`. The panel and `deckwire-gadget status` read it from there
(`wired.link_status()`).

## CLI: `bin/deckwire-gadget`

What the unit runs. Also usable by hand, as root, with the system Python (Desktop Mode, Konsole;
SteamOS has no sudo password until you set one with `passwd`). If the file lost its executable bit
(Decky's zip install does not keep it), run it as `sudo python3 bin/deckwire-gadget …`.

```sh
sudo bin/deckwire-gadget up [--speed high-speed|super-speed|super-speed-plus] [--net | --no-net] [--mtu N]
sudo bin/deckwire-gadget status [--json]
sudo bin/deckwire-gadget down [--only-pid PID]
sudo bin/deckwire-gadget usb-mode [status|on|off] [--backup-dir DIR]
```

- `up` builds and binds the gadget and, with `--net` (default), configures the interface and serves
  DHCP. It prints the status as JSON (again on every change), stays in the foreground until Ctrl-C,
  SIGTERM, SIGHUP (Konsole closed, ssh dropped) or `down`, and removes everything when it ends,
  including after a failed start. It refuses to start while another `up` owns the cable. Exit codes:
  0 ok, 1 failed, 2 bad arguments. `up --no-net` is a pure enumeration / link-speed test.
- **Old flags (before 0.6.0):** `--functions`, `--identity`, `--grab`, `--shared`, `--mask`,
  `--pad-mode` and `--profile` are accepted and ignored, with one log line ("ignored (network only
  since 0.6.0): …"). So a `cable.env` written by an older plugin or by the install script still
  starts the network cable instead of failing and retrying. To be dropped in a later release.
  A stored `--identity neutral` or a `--profile` other than the DualSense Edge (the panel never
  wrote either) now gets the standard identity, so the Mac sees a new device: "Allow accessory"
  again and a new network service.
- **Bad arguments** (exit 2, e.g. an unknown flag in a hand-edited `cable.env`): the unit does not
  retry them (`RestartPreventExitStatus=2`); the panel shows "Off: the last run failed" and the
  reason. Switching the cable on rewrites `cable.env` to network only first.
- `--mtu N` (1280-7986), device-verified 2 December 2026 (the panel's **Large packets** uses 7986).
  Without it nothing changes (MTU 1500). With it, `up` writes `max_segment_size` = N + 14 to the
  NCM function before it is linked (Linux 6.8+ f_ncm; the kernel caps it at 8000 and refuses it
  later), sets `usb0` to MTU N, and sends N to the Mac as DHCP option 26 (macOS ignores it). If the
  kernel lacks or refuses the attribute, it logs one warning and the link runs at 1500.
  `status --json` shows `net.mtu_asked` and `net.mtu` (active). The Mac's MTU range then goes up
  to N; set it once with `networksetup` (see [Large packets](#large-packets)).
- `down` stops the cable's owner (a running `up`), waits until it has **exited**, then removes
  anything a crashed owner left behind (gadget, address, NetworkManager file, firewall change). If
  the owner doesn't stop within 10 s it leaves its gadget alone and exits 1. `--only-pid PID`
  stops the owner only if it is that process (the unit's ExecStop passes `$MAINPID`: systemd runs
  ExecStop also after `up` exited on its own, and then it must not stop a cable started by hand).
  `--keep-plugin`, which units written before 0.6.0 pass, is accepted and does nothing.
- `status` reads sysfs live, the owner, lease, firewall and enumeration watch from the files
  below, and prints each warning on a `WARNING:` line.
- `usb-mode on|off` is the plugin's USB mode switch from a console (Deck OLED BIOS F7G0114 only);
  restart the Deck after it. The original `AmdSetup` variable is copied once, before the first
  change, to the plugin's Decky settings dir (`~deck/homebrew/settings/deckwire/AmdSetup.original`,
  the same place the plugin uses; `/var/lib/deckwire` where there is no `/home/deck`). `up` without
  USB mode names this command.

**As a boot service without the plugin:** `sudo python3 scripts/deckwire-service.py install`
writes the same unit the plugin writes (without the plugin start condition), copies `bin/` and
`py_modules/` to `/var/lib/deckwire/app` (root-owned), writes `/etc/deckwire/cable.env`
(`DECKWIRE_UP_ARGS=--functions ncm`, `DECKWIRE_START_WITH_DECK=1`), enables and starts it. Run it
again after a `git pull` to update the copy. Remove with `sudo python3
scripts/deckwire-service.py uninstall [--purge]`. With the plugin installed, use the panel
instead: it takes such an install over as it is.

Ownership: one process owns the cable at a time. It holds an exclusive `flock` on
`/run/deckwire/owner.json.lock` for its lifetime (the kernel drops it when the process dies, however
it dies); `owner.json` next to it only says who that is. Clean-up after a crash (`down`) takes the
same lock, so it never removes a new owner's files.

## Which mode for which step

| Step | Where |
|---|---|
| Phase 0 test 3, the CLI (`deckwire-gadget up/status/down`), `deck_snapshot.sh`, `nettest.py` | **Desktop Mode**, Konsole, with sudo |
| Simplest first stream over the cable | **Desktop Mode**: `sudo bin/deckwire-gadget up`, then the desktop Punktfunk app on the Deck, connecting to the Mac at its cable address (`status` shows it once leased: 10.77.90.2) |
| Installing and using the plugin | **Gaming Mode**, from the Quick Access Menu (⋯ → Decky → Deckwire). The cable keeps running in Desktop Mode. |

## Starting and leaving a stream

Network only (default):

1. In deckwire turn on **Cable to the Mac** and plug in the Mac. Click Allow on the Mac if it
   asks. The panel shows "Connected" and "10.77.90.2 given to the Mac".
2. Start the stream from the Punktfunk client, to the host at 10.77.90.2, with **Forward
   controllers** on. The Mac card's **Link** row shows the stream's Mbit/s on the cable.
3. Leave with the client's own leave chord or menu. The cable stays up until you turn it off.

## Beside Deck as Controller

deckwire is a fork of Deck as Controller; both can be installed. Use one at a time.

- deckwire never asks to remove or disable it and never touches its files or settings.
- While deckwire's switch is off it holds nothing: no gadget, no USB port, no hidraw, no
  controller interface unbound, nothing in configfs.
- deckwire refuses to start, and says why, while Deck as Controller is in use: its USB gadget
  exists, or its daemon runs.
- deckwire never touches the Deck's controller at all (since 0.6.0 it has no controller code).
  A controller left grabbed by a crashed process of an older version (`up --grab`, before 0.6.0)
  is not handed back by `down` any more; a reboot gives it back to Steam.

Shared names, checked:

| Thing | Deck as Controller | deckwire | Clash? |
|---|---|---|---|
| Decky plugin name / folder / settings | "Deck as Controller" / `deck-as-controller` | "Deckwire" / `deckwire` | no |
| configfs gadget | `deck_as_controller` | `deckwire` | no |
| Run files | `/run/sd-controller*`, `/run/sdcd-debug` | `/run/deckwire*` | no |
| Python package in `py_modules` | `sdcd` | `sdcd` | **yes, by name.** Each Decky plugin runs in its own process with its own path, so imports don't mix. Where it mattered: a process scan for `python3 -m sdcd` finds its daemon. deckwire counts only `deckwire-gadget` processes as its own and recognises the other by its folder. |
| USB mode (BIOS DRD) switch | same UEFI variable | same UEFI variable | Shared setting, not a clash: both see and set the same value. Each keeps its own backup. |

## Installing on a Deck

Prerequisites: [Decky Loader](https://decky.xyz) installed. Deck as Controller can stay installed
(see [Beside Deck as Controller](#beside-deck-as-controller)).

**Download (no build needed):** every push to `main` that touches the plugin runs the `deckwire
gadget` workflow (`.github/workflows/deckwire-gadget.yml`). **Actions** → **deckwire gadget** → the
latest successful run → **Artifacts** → **deckwire-plugin** (kept 90 days; needs a GitHub login).
The download is a zip that contains `Deckwire.zip`: unzip it once and copy `Deckwire.zip` to the
Deck, e.g. to `~/Downloads`. **Keep the file name `Deckwire.zip`** (see below).

On the Deck, Gaming Mode. Menu names from the decky-loader source (`main`, a1bb3f7), not yet
followed on this Deck:

1. **⋯ → Decky (plug icon) → ⚙ → General → Other → Developer mode**: on.
2. **⚙ → Developer → Third-Party Plugins → Install Plugin from ZIP File → Browse**, pick
   `Deckwire.zip`, confirm the install prompt.
3. Open **⋯ → Deckwire** (USB-C icon). The switch is off after a fresh install, and nothing runs. If the boot
   service from `scripts/deckwire-service.py` is installed, the panel shows it running: that is
   the take-over, nothing to do.
4. If the panel says USB mode is off, turn it on there (Deck OLED BIOS F7G0114; the Deck restarts).
5. Turn on **Cable to the Mac** and plug in the Mac.

Updating: install the new `Deckwire.zip` the same way. Decky then removes the old version first
(`_uninstall`); the cable drops once and comes back as it was. A zip with any other file name is
unpacked over the old folder instead (Decky looks for an installed plugin whose `plugin.json`
`name` is the file name): stale files can stay, and a running cable keeps its old code until
**Restart the cable**.

**From 0.6.0 or older to 0.6.1 (once):** the plugin's name changed from "deckwire" to "Deckwire",
so Decky does not see the old one as the same plugin. Read from Decky's source, not yet run on a
Deck:

1. Decky → ⚙ → Plugins → deckwire → Uninstall.
2. Within 2 minutes install `Deckwire.zip`. The cable comes back as it was.

Installing over the old one instead leaves two entries ("deckwire" and "Deckwire") until Decky
restarts. The folder (`~/homebrew/plugins/deckwire`), settings and logs keep their names.

Uninstalling: Decky → ⚙ → Plugins → Deckwire → Uninstall. The cable stops, is disabled, and the
unit, `/var/lib/deckwire` and `/etc/deckwire` are removed. Decky keeps
`~/homebrew/settings/deckwire` (the USB mode backup is there).

**Build it yourself instead:** on any machine with Node 22 and pnpm 11.0.8 (`package.json`'s
`packageManager`; `corepack enable` provides it), plus `rsync` and `zip`:
`pnpm install --frozen-lockfile && scripts/package.sh` → `out/Deckwire.zip`. Or, for testing in
Desktop Mode only, copy this folder to the Deck and run `sudo python3 bin/deckwire-gadget …`.

Logs: the panel's actions in Decky's plugin log (`~/homebrew/logs/deckwire/`); the cable in
`journalctl -u deckwire-cable`.

## Verified against a real kernel (dummy_hcd)

`tests/integration/` runs the plugin's own code against a real Linux kernel: `dummy_hcd`, the
kernel's loopback USB controller, provides a device controller (where the gadget binds, as on the
Deck's dwc3) and a host controller whose bus is enumerated by the same kernel's host drivers
(cdc_ncm). It runs in a throwaway Arch Linux VM (stock kernel 7.2.11, systemd 262, NetworkManager
1.58, dhcpcd 10.5, Python 3.14; all pinned to the Arch Linux Archive of 1 Nov 2026), under KVM in
CI. Until 0.6.0 the suite also covered the controller functions (59 tests; first green run:
[actions run 46176594321](https://github.com/Nodman/macos-on-ios-public/actions/runs/46176594321),
evidence in its `deckwire-gadget-evidence` artifact: lsusb output, status JSON, DHCP leases,
dmesg per test). Since 0.6.0 it covers the network gadget, the old-flag tolerance and the system
unit. What it showed:

- **Gadget:** configfs accepts every attribute in the plugin's order; it binds; at each speed the
  host enumerates 054c:0df2 with the expected strings, device class 0xEF/02/01, one IAD covering
  exactly the two NCM interfaces, bulk endpoint sizes, at high speed and SuperSpeed; the old
  controller flags build the same gadget; `status`/`status --json` report the negotiated speed,
  addresses and owner; `down`, SIGTERM, SIGHUP and SIGINT leave nothing behind; a second instance
  is refused; a build failing half way (UDC taken; a value configfs refuses) is undone.
- **Until 0.6.0 (code removed since):** Linux's hid-playstation accepted the DualSense emulation
  and its preloaded feature reports; the mouse/keyboard function, f_hid's back-pressure and the
  controller grab were checked the same way (see the git history for those tests).
- **Network:** `usb0` keeps its name (the host end is renamed by udev, e.g. `enu1i2`); with the host
  end in its own network namespace, dhcpcd and systemd-networkd both get 10.77.90.2/30 with no
  router (dhcpcd's lease dump: no DNS server either; lease 24 h, renewal 12 h) and renew it;
  dhcpcd gets it again after the host lets go of the
  device and takes it again (the Deck sees the link go down and up; a real cable pull can't be
  simulated: dummy_hcd's soft-disconnect leaves the host unable to enumerate again), and ping and
  `phase0/test3-gadget/nettest.py` work across the link (dummy_hcd's throughput means nothing).
  NetworkManager: see [USB network](#usb-network) for what keeps it off `usb0`, checked with a
  control case.
- **Phase 0 Deck scripts:** `deck_snapshot.sh` records the live gadget correctly (after three
  fixes: it failed with `HOME` unset, wrote report descriptors as raw bytes into its text files,
  and needed `deckwire-gadget` to be executable, which a Decky zip install doesn't keep);
  `deck_power_log.sh` runs and summarises (with a fake power-supply tree: the VM has no battery;
  it had the same `HOME` problem).

**Firewall tests** (`test_firewalld_*` in `test_it_net.py`): the VM image has firewalld (not
enabled at boot); the tests start it, check that `up` puts
`usb0` in the trusted zone and dhcpcd gets its lease, run the control (usb0 taken out again: no
lease until deckwire notices after 20 s, puts usb0 back and says so in `status`; then a lease),
and check that `down` after a killed `up` puts back the zone `usb0` had before.

What dummy_hcd **cannot** tell us, still for the Deck and the Mac: the Deck's dwc3 controller in
device mode (cable and port behaviour, DRD switching; SuperSpeed training is known to work on the
Deck, see [The USB gadget](#the-usb-gadget)); real throughput; macOS's NCM/DHCP stack and the
"Allow accessory" prompt; SteamOS's own NetworkManager configuration and its older kernel (6.16 /
6.18 in SteamOS 3.8; the tests ran on 7.2).

## Development

```sh
pytest                      # in this folder; Python 3.11+, no device, no root
pnpm install --frozen-lockfile && pnpm typecheck && pnpm test:ui && pnpm build
```

The unit tests run the gadget builder against a fake configfs that enforces configfs rules
(attributes only where the kernel makes them, no rmdir while linked or bound), pin the USB identity
(`tests/test_identity.py`), and cover the DHCP exchange, the network and firewall commands, cable
ownership between processes, the CLI, the cable unit against a fake systemd, the Decky backend and
the Mac status. The fakes follow what the real-kernel tests showed.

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
inside the VM (or with `DECKWIRE_IT_ALLOW_HOST=1`), with dummy_hcd's controller as the only UDC,
and, unless allowed, with no real USB device attached.

## Panel test list

For the owner, on the Deck, in this order. Write pass or fail after each line. Commands are
read-only and run as `deck` (in Desktop Mode or over ssh). `S` is
`systemctl show deckwire-cable -p ActiveState,UnitFileState,MainPID`.

**Take-over and install**

1. Before installing: `S` shows active, enabled (the script's install). ___
2. Install `Deckwire.zip`. The panel opens. Switch **on**, "Start with the Deck" **on**, mode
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
   cable". ___
7. Stream from Punktfunk to 10.77.90.2: the card's **Link** row shows hundreds of Mbit/s ↓. ___
8. Connect Punktfunk to the Mac's Wi-Fi address instead: the "Stream path" warning appears. ___
9. Replug with a USB 2 cable: the USB 2 warning shows in the panel and as a toast. ___
10. If the Mac asks "Allow accessory to connect?": the panel and a toast say to click Allow. ___

**Mode and boot**

11. No mode choice in the panel. `cat /etc/deckwire/cable.env` says `--functions ncm` (plus
    `--mtu 7986` with Large packets). After installing 0.5.1 over an install in the shared mode:
    the same, and the cable came back network only. ___
12. "Start with the Deck" on, restart the Deck: cable on after boot without opening the panel. ___
13. "Start with the Deck" off (cable on): `S` disabled, still active. ___

**Survive**

14. Desktop Mode and back to Game Mode during a stream: the link stays (MainPID unchanged). ___
15. Sleep and wake with the cable on: note what the Mac and the panel show after wake. ___
16. Restart Decky (`sudo systemctl restart plugin_loader`): MainPID unchanged. ___
17. Install the same `Deckwire.zip` again (an update): link drops once and comes back; mode and
    "Start with the Deck" kept. ___
18. Start `sudo python3 bin/deckwire-gadget up --functions ncm` in Konsole with the switch off:
    the panel shows "Started outside the plugin"; the switch refuses with a message; **Stop it** ends it. ___
19. Uninstall: `S` → not-found or inactive/disabled; `ls /etc/deckwire /var/lib/deckwire` → missing;
    `pgrep -af deckwire-gadget` → nothing. ___

**Large packets** (the Mac set once to 7986, see [Large packets](#large-packets))

20. Cable on, **Large packets** on, confirm. Link back; Details shows "Large packets: MTU 7986";
    `cat /etc/deckwire/cable.env` is `--functions ncm --mtu 7986`. ___
21. (Removed in 0.5.1: there are no modes to switch.) ___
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

**0.6.0: controller code removed** (install over 0.5.x, cable on, Large packets on)

32. After the update the cable comes back by itself within about 30 s; the Mac card shows the
    Mac. `S`: active, a new MainPID. ___
33. **The Mac does not ask "Allow accessory to connect?" again**, and keeps the same network
    service (System Settings → Network: no new entry). ___
34. Large packets: Details shows "MTU 7986"; `cat /etc/deckwire/cable.env` is
    `--functions ncm --mtu 7986`. ___
35. **Check the cable**: "Link works (… ms). Large packets work (7986)." ___
36. Mac card: battery, CPU, GPU, heat and the Link row as in 0.5.x; a stream shows hundreds of
    Mbit/s ↓. ___
37. Switch off, then on: off check clean (no "Left over" rows), link back on. `journalctl -u
    deckwire-cable -n 20` has no "ignored (network only since 0.6.0)" line (the config is
    already network only). ___
38. `ls /sys/kernel/config/usb_gadget/deckwire/functions` shows only `ncm.usb0`. ___

## Device test checklist

For the owner, on the real Deck and Mac. Nothing below has been observed on them yet; the items
dummy_hcd already answered on Linux are left out (see above). **Enumeration, link speed and
throughput are Phase 0 test 3:** run them from the run book, `../phase0/README.md` ("Test 3"),
which used this CLI with flags removed in 0.6.0 (that run book is historical); they are not repeated
here.

**macOS and the gadget**

- [ ] macOS "Allow accessory to connect?" prompt appears once and accepting it is remembered.
- [ ] `down` removes everything (`ls /sys/kernel/config/usb_gadget` empty).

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

**Safety**

- [ ] Unplug mid-session, stop from the panel, kill `up`: the panel's off check finds nothing left
      (or cleans it up).
- [ ] Turning USB mode off and on from the plugin still works exactly as upstream.
- [ ] `sudo bin/deckwire-gadget usb-mode on` from Konsole, restart: USB mode is on, and
      `AmdSetup.original` is still in `~/homebrew/settings/deckwire` after the restart.

## Licence

MIT, see `LICENSE` (Copyright (c) 2026 jmedina21). deckwire's changes are under the same licence.
Steam and Steam Deck are trademarks of Valve Corporation; PlayStation and DualSense of Sony
Interactive Entertainment; Mac of Apple. Not affiliated with or endorsed by any of them.
