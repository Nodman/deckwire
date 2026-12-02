"""The network gadget on a real kernel: build, bind, what the host enumerates, status, down.

Proves: configfs accepts the plugin's attributes in the plugin's order; libcomposite binds the
gadget to a UDC; Linux's USB host stack enumerates it with the descriptors asserted below at
the negotiated speed; `status` reports what sysfs says; teardown leaves nothing; failures and
signals clean up. dummy_hcd is not the Deck's dwc3: endpoint budget, SuperSpeed link training
and a macOS host are not tested here.
"""
import json
import os
import signal

import pytest

import kit

EDGE_VID, EDGE_PID = 0x054C, 0x0DF2  # the identity the Mac knows (tests/test_identity.py)
# speed option -> (sysfs `speed` on the host side, UDC current_speed, bcdUSB the host sees)
# The bcdUSB the plugin writes is not what the host sees: composite.c sets it from the speed
# actually connected at, on a SuperSpeed-capable controller (dummy_hcd here, dwc3 on the Deck)
# 0x0320 at SuperSpeed and 0x0210 at high speed (0x0200/0x0201 only on USB 2 controllers).
# dummy_hcd stops at SuperSpeed (5 Gb/s), so super-speed-plus connects at super-speed.
SPEEDS = {"high-speed": ("480", "high-speed", 0x0210),
          "super-speed": ("5000", "super-speed", 0x0320),
          "super-speed-plus": ("5000", "super-speed", 0x0320)}
CDC, CDC_DATA = 2, 10
# What a cable.env from before 0.6.0 may hold: accepted, ignored, same gadget.
OLD_FLAGS = ("--functions", "ncm,dualsense,mousekbd", "--identity", "neutral", "--shared",
             "--mask", "l4,r4,l5,r5")


def check_enumerated(up, speed: str, tag: str) -> str:
    """The host's and the plugin's view of a running `up`; returns the host's device path."""
    first = up.wait_started()
    dev = kit.host_device(EDGE_VID, EDGE_PID)
    assert dev, f"the host never enumerated {EDGE_VID:04x}:{EDGE_PID:04x}:\n{up.stderr()}"
    host_speed, udc_speed, bcd = SPEEDS[speed]

    desc = kit.parse_descriptors(dev)
    kit.save(f"lsusb-{tag}.txt", kit.sh("lsusb", "-v", "-d", f"{EDGE_VID:04x}:{EDGE_PID:04x}",
                                        check=False).stdout)
    strings = kit.usb_strings(dev)
    assert strings["speed"] == host_speed
    assert desc["bcdUSB"] == bcd
    assert (desc["idVendor"], desc["idProduct"]) == (EDGE_VID, EDGE_PID)
    assert (desc["class"], desc["subclass"], desc["protocol"]) == (0xEF, 0x02, 0x01)
    iads = desc["configs"][0]["iads"]
    assert [(i["first"], i["count"], i["class"], i["subclass"]) for i in iads] == \
        [(0, 2, CDC, 0x0D)], iads
    assert strings["manufacturer"] == "Sony Interactive Entertainment"
    assert strings["product"] == "DualSense Edge Wireless Controller"
    assert strings["serial"]  # empty serial numbers upset Windows
    assert len(desc["configs"]) == 1

    got = kit.interfaces(desc)
    assert [i["class"] for i in got] == [CDC, CDC_DATA]  # nothing but the network
    assert got[0]["subclass"] == 0x0D  # NCM
    data_alts = [i for i in kit.interfaces(desc, alt=None) if i["class"] == CDC_DATA]
    assert [i["num_endpoints"] for i in data_alts] == [0, 2]  # alt 0 idle, alt 1 bulk
    bulk = data_alts[1]["endpoints"]
    assert {e["attributes"] & 3 for e in bulk} == {2}
    assert {e["max_packet"] for e in bulk} == {1024 if host_speed == "5000" else 512}
    assert kit.wait_for(lambda: kit.interface_driver(dev, 0) == "cdc_ncm", 10)

    st = kit.status()
    kit.save(f"status-{tag}.json", json.dumps(st, indent=2))
    assert st["gadget"] is True and st["udc"] == kit.UDC
    assert st["functions"] == ["ncm"]
    assert st["udc_state"] == "configured"
    assert st["speed"] == udc_speed and st["max_speed"] == speed
    assert st["udc_max_speed"] == "super-speed"
    assert st["owner"] == "deckwire-gadget" and st["owner_pid"] == up.proc.pid
    assert first["speed"] == udc_speed and first["udc_state"] == "configured"
    assert first["gadget"]["vendor_id"] == f"{EDGE_VID:04x}"
    assert st["ncm_ifname"] == "usb0"  # nothing renamed the gadget's interface
    assert st["net"]["deck_ip"] == "10.77.90.1" and st["net"]["mac_ip"] == "10.77.90.2"
    assert "10.77.90.1/30" in kit.sh("ip", "-br", "addr", "show", "usb0").stdout
    assert os.path.exists(kit.NM_CONF)
    assert udc_speed in kit.cli("status", check=True).stdout
    return dev


@pytest.mark.parametrize("speed", list(SPEEDS))
def test_up_enumerates_and_down_leaves_nothing(speed):
    with kit.Up("--speed", speed) as up:
        dev = check_enumerated(up, speed, speed)
        assert kit.cli("down", check=True).returncode == 0
        assert up.proc.wait(20) == 0  # `down` stopped the owner, which cleaned up
    assert kit.host_gone(dev)
    kit.assert_clean()
    assert kit.status()["gadget"] is False


def test_old_controller_flags_build_the_same_network_gadget():
    """A stored cable.env from 0.5.x or older: `up` starts, network only, and says so once."""
    with kit.Up(*OLD_FLAGS) as up:
        dev = check_enumerated(up, "super-speed-plus", "old-flags")
        assert "ignored (network only since 0.6.0)" in up.stderr()
        assert up.stop() == 0
    assert kit.host_gone(dev)
    kit.assert_clean()


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGHUP, signal.SIGINT])
def test_signal_cleans_up(sig):
    with kit.Up() as up:
        up.wait_started()
        dev = kit.host_device(EDGE_VID, EDGE_PID)
        assert dev
        assert up.stop(sig) == 0
    assert kit.host_gone(dev)
    kit.assert_clean()


def test_second_instance_is_refused_and_the_first_keeps_working():
    with kit.Up() as first:
        first.wait_started()
        dev = kit.host_device(EDGE_VID, EDGE_PID)
        second = kit.cli("up", timeout=60)
        assert second.returncode == 1
        assert "in use by deckwire-gadget" in second.stdout
        assert first.proc.poll() is None
        st = kit.status()
        assert st["udc_state"] == "configured" and st["owner_pid"] == first.proc.pid
        assert os.path.exists(dev) and os.path.exists(kit.NM_CONF)
        assert first.stop() == 0
    kit.assert_clean()


def test_build_failing_half_way_leaves_nothing():
    """Binding fails after the gadget is built, its NetworkManager file written and the
    network prepared: another gadget holds the UDC (as Deck as Controller's would)."""
    blocker = kit.CONFIGFS + "/deckwire_it_blocker"
    os.mkdir(blocker)
    try:
        os.mkdir(blocker + "/configs/c.1")
        os.mkdir(blocker + "/functions/hid.x")
        kit.write(blocker + "/functions/hid.x/report_length", "8")
        with open(blocker + "/functions/hid.x/report_desc", "wb") as f:
            f.write(bytes([0x05, 0x01, 0x09, 0x06, 0xA1, 0x01, 0xC0]))
        os.symlink(blocker + "/functions/hid.x", blocker + "/configs/c.1/hid.x")
        kit.write(blocker + "/UDC", kit.UDC)
        r = kit.cli("up", timeout=60)
        assert r.returncode == 1
        assert "in use by the gadget 'deckwire_it_blocker'" in r.stdout
        assert os.listdir(kit.CONFIGFS) == ["deckwire_it_blocker"]  # theirs is untouched
        assert kit.read(blocker + "/UDC") == kit.UDC
    finally:
        from sdcd import gadget as g
        g.Gadget(name="deckwire_it_blocker").teardown()
    kit.assert_clean()


def test_kernel_refusing_a_value_cleans_up(tmp_path):
    """configfs refuses a write half way through the build (an NCM address the kernel can't
    parse, injected by a wrapper): everything built before it is removed."""
    driver = tmp_path / "bad_mac.py"
    driver.write_text(
        "import sys, importlib.machinery, importlib.util\n"
        f"sys.path.insert(0, {os.path.join(kit.PLUGIN, 'py_modules')!r})\n"
        "from sdcd import gadget\n"
        "real = gadget.ncm_macs\n"
        "gadget.ncm_macs = lambda serial: ('zz:not:a:mac', real(serial)[1])\n"
        f"loader = importlib.machinery.SourceFileLoader('cli', {kit.CLI!r})\n"
        "spec = importlib.util.spec_from_loader('cli', loader)\n"
        "cli = importlib.util.module_from_spec(spec)\n"
        "loader.exec_module(cli)\n"
        "sys.exit(cli.main(sys.argv[1:]))\n")
    r = kit.sh("python3", str(driver), "up", check=False, timeout=60)
    assert r.returncode == 1, r.stdout
    assert "Invalid argument" in r.stdout
    kit.assert_clean()
