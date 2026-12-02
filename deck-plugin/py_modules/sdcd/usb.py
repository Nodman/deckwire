"""USB mode (the DRD switch, from Deck as Controller) and the gadget's serial number.

The Deck's USB-C port can only act as a USB device when the BIOS option "USB Dual
Role Device" is DRD. That option's form value (variable `Setup`) is write-protected,
but the firmware applies the copy in `AmdSetup` at boot, which is writable from the
OS. So the switch is: change one byte there, then restart. The byte's position is
specific to each BIOS version, so only known versions can be switched from here.
"""
import fcntl
import logging
import os
import shutil
import struct
from pathlib import Path

log = logging.getLogger("sdcd.usb")

# ---- the DRD switch -------------------------------------------------------

AMDSETUP = Path("/sys/firmware/efi/efivars/AmdSetup-3a997502-647a-4c82-998e-52ef9486a247")
AMDSETUP_SIZE = 1474  # 4 attribute bytes + data
# "USB Dual Role Device" in AmdSetup's data, by BIOS version (0 = XHCI, 1 = DRD).
# Found by comparing the variable with the option set each way in the BIOS.
DRD_OFFSETS = {"F7G0114": 224}
BIOS_VERSION = Path("/sys/class/dmi/id/bios_version")
UDC = Path("/sys/class/udc")
BACKUP_NAME = "AmdSetup.original"
FALLBACK_BACKUP_DIR = "/var/lib/deckwire"  # not on a Deck (no /home/deck)

FS_IOC_GETFLAGS, FS_IOC_SETFLAGS, FS_IMMUTABLE_FL = 0x80086601, 0x40086602, 0x10


def bios_version() -> str:
    try:
        return BIOS_VERSION.read_text().strip()
    except OSError:
        return ""


def udc_name() -> str | None:
    """The USB device controller, present only while the port is in DRD mode."""
    try:
        return next(iter(sorted(os.listdir(UDC))), None)
    except OSError:
        return None


def _drd_byte() -> tuple[bytes, int] | None:
    """(AmdSetup contents, index of the DRD byte), if this BIOS is known and the variable looks right."""
    offset = DRD_OFFSETS.get(bios_version())
    if offset is None:
        return None
    try:
        data = AMDSETUP.read_bytes()
    except OSError:
        return None
    index = 4 + offset
    if len(data) != AMDSETUP_SIZE or data[index] not in (0, 1):
        return None
    return data, index


def drd_status() -> dict:
    """active: the port is in DRD mode now. configured: what the next boot uses (None if unknown)."""
    found = _drd_byte()
    return {"bios": bios_version(), "active": udc_name() is not None,
            "configured": bool(found[0][found[1]]) if found else None}


def default_backup_dir() -> str:
    """Where the AmdSetup backup goes when no dir is given: the plugin's Decky settings dir
    (what the plugin passes too, so both use one copy). /home survives reboots and updates."""
    user = os.environ.get("SUDO_USER")
    for home in (os.path.expanduser(f"~{user}") if user and user != "root" else None, "/home/deck"):
        if home and os.path.isdir(home):
            return os.path.join(home, "homebrew", "settings", "deckwire")
    return FALLBACK_BACKUP_DIR


def set_drd(enabled: bool, backup_dir: str) -> dict:
    """Set the DRD byte for the next boot. Keeps a copy of the original variable in backup_dir."""
    found = _drd_byte()
    if not found:
        raise RuntimeError(f"switching USB mode isn't supported on BIOS {bios_version() or 'unknown'}")
    data, index = found
    os.makedirs(backup_dir, exist_ok=True)
    backup = os.path.join(backup_dir, BACKUP_NAME)
    if not os.path.exists(backup):
        shutil.copyfile(AMDSETUP, backup)
    new = bytearray(data)
    new[index] = 1 if enabled else 0
    if new != data:
        # efivarfs marks variables immutable; lift that for the write, then put it back.
        fd = os.open(AMDSETUP, os.O_RDONLY)
        try:
            flags = struct.unpack("i", fcntl.ioctl(fd, FS_IOC_GETFLAGS, b"\0" * 8)[:4])[0]
            fcntl.ioctl(fd, FS_IOC_SETFLAGS, struct.pack("i4x", flags & ~FS_IMMUTABLE_FL))
            try:
                with open(AMDSETUP, "wb", buffering=0) as f:
                    f.write(bytes(new))  # one write: efivarfs takes attributes + data at once
            finally:
                fcntl.ioctl(fd, FS_IOC_SETFLAGS, struct.pack("i4x", flags))
        finally:
            os.close(fd)
        log.info("USB mode %s for the next boot", "on" if enabled else "off")
    status = drd_status()
    if status["configured"] != enabled:
        raise RuntimeError("the firmware didn't keep the change")
    return {**status, "backup": backup}


# ---- the gadget's serial number -------------------------------------------------

def usb_serial(mac: bytes) -> str:
    if any(mac):
        return mac.hex().upper()
    try:
        with open("/sys/class/dmi/id/product_uuid") as f:
            value = f.read().strip().replace("-", "").upper()
        if value:
            return value[:16]
    except OSError:
        pass
    return "DECKWIRE"
