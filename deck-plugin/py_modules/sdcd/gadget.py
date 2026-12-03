"""The deckwire USB gadget, built with configfs/libcomposite: one CDC-NCM network function
(functions/ncm.usb0) in configuration c.1. macOS has a built-in NCM host driver.

The gadget is built when the cable starts and stays until it stops. Changing its speed or
MTU means rebuilding it, which re-enumerates the device and drops the network.

Every path (configfs, sysfs, /dev) can be given to Gadget, and all filesystem access
goes through an Fs object, so the builder can be tested against a fake configfs tree.
"""
import hashlib
import logging
import os
import subprocess
import time
from dataclasses import dataclass

log = logging.getLogger("sdcd.gadget")

CONFIGFS = "/sys/kernel/config"
SYSFS = "/sys"
DEVFS = "/dev"
GADGET_NAME = "deckwire"  # Deck as Controller uses "deck_as_controller"; the two can't collide
CONFIG = "c.1"
LANG = "0x409"

FUNCTIONS = ("ncm",)
FUNCTION_DIRS = {"ncm": "ncm.usb0"}

# max_speed value -> bcdUSB. The kernel rewrites bcdUSB in the device descriptor to
# match the speed it actually connects at, so this is what we ask for, not a promise.
SPEEDS = {"high-speed": 0x0200, "super-speed": 0x0300, "super-speed-plus": 0x0320}
# Fastest first. The Deck's dwc3 trains at 5 and 10 Gbit/s in device mode (owner's Deck,
# 30 Nov 2026, read on the Mac); current_speed in the status shows what a link got.
DEFAULT_SPEED = "super-speed-plus"

# The identity the Mac knows this cable by, kept from the DualSense Edge that Deck as Controller
# presented. Changing any of it makes macOS ask "Allow accessory" again and create a new network
# service (losing its MTU setting). tests/test_identity.py pins these values.
IDENTITY = "sony"
VENDOR_ID, PRODUCT_ID = 0x054C, 0x0DF2
MANUFACTURER = "Sony Interactive Entertainment"
PRODUCT = "DualSense Edge Wireless Controller"
BCD_DEVICE = "0x0100"

# f_ncm max_segment_size (Linux 6.8+) is the whole Ethernet frame: MTU + ETH_HLEN, at most
# MAX_DATAGRAM_SIZE (8000). The kernel refuses it once the function is linked (-EBUSY).
ETH_HLEN = 14
NCM_MAX_SEGMENT = 8000
MTU_MIN, MTU_MAX = 1280, NCM_MAX_SEGMENT - ETH_HLEN  # 1280: what macOS allows at the low end

MAX_POWER_MA = 500


class GadgetError(RuntimeError):
    pass


def check_mtu(value) -> int:
    """An NCM MTU the kernel can take (MTU_MIN..MTU_MAX), else GadgetError."""
    try:
        mtu = int(value)
    except (TypeError, ValueError):
        raise GadgetError(f"MTU {value!r} is not a number")
    if not MTU_MIN <= mtu <= MTU_MAX:
        raise GadgetError(f"MTU {mtu} is out of range ({MTU_MIN}-{MTU_MAX})")
    return mtu


def derive_mac(serial: str, role: str) -> str:
    """A stable, locally administered unicast MAC address for `role` ("host" or "dev")."""
    digest = hashlib.sha256(f"deckwire:ncm:{role}:{serial}".encode()).digest()
    mac = bytearray(digest[:6])
    mac[0] = (mac[0] | 0x02) & 0xFE  # locally administered, unicast
    return ":".join(f"{b:02x}" for b in mac)


def ncm_macs(serial: str) -> tuple[str, str]:
    """(host_addr, dev_addr): the Mac's end and the Deck's end of the NCM link."""
    host, dev = derive_mac(serial, "host"), derive_mac(serial, "dev")
    if host == dev:  # practically impossible, but the link would not work
        dev = dev[:-2] + f"{int(dev[-2:], 16) ^ 0x01:02x}"
    return host, dev


def deck_serial(sysfs: str = SYSFS, fallback: str = "") -> str:
    """The Deck's serial number (DMI, root only), or `fallback` if it can't be read."""
    for name in ("product_serial", "board_serial", "product_uuid"):
        try:
            with open(os.path.join(sysfs, "class/dmi/id", name)) as f:
                value = f.read().strip()
        except OSError:
            continue
        if value and value.lower() not in ("none", "to be filled by o.e.m.", "default string"):
            return value
    return fallback


@dataclass
class GadgetSpec:
    """Everything the gadget is built from. See build_spec()."""
    speed: str = DEFAULT_SPEED
    serial: str = "DECKWIRE"
    host_mac: str = ""
    dev_mac: str = ""
    mtu: int | None = None  # NCM MTU to ask for; None: the kernel's 1500
    functions: tuple[str, ...] = FUNCTIONS
    vendor_id: int = VENDOR_ID
    product_id: int = PRODUCT_ID
    manufacturer: str = MANUFACTURER
    product: str = PRODUCT

    def summary(self) -> dict:
        return {"functions": list(self.functions), "speed": self.speed, "identity": IDENTITY,
                "vendor_id": f"{self.vendor_id:04x}", "product_id": f"{self.product_id:04x}",
                "host_mac": self.host_mac, "dev_mac": self.dev_mac}


def build_spec(speed: str, serial: str, mac_seed: str, mtu: int | None = None) -> GadgetSpec:
    """The gadget for these options. `serial` is the USB serial number string, `mac_seed`
    what the NCM MACs come from, `mtu` the NCM MTU to ask for (None: the kernel's default)."""
    if speed not in SPEEDS:
        raise GadgetError(f"unknown USB speed {speed!r} (choose from {', '.join(SPEEDS)})")
    spec = GadgetSpec(speed=speed, serial=serial, mtu=check_mtu(mtu) if mtu else None)
    spec.host_mac, spec.dev_mac = ncm_macs(mac_seed)
    return spec


class Fs:
    """Filesystem access for the builder (the real one). Tests substitute a fake configfs."""

    def exists(self, path: str) -> bool:
        return os.path.lexists(path)

    def isdir(self, path: str) -> bool:
        return os.path.isdir(path) and not os.path.islink(path)

    def islink(self, path: str) -> bool:
        return os.path.islink(path)

    def listdir(self, path: str) -> list[str]:
        return sorted(os.listdir(path))

    def mkdir(self, path: str):
        os.mkdir(path)

    def rmdir(self, path: str):
        os.rmdir(path)

    def symlink(self, target: str, link: str):
        os.symlink(target, link)

    def unlink(self, path: str):
        os.unlink(path)

    def read(self, path: str) -> str:
        with open(path) as f:
            return f.read().strip()

    def write(self, path: str, value):
        """One write() of the whole value, as configfs attributes need."""
        data = value if isinstance(value, bytes) else str(value).encode()
        fd = os.open(path, os.O_WRONLY | os.O_TRUNC)
        try:
            os.write(fd, data)
        finally:
            os.close(fd)


def _run(*args: str):
    subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)


# ---- the device controller (UDC) ---------------------------------------------

def udc_names(sysfs: str = SYSFS) -> list[str]:
    try:
        return sorted(os.listdir(os.path.join(sysfs, "class/udc")))
    except OSError:
        return []


def udc_name(sysfs: str = SYSFS) -> str | None:
    """The USB device controller, present only while the port is in DRD mode."""
    return next(iter(udc_names(sysfs)), None)


def udc_attr(udc: str | None, name: str, sysfs: str = SYSFS) -> str | None:
    """state ("configured", "not attached", ...), current_speed, maximum_speed, ..."""
    if not udc:
        return None
    try:
        with open(os.path.join(sysfs, "class/udc", udc, name)) as f:
            return f.read().strip()
    except OSError:
        return None


# Link speeds slowest first, as the kernel names them (current_speed, maximum_speed, max_speed).
SPEED_ORDER = ("low-speed", "full-speed", "high-speed", "super-speed", "super-speed-plus")
# Signalling rate per direction, the full scale of the panel's link bar.
SPEED_MBPS = {"low-speed": 1.5, "full-speed": 12, "high-speed": 480, "super-speed": 5000,
              "super-speed-plus": 10000}


def speed_mbps(speed: str | None) -> float | None:
    return SPEED_MBPS.get(speed or "")


SLOW_NAMES = {"low-speed": "USB 1 (1.5 Mbit/s)", "full-speed": "USB 1 (12 Mbit/s)",
              "high-speed": "USB 2 (480 Mbit/s)"}


def slow_link_warning(current: str | None, asked: str | None, controller: str | None) -> str | None:
    """A warning when the link came up at USB 2 or slower although both the gadget and the
    controller could go faster: almost always a USB 2 only cable."""
    rank = {name: i for i, name in enumerate(SPEED_ORDER)}
    usb3 = rank["super-speed"]
    if (current not in rank or rank[current] >= usb3 or rank.get(asked, -1) < usb3
            or rank.get(controller, -1) < usb3):
        return None
    return (f"The link is {SLOW_NAMES[current]}; the cable is probably USB 2 only. "
            "A USB 3 cable gives 5 or 10 Gbit/s.")


def soft_connect(udc: str, connect: bool, sysfs: str = SYSFS):
    """Switch the port's pull-up on or off: off and on again looks like a replug to the host.
    The gadget stays bound, so the network interface is kept. Raises OSError."""
    write_sysfs(os.path.join(sysfs, "class/udc", udc, "soft_connect"),
                "connect" if connect else "disconnect")


def write_sysfs(path: str, value: str):
    fd = os.open(path, os.O_WRONLY | os.O_TRUNC)  # no O_CREAT: a missing attribute is an error
    try:
        os.write(fd, value.encode())
    finally:
        os.close(fd)


class Gadget:
    def __init__(self, name: str = GADGET_NAME, configfs: str = CONFIGFS, sysfs: str = SYSFS,
                 devfs: str = DEVFS, fs: Fs | None = None, run=_run):
        self.name = name
        self.configfs, self.sysfs, self.devfs = configfs, sysfs, devfs
        self.gadgets = os.path.join(configfs, "usb_gadget")
        self.root = os.path.join(self.gadgets, name)
        self.fs = fs or Fs()
        self.run = run
        self.ncm_mtu: int | None = None  # the MTU the last build() got the kernel to take

    def _p(self, *parts: str) -> str:
        return os.path.join(self.root, *parts)

    def exists(self) -> bool:
        return self.fs.exists(self.root)

    # ---- build ---------------------------------------------------------------

    def ensure_configfs(self):
        if not self.fs.exists(self.gadgets):
            self.run("modprobe", "libcomposite")
        if not self.fs.exists(self.gadgets):
            self.run("mount", "-t", "configfs", "none", self.configfs)
        if not self.fs.exists(self.gadgets):
            raise GadgetError(f"{self.gadgets} is missing (no libcomposite/configfs)")

    def build(self, spec: GadgetSpec):
        """Create the gadget (not yet bound to the UDC). Removes an old one of ours first."""
        self.teardown()
        self.ensure_configfs()
        self.ncm_mtu = None
        fs, p = self.fs, self._p
        fs.mkdir(self.root)
        fs.write(p("idVendor"), f"0x{spec.vendor_id:04x}")
        fs.write(p("idProduct"), f"0x{spec.product_id:04x}")
        fs.write(p("bcdDevice"), BCD_DEVICE)
        fs.write(p("bcdUSB"), f"0x{SPEEDS[spec.speed]:04x}")
        # NCM comes with an interface association descriptor; announce it in the device
        # descriptor (Miscellaneous / Common Class / IAD) as the IAD ECN asks.
        fs.write(p("bDeviceClass"), "0xef")
        fs.write(p("bDeviceSubClass"), "0x02")
        fs.write(p("bDeviceProtocol"), "0x01")
        fs.write(p("max_speed"), spec.speed)
        fs.mkdir(p("strings", LANG))
        fs.write(p("strings", LANG, "manufacturer"), spec.manufacturer)
        fs.write(p("strings", LANG, "product"), spec.product)
        # windows won't start a device whose serial number string is empty
        fs.write(p("strings", LANG, "serialnumber"), spec.serial)
        config = p("configs", CONFIG)
        fs.mkdir(config)
        fs.write(os.path.join(config, "MaxPower"), MAX_POWER_MA)
        fs.mkdir(os.path.join(config, "strings", LANG))
        fs.write(os.path.join(config, "strings", LANG, "configuration"),
                 "+".join(spec.functions))
        fdir = p("functions", FUNCTION_DIRS["ncm"])
        fs.mkdir(fdir)
        fs.write(os.path.join(fdir, "dev_addr"), spec.dev_mac)
        fs.write(os.path.join(fdir, "host_addr"), spec.host_mac)
        if spec.mtu:
            self.ncm_mtu = self._ncm_segment(fdir, spec.mtu)
        fs.symlink(fdir, os.path.join(config, FUNCTION_DIRS["ncm"]))
        log.info("USB gadget %s built: %s at %s as %04x:%04x", self.name, "+".join(spec.functions),
                 spec.speed, spec.vendor_id, spec.product_id)

    def _ncm_segment(self, fdir: str, mtu: int) -> int | None:
        """Ask for `mtu` through max_segment_size (before linking). None: MTU 1500 stays."""
        path = os.path.join(fdir, "max_segment_size")
        if not self.fs.exists(path):
            log.warning("MTU %d asked, but this kernel has no NCM max_segment_size; "
                        "the link stays at MTU 1500", mtu)
            return None
        try:
            self.fs.write(path, mtu + ETH_HLEN)
        except OSError as e:
            log.warning("the kernel refused NCM max_segment_size %d (%s); "
                        "the link stays at MTU 1500", mtu + ETH_HLEN, e)
            return None
        log.info("NCM max_segment_size %d (MTU %d)", mtu + ETH_HLEN, mtu)
        return mtu

    # ---- bind ----------------------------------------------------------------

    def bound_udc(self) -> str:
        try:
            return self.fs.read(self._p("UDC"))
        except OSError:
            return ""

    def udc_owner(self, udc: str) -> str | None:
        """The gadget (any name) bound to `udc`, if any."""
        try:
            names = self.fs.listdir(self.gadgets)
        except OSError:
            return None
        for name in names:
            try:
                if self.fs.read(os.path.join(self.gadgets, name, "UDC")) == udc:
                    return name
            except OSError:
                continue
        return None

    def bind(self, udc: str):
        owner = self.udc_owner(udc)
        if owner and owner != self.name:
            hint = " (is Deck as Controller running?)" if owner == "deck_as_controller" else ""
            raise GadgetError(f"the USB port is in use by the gadget {owner!r}{hint}")
        self.fs.write(self._p("UDC"), udc)
        log.info("USB gadget bound to %s", udc)

    def unbind(self):
        if self.bound_udc():
            self.fs.write(self._p("UDC"), "\n")

    # ---- teardown ------------------------------------------------------------

    def teardown(self) -> bool:
        """Remove the gadget, whatever it contains: unbind, unlink every function from every
        configuration, remove configurations, functions and strings, then the gadget."""
        fs, p = self.fs, self._p
        if not fs.exists(self.root):
            return False
        try:
            self.unbind()
        except OSError:
            log.warning("unbinding the USB gadget failed", exc_info=True)
        for cfg in self._children(p("configs")):
            cdir = p("configs", cfg)
            for entry in fs.listdir(cdir):
                if fs.islink(os.path.join(cdir, entry)):
                    fs.unlink(os.path.join(cdir, entry))
            for lang in self._children(os.path.join(cdir, "strings")):
                fs.rmdir(os.path.join(cdir, "strings", lang))
            fs.rmdir(cdir)
        for fn in self._children(p("functions")):
            fs.rmdir(p("functions", fn))
        for lang in self._children(p("strings")):
            fs.rmdir(p("strings", lang))
        if fs.exists(p("os_desc")):
            for entry in fs.listdir(p("os_desc")):
                if fs.islink(p("os_desc", entry)):
                    fs.unlink(p("os_desc", entry))
        fs.rmdir(self.root)
        log.info("USB gadget %s removed", self.name)
        return True

    def _children(self, path: str) -> list[str]:
        """Subdirectories of a configfs group (not attributes, not links)."""
        if not self.fs.exists(path):
            return []
        return [n for n in self.fs.listdir(path) if self.fs.isdir(os.path.join(path, n))]

    # ---- what's there ----------------------------------------------------------

    def linked_functions(self) -> list[str]:
        """The deckwire functions linked into the configuration (an older gadget's HID
        functions are not listed; teardown() removes them all the same)."""
        cdir = self._p("configs", CONFIG)
        if not self.fs.exists(cdir):
            return []
        return [name for name in FUNCTIONS
                if self.fs.islink(os.path.join(cdir, FUNCTION_DIRS[name]))]

    def ncm_ifname(self) -> str | None:
        """The NCM network interface (e.g. usb0), once the gadget is bound."""
        try:
            name = self.fs.read(self._p("functions", FUNCTION_DIRS["ncm"], "ifname"))
        except OSError:
            return None
        # before binding the kernel reports a pattern ("usb%d") or "(unnamed net_device)"
        if not name or "%" in name or name.startswith("("):
            return None
        return name

    def wait_for(self, check, timeout: float = 5.0, step: float = 0.1):
        """Poll `check()` until it returns something truthy, or None after `timeout`."""
        deadline = time.monotonic() + timeout
        while True:
            value = check()
            if value or time.monotonic() >= deadline:
                return value or None
            time.sleep(step)
