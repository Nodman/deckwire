"""The cable as a system unit, driven as the Decky plugin drives it (sdcd.service.Cable):
real systemd, real firewalld, a real gadget on dummy_hcd, a real DHCP client.
Off must mean off: unit stopped and disabled, no process, no gadget, firewall undone, no
DHCP server, no files."""
import os
import shutil
import stat
import subprocess
import time

import pytest

import kit
from sdcd import service
from test_it_net import Dhcpcd, firewalld  # noqa: F401  (fixture)

UNIT = service.UNIT_NAME


def systemctl(*args) -> str:
    return kit.sh("systemctl", *args, check=False).stdout.strip()


@pytest.fixture
def cable(monkeypatch):
    # Decky gives _uninstall 5 s; a slow VM needs longer to stop the unit.
    monkeypatch.setattr(service, "UNINSTALL_BUDGET", 20.0)
    c = service.Cable(kit.PLUGIN, plugin_file=os.path.join(kit.PLUGIN, "plugin.json"))
    yield c
    c.turn_off()
    c.on_uninstall()
    for path in (c.paths.handover_file,):
        if os.path.exists(path):
            os.remove(path)
    shutil.rmtree(c.paths.config_dir, ignore_errors=True)
    shutil.rmtree(c.paths.var_dir, ignore_errors=True)
    if os.path.exists(c.paths.unit_file):
        os.remove(c.paths.unit_file)
    systemctl("daemon-reload")
    systemctl("reset-failed", UNIT)


def our_processes() -> list[str]:
    out = subprocess.run(["pgrep", "-af", "deckwire-gadget|-m sdcd"], capture_output=True,
                         text=True).stdout
    return [line for line in out.splitlines() if "pgrep" not in line]


def dhcp_servers() -> list[str]:
    out = kit.sh("ss", "-H", "-uln", "sport = :67", check=False).stdout
    return [line for line in out.splitlines() if line.strip()]


def assert_off(c: service.Cable):
    assert c.leftovers() == []
    assert systemctl("is-active", UNIT) in ("inactive", "failed", "unknown")
    assert systemctl("is-enabled", UNIT) in ("disabled", "not-found", "")
    assert our_processes() == []
    assert dhcp_servers() == []
    kit.assert_clean()


def wait_configured(c: service.Cable) -> dict:
    def ready():
        s = c.status()
        link = s["link"] or {}
        return s if link.get("udc_state") == "configured" and (link.get("net") or {}).get(
            "ifname") else None
    s = kit.wait_for(ready, 60, 0.5)
    assert s, (c.status(), c.last_error())
    return s


def host_end() -> str:
    vid = int(kit.read(os.path.join(kit.CONFIGFS, "deckwire", "idVendor")), 16)
    pid = int(kit.read(os.path.join(kit.CONFIGFS, "deckwire", "idProduct")), 16)
    dev = kit.host_device(vid, pid)
    assert dev
    hif = kit.host_netdev(dev)
    assert hif, "cdc_ncm made no interface"
    return hif


def test_on_then_off_with_firewall_and_dhcp(firewalld, cable, tmp_path):  # noqa: F811
    assert cable.on_load() == "nothing to do"  # a fresh install starts nothing
    assert_off(cable)
    cable.turn_on()
    s = wait_configured(cable)
    assert s["state"] == "on" and s["running"]["mode"] == "network"
    assert s["unit"]["enabled"] is False  # "Start with the Deck" is off by default
    for root, dirs, files in os.walk(cable.paths.app_dir):
        for path in [root, *(os.path.join(root, f) for f in files)]:
            st = os.stat(path)
            assert st.st_uid == 0 and not st.st_mode & (stat.S_IWGRP | stat.S_IWOTH), path
    assert kit.wait_for(lambda: (cable.status()["link"]["net"].get("firewall") or {})
                        .get("opened"), 30), cable.status()
    assert kit.firewall_zone("usb0") == "trusted"
    assert dhcp_servers()
    hif = host_end()
    with kit.netns("mac") as ns:
        kit.move_to_ns(hif, ns)
        client = Dhcpcd({"tmp": tmp_path}, hif)
        try:
            assert client.leased(), client.output()
            assert kit.wait_for(lambda: cable.status()["link"]["net"]["leased"], 15)
        finally:
            client.stop()
        assert cable.turn_off() == []
    assert_off(cable)
    assert kit.firewall_zone("usb0") is None


def test_start_with_the_deck_only_while_on(cable):
    cable.set_boot(True)
    assert systemctl("is-enabled", UNIT) in ("not-found", "disabled", "")
    cable.turn_on()
    wait_configured(cable)
    assert systemctl("is-enabled", UNIT) == "enabled"
    assert cable.turn_off() == []
    assert_off(cable)
    assert cable.status()["config"]["boot"] is True


def test_a_killed_cable_is_cleaned_up(cable):
    cable.turn_on()
    wait_configured(cable)
    systemctl("kill", "-s", "KILL", "--kill-whom=main", UNIT)
    assert cable.turn_off() == []
    assert_off(cable)


def test_update_restores_and_uninstall_leaves_nothing(cable):
    cable.set_boot(True)
    cable.turn_on()
    wait_configured(cable)
    assert cable.on_uninstall() == []  # Decky's _uninstall before an update
    assert_off(cable)
    assert not os.path.exists(cable.paths.unit_file) and not os.path.exists(cable.paths.app_dir)
    new = service.Cable(kit.PLUGIN, plugin_file=os.path.join(kit.PLUGIN, "plugin.json"))
    assert new.on_load() == "restored after an update: on"
    wait_configured(new)
    assert systemctl("is-enabled", UNIT) == "enabled"
    assert new.on_uninstall() == []  # a real uninstall
    assert_off(new)


def test_the_unit_does_not_start_without_the_plugin(cable, tmp_path):
    """After an uninstall whose _uninstall Decky skipped: the unit is still enabled, but the
    plugin's files are gone, so it doesn't start."""
    plugin_json = tmp_path / "plugin.json"
    plugin_json.write_text("{}")
    c = service.Cable(kit.PLUGIN, plugin_file=str(plugin_json))
    c.set_boot(True)
    c.turn_on()
    wait_configured(c)
    systemctl("stop", UNIT)
    plugin_json.unlink()
    systemctl("start", UNIT)
    assert systemctl("is-active", UNIT) == "inactive"
    assert our_processes() == []


def test_bad_arguments_fail_once_and_are_named(cable):
    """A cable.env `up` can't parse (edited by hand): exit 2, no retry loop, the reason shown."""
    cable.turn_on()
    wait_configured(cable)
    systemctl("stop", UNIT)
    service.write_file(cable.paths.config_file, service.config_text("--functions ncm --bogus"))
    systemctl("start", UNIT)
    assert kit.wait_for(lambda: cable.unit()["active"] == "failed", 30), cable.unit()
    time.sleep(15)  # longer than RestartSec: a retry would show by now
    unit = cable.unit()
    assert unit["active"] == "failed" and unit["restarts"] == 0, unit
    s = cable.status()
    assert s["state"] == "failed" and "unrecognized arguments: --bogus" in (s["error"] or ""), s
    assert cable.turn_off() == []  # and off still means off
    assert_off(cable)
    cable.turn_on()  # the cable.env is reset to network only
    wait_configured(cable)
