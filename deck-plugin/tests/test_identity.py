"""The cable's USB identity must never change: macOS would ask "Allow accessory" again, create a
new network service and lose its MTU setting. The expected values were recorded from plugin
0.5.1 (the code the owner's Deck runs) before the controller code was removed. Change them only
on purpose, knowing the Mac will see a new device."""
import os

from fakes import FakeConfigfs
from sdcd import gadget as g
from sdcd import usb, wired

BT_ADDRESS = "A1:B2:C3:D4:E5:F6\n"
DECK_SERIAL = "FVAA12345678\n"

RECORDED_0_5_1 = [
    ["mkdir", "deckwire", None],
    ["write", "deckwire/idVendor", "0x054c"],
    ["write", "deckwire/idProduct", "0x0df2"],
    ["write", "deckwire/bcdDevice", "0x0100"],
    ["write", "deckwire/bcdUSB", "0x0320"],
    ["write", "deckwire/bDeviceClass", "0xef"],
    ["write", "deckwire/bDeviceSubClass", "0x02"],
    ["write", "deckwire/bDeviceProtocol", "0x01"],
    ["write", "deckwire/max_speed", "super-speed-plus"],
    ["mkdir", "deckwire/strings/0x409", None],
    ["write", "deckwire/strings/0x409/manufacturer", "Sony Interactive Entertainment"],
    ["write", "deckwire/strings/0x409/product", "DualSense Edge Wireless Controller"],
    ["write", "deckwire/strings/0x409/serialnumber", "A1B2C3D4E5F6"],
    ["mkdir", "deckwire/configs/c.1", None],
    ["write", "deckwire/configs/c.1/MaxPower", 500],
    ["mkdir", "deckwire/configs/c.1/strings/0x409", None],
    ["write", "deckwire/configs/c.1/strings/0x409/configuration", "ncm"],
    ["mkdir", "deckwire/functions/ncm.usb0", None],
    ["write", "deckwire/functions/ncm.usb0/dev_addr", "32:88:8f:4d:da:c9"],
    ["write", "deckwire/functions/ncm.usb0/host_addr", "72:80:2c:7f:29:cd"],
    ["symlink", "deckwire/configs/c.1/ncm.usb0", "deckwire/functions/ncm.usb0"],
]


def deck_sysfs(tmp_path) -> str:
    sysfs = str(tmp_path / "sys")
    os.makedirs(f"{sysfs}/class/dmi/id")
    os.makedirs(f"{sysfs}/class/bluetooth/hci0")
    with open(f"{sysfs}/class/dmi/id/product_serial", "w") as f:
        f.write(DECK_SERIAL)
    with open(f"{sysfs}/class/bluetooth/hci0/address", "w") as f:
        f.write(BT_ADDRESS)
    return sysfs


def build(tmp_path, mtu=None) -> list:
    sysfs = deck_sysfs(tmp_path)
    spec = wired.cable_spec(wired.bt_address(sysfs), mtu=mtu, sysfs=sysfs)
    fs = FakeConfigfs(str(tmp_path / "config"))
    g.Gadget(configfs=fs.configfs, fs=fs, run=lambda *a: None).build(spec)
    return [list(e) for e in fs.log]


def test_identity_constants():
    assert (g.VENDOR_ID, g.PRODUCT_ID) == (0x054C, 0x0DF2)
    assert g.MANUFACTURER == "Sony Interactive Entertainment"
    assert g.PRODUCT == "DualSense Edge Wireless Controller"
    assert g.BCD_DEVICE == "0x0100" and g.GADGET_NAME == "deckwire"


def test_serial_and_macs():
    assert usb.usb_serial(bytes.fromhex("A1B2C3D4E5F6")) == "A1B2C3D4E5F6"
    assert g.ncm_macs("FVAA12345678") == ("72:80:2c:7f:29:cd", "32:88:8f:4d:da:c9")


def test_the_gadget_is_written_exactly_as_0_5_1_wrote_it(tmp_path):
    assert build(tmp_path) == RECORDED_0_5_1


def test_large_packets_only_add_the_segment_size(tmp_path):
    log = build(tmp_path, mtu=7986)
    segment = ["write", "deckwire/functions/ncm.usb0/max_segment_size", 8000]
    assert segment in log
    log.remove(segment)
    assert log == RECORDED_0_5_1


def test_status_summary_keeps_its_keys(tmp_path):
    sysfs = deck_sysfs(tmp_path)
    summary = wired.cable_spec(wired.bt_address(sysfs), sysfs=sysfs).summary()
    assert summary == {"functions": ["ncm"], "speed": "super-speed-plus", "identity": "sony",
                       "vendor_id": "054c", "product_id": "0df2",
                       "host_mac": "72:80:2c:7f:29:cd", "dev_mac": "32:88:8f:4d:da:c9"}
