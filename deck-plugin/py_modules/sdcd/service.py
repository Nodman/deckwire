"""The cable as a system service: deckwire-cable.service, driven by the Decky plugin and by
scripts/deckwire-service.py.

One engine: the unit runs `deckwire-gadget up` from a root-owned copy of bin/ and py_modules/
(APP_DIR), with its arguments in CONFIG_FILE. The plugin only starts, stops, enables and
reads it; it never runs the cable itself.

Rules:
- The copy is replaced only while the unit is stopped, so a running process never mixes versions.
- The unit is enabled only while the cable is on AND "Start with the Deck" is on.
- Off is checked, not assumed: leftovers() lists what is still there.
"""
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass

from . import gadget as gadget_mod
from . import wired
from .deck import parse_mask
from .net import NM_CONF_DIR, NM_CONF_NAME

log = logging.getLogger("sdcd.service")

UNIT_NAME = "deckwire-cable.service"
# The transient unit of the old manual line `sudo systemd-run --unit=deckwire-gadget ...`.
OLD_UNIT = "deckwire-gadget.service"
PYTHON = "/usr/bin/python3"
ARGS_KEY = "DECKWIRE_UP_ARGS"
BOOT_KEY = "DECKWIRE_START_WITH_DECK"
BACK_BUTTONS = "l4,r4,l5,r5"
MODES = {
    "network": ["--functions", "ncm"],  # the controller goes over the Punktfunk stream
    "shared": ["--functions", "ncm,dualsense", "--shared"],  # USB DualSense beside Steam
}
DEFAULT_MODE = "network"
LARGE_ARGS = ["--mtu", str(gadget_mod.MTU_MAX)]  # "Large packets": combines with every mode
DEFAULT_ARGS = " ".join(MODES[DEFAULT_MODE])
HANDOVER_MAX_AGE = 120.0  # seconds: an update's _uninstall to the new version's _main
UNINSTALL_BUDGET = 4.0  # seconds for all of _uninstall (Decky kills at 5)
STOP_WAIT = 45.0  # seconds to wait for a stopping unit: ExecStop and the main process each get 20
ACTIVE = ("active", "activating", "reloading")
CLEAN_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
DECK_AS_CONTROLLER_GADGET = wired.DECK_AS_CONTROLLER_GADGET


class CableError(RuntimeError):
    """A request the panel shows as an error, in plain words."""


@dataclass
class Paths:
    """Every place the service touches. Tests point them all into a temp folder."""
    unit_dir: str = "/etc/systemd/system"
    config_dir: str = "/etc/deckwire"
    var_dir: str = "/var/lib/deckwire"
    run_dir: str = wired.STATE_DIR
    configfs: str = gadget_mod.CONFIGFS
    sysfs: str = gadget_mod.SYSFS
    proc: str = "/proc"
    nm_conf_dir: str = NM_CONF_DIR
    python: str = PYTHON

    @property
    def unit_file(self) -> str:
        return os.path.join(self.unit_dir, UNIT_NAME)

    @property
    def config_file(self) -> str:
        return os.path.join(self.config_dir, "cable.env")

    @property
    def app_dir(self) -> str:
        return os.path.join(self.var_dir, "app")

    @property
    def owner_file(self) -> str:
        return os.path.join(self.run_dir, "owner.json")

    @property
    def state_file(self) -> str:
        return os.path.join(self.run_dir, "link.json")

    @property
    def firewall_file(self) -> str:
        return os.path.join(self.run_dir, "firewall.json")

    @property
    def handover_file(self) -> str:
        return os.path.join(self.run_dir, "handover.json")

    @property
    def nm_conf(self) -> str:
        return os.path.join(self.nm_conf_dir, NM_CONF_NAME)


# ---- unit and config text ---------------------------------------------------------

def unit_text(app_dir: str = "/var/lib/deckwire/app",
              config_file: str = "/etc/deckwire/cable.env",
              python: str = PYTHON, require: str | None = None) -> str:
    """require: a file that must exist for the unit to start (the plugin's plugin.json), so a
    unit left behind by an uninstall never starts again at boot."""
    cli = f"{python} -I -B {app_dir}/bin/deckwire-gadget"
    condition = f"ConditionPathExists={require}\n" if require else ""
    return f"""[Unit]
Description=deckwire: USB cable to the Mac (network and controller)
# The firewall and NetworkManager must be up first: the cable's interface is set up once.
After=firewalld.service NetworkManager.service
{condition}
[Service]
Type=simple
EnvironmentFile={config_file}
ExecStart={cli} up ${ARGS_KEY}
ExecStop={cli} down --keep-plugin --only-pid $MAINPID
# A refused start (USB mode off, another owner of the cable) is retried.
Restart=on-failure
RestartSec=10
TimeoutStopSec=20

[Install]
WantedBy=multi-user.target
"""


def config_text(args: str, boot: bool | None = None) -> str:
    text = (f"# deckwire cable service: arguments for `deckwire-gadget up`.\n"
            f"# The Decky plugin writes this file. By hand: sudo systemctl restart "
            f"{UNIT_NAME.removesuffix('.service')} after a change.\n"
            f"{ARGS_KEY}={args}\n")
    if boot is not None:
        text += f"# The plugin's \"Start with the Deck\" (1 or 0)\n{BOOT_KEY}={int(boot)}\n"
    return text


def _config_values(text: str) -> dict:
    values = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key] = value
    return values


def parse_config(text: str) -> list[str]:
    """The `up` arguments in a config file, split as systemd splits an unbraced $VAR.
    Raises ValueError if the key is missing."""
    values = _config_values(text)
    if ARGS_KEY not in values:
        raise ValueError(f"{ARGS_KEY}= is missing")
    return values[ARGS_KEY].split()


def parse_boot(text: str) -> bool | None:
    value = _config_values(text).get(BOOT_KEY)
    return {"1": True, "0": False}.get(value)


def mode_args(mode: str, keep_back: bool = False) -> list[str]:
    if mode not in MODES:
        raise CableError(f"unknown mode {mode!r}")
    args = list(MODES[mode])
    if keep_back:
        if mode != "shared":
            raise CableError("the back buttons can only be kept in the USB controller mode")
        args += ["--mask", BACK_BUTTONS]
    return args


def _without(args: list[str], flag: str) -> list[str]:
    """args without `flag` and its value."""
    out = list(args)
    if flag in out[:-1]:
        i = out.index(flag)
        del out[i:i + 2]
    return out


def with_large(args: list[str], large: bool) -> list[str]:
    """args with "Large packets" on or off, the rest kept."""
    return _without(args, "--mtu") + (LARGE_ARGS if large else [])


def network_args(large: bool) -> list[str]:
    """The only cable the panel offers since 0.5.1: network, plus "Large packets"."""
    return with_large(list(MODES["network"]), large)


def migrated_args(args: list[str]) -> list[str]:
    """Any stored args (an older mode, custom flags) as network only; Large packets kept."""
    return network_args(describe_args(args)["large"])


def describe_args(args: list[str]) -> dict:
    """What `up ARGS` does, for the panel: mode network, shared or custom (anything else),
    and whether "Large packets" (any --mtu) is on."""
    def value(flag):
        return args[args.index(flag) + 1] if flag in args[:-1] else None
    mask = value("--mask") or ""
    try:
        keep_back = set(parse_mask(mask)) >= set(BACK_BUTTONS.split(","))
    except ValueError:
        keep_back = False
    base = _without(_without(args, "--mask"), "--mtu")
    mode = next((m for m, a in MODES.items() if a == base), "custom")
    return {"mode": mode, "keep_back": keep_back, "mask": mask,
            "large": value("--mtu") is not None, "args": " ".join(args)}


def load_cli(source: str):
    """bin/deckwire-gadget under source, as a module (its argument parser)."""
    import importlib.machinery
    import importlib.util
    path = os.path.join(source, "bin", "deckwire-gadget")
    loader = importlib.machinery.SourceFileLoader("deckwire_gadget", path)
    spec = importlib.util.spec_from_loader("deckwire_gadget", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def check_args(args: list[str], source: str) -> str | None:
    """None if `deckwire-gadget up ARGS` parses, else why not."""
    if any("$" in a or "\\" in a for a in args):
        return "no $ or \\ in the arguments (systemd would expand them)"
    try:
        load_cli(source).parse_args(["up", *args])
    except SystemExit:
        return f"`deckwire-gadget up {' '.join(args)}` is not valid"
    return None


# ---- "Check the cable" ------------------------------------------------------------

IP_ICMP_HEADERS = 28  # a ping payload of MTU - 28 fills one frame exactly
NORMAL_MTU = 1500
NO_LARGE = ("Large packets do not pass. The Mac is probably still at 1500. "
            "Run the one-time setup on the Mac (README).")


def ping(run, address: str, payload: int) -> float | None:
    """Average round trip in ms of a don't-fragment ping, or None without an answer."""
    code, out = run(["ping", "-M", "do", "-s", str(payload), "-c", "2", "-W", "1", address], 5)
    if code:
        return None
    m = re.search(r"= [\d.]+/([\d.]+)/", out)  # rtt min/avg/max/mdev = 0.5/0.8/1.1/0.3 ms
    return float(m.group(1)) if m else 0.0


def check_link(on: bool, net: dict | None, run) -> dict:
    """Ping the Mac at 1500, then at the active MTU if Large packets is on and active."""
    if not on:
        return {"ok": False, "rtt_ms": None, "lines": ["The cable is off."]}
    if not net or not net.get("leased") or not net.get("mac_ip"):
        return {"ok": False, "rtt_ms": None,
                "lines": ["The Mac has no address from the cable yet."]}
    rtt = ping(run, net["mac_ip"], NORMAL_MTU - IP_ICMP_HEADERS)
    if rtt is None:
        return {"ok": False, "rtt_ms": None, "lines": ["No answer from the Mac."]}
    lines, ok = [f"Link works ({rtt:g} ms)."], True
    mtu = net.get("mtu")
    if net.get("mtu_asked") and mtu == net["mtu_asked"] and mtu > NORMAL_MTU:
        ok = ping(run, net["mac_ip"], mtu - IP_ICMP_HEADERS) is not None
        lines.append(f"Large packets work ({mtu})." if ok else NO_LARGE)
    return {"ok": ok, "rtt_ms": rtt, "lines": lines}


# ---- the code copy ------------------------------------------------------------------

def _ignore(_dir, names):
    return [n for n in names if n == "__pycache__" or n.endswith(".pyc")]


def code_files(root: str) -> list[str]:
    """bin/ and py_modules/ files under root, relative, sorted (no caches)."""
    out = []
    for top in ("bin", "py_modules"):
        for d, dirs, files in os.walk(os.path.join(root, top)):
            dirs[:] = sorted(x for x in dirs if x != "__pycache__")
            out += [os.path.relpath(os.path.join(d, f), root) for f in files
                    if not f.endswith(".pyc")]
    return sorted(out)


def code_stamp(root: str) -> str | None:
    """A hash of the code under root (None if there is none), to tell two copies apart."""
    files = code_files(root)
    if not files:
        return None
    h = hashlib.sha256()
    for rel in files:
        h.update(rel.encode() + b"\0")
        with open(os.path.join(root, rel), "rb") as f:
            h.update(f.read() + b"\0")
    return h.hexdigest()[:12]


def copy_app(source: str, app_dir: str, owner: tuple | None = (0, 0)):
    """Replace app_dir with bin/ and py_modules/ from source: root-owned, nothing writable by
    group or others. owner None (tests) skips chown."""
    parent = os.path.dirname(app_dir)
    os.makedirs(parent, mode=0o755, exist_ok=True)
    _secure(parent, 0o755, owner)
    stage, old = f"{app_dir}.new", f"{app_dir}.old"
    for path in (stage, old):
        shutil.rmtree(path, ignore_errors=True)
    os.mkdir(stage, 0o755)
    for name in ("bin", "py_modules"):
        shutil.copytree(os.path.join(source, name), os.path.join(stage, name), ignore=_ignore,
                        symlinks=False)
    for root, dirs, files in os.walk(stage):
        _secure(root, 0o755, owner)
        for f in files:
            path = os.path.join(root, f)
            _secure(path, 0o755 if root.endswith(os.sep + "bin") else 0o644, owner)
    if os.path.exists(app_dir):
        os.rename(app_dir, old)
    os.rename(stage, app_dir)
    shutil.rmtree(old, ignore_errors=True)


def _secure(path: str, mode: int, owner: tuple | None):
    if owner is not None:
        os.chown(path, *owner, follow_symlinks=False)
    os.chmod(path, mode)


def write_file(path: str, text: str, mode: int = 0o644):
    os.makedirs(os.path.dirname(path), mode=0o755, exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w") as f:
        f.write(text)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def _read(path: str) -> str | None:
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return None


# ---- commands -------------------------------------------------------------------------

def run_command(argv: list[str], timeout: float = 30.0) -> tuple[int, str]:
    """Run a system tool with a clean environment (Decky's own Python sets LD_LIBRARY_PATH to
    its bundled libraries, which can break system binaries). Never raises."""
    env = {"PATH": CLEAN_PATH, "LANG": "C.UTF-8", "SYSTEMD_PAGER": "", "SYSTEMD_COLORS": "0"}
    try:
        p = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                           timeout=timeout, env=env, stdin=subprocess.DEVNULL)
        return p.returncode, p.stdout
    except subprocess.TimeoutExpired:
        return 124, f"{argv[0]} timed out after {timeout:.0f} s"
    except OSError as e:
        return 127, f"{argv[0]}: {e}"


UNIT_PROPS = ("LoadState", "ActiveState", "SubState", "UnitFileState", "MainPID", "Result",
              "NRestarts")


def parse_show(out: str) -> dict:
    return dict(line.split("=", 1) for line in out.splitlines() if "=" in line)


# ---- the cable ------------------------------------------------------------------------

class Cable:
    """What the plugin does with the unit. Blocking; the Decky backend calls it in a thread.

    source: the plugin's folder (bin/ and py_modules/ are copied from there).
    plugin_file: the plugin's plugin.json, the unit's start condition (None: no condition).
    run: run_command or a fake."""

    def __init__(self, source: str, paths: Paths | None = None, run=run_command,
                 plugin_file: str | None = None, owner: tuple | None = (0, 0), clock=time.time):
        self.source = source
        self.paths = paths or Paths()
        self.run = run
        self.plugin_file = plugin_file
        self.owner = owner
        self.clock = clock
        self.source_stamp = code_stamp(source)
        self._copy_stamp: tuple | None = None  # (stat key, stamp)

    # ---- reading -----------------------------------------------------------------

    def systemctl(self, *args: str, timeout: float = 30.0) -> tuple[int, str]:
        return self.run(["systemctl", *args], timeout)

    def unit(self, name: str = UNIT_NAME, timeout: float = 10) -> dict:
        _, out = self.systemctl("show", name, "-p", ",".join(UNIT_PROPS), timeout=timeout)
        p = parse_show(out)
        try:
            pid = int(p.get("MainPID", "0")) or None
        except ValueError:
            pid = None
        try:
            restarts = int(p.get("NRestarts", "0"))
        except ValueError:
            restarts = 0
        active, sub = p.get("ActiveState", "unknown"), p.get("SubState", "")
        # auto-restart, auto-restart-queued; failed/dead-before-auto-restart (systemd 254+)
        retrying = sub.startswith("auto-restart") or sub.endswith("before-auto-restart")
        return {"installed": p.get("LoadState") == "loaded", "active": active,
                "sub": sub, "on": active in ACTIVE or retrying, "retrying": retrying,
                "enabled": p.get("UnitFileState") in ("enabled", "enabled-runtime"),
                "unit_file_state": p.get("UnitFileState", ""), "pid": pid,
                "result": p.get("Result", ""), "restarts": restarts}

    def config(self) -> dict:
        text = _read(self.paths.config_file)
        args, boot = DEFAULT_ARGS.split(), None
        if text is not None:
            try:
                args = parse_config(text)
            except ValueError:
                pass
            boot = parse_boot(text)
        return {"exists": text is not None, "args": args, "boot": boot}

    def boot_wanted(self, unit: dict | None = None) -> bool:
        """"Start with the Deck": the config's value; an install without one (the script's)
        counts as on when its unit is enabled. Default off."""
        boot = self.config()["boot"]
        if boot is None:
            return bool((unit or self.unit())["enabled"])
        return boot

    def running_args(self, pid: int | None) -> list[str] | None:
        """The arguments the running `up` really got, from /proc."""
        if not pid:
            return None
        raw = _read_bytes(os.path.join(self.paths.proc, str(pid), "cmdline"))
        if not raw:
            return None
        argv = [a.decode(errors="replace") for a in raw.rstrip(b"\0").split(b"\0")]
        if "up" not in argv:
            return None
        return argv[argv.index("up") + 1:]

    def copy_stamp(self) -> str | None:
        app = self.paths.app_dir
        try:
            st = os.stat(app)
            key = (st.st_ino, st.st_mtime_ns)
        except OSError:
            return None
        if not self._copy_stamp or self._copy_stamp[0] != key:
            self._copy_stamp = (key, code_stamp(app))
        return self._copy_stamp[1]

    def processes(self) -> list[dict]:
        """Every process of ours: `deckwire-gadget`, the unit's or one started by hand."""
        found = []
        try:
            pids = [p for p in os.listdir(self.paths.proc) if p.isdigit()]
        except OSError:
            return found
        for pid in pids:
            if int(pid) == os.getpid():
                continue
            raw = _read_bytes(os.path.join(self.paths.proc, pid, "cmdline"))
            if not raw:
                continue
            argv = [a.decode(errors="replace") for a in raw.rstrip(b"\0").split(b"\0")]
            # Not `-m sdcd`: Deck as Controller's daemon has the same package name.
            if any(os.path.basename(a) == "deckwire-gadget" for a in argv[:4]):
                found.append({"pid": int(pid), "cmd": " ".join(argv)})
        return sorted(found, key=lambda p: p["pid"])

    def owner_info(self) -> dict | None:
        return wired.live_owner(self.paths.owner_file)

    def gadgets(self) -> list[dict]:
        """Every USB gadget in configfs, with the port it is bound to."""
        root = os.path.join(self.paths.configfs, "usb_gadget")
        try:
            names = sorted(os.listdir(root))
        except OSError:
            return []
        out = []
        for name in names:
            udc = (_read(os.path.join(root, name, "UDC")) or "").strip()
            out.append({"name": name, "udc": udc or None})
        return out

    def outside(self, unit: dict) -> list[dict]:
        """Owners of the cable the plugin did not start: a `deckwire-gadget up` in a console,
        the old transient unit. The plugin shows them and stops them only on a click."""
        found = []
        owner = self.owner_info()
        if owner and owner.get("pid") and owner["pid"] != unit.get("pid"):
            found.append({"kind": "owner", "pid": owner["pid"], "who": owner.get("who") or "?"})
        old = self.unit(OLD_UNIT)
        if old["on"]:
            found.append({"kind": "old_unit", "pid": old["pid"], "who": OLD_UNIT})
        return found

    def conflicts(self) -> list[str]:
        """Others on the USB port, in plain words."""
        out = []
        other = wired.foreign_controller(self.paths.proc, self.paths.configfs)
        if other:
            out.append(f"{other} is in use. deckwire doesn't start while it is, and leaves "
                       "its USB port and controller alone.")
        port = gadget_mod.udc_name(self.paths.sysfs)
        for g in self.gadgets():
            if (g["name"] not in (gadget_mod.GADGET_NAME, DECK_AS_CONTROLLER_GADGET) and port
                    and g["udc"] == port):
                out.append(f"Another USB gadget ({g['name']}) holds the USB port. The cable "
                           "can't start until it lets go.")
        return out

    def leftovers(self, unit: dict | None = None) -> list[str]:
        """What is still there although the cable should be off. Empty means off."""
        p = self.paths
        unit = unit or self.unit()
        left = []
        if unit["on"] or unit["active"] == "deactivating":
            left.append(f"The service still runs ({unit['active']}).")
        if unit["enabled"]:
            left.append("The service is still set to start with the Deck.")
        for proc in self.processes():
            left.append(f"A deckwire process still runs: pid {proc['pid']} ({proc['cmd']}).")
        g = next((g for g in self.gadgets() if g["name"] == gadget_mod.GADGET_NAME), None)
        if g:
            left.append("The USB gadget is still bound to the port." if g["udc"]
                        else "The USB gadget is still there (not bound).")
        if self.owner_info():
            left.append("Something still holds the cable's lock.")
        if os.path.exists(p.firewall_file):
            left.append("The firewall change for the cable is not undone.")
        if os.path.exists(p.nm_conf):
            left.append("The NetworkManager setting for the cable is still there.")
        if os.path.exists(p.state_file):
            left.append("The cable's status file is still there.")
        return left

    # ---- changing ----------------------------------------------------------------

    def _install_files(self, unit: dict):
        """Write the config (if missing), the unit and the code copy. Only while the unit is
        stopped: a running process never sees its files change."""
        if unit["active"] == "deactivating":
            unit = self._wait_stopped(STOP_WAIT)
        if unit["on"] or unit["active"] == "deactivating":
            raise CableError("the service is still running; try again in a moment")
        p = self.paths
        if not os.path.exists(p.config_file):
            write_file(p.config_file, config_text(DEFAULT_ARGS, False))
        if self.copy_stamp() != self.source_stamp:
            copy_app(self.source, p.app_dir, self.owner)
        text = unit_text(p.app_dir, p.config_file, p.python, self.plugin_file)
        if _read(p.unit_file) != text:
            write_file(p.unit_file, text)
            self._check(self.systemctl("daemon-reload"), "reloading systemd")

    def _wait_stopped(self, timeout: float) -> dict:
        deadline = time.monotonic() + timeout
        unit = self.unit()
        while unit["active"] not in ("inactive", "failed") and time.monotonic() < deadline:
            time.sleep(0.2)
            unit = self.unit()
        return unit

    def _check(self, result: tuple[int, str], what: str) -> str:
        code, out = result
        if code:
            lines = [ln for ln in out.strip().splitlines() if ln.strip()]
            raise CableError(f"{what} failed: {lines[-1] if lines else f'exit code {code}'}")
        return out

    def _blockers(self, unit: dict) -> list[str]:
        out = []
        for o in self.outside(unit):
            if o["kind"] == "old_unit":
                out.append(f"The old manual service {OLD_UNIT} runs the cable. Stop it first.")
            else:
                out.append(f"The cable was started outside the plugin ({o['who']}, pid "
                           f"{o['pid']}). Stop it first.")
        out += self.conflicts()
        if gadget_mod.udc_name(self.paths.sysfs) is None:
            out.append("USB mode is off. Turn it on below, then restart the Deck.")
        return out

    def turn_on(self) -> dict:
        unit = self.unit()
        if unit["on"]:
            return unit
        blockers = self._blockers(unit)
        if blockers:
            raise CableError(blockers[0])
        self._install_files(unit)
        boot = self.boot_wanted(unit)
        self._check(self.systemctl("enable" if boot else "disable", UNIT_NAME),
                    "setting the start with the Deck")
        self._check(self.systemctl("start", UNIT_NAME), "starting the cable")
        return self.unit()

    def turn_off(self) -> list[str]:
        """Stop and disable the unit, then check. Remains of a crash are cleaned with
        `deckwire-gadget down`; a cable started outside the plugin is left alone."""
        unit = self.unit()
        if unit["installed"]:
            self._check(self.systemctl("disable", "--now", UNIT_NAME), "stopping the cable")
        elif unit["on"] or unit["active"] == "deactivating":  # its file was removed meanwhile
            self._check(self.systemctl("stop", UNIT_NAME), "stopping the cable")
        self.systemctl("reset-failed", UNIT_NAME)  # a deliberate off is not a failure
        unit = self.unit()
        left = self.leftovers(unit)
        if left and not self.outside(unit) and not unit["on"]:
            self.clean_up()
            left = self.leftovers()
        return left

    def clean_up(self) -> tuple[int, str]:
        """`deckwire-gadget down`: stops a cable started by hand and removes whatever is left.
        Run from the root-owned copy when there is one."""
        app_cli = os.path.join(self.paths.app_dir, "bin", "deckwire-gadget")
        cli = app_cli if os.path.exists(app_cli) else os.path.join(self.source, "bin",
                                                                     "deckwire-gadget")
        return self.run([self.paths.python, "-I", "-B", cli, "down"], 30)

    def stop_outside(self) -> list[str]:
        """The panel's "Stop it" for a cable started outside the plugin (a click)."""
        unit = self.unit()
        if self.unit(OLD_UNIT)["on"]:
            self.systemctl("stop", OLD_UNIT)
        if any(o["kind"] == "owner" for o in self.outside(unit)):  # a known pid, not ours
            self._check(self.clean_up(), "stopping the other cable")
        return [o["who"] for o in self.outside(self.unit())]

    def set_boot(self, on: bool) -> dict:
        cfg = self.config()
        write_file(self.paths.config_file, config_text(" ".join(cfg["args"]), bool(on)))
        unit = self.unit()
        if unit["on"]:
            self._check(self.systemctl("enable" if on else "disable", UNIT_NAME),
                        "setting the start with the Deck")
        elif unit["installed"] and unit["enabled"]:  # off means off, whoever stopped it
            self._check(self.systemctl("disable", UNIT_NAME), "setting the start with the Deck")
        return self.unit()

    def set_mode(self, mode: str, keep_back: bool = False) -> dict:
        cfg = self.config()
        large = describe_args(cfg["args"])["large"]
        return self._set_args(with_large(mode_args(mode, keep_back), large), cfg)

    def set_large(self, on: bool) -> dict:
        """"Large packets" on or off; the cable is network only."""
        cfg = self.config()
        return self._set_args(network_args(bool(on)), cfg)

    def _set_args(self, args: list[str], cfg: dict) -> dict:
        """Write the config; restart the cable if it runs and the args changed."""
        if cfg["exists"] and cfg["args"] == args:
            return self.unit()
        boot = cfg["boot"] if cfg["boot"] is not None else self.boot_wanted()
        write_file(self.paths.config_file, config_text(" ".join(args), boot))
        if self.unit()["on"]:
            return self.restart()
        return self.unit()

    def restart(self) -> dict:
        """Stop, bring the files up to date, start. The link drops for a moment."""
        self._check(self.systemctl("stop", UNIT_NAME), "stopping the cable")
        unit = self.unit()
        self._install_files(unit)
        self._check(self.systemctl("start", UNIT_NAME), "starting the cable")
        return self.unit()

    def check_link(self) -> dict:
        """The panel's "Check the cable". On demand only."""
        on = self.unit()["on"]
        return check_link(on, (self._link() or {}).get("net") if on else None, self.run)

    def _link(self) -> dict:
        return wired.link_status(gadget_mod.Gadget(configfs=self.paths.configfs,
                                                   sysfs=self.paths.sysfs),
                                 self.paths.sysfs, self.paths.state_file, self.paths.owner_file)

    def last_error(self) -> str | None:
        """The last line the unit logged, for a failed or retrying start."""
        code, out = self.run(["journalctl", "-u", UNIT_NAME, "-n", "15", "-o", "cat",
                              "--no-pager"], 10)
        if code:
            return None
        lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
        for line in reversed(lines):
            if line.startswith("deckwire-gadget:"):
                return line.removeprefix("deckwire-gadget:").strip()
        return lines[-1] if lines else None

    # ---- plugin load, update and uninstall ---------------------------------------

    def on_load(self) -> str:
        """Decky loaded the plugin. After an update, put back what the old version ran.
        Otherwise bring a stopped unit's files up to date. Never starts or stops anything
        on its own, except to restore an update."""
        handover = self._take_handover()
        if handover is not None:
            if handover.get("args") is not None:
                args = migrated_args(handover["args"])
                write_file(self.paths.config_file, config_text(" ".join(args), handover.get("boot")))
            if handover.get("on"):
                try:
                    self.turn_on()
                except CableError:
                    write_file(self.paths.handover_file, json.dumps(handover))  # next load
                    raise
                return "restored after an update: on"
            return "restored after an update: off"
        migrated = self._migrate_config()
        unit = self.unit()
        # Not an enabled unit: at boot Decky can load before systemd starts it.
        if (unit["installed"] and not unit["on"] and not unit["enabled"]
                and unit["active"] != "deactivating" and self.copy_stamp() is not None):
            self._install_files(unit)
            return "updated the stopped service's files" + migrated
        return "nothing to do" + migrated

    def _migrate_config(self) -> str:
        """An older mode in cable.env becomes network only, at the next start. A running
        cable keeps what it runs until a click restarts it."""
        cfg = self.config()
        if not cfg["exists"] or cfg["args"] == migrated_args(cfg["args"]):
            return ""
        boot = cfg["boot"] if cfg["boot"] is not None else self.boot_wanted()
        args = migrated_args(cfg["args"])
        write_file(self.paths.config_file, config_text(" ".join(args), boot))
        return f"; cable.env moved to network only ({' '.join(args)})"

    def _take_handover(self) -> dict | None:
        path = self.paths.handover_file
        text = _read(path)
        if text is None:
            return None
        try:
            os.remove(path)
        except OSError:
            pass
        try:
            h = json.loads(text)
        except ValueError:
            return None
        age = self.clock() - float(h.get("time", 0)) if isinstance(h, dict) else -1
        if not 0 <= age <= HANDOVER_MAX_AGE:
            return None
        return h

    def on_uninstall(self) -> list[str]:
        """Decky's _uninstall: on a real uninstall AND before every update (Decky can't tell
        them apart). Stops and disables the cable, notes the state for a new version, and
        removes the unit, the copy and the config once the unit has stopped. All within
        UNINSTALL_BUDGET: Decky kills the plugin 5 s after asking it to stop."""
        deadline = time.monotonic() + UNINSTALL_BUDGET
        left = lambda: max(0.2, deadline - time.monotonic())  # noqa: E731
        p = self.paths
        unit = self.unit(timeout=left())
        if not unit["installed"]:
            return []
        cfg = self.config()
        handover = {"on": unit["on"], "boot": self.boot_wanted(unit), "args": cfg["args"],
                    "time": self.clock()}
        write_file(p.handover_file, json.dumps(handover))
        self.systemctl("disable", "--no-reload", UNIT_NAME, timeout=left())
        self.systemctl("stop", "--no-block", UNIT_NAME, timeout=left())
        while True:
            unit = self.unit(timeout=left())
            if unit["active"] in ("inactive", "failed") and not unit["retrying"]:
                break
            if time.monotonic() >= deadline - 0.5:
                # ExecStop still needs the copy and the config; the unit is disabled and its
                # start condition fails once Decky removes the plugin folder.
                self.systemctl("daemon-reload", timeout=left())
                return [f"{UNIT_NAME} is still stopping; its files are left in place"]
            time.sleep(0.2)
        try:
            os.remove(p.unit_file)
        except OSError:
            pass
        shutil.rmtree(p.var_dir, ignore_errors=True)
        shutil.rmtree(p.config_dir, ignore_errors=True)
        self.systemctl("daemon-reload", timeout=left())
        self.systemctl("reset-failed", UNIT_NAME, timeout=left())
        return []

    # ---- the panel's view ------------------------------------------------------------

    def status(self) -> dict:
        unit = self.unit()
        cfg = self.config()
        running = self.running_args(unit["pid"]) if unit["on"] else None
        copy = self.copy_stamp()
        if not unit["on"]:
            state = "failed" if unit["active"] == "failed" else "off"
        elif unit["retrying"]:
            state = "retrying"
        elif unit["active"] == "activating":
            state = "starting"
        else:
            state = "on"
        link = self._link() if unit["on"] else None
        outside = self.outside(unit)
        return {
            "state": state,
            "unit": unit,
            "error": self.last_error() if state in ("retrying", "failed") else None,
            "config": {**describe_args(cfg["args"]), "boot": self.boot_wanted(unit),
                       "exists": cfg["exists"]},
            "running": describe_args(running) if running is not None else None,
            "link": link,
            "code": {"plugin": self.source_stamp, "copy": copy,
                     "update_waiting": bool(unit["on"] and copy and copy != self.source_stamp)},
            "outside": outside,
            "conflicts": self.conflicts(),
            "leftovers": [] if unit["on"] or outside else self.leftovers(unit),
            "usb_mode": gadget_mod.udc_name(self.paths.sysfs) is not None,
        }


def _read_bytes(path: str) -> bytes | None:
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None
