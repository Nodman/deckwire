# Deck plugin: tests and checklists

Developer notes for [`deck-plugin/`](../deck-plugin/), moved here from the plugin README on
4 December 2026.

- The first two sections describe the automated tests on a real Linux kernel. They run in CI
  (workflow `deckwire gadget`).
- The two checklists are for a person with a Deck and a Mac. They were written before each
  feature was tried on the device, so their wording is "check that…".
- Which lines were really run, and when, is in [`test-ledger.md`](test-ledger.md). In short, on
  the test Deck (OLED) by 3 December 2026: take-over, off means off, on, a stream over the cable,
  Large packets on, Check the cable, the Mac card, and the 0.6.0 update (items 32 to 35 and 38).
- Not run on a device: start at boot, sleep and wake, dock, update with the same zip, uninstall,
  Large packets off again, the Mac set back to 1500, the USB 2 warning, toasts during a stream.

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
  NetworkManager: see [USB network](plugin-internals.md#usb-network) for what keeps it off `usb0`, checked with a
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
Deck, see [The USB gadget](plugin-internals.md#the-usb-gadget)); real throughput; macOS's NCM/DHCP stack and the
"Allow accessory" prompt; SteamOS's own NetworkManager configuration and its older kernel (6.16 /
6.18 in SteamOS 3.8; the tests ran on 7.2).

## Running the real-kernel tests yourself

From `deck-plugin/`, on a Linux host (KVM preferred; root for the image build):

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

On the Deck, in this order. Write pass or fail after each line. Commands are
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

**Large packets** (the Mac set once to 7986, see the plugin README, "Large packets")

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

On a real Deck and Mac. The items dummy_hcd already answered on Linux are left out (see above).
Enumeration, link speed and throughput were Phase 0 test 3 ([`phase0/README.md`](../phase0/README.md))
and are not repeated here. Several lines below were seen during the device sessions without being
ticked one by one: the Mac gets 10.77.90.2 with no manual firewall command, and the same
address after a replug ([`test-ledger.md`](test-ledger.md)).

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

