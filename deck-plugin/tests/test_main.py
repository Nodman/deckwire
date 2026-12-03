"""main.py, the Decky backend, with a fake `decky` module: Decky's hooks in the order Decky
calls them (decky-loader: _main on load; _unload on reload, disable and restart; _unload then
_uninstall on uninstall and on every update)."""
import asyncio
import importlib.util
import json
import os
import sys
import types

import pytest

from fake_systemd import FakeSystemd, make_paths, make_source
from sdcd import service, usb
from sdcd.service import UNIT_NAME

MAIN = os.path.join(os.path.dirname(__file__), "..", "main.py")


class Decky(types.ModuleType):
    def __init__(self, plugin_dir: str, settings_dir: str):
        super().__init__("decky")
        self.DECKY_PLUGIN_DIR = plugin_dir
        self.DECKY_PLUGIN_SETTINGS_DIR = settings_dir
        self.events: list[tuple] = []
        import logging
        self.logger = logging.getLogger("decky-test")

    async def emit(self, event, *args):
        self.events.append((event, *args))


@pytest.fixture
def world(tmp_path, monkeypatch):
    plugins = tmp_path / "homebrew/plugins"
    source = make_source(str(plugins / "deckwire"))
    paths = make_paths(str(tmp_path / "root"))
    fake = FakeSystemd(paths)
    decky = Decky(source, str(tmp_path / "settings"))
    monkeypatch.setitem(sys.modules, "decky", decky)
    spec = importlib.util.spec_from_file_location("deckwire_main", MAIN)
    main = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(main)
    clock = [1000.0]

    def cable(source, plugin_file=None):
        return service.Cable(source, paths, run=fake, plugin_file=plugin_file, owner=None,
                             clock=lambda: clock[0])
    monkeypatch.setattr(main, "Cable", cable)
    traffic = main.Traffic
    monkeypatch.setattr(main, "Traffic", lambda: traffic(str(tmp_path / "sys")))
    monkeypatch.setattr(usb, "drd_status",
                        lambda: {"bios": "F7G0114", "active": True, "configured": True})
    return main, decky, fake, paths, clock


def run(coro):
    return asyncio.run(coro)


async def load(main):
    plugin = main.Plugin()
    await plugin._main()
    return plugin


async def unload(plugin):
    await plugin._unload()


def test_load_reload_and_power(world):
    main, decky, fake, paths, _ = world

    async def scenario():
        p = await load(main)
        s = await p.get_state()
        assert s["state"] == "off" and s["leftovers"] == [] and fake.verbs() == []
        assert s["link_max_mbps"] is None
        s = await p.set_power(True)
        assert s["state"] == "on" and s["action_error"] is None
        assert s["link_max_mbps"] == 10000  # the bar's full scale: the negotiated USB speed
        await unload(p)  # Decky reload: the cable keeps running
        assert fake.units[UNIT_NAME]["active"] == "active"
        p = await load(main)
        s = await p.set_power(False)
        assert s["state"] == "off" and s["leftovers"] == []
        await unload(p)
    run(scenario())


def test_large_packets_switch(world):
    main, decky, fake, paths, _ = world

    async def scenario():
        p = await load(main)
        s = await p.set_large(True)
        assert s["config"]["large"] is True and s["config"]["mode"] == "network"
        assert (await p.check_link())["lines"] == ["The cable is off."]
        await unload(p)
    run(scenario())


def test_errors_reach_the_panel_and_a_toast(world):
    main, decky, fake, paths, _ = world
    fake.units[service.OLD_UNIT].update(active="active", sub="running", pid=77)

    async def scenario():
        p = await load(main)
        s = await p.set_power(True)
        assert service.OLD_UNIT in s["action_error"] and s["state"] == "off"
        assert decky.events[-1][0] == "error"
        await unload(p)
    run(scenario())


def test_update_keeps_the_cable_and_uninstall_leaves_nothing(world):
    main, decky, fake, paths, clock = world

    async def scenario():
        p = await load(main)
        await p.set_boot(True)
        await p.set_power(True)
        await unload(p)
        await p._uninstall()  # first half of an update
        assert fake.units[UNIT_NAME]["active"] == "inactive"
        clock[0] += 20
        p = await load(main)  # the new version
        s = await p.get_state()
        assert s["state"] == "on" and s["unit"]["enabled"]
        await unload(p)
        await p._uninstall()  # a real uninstall: nothing loads after it
        assert fake.units[UNIT_NAME]["active"] == "inactive"
        assert not fake.units[UNIT_NAME]["enabled"]
        assert not os.path.exists(paths.unit_file) and not os.path.exists(paths.app_dir)
    run(scenario())


def test_warnings_become_toasts_once(world):
    main, decky, fake, paths, _ = world
    main.WATCH_EVERY = 0.01

    async def scenario():
        p = await load(main)
        service.write_file(paths.state_file,
                           '{"warnings": ["Click Allow on the Mac"], "pid": 1}')
        await asyncio.sleep(0.1)
        await unload(p)
        assert decky.events.count(("warning", "Click Allow on the Mac")) == 1
    run(scenario())


def bare_main(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "decky", Decky(str(tmp_path), str(tmp_path)))
    spec = importlib.util.spec_from_file_location("deckwire_main", MAIN)
    main = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(main)
    return main


def test_deck_as_controller_is_found(tmp_path, monkeypatch):
    main = bare_main(tmp_path, monkeypatch)
    for folder, name in (("deck-as-controller", "Deck as Controller"), ("punktfunk", "Punktfunk")):
        service.write_file(str(tmp_path / folder / "plugin.json"), f'{{"name": "{name}"}}')
    found = main.installed_plugins(str(tmp_path))
    assert main.has_deck_as_controller(found)
    assert not main.has_deck_as_controller([p for p in found if p["folder"] == "punktfunk"])


def test_shown_name_and_zip_name_match():
    """Decky lists the plugin by plugin.json's name and updates cleanly only from a zip of that name."""
    root = os.path.dirname(MAIN)
    with open(os.path.join(root, "plugin.json")) as f:
        assert json.load(f)["name"] == "Deckwire"
    with open(os.path.join(root, "scripts", "package.sh")) as f:
        script = f.read()
    assert 'NAME="deckwire"' in script and 'ZIP="Deckwire.zip"' in script


def test_traffic_rates(tmp_path, monkeypatch):
    main = bare_main(tmp_path, monkeypatch)
    net = tmp_path / "class/net"
    for name, wireless in (("usb0", False), ("wlan0", True)):
        os.makedirs(net / name / "statistics")
        if wireless:
            os.makedirs(net / name / "wireless")

    def rx(name, value, way="rx"):
        (net / name / f"statistics/{way}_bytes").write_text(str(value))
    t = main.Traffic(str(tmp_path))
    rx("usb0", 0)
    rx("usb0", 0, "tx")
    rx("wlan0", 0)
    assert t.sample("usb0", now=0.0) is None
    rx("usb0", 150_000_000)  # 600 Mbit in 2 s, the panel's poll
    rx("usb0", 3_000_000, "tx")
    rx("wlan0", 250_000)
    assert t.sample("usb0", now=2.0) == {"cable_mbps": 600.0, "cable_tx_mbps": 12.0,
                                         "wifi_mbps": 1.0}
    rx("usb0", 100, "tx")  # counter reset (interface rebuilt): no negative rate
    assert t.sample("usb0", now=4.0)["cable_tx_mbps"] is None
    assert t.sample(None, now=6.0) == {"cable_mbps": None, "cable_tx_mbps": None,
                                       "wifi_mbps": 0.0}


def test_link_full_scale():
    from sdcd import gadget
    assert gadget.speed_mbps("super-speed-plus") == 10000
    assert gadget.speed_mbps("high-speed") == 480
    assert gadget.speed_mbps(None) is None and gadget.speed_mbps("weird") is None


MAC_STATUS = {"battery": {"pct": 50.0, "charging": False, "on_ac": False, "minutes_left": 90.0},
              "cpu_pct": 10.0, "gpu_pct": 40.0, "thermal": "nominal", "chip_c": 50.0,
              "battery_c": 33.0, "lid_closed": True,
              "lid_awake": {"setting": True, "state": "stopping", "reason": "battery 19 floor 20"},
              "sessions": 1, "host_version": "0.48.0", "patches": 20}


@pytest.fixture
def mac_fetch(world, monkeypatch):
    main = world[0]
    calls = []

    def fetch(address):
        calls.append(address)
        return MAC_STATUS
    monkeypatch.setattr(main.macstatus, "fetch", fetch)
    return calls


def test_mac_status_not_fetched_without_a_lease(world, mac_fetch):
    main, decky, fake, paths, _ = world
    main.WATCH_EVERY = 0.01

    async def scenario():
        p = await load(main)
        s = await p.get_state()
        assert s["mac"] is None
        service.write_file(paths.state_file, '{"pid": 1, "net": {"leased": false, "up": true, '
                           '"client_ip": null, "mac_ip": "192.0.2.2"}}')
        await asyncio.sleep(0.1)
        await unload(p)
    run(scenario())
    assert mac_fetch == []
    assert not [e for e in decky.events if e[0] == "mac"]


def test_mac_status_watch_fetches_every_10_s_and_toasts(world, mac_fetch):
    main, decky, fake, paths, _ = world
    main.WATCH_EVERY = 0.01

    async def scenario():
        p = await load(main)
        service.write_file(paths.state_file, '{"pid": 1, "net": {"leased": true, "up": true, '
                           '"client_ip": "192.0.2.2", "mac_ip": "192.0.2.9"}}')
        await asyncio.sleep(0.1)
        assert mac_fetch == ["192.0.2.2"]  # once: the next is due after 10 s
        assert decky.events.count(("mac", "Lid-closed play stops; the Mac will sleep with the "
                                          "lid closed: battery 19 floor 20.")) == 1
        os.remove(paths.state_file)  # the Mac slept: link down, lease gone
        await asyncio.sleep(0.1)
        await unload(p)
    run(scenario())
    assert ("mac", "The Mac went silent after: battery 19 floor 20.") in decky.events


def test_mac_status_for_the_panel_at_most_every_2_s(world, mac_fetch, monkeypatch):
    main, decky, fake, paths, _ = world
    net = {"leased": True, "up": True, "client_ip": "192.0.2.2"}

    async def scenario():
        p = await load(main)
        p.watcher.cancel()
        now = [0.0]
        p.mac.clock = lambda: now[0]
        first = await p._mac(net, main.macstatus.PANEL_EVERY)
        assert first["ok"] and first["cpu_pct"] == 10.0
        now[0] = 1.9
        assert await p._mac(net, main.macstatus.PANEL_EVERY) == first
        assert len(mac_fetch) == 1
        now[0] = 2.0
        await p._mac(net, main.macstatus.PANEL_EVERY)
        assert len(mac_fetch) == 2
        monkeypatch.setattr(main.macstatus, "fetch", lambda address: None)  # old host
        now[0] = 4.0
        assert await p._mac(net, main.macstatus.PANEL_EVERY) == {"ok": False}
        assert await p._mac(None, main.macstatus.PANEL_EVERY) is None
    run(scenario())
