import os

import pytest

from fakes import FakeConfigfs, make_sysfs
from sdcd import gadget as g

SERIAL = "AABBCCDDEEFF"
HOST_MAC, DEV_MAC = g.ncm_macs("FVAA12345678")


def spec(speed="super-speed-plus"):
    return g.build_spec(speed, SERIAL, "FVAA12345678")


@pytest.fixture
def tree(tmp_path):
    fs = FakeConfigfs(str(tmp_path / "config"))
    sysfs = make_sysfs(str(tmp_path / "sys"))
    devfs = str(tmp_path / "dev")
    os.makedirs(devfs)
    runs = []
    gadget = g.Gadget(configfs=fs.configfs, sysfs=sysfs, devfs=devfs, fs=fs,
                      run=lambda *a: runs.append(a))
    return fs, gadget, runs, sysfs, devfs


def test_build_exact(tree):
    """The network gadget, write by write (tests/test_identity.py pins the identity)."""
    fs, gadget, _, _, _ = tree
    gadget.build(spec())
    assert fs.log == [
        ("mkdir", "deckwire", None),
        ("write", "deckwire/idVendor", "0x054c"),
        ("write", "deckwire/idProduct", "0x0df2"),
        ("write", "deckwire/bcdDevice", "0x0100"),
        ("write", "deckwire/bcdUSB", "0x0320"),
        ("write", "deckwire/bDeviceClass", "0xef"),
        ("write", "deckwire/bDeviceSubClass", "0x02"),
        ("write", "deckwire/bDeviceProtocol", "0x01"),
        ("write", "deckwire/max_speed", "super-speed-plus"),
        ("mkdir", "deckwire/strings/0x409", None),
        ("write", "deckwire/strings/0x409/manufacturer", "Sony Interactive Entertainment"),
        ("write", "deckwire/strings/0x409/product", "DualSense Edge Wireless Controller"),
        ("write", "deckwire/strings/0x409/serialnumber", SERIAL),
        ("mkdir", "deckwire/configs/c.1", None),
        ("write", "deckwire/configs/c.1/MaxPower", 500),
        ("mkdir", "deckwire/configs/c.1/strings/0x409", None),
        ("write", "deckwire/configs/c.1/strings/0x409/configuration", "ncm"),
        ("mkdir", "deckwire/functions/ncm.usb0", None),
        ("write", "deckwire/functions/ncm.usb0/dev_addr", DEV_MAC),
        ("write", "deckwire/functions/ncm.usb0/host_addr", HOST_MAC),
        ("symlink", "deckwire/configs/c.1/ncm.usb0", "deckwire/functions/ncm.usb0"),
    ]
    assert gadget.linked_functions() == ["ncm"]


@pytest.mark.parametrize("speed,bcd", [("high-speed", "0x0200"), ("super-speed", "0x0300"),
                                       ("super-speed-plus", "0x0320")])
def test_speed_sets_bcdusb(tree, speed, bcd):
    fs, gadget, _, _, _ = tree
    gadget.build(spec(speed))
    writes = {p: v for op, p, v in fs.log if op == "write"}
    assert writes["deckwire/bcdUSB"] == bcd and writes["deckwire/max_speed"] == speed


def test_teardown_order(tree):
    fs, gadget, _, _, _ = tree
    gadget.build(spec())
    gadget.bind("dwc3.1.auto")
    fs.log.clear()
    assert gadget.teardown() is True
    assert fs.log == [
        ("write", "deckwire/UDC", "\n"),
        ("unlink", "deckwire/configs/c.1/ncm.usb0", None),
        ("rmdir", "deckwire/configs/c.1/strings/0x409", None),
        ("rmdir", "deckwire/configs/c.1", None),
        ("rmdir", "deckwire/functions/ncm.usb0", None),
        ("rmdir", "deckwire/strings/0x409", None),
        ("rmdir", "deckwire", None),
    ]
    assert os.listdir(fs.gadgets) == []
    assert gadget.teardown() is False  # nothing left: a no-op


def old_hid_gadget(fs, gadget):
    """What a version before 0.6.0 left with its USB controller on: HID functions linked."""
    gadget.build(spec())
    for name in ("hid.dualsense", "hid.mousekbd"):
        fs.mkdir(os.path.join(gadget.root, "functions", name))
        fs.symlink(os.path.join(gadget.root, "functions", name),
                   os.path.join(gadget.root, "configs", "c.1", name))


def test_teardown_removes_an_older_versions_hid_functions(tree):
    fs, gadget, _, _, _ = tree
    old_hid_gadget(fs, gadget)
    fs.mkdir(os.path.join(gadget.root, "configs", "c.2"))
    fs.mkdir(os.path.join(gadget.root, "configs", "c.2", "strings", "0x409"))
    fs.symlink(os.path.join(gadget.root, "configs", "c.1"), os.path.join(gadget.root, "os_desc", "c.1"))
    assert gadget.linked_functions() == ["ncm"]
    gadget.teardown()
    assert os.listdir(fs.gadgets) == []


def test_build_replaces_an_old_gadget(tree):
    fs, gadget, _, _, _ = tree
    old_hid_gadget(fs, gadget)
    gadget.bind("dwc3.1.auto")
    gadget.build(spec())
    assert sorted(os.listdir(os.path.join(gadget.root, "functions"))) == ["ncm.usb0"]
    assert gadget.bound_udc() == ""


def test_ensure_configfs_loads_and_mounts(tmp_path):
    runs = []
    gadget = g.Gadget(configfs=str(tmp_path / "config"), sysfs=str(tmp_path),
                      run=lambda *a: runs.append(a))
    with pytest.raises(g.GadgetError):
        gadget.ensure_configfs()
    assert runs == [("modprobe", "libcomposite"),
                    ("mount", "-t", "configfs", "none", str(tmp_path / "config"))]


def test_bind_refuses_a_port_in_use(tree):
    fs, gadget, _, _, _ = tree
    other = g.Gadget(name="deck_as_controller", configfs=fs.configfs, fs=fs)
    fs.mkdir(other.root)
    fs.write(os.path.join(other.root, "UDC"), "dwc3.1.auto")
    gadget.build(spec())
    with pytest.raises(g.GadgetError, match="Deck as Controller"):
        gadget.bind("dwc3.1.auto")
    assert gadget.udc_owner("dwc3.1.auto") == "deck_as_controller"


def test_ncm_ifname_only_after_bind(tree):
    _, gadget, _, _, _ = tree
    gadget.build(spec())
    assert gadget.ncm_ifname() is None
    gadget.bind("dwc3.1.auto")
    assert gadget.ncm_ifname() == "usb0"


def test_udc_helpers(tmp_path):
    sysfs = make_sysfs(str(tmp_path), state="configured", speed="high-speed")
    assert g.udc_name(sysfs) == "dwc3.1.auto"
    assert g.udc_attr("dwc3.1.auto", "state", sysfs) == "configured"
    assert g.udc_attr("dwc3.1.auto", "current_speed", sysfs) == "high-speed"
    assert g.udc_attr("dwc3.1.auto", "maximum_speed", sysfs) == "super-speed-plus"
    assert g.udc_attr(None, "state", sysfs) is None
    assert g.udc_name(str(tmp_path / "nothing")) is None


def test_build_spec_rejects_bad_values():
    with pytest.raises(g.GadgetError):
        g.build_spec("full-speed", SERIAL, "x")


def test_mtu_range():
    assert (g.MTU_MIN, g.MTU_MAX) == (1280, 7986)  # f_ncm: max_segment_size <= 8000 = MTU + 14
    assert g.check_mtu("7986") == 7986 and g.check_mtu(1280) == 1280
    for bad in (1279, 7987, "9000", "big", None):
        with pytest.raises(g.GadgetError):
            g.check_mtu(bad)
    with pytest.raises(g.GadgetError):
        g.build_spec("high-speed", SERIAL, "x", mtu=9000)
    assert g.build_spec("high-speed", SERIAL, "x").mtu is None


def test_mtu_written_before_the_function_is_linked(tree):
    fs, gadget, _, _, _ = tree
    gadget.build(g.build_spec("super-speed-plus", SERIAL, "FVAA12345678", mtu=7986))
    ncm = [e for e in fs.log if "ncm.usb0" in e[1]]
    assert ncm == [
        ("mkdir", "deckwire/functions/ncm.usb0", None),
        ("write", "deckwire/functions/ncm.usb0/dev_addr", DEV_MAC),
        ("write", "deckwire/functions/ncm.usb0/host_addr", HOST_MAC),
        ("write", "deckwire/functions/ncm.usb0/max_segment_size", 8000),
        ("symlink", "deckwire/configs/c.1/ncm.usb0", "deckwire/functions/ncm.usb0"),
    ]
    assert gadget.ncm_mtu == 7986
    fs.log.clear()
    gadget.build(spec())  # a rebuild without --mtu forgets it
    assert gadget.ncm_mtu is None
    assert not any(e[1].endswith("max_segment_size") for e in fs.log)


def test_fake_refuses_segment_size_like_the_kernel(tree):
    fs, gadget, _, _, _ = tree
    gadget.build(spec())
    path = os.path.join(gadget.root, "functions/ncm.usb0/max_segment_size")
    with pytest.raises(OSError) as e:
        fs.write(path, 1514)  # linked: EBUSY
    assert e.value.errno == 16


def test_mtu_without_the_attribute_keeps_1500(tmp_path, caplog):
    fs = FakeConfigfs(str(tmp_path / "config"), ncm_attrs=("dev_addr", "host_addr", "qmult"))
    gadget = g.Gadget(configfs=fs.configfs, sysfs=str(tmp_path), fs=fs, run=lambda *a: None)
    gadget.build(g.build_spec("super-speed-plus", SERIAL, "x", mtu=4000))
    assert gadget.ncm_mtu is None
    assert gadget.linked_functions() == ["ncm"]
    assert "no NCM max_segment_size" in caplog.text


def test_mtu_refused_by_the_kernel_keeps_1500(tree, caplog):
    fs, gadget, _, _, _ = tree
    real_write = fs.write

    def write(path, value):
        if path.endswith("max_segment_size"):
            raise OSError(22, "Invalid argument")
        real_write(path, value)
    fs.write = write
    gadget.build(g.build_spec("super-speed-plus", SERIAL, "x", mtu=4000))
    assert gadget.ncm_mtu is None
    assert gadget.linked_functions() == ["ncm"]
    assert "refused NCM max_segment_size 4014" in caplog.text
