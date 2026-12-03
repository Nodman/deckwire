# Deckwire: the Deck plugin

> **Fork of [Deck as Controller](https://github.com/jmedina21/deck-as-controller) 0.6.8 by jmedina21,
> at commit `95ac7b9` (`95ac7b91f32f240f198140e6eb48dec9b093c340`), MIT licence.**
> Upstream's `LICENSE` and copyright notice are kept unchanged in this folder; the changes are under
> the same licence. What changed is listed in [What differs from upstream](#what-differs-from-upstream).

A [Decky Loader](https://decky.xyz) plugin that turns the Steam Deck's USB-C port into a network
adapter. Plug the Deck into a Mac and the two share a private two-address network:

- Deck `10.77.90.1`, Mac `10.77.90.2`. The Deck hands the Mac its address. No router, no DNS, so
  the Mac keeps its own internet connection.
- The plugin only makes the cable. Picture, sound, pad and mouse travel over it in the Punktfunk
  stream ([`../mac-host/`](../mac-host/)). The plugin has no controller code.

Version 0.6.1 runs on a Steam Deck OLED (BIOS F7G0114, SteamOS 3.9.5) against a MacBook Pro on
macOS 27. The LCD model is untested. What was checked and how: [`../STATUS.md`](../STATUS.md).

## Installing on a Deck

You need [Decky Loader](https://decky.xyz). Deck as Controller can stay installed; use one of the
two at a time.

1. **Get the zip.** On GitHub: Actions → **deckwire gadget** → newest green run → Artifacts →
   **deckwire-plugin** (needs a GitHub login; kept 90 days). The download contains `Deckwire.zip`.
   Copy that file to the Deck, for example to `~/Downloads`. **Keep the name `Deckwire.zip`.**
2. **Developer mode in Decky.** ⋯ → Decky (plug icon) → ⚙ → General → Other → Developer mode: on.
3. **Install.** ⚙ → Developer → Third-Party Plugins → Install Plugin from ZIP File → Browse, pick
   `Deckwire.zip`, confirm.
4. **USB device mode.** The port must be allowed to act as a USB device. This is one firmware
   setting ("USB Dual Role Device"), mapped for the Deck OLED with BIOS F7G0114 only. While it
   is on, USB drives, hubs and docks may not work on that port.
   - Tested way, from a console in Desktop Mode: `sudo python3 bin/deckwire-gadget usb-mode on`
     ([CLI](#cli-bindeckwire-gadget)), then restart the Deck. The test Deck was switched with
     the command line.
   - The panel offers the same switch when it finds USB mode off. That switch has not been
     tested on a device.
5. **Turn on *Cable to the Mac*** and plug in the Mac. If macOS asks "Allow accessory to
   connect?", click Allow. The panel shows "10.77.90.2 given to the Mac".

Then add the Mac in the Punktfunk client at `10.77.90.2`
([`../mac-host/README.md`](../mac-host/README.md#first-run)).

- **Updating:** install the new `Deckwire.zip` the same way. The cable drops once and comes back
  as it was. A zip with another file name is unpacked over the old folder instead, and a running
  cable keeps its old code until **Restart the cable**.
- **From 0.6.0 or older:** the plugin's name changed from "deckwire" to "Deckwire". Uninstall
  the old one in Decky first, then install the zip within 2 minutes; the cable comes back as it
  was. This path is read from Decky's source and was not watched on a Deck.
- **Uninstalling:** Decky → ⚙ → Plugins → Deckwire → Uninstall. The cable stops and the service
  files are removed. Decky keeps `~/homebrew/settings/deckwire`, where the firmware setting's
  backup is. Not yet run on a Deck.
- **Logs:** the panel's actions in `~/homebrew/logs/deckwire/`; the cable in
  `journalctl -u deckwire-cable`.

## The panel

| Panel | What it does |
|---|---|
| **Mac card** | On top while the Mac is connected: battery with time left, CPU, GPU and heat bars, Mbit/s on the cable against the USB speed, a badge for lid-closed play. Needs the patched host. |
| **Cable to the Mac** | On: installs and starts the cable service. Off: stops it and checks that nothing is left (no process, no USB gadget, no address, no firewall change). Anything left is listed with a **Clean up** button. |
| **Start with the Deck** | The cable starts at boot, but only while the switch above is on. Default off. |
| **Large packets** | Runs the cable at MTU 7986 instead of 1500. Needs a one-time step on the Mac, see below. Default off. |
| **Details** | Cable plugged in or not, USB speed, the Mac's address, firewall, MTU, Mbit/s on the cable and on Wi-Fi, **Check the cable**, versions, the credit. |
| **Check the cable** | Pings the Mac at 1500 bytes and, with Large packets on, at the full size. Says in words what failed. |
| Warnings | "Allow accessory" on the Mac, replug, USB 2 cable, no DHCP request, a stream running over Wi-Fi while the cable is idle, another gadget on the port, a cable started outside the plugin (with **Stop it**). New ones also come as toasts. |
| **Update waiting** | The running cable uses older code than the plugin. **Restart the cable** updates it. |

- What the panel shows is read from the system (`systemctl`, sysfs, `/run/deckwire`), not from
  what it last asked for. It polls every 2 s, only while open.
- Toasts, also with the panel closed: Mac battery at 30% and 10%, "The Mac is hot and may slow
  down", lid-closed play refused or stopping. Toasts during a running stream are not yet tested.
- The Mac card reads `http://10.77.90.2:47970/deckwire/v1/status` (host patch 20): every 2 s with
  the panel open, every 10 s closed, only while the Mac holds its address.

### Large packets

Fewer, bigger packets: the host's send time per frame fell from 4.0 to 2.2 ms (worst 1%: 11.2 to
4.2 ms) on the test setup.

- **One-time setup on the Mac.** macOS ignores the MTU the Deck offers. Find the cable's
  interface, the one with address 10.77.90.2 (`ifconfig | grep -B4 10.77.90.2`, for example
  `en7`), then run `sudo networksetup -setMTU <interface> 7986`. macOS keeps it across replugs.
- Switch off with the Mac still at 7986: harmless. The Mac falls back to 1500 by itself.
- If **Check the cable** says "Large packets do not pass", the Mac lost that setting.

## How it works

- **A system service, not a daemon inside Decky.** `deckwire-cable.service` runs
  `bin/deckwire-gadget up` from a root-owned copy in `/var/lib/deckwire/app`, with its arguments
  in `/etc/deckwire/cable.env`. The plugin's backend only starts, stops and reads it. So the
  cable survives a Decky reload and the switch between Desktop and Game Mode.
- **One USB gadget, one function.** A CDC-NCM network function, built in configfs when the cable
  starts. It keeps the USB identity Deck as Controller used (`054c:0df2`, "DualSense Edge
  Wireless Controller"), because the Mac knows the cable by it: a new identity makes macOS ask
  "Allow accessory" again and forget the MTU setting. `tests/test_identity.py` pins every value.
- **Network.** `10.77.90.0/30`, kept away from NetworkManager. A single-lease DHCP server in pure
  Python serves the Mac on that interface only.
- **Firewall.** SteamOS's firewall rejects the Mac's DHCP request. The plugin puts the cable
  interface in firewalld's trusted zone while the cable is up and puts the old zone back after,
  also after a crash.
- **Watching the link.** A USB 2 link, a Mac that never enumerates the gadget and a missing DHCP
  request each give a warning. The automatic reconnect for a Mac that does not enumerate is
  unit-tested only.

Details, the Decky hooks, the status file and all the edge cases:
[`../docs/plugin-internals.md`](../docs/plugin-internals.md).

## CLI: `bin/deckwire-gadget`

What the service runs. Also usable by hand, as root, in Desktop Mode. SteamOS has no sudo
password until you set one with `passwd`. Decky's zip install drops the executable bit, hence
`python3`:

```sh
sudo python3 bin/deckwire-gadget up [--speed high-speed|super-speed|super-speed-plus] [--no-net] [--mtu N]
sudo python3 bin/deckwire-gadget status [--json]
sudo python3 bin/deckwire-gadget down
sudo python3 bin/deckwire-gadget usb-mode [status|on|off]
```

- `up` builds the gadget, serves DHCP and stays in the foreground until Ctrl-C or `down`. It
  removes everything when it ends. It refuses while another `up` (or the plugin's cable) runs.
- `status` prints the link speed, the lease, the firewall state and each warning.
- `down` stops a running `up` and removes what a crashed one left behind.
- `usb-mode on|off` switches the firmware setting; restart the Deck after it. The original
  value is saved once to `~/homebrew/settings/deckwire/AmdSetup.original`.
- Flags from before 0.6.0 (`--functions`, `--identity`, `--grab`, `--shared`, …) are accepted
  and ignored, so an old `cable.env` still starts the cable.
- Without the plugin: `sudo python3 scripts/deckwire-service.py install` sets up the same boot
  service; `uninstall [--purge]` removes it. With the plugin installed, use the panel.

## Beside Deck as Controller

Both plugins can be installed. Use one at a time.

- Deckwire never touches Deck as Controller's files or settings, and holds nothing while its
  switch is off.
- It refuses to start, and says why, while Deck as Controller's gadget exists or its daemon runs.
- Both set the same firmware switch (USB mode). Each keeps its own backup.

## What differs from upstream

Deckwire started as a fork of Deck as Controller 0.6.8. Since 0.6.0 these parts derive from it:
the USB mode switch in `py_modules/sdcd/usb.py` (byte for byte upstream, with its checks and
firmware backup), the configfs gadget skeleton in `gadget.py`, and the gadget's USB identity.

| Area | Upstream 0.6.8 | Deckwire |
|---|---|---|
| What the port is | A DualSense (one HID function) | A network link (one CDC-NCM function), same identity |
| Names | "Deck as Controller", gadget `deck_as_controller`, `/run/sd-controller*` | "Deckwire", folder and gadget `deckwire`, `/run/deckwire*` |
| Network | none | Fixed address, DHCP server, firewall handling (`net.py`, `dhcp.py`, `firewall.py`, `wired.py`) |
| Running | A daemon inside the plugin | A system unit the panel drives |
| CLI | none | `bin/deckwire-gadget` |
| Panel | Bluetooth controller settings | The cable's control panel and the Mac card |
| Removed | | Bluetooth, the DualSense and mouse/keyboard functions, the controller grab, trackpad mouse, screen blanking, controller profiles; upstream's `.github/` and `docs/` |

## Layout

| Path | What |
|---|---|
| `main.py` | Decky backend: the panel's calls, toasts |
| `py_modules/sdcd/service.py` | The cable unit: install, start, stop, boot, update, uninstall |
| `py_modules/sdcd/gadget.py` | Gadget builder (configfs), the fixed identity, MAC addresses |
| `py_modules/sdcd/wired.py` | Gadget, network and DHCP as one unit; ownership lock; status |
| `py_modules/sdcd/net.py`, `firewall.py`, `dhcp.py` | Address and NetworkManager handling, firewalld, the DHCP server |
| `py_modules/sdcd/macstatus.py` | The Mac's status over the cable |
| `py_modules/sdcd/usb.py` | USB mode switch (upstream) |
| `bin/deckwire-gadget` | The CLI the unit runs |
| `src/` | Panel (TypeScript, React) |
| `scripts/` | `package.sh` (the zip), `deckwire-service.py` (boot service without the plugin) |
| `tests/` | pytest suite with fakes; `tests/ui/` panel logic; `tests/integration/` real-kernel tests |

## Building and testing

Node 22 and pnpm 11.0.8 (`corepack enable` provides it), plus `rsync` and `zip`:

```sh
pnpm install --frozen-lockfile
pnpm typecheck && pnpm test:ui && pnpm build
scripts/package.sh            # out/Deckwire.zip
pytest                        # Python 3.11+, no device, no root
```

- The unit tests run against a fake configfs, a fake systemd and fake network commands.
- `tests/integration/` runs the same code on a real Linux kernel in a throwaway VM, where
  `dummy_hcd` loops the gadget back into the kernel's own USB host. CI runs it on every change.
- How to run that VM yourself, what it showed, and the manual checklists for a real Deck:
  [`../docs/plugin-testing.md`](../docs/plugin-testing.md).

## Troubleshooting

| What you see | Likely cause |
|---|---|
| "USB mode is off" | The firmware setting, step 4 above. After turning it on the Deck must restart. |
| The Mac shows nothing when plugged in | Look for "Allow accessory to connect?" on the Mac. If there is none, unplug and plug in again; this happened once on the first plug-in. |
| USB speed says USB 2 (480 Mbit/s) | The cable. Many USB-C cables carry only USB 2 data. The stream works, at a lower bitrate. |
| The Mac stays on a 169.254 address | The DHCP request did not arrive. `sudo python3 bin/deckwire-gadget status` shows the firewall line and a warning after 20 s. |
| "Large packets do not pass" | The Mac's interface is back at MTU 1500; see [Large packets](#large-packets). |
| "Check the cable" says "No answer" but the stream works | The Mac's firewall is in stealth mode and drops pings. |
| The switch refuses to turn on | The panel names the reason: USB mode off, Deck as Controller in use, or a cable started outside the plugin. |
| "⚠ Stream path": Wi-Fi receives the traffic, the cable almost nothing | The Punktfunk client connected to the Mac's Wi-Fi address. Connect to `10.77.90.2`. |

## Licence

MIT, see [`LICENSE`](LICENSE) (Copyright (c) 2026 jmedina21). Deckwire's changes are under the
same licence. Credits for the whole project: [`../NOTICE.md`](../NOTICE.md).

Steam and Steam Deck are trademarks of Valve Corporation; PlayStation and DualSense of Sony
Interactive Entertainment; Mac of Apple. Not affiliated with or endorsed by any of them.
