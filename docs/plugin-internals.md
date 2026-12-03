# Deck plugin: internals

Developer notes for [`deck-plugin/`](../deck-plugin/): the Decky hooks, the USB gadget, the cable
network, the status file and how the plugin lives beside Deck as Controller. Moved here from the
plugin README on 4 December 2026. The text describes plugin 0.6.1.

Where a line says "STATUS item N", the numbered list is in
[`test-ledger.md`](test-ledger.md), "Found on the real hardware".

## Taking over a script install

An install made by `scripts/deckwire-service.py` (the boot service without the plugin) is shown
by the panel as it is (on, started at boot, its mode, "update waiting" if its copy is older). Nothing is stopped or rewritten
until a click; the first start or restart from the panel writes the plugin's unit.

## Decky hooks

Checked in decky-loader `main` at a1bb3f7, `backend/decky_loader/`:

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

## Removed from the panel since the fork

| Removed | Why |
|---|---|
| Bluetooth connection, pairing, device list, controller type | The product is a cable. |
| Taking the whole controller ("grab"), **Use as controller**, hold ⋯ to release | The pad goes over the stream. Code removed in 0.6.0. |
| Trackpad mouse, its options, "Type on the computer" | macOS ignores the mouse beside the controller identity (STATUS item 9); the Punktfunk client sends the trackpad as a mouse. Code removed in 0.6.0. |
| USB controller shared with Steam (0.5.0 and older) | The host's virtual pad replaced it. Code removed in 0.6.0. |
| USB speed, identity, "Give the computer an address" | Fixed: fastest speed, Sony identity, DHCP always on. CLI only. |
| Screen off, the blanker, Keep the Deck awake | The Deck is the display, and Steam sees the Deck's input in both modes. |
| The old daemon supervision, `--restore` at load (restarted bluetoothd) | The plugin runs no cable of its own. |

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
  **The Deck's dwc3 trains at SuperSpeed in device mode:** 5 and 10 Gbit/s on the test Deck
  (30 November 2026, read on the Mac, with a 10 Gbit/s cable). The status shows `current_speed`
  and `maximum_speed` from `/sys/class/udc/<udc>/`.
  **Slow link warning:** when the host has configured the gadget at `high-speed` or slower although
  SuperSpeed or faster was asked for and the controller can do it, `speed_warning` says "The link is
  USB 2 (480 Mbit/s); the cable is probably USB 2 only." Three of the four USB-C cables at hand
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

## Cable ownership

One process owns the cable at a time. It holds an exclusive `flock` on
`/run/deckwire/owner.json.lock` for its lifetime (the kernel drops it when the process dies, however
it dies); `owner.json` next to it only says who that is. Clean-up after a crash (`down`) takes the
same lock, so it never removes a new owner's files.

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

