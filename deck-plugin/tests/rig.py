"""A fake wired Deck for running the CLI end to end off-device: a fake configfs, sysfs (UDC,
usb0), NetworkManager dir, owner and state files under one temp directory, and an event log
(a file, so a test can read it from another process)."""
import json
import os
import time

from fakes import FakeConfigfs, make_sysfs

UDC = "dwc3.1.auto"


# ---- the fake Deck ----------------------------------------------------------------------

class Rig:
    def __init__(self, root: str, udc: bool = True, configured: bool = True):
        self.root = root
        self.devfs = os.path.join(root, "dev")
        # /dev/hidgN appear a moment after binding and go at unbinding, as with udev
        self.fs = FakeConfigfs(os.path.join(root, "config"), devfs=self.devfs)
        self.sysfs = make_sysfs(os.path.join(root, "sys"), udc=UDC if udc else None,
                                state="configured" if configured else "not attached")
        os.makedirs(os.path.join(self.sysfs, "class/net/usb0"))
        with open(os.path.join(self.sysfs, "class/net/usb0/carrier"), "w") as f:
            f.write("1\n" if configured else "0\n")
        self.nm_dir = os.path.join(root, "nm")
        self.owner_file = os.path.join(root, "run/owner.json")
        self.state_file = os.path.join(root, "run/link.json")
        self.events_file = os.path.join(root, "events.log")

    # event log, readable from another process
    def event(self, *what):
        with open(self.events_file, "a") as f:
            f.write(json.dumps(list(what)) + "\n")

    @staticmethod
    def read_events(root: str) -> list:
        try:
            with open(os.path.join(root, "events.log")) as f:
                return [tuple(json.loads(line)) for line in f]
        except FileNotFoundError:
            return []

    def events(self) -> list:
        return self.read_events(self.root)

    def run(self, *args):
        self.event("run", *args)
        return 0, ""

    def host_connected(self) -> bool:
        try:
            with open(os.path.join(self.sysfs, "class/udc", UDC, "state")) as f:
                return f.read().strip() == "configured"
        except OSError:
            return False

    def stack_class(self):
        from sdcd import gadget as g
        from sdcd import net, wired
        rig = self

        class FakeDhcp:
            def __init__(self, ifname, server, on_change=None):
                self.ifname = ifname

            def start(self):
                rig.event("dhcp", "start", self.ifname)

            def stop(self):
                rig.event("dhcp", "stop")

        class Stack(wired.WiredStack):
            def __init__(self, spec, net=True, **kw):
                kw.pop("sysfs", None)
                super().__init__(
                    spec, net=net, sysfs=rig.sysfs,
                    gadget=g.Gadget(configfs=rig.fs.configfs, sysfs=rig.sysfs, devfs=rig.devfs,
                                    fs=rig.fs, run=lambda *a: None),
                    usbnet=net_mod.UsbNet(spec.dev_mac, run=rig.run, sysfs=rig.sysfs,
                                          nm_conf_dir=rig.nm_dir),
                    state_file=rig.state_file, owner_file=rig.owner_file,
                    dhcp_service=FakeDhcp, **kw)
        net_mod = net
        return Stack

    # ---- the invariant: after any exit path ----------------------------------------------

    def assert_clean(self):
        events = self.events()
        assert os.listdir(self.fs.gadgets) == [], "the gadget is still there"
        assert not os.path.exists(os.path.join(self.nm_dir, "90-deckwire-usb.conf")), "NM conf left"
        assert not os.path.exists(self.owner_file), "still claimed"
        assert not os.path.exists(self.state_file), "state file left"
        if ("run", "ip", "addr", "add", "10.77.90.1/30", "dev", "usb0") in events:
            assert ("run", "ip", "addr", "flush", "dev", "usb0") in events, "address left"


def wait_for(check, timeout: float = 5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.01)
    return False
