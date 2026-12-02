"""A fake systemd for sdcd.service: systemctl, journalctl and `deckwire-gadget down`, acting on
a temp folder that stands in for /etc, /var/lib, /run, configfs, sysfs and /proc."""
import os
import shutil

from sdcd import service
from sdcd.service import OLD_UNIT, UNIT_NAME, Paths

UDC = "fe800000.usb"


def make_paths(root: str, udc: bool = True) -> Paths:
    p = Paths(unit_dir=f"{root}/etc/systemd/system", config_dir=f"{root}/etc/deckwire",
              var_dir=f"{root}/var/lib/deckwire", run_dir=f"{root}/run/deckwire",
              configfs=f"{root}/sys/kernel/config", sysfs=f"{root}/sys", proc=f"{root}/proc",
              nm_conf_dir=f"{root}/run/NetworkManager/conf.d", python="/usr/bin/python3")
    os.makedirs(f"{p.configfs}/usb_gadget")
    os.makedirs(p.proc)
    if udc:
        os.makedirs(f"{p.sysfs}/class/udc/{UDC}")
        _write(f"{p.sysfs}/class/udc/{UDC}/state", "configured")
        _write(f"{p.sysfs}/class/udc/{UDC}/current_speed", "super-speed-plus")
        _write(f"{p.sysfs}/class/udc/{UDC}/maximum_speed", "super-speed-plus")
    return p


def make_source(root: str) -> str:
    """A plugin folder with a small bin/ and py_modules/."""
    os.makedirs(f"{root}/bin")
    os.makedirs(f"{root}/py_modules/sdcd")
    _write(f"{root}/bin/deckwire-gadget", "#!/usr/bin/env python3\n")
    _write(f"{root}/py_modules/sdcd/__init__.py", "")
    _write(f"{root}/plugin.json", "{}")
    return root


def _write(path: str, text: str):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


class FakeSystemd:
    """Units: our cable unit and the old transient one. Starting the cable unit does what
    `deckwire-gadget up` does to the system; stopping it undoes that, unless `crash_on_stop`
    (the process died hard: the gadget, firewall record and files stay behind)."""

    PID = 4242

    def __init__(self, paths: Paths):
        self.p = paths
        self.calls: list[list[str]] = []
        self.loaded = False  # the unit file systemd last read
        self.units = {UNIT_NAME: self._unit(), OLD_UNIT: self._unit()}
        self.crash_on_stop = False
        self.fail_start = None  # text: the start fails and the unit keeps retrying
        self.stop_hangs = False
        self.fail_on_stop = False  # the main process exits non-zero on SIGTERM: "failed"
        self.journal = ""
        self.downs = 0

    @staticmethod
    def _unit():
        return {"active": "inactive", "sub": "dead", "enabled": False, "pid": None,
                "result": "success"}

    # ---- the runner sdcd.service.Cable calls -------------------------------------------

    def __call__(self, argv: list[str], timeout: float = 30.0) -> tuple[int, str]:
        self.calls.append(list(argv))
        if argv[0] == "systemctl":
            return self.systemctl(argv[1:])
        if argv[0] == "journalctl":
            return 0, self.journal
        if argv[0] == self.p.python and argv[-1] == "down":
            self.downs += 1
            self._remove_effects(kill_outside=True)
            return 0, ""
        return 127, f"{argv[0]}: not faked"

    def systemctl(self, args: list[str]) -> tuple[int, str]:
        cmd, rest = args[0], [a for a in args[1:] if not a.startswith("-")]
        if cmd == "show":
            name = args[1]
            u = self.units.get(name, self._unit())
            loaded = self.loaded if name == UNIT_NAME else u["active"] != "inactive"
            return 0, (f"LoadState={'loaded' if loaded else 'not-found'}\n"
                       f"ActiveState={u['active']}\nSubState={u['sub']}\n"
                       f"UnitFileState={'enabled' if u['enabled'] else ('disabled' if loaded else '')}\n"
                       f"MainPID={u['pid'] or 0}\nResult={u['result']}\nNRestarts=0\n")
        if cmd == "daemon-reload":
            self.loaded = os.path.exists(self.p.unit_file)
            return 0, ""
        name = rest[0] if rest else ""
        if cmd == "reset-failed":
            u = self.units[name]
            if u["active"] == "failed":
                u.update(active="inactive", sub="dead", result="success")
            return 0, ""
        u0 = self.units.get(name)
        if cmd == "stop" and u0 and u0["active"] != "inactive" and name == UNIT_NAME and not self.loaded:
            self._stop(name)  # a loaded unit whose file is gone can still be stopped
            return 0, ""
        if name == UNIT_NAME and not self.loaded:
            return 5, f"Failed to {cmd} {name}: Unit {name} not found."
        u = self.units[name]
        if cmd == "enable":
            u["enabled"] = True
        elif cmd == "disable":
            u["enabled"] = False
            if "--now" in args:
                self._stop(name)
        elif cmd == "start":
            self._start(name)
        elif cmd == "stop":
            self._stop(name)
        else:
            return 1, f"unknown command {cmd}"
        return 0, ""

    # ---- what the running cable does to the system -------------------------------------

    def _start(self, name: str):
        u = self.units[name]
        if u["active"] == "active":
            return
        if self.fail_start:
            u.update(active="activating", sub="auto-restart", pid=None, result="exit-code")
            self.journal = f"deckwire-gadget: {self.fail_start}\n"
            return
        args = self.config_args()
        u.update(active="active", sub="running", pid=self.PID, result="success")
        cmd = [self.p.python, "-I", "-B", f"{self.p.app_dir}/bin/deckwire-gadget", "up", *args]
        _write(f"{self.p.proc}/{self.PID}/cmdline", "\0".join(cmd) + "\0")
        g = f"{self.p.configfs}/usb_gadget/deckwire"
        _write(f"{g}/UDC", UDC)
        _write(f"{g}/max_speed", "super-speed-plus")
        _write(self.p.firewall_file, '{"zone": null}')
        _write(self.p.nm_conf, "[keyfile]\n")
        _write(self.p.state_file, '{"pid": 4242}')
        _write(self.p.owner_file, '{"pid": 4242}')  # no flock held: like a dead owner's file

    def _stop(self, name: str):
        u = self.units[name]
        if u["active"] == "inactive":
            return
        if self.stop_hangs:
            u.update(active="deactivating", sub="stop-sigterm")
            return
        if self.fail_on_stop:
            u.update(active="failed", sub="failed", pid=None, result="exit-code")
        else:
            u.update(active="inactive", sub="dead", pid=None)
        shutil.rmtree(f"{self.p.proc}/{self.PID}", ignore_errors=True)
        if not self.crash_on_stop:
            self._remove_effects()

    def _remove_effects(self, kill_outside: bool = False):
        shutil.rmtree(f"{self.p.configfs}/usb_gadget/deckwire", ignore_errors=True)
        for path in (self.p.firewall_file, self.p.nm_conf, self.p.state_file, self.p.owner_file):
            if os.path.exists(path):
                os.remove(path)

    def config_args(self) -> list[str]:
        with open(self.p.config_file) as f:
            return service.parse_config(f.read())

    def verbs(self) -> list[tuple]:
        """systemctl calls other than show, as (verb, unit)."""
        return [(c[1], c[-1]) for c in self.calls
                if c[0] == "systemctl" and c[1] != "show"]
