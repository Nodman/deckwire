"""deckwire: Decky backend (a fork of Deck as Controller 0.6.8 by jmedina21, MIT).

The panel of deckwire-cable.service. The cable runs as that system unit, never in this
process: the backend starts, stops, enables and reads it (py_modules/sdcd/service.py).
"""
import asyncio
import json
import os
import time

import decky
from sdcd import gadget, macstatus, usb, wired
from sdcd.service import Cable, CableError

WATCH_EVERY = 2.0  # seconds between looks at the cable's warnings, for toasts
DECK_AS_CONTROLLER = ("deck as controller", "deck-as-controller")


def installed_plugins(plugins_dir: str) -> list[dict]:
    """Name and folder of every Decky plugin, from their plugin.json."""
    out = []
    try:
        folders = sorted(os.listdir(plugins_dir))
    except OSError:
        return out
    for folder in folders:
        try:
            with open(os.path.join(plugins_dir, folder, "plugin.json")) as f:
                name = json.load(f).get("name", "")
        except (OSError, ValueError, AttributeError):
            continue
        out.append({"folder": folder, "name": str(name)})
    return out


def has_deck_as_controller(plugins: list[dict]) -> bool:
    return any(p["name"].lower() in DECK_AS_CONTROLLER or p["folder"].lower() in DECK_AS_CONTROLLER
               for p in plugins)


class Traffic:
    """Bits per second on the cable (both ways) and received on Wi-Fi, between two calls.
    Read only when the panel asks (get_state)."""

    def __init__(self, sysfs: str = "/sys"):
        self.sysfs = sysfs
        self.last: tuple[float, dict] | None = None

    def wifi(self) -> list[str]:
        root = os.path.join(self.sysfs, "class/net")
        try:
            return [n for n in os.listdir(root) if os.path.isdir(os.path.join(root, n, "wireless"))]
        except OSError:
            return []

    def _bytes(self, ifname: str, way: str = "rx") -> int | None:
        try:
            with open(os.path.join(self.sysfs, "class/net", ifname, f"statistics/{way}_bytes")) as f:
                return int(f.read())
        except (OSError, ValueError):
            return None

    def sample(self, cable_if: str | None, now: float | None = None) -> dict | None:
        """cable_mbps (received), cable_tx_mbps (sent), wifi_mbps (received)."""
        now = time.monotonic() if now is None else now
        wifi = [self._bytes(n) for n in self.wifi()]
        counts = {"cable": self._bytes(cable_if) if cable_if else None,
                  "cable_tx": self._bytes(cable_if, "tx") if cable_if else None,
                  "wifi": sum(x for x in wifi if x is not None) if any(
                      x is not None for x in wifi) else None}
        last, self.last = self.last, (now, counts)
        if not last or not 0.3 <= now - last[0] <= 10:
            return None
        dt = now - last[0]
        out = {}
        for key, value in counts.items():
            before = last[1].get(key)
            ok = value is not None and before is not None and value >= before
            out[f"{key}_mbps"] = round((value - before) * 8 / dt / 1e6, 1) if ok else None
        return out


class Plugin:
    cable: Cable | None = None
    lock: asyncio.Lock | None = None
    watcher: asyncio.Task | None = None
    traffic: Traffic | None = None
    seen_warnings: set = set()
    last_error: str | None = None
    mac: macstatus.MacStatus | None = None
    alerts: macstatus.Alerts | None = None
    mac_lock: asyncio.Lock | None = None

    # ---- lifecycle --------------------------------------------------------

    async def _main(self):
        self.cable = Cable(decky.DECKY_PLUGIN_DIR,
                           plugin_file=os.path.join(decky.DECKY_PLUGIN_DIR, "plugin.json"))
        self.lock = asyncio.Lock()
        self.traffic = Traffic()
        self.seen_warnings = set()
        self.mac = macstatus.MacStatus()
        self.alerts = macstatus.Alerts()
        self.mac_lock = asyncio.Lock()
        try:
            async with self.lock:
                result = await asyncio.to_thread(self.cable.on_load)
            decky.logger.info("load: %s", result)
        except Exception as e:  # noqa: BLE001  the panel must load anyway
            decky.logger.exception("load failed")
            self.last_error = str(e)
        self.watcher = asyncio.get_event_loop().create_task(self._watch())

    async def _unload(self):
        # Decky reload, disable, restart, or the first half of an update: the cable is a
        # system service and keeps running.
        if self.watcher:
            self.watcher.cancel()

    async def _uninstall(self):
        # Real uninstall AND every update: Decky calls this before both. A new version
        # restores the cable from the note this leaves in /run/deckwire.
        cable = self.cable or Cable(decky.DECKY_PLUGIN_DIR)
        locked = False
        if self.lock:
            try:  # let a running action finish first, but stay inside Decky's 5 s
                await asyncio.wait_for(self.lock.acquire(), 0.5)
                locked = True
            except asyncio.TimeoutError:
                decky.logger.warning("uninstall: an action is still running")
        try:
            lines = await asyncio.to_thread(cable.on_uninstall)
        finally:
            if locked:
                self.lock.release()
        for line in lines:
            decky.logger.warning("uninstall: %s", line)

    # ---- frontend API -----------------------------------------------------

    async def get_version(self) -> str:
        try:
            with open(os.path.join(decky.DECKY_PLUGIN_DIR, "package.json")) as f:
                return json.load(f).get("version", "")
        except (OSError, ValueError):
            return ""

    async def get_state(self) -> dict:
        s = await asyncio.to_thread(self._state)
        s["mac"] = await self._mac(((s.get("link") or {}).get("net")), macstatus.PANEL_EVERY)
        return s

    async def set_power(self, on: bool) -> dict:
        return await self._act(self.cable.turn_on if on else self.cable.turn_off)

    async def set_boot(self, on: bool) -> dict:
        return await self._act(lambda: self.cable.set_boot(bool(on)))

    async def set_mode(self, mode: str, keep_back: bool) -> dict:
        return await self._act(lambda: self.cable.set_mode(str(mode), bool(keep_back)))

    async def set_large(self, on: bool) -> dict:
        return await self._act(lambda: self.cable.set_large(bool(on)))

    async def check_link(self) -> dict:
        """"Check the cable": two pings to the Mac, on demand only."""
        async with self.lock:
            return await asyncio.to_thread(self.cable.check_link)

    async def restart(self) -> dict:
        return await self._act(self.cable.restart)

    async def stop_outside(self) -> dict:
        return await self._act(self.cable.stop_outside)

    async def set_usb_mode(self, enabled: bool) -> dict:
        """USB mode (BIOS "USB Dual Role Device") for the next boot."""
        def switch():
            try:
                usb.set_drd(bool(enabled), decky.DECKY_PLUGIN_SETTINGS_DIR)
            except (RuntimeError, OSError) as e:
                raise CableError(str(e))
        return await self._act(switch)

    # ---- helpers ----------------------------------------------------------

    async def _act(self, fn) -> dict:
        """One change at a time. The answer is the state read afterwards, never the request."""
        async with self.lock:
            try:
                await asyncio.to_thread(fn)
                self.last_error = None
            except CableError as e:
                self.last_error = str(e)
                await decky.emit("error", str(e))
            except Exception as e:  # noqa: BLE001
                decky.logger.exception("action failed")
                self.last_error = f"Unexpected error: {e}"
                await decky.emit("error", self.last_error)
        return await self.get_state()

    async def _mac(self, net: dict | None, every: float) -> dict | None:
        """The Mac's status, fetched at most once per `every` and only while the Mac holds the
        cable's lease. Toasts on its edges."""
        try:
            address = macstatus.mac_address(net)
            async with self.mac_lock:
                if address is None:
                    if self.mac.clear():
                        await self._mac_toasts(None)
                    return None
                if self.mac.due(address, every):
                    reading = await asyncio.to_thread(macstatus.fetch, address)
                    self.mac.store(address, reading)
                    await self._mac_toasts(reading)
                return self.mac.view()
        except Exception:  # noqa: BLE001  the panel must load anyway
            decky.logger.exception("mac status")
            return None

    async def _mac_toasts(self, reading: dict | None):
        for text in self.alerts.update(reading):
            await decky.emit("mac", text)

    def _state(self) -> dict:
        s = self.cable.status()
        link = s["link"] or {}
        net = link.get("net") or {}
        s["traffic"] = self.traffic.sample(net.get("ifname") or link.get("ncm_ifname"))
        s["link_max_mbps"] = (gadget.speed_mbps(link.get("speed"))
                              if link.get("udc_state") == "configured" else None)
        s["usb"] = usb.drd_status()
        plugins_dir = os.path.dirname(decky.DECKY_PLUGIN_DIR.rstrip("/"))
        s["deck_as_controller_installed"] = has_deck_as_controller(installed_plugins(plugins_dir))
        s["action_error"] = self.last_error
        return s

    async def _watch(self):
        """A toast for each new warning while the cable runs (Allow on the Mac, replug,
        USB 2 cable), also with the panel closed. Reads one file; asks the Mac for its status
        every 10 s only while it holds the lease."""
        while True:
            try:
                state = wired.read_state(self.cable.paths.state_file)
                warnings = set((state or {}).get("warnings") or [])
                for text in sorted(warnings - self.seen_warnings):
                    await decky.emit("warning", text)
                self.seen_warnings = warnings
                await self._mac((state or {}).get("net"), macstatus.WATCH_EVERY)
            except Exception:  # noqa: BLE001
                decky.logger.exception("watch")
            await asyncio.sleep(WATCH_EVERY)
