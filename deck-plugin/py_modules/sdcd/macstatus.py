"""The Mac's status (battery, load, heat, lid-closed play), read over the cable.

Served by the patched Punktfunk host (mac-host patch 20) at GET /deckwire/v1/status. Only
asked while the Mac holds the cable's DHCP lease; the address comes from that lease.
"""
import http.client
import json
import math
import time
import urllib.error
import urllib.request

PORT = 47970
PATH = "/deckwire/v1/status"
TIMEOUT = 1.0  # seconds; the cable answers in under 1 ms
MAX_BODY = 64 * 1024
PANEL_EVERY = 2.0  # at most one fetch per this many seconds while the panel is open
WATCH_EVERY = 10.0  # with the panel closed

BATTERY_LOW = (25, 15)  # percent, while on battery: one toast per crossing
BATTERY_REARM = 5  # points above a threshold before it can toast again
THERMAL = ("nominal", "fair", "serious", "critical")
HOT = ("serious", "critical")
LID_STATES = ("off", "on", "refused", "stopping", "no-helper")
MAX_REASON = 160

# urllib would follow http_proxy from the environment; the cable never needs a proxy.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def mac_address(net: dict | None) -> str | None:
    """The Mac's address while it holds the lease, else None (then nothing is fetched).
    `mac_ip` is the same address, written by a cable service older than plugin 0.4.0."""
    if not net or not net.get("leased") or net.get("up") is False:
        return None
    return net.get("client_ip") or net.get("mac_ip") or None


def fetch(address: str, port: int = PORT, timeout: float = TIMEOUT,
          opener=_OPENER) -> dict | None:
    """One GET. None for no answer, an error status, or a body that isn't a status."""
    url = f"http://{address}:{port}{PATH}"
    try:
        with opener.open(url, timeout=timeout) as r:
            if r.status != 200:
                return None
            body = r.read(MAX_BODY + 1)
    except (OSError, ValueError, http.client.HTTPException, urllib.error.URLError):
        return None
    if len(body) > MAX_BODY:
        return None
    return parse(body)


def _num(v) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v) if math.isfinite(v) else None


def _int(v) -> int | None:
    n = _num(v)
    return int(n) if n is not None and n == int(n) else None


def _bool(v) -> bool | None:
    return v if isinstance(v, bool) else None


def _text(v, limit: int = MAX_REASON) -> str | None:
    if not isinstance(v, str):
        return None
    clean = "".join(c if c.isprintable() else " " for c in v).strip()
    return clean[:limit] or None


def parse(body: bytes | str) -> dict | None:
    """The fields this plugin knows, each one valid or None. Extra keys are ignored."""
    try:
        raw = json.loads(body)
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(raw, dict) or not (_int(raw.get("v")) or 0) >= 1:
        return None
    bat = raw.get("battery") if isinstance(raw.get("battery"), dict) else {}
    lid = raw.get("lid_awake") if isinstance(raw.get("lid_awake"), dict) else {}
    thermal = raw.get("thermal")
    state = lid.get("state")
    return {
        "battery": {"pct": _num(bat.get("pct")), "charging": _bool(bat.get("charging")),
                    "on_ac": _bool(bat.get("on_ac")),
                    "minutes_left": _num(bat.get("minutes_left"))},
        "cpu_pct": _num(raw.get("cpu_pct")),
        "gpu_pct": _num(raw.get("gpu_pct")),
        "thermal": thermal if thermal in THERMAL else None,
        "chip_c": _num(raw.get("chip_c")),
        "battery_c": _num(raw.get("battery_c")),
        "lid_closed": _bool(raw.get("lid_closed")),
        "lid_awake": {"setting": _bool(lid.get("setting")),
                      "state": state if state in LID_STATES else None,
                      "reason": _text(lid.get("reason"))},
        "sessions": _int(raw.get("sessions")),
        "host_version": _text(raw.get("host_version"), 40),
        "patches": _int(raw.get("patches")),
    }


class Alerts:
    """Toast texts for edges in the Mac's status. Feed every reading; None means no answer
    (or the lease is gone). Pure: no I/O, no clock."""

    def __init__(self):
        self.battery_fired: set[int] = set()
        self.hot = False
        self.lid_state: str | None = None
        self.lid_reason: str | None = None

    def update(self, status: dict | None) -> list[str]:
        if status is None:
            out = []
            if self.lid_state == "stopping":
                out.append(_with_reason("The Mac went silent after", self.lid_reason))
            self.lid_state = self.lid_reason = None
            return out
        return self._battery(status["battery"]) + self._heat(status["thermal"]) + \
            self._lid(status["lid_awake"])

    def _battery(self, b: dict) -> list[str]:
        pct, on_battery = b["pct"], b["on_ac"] is False and b["charging"] is not True
        if pct is None:
            return []
        if not on_battery:
            self.battery_fired.clear()
            return []
        self.battery_fired = {t for t in self.battery_fired if pct < t + BATTERY_REARM}
        crossed = [t for t in BATTERY_LOW if pct <= t and t not in self.battery_fired]
        if not crossed:
            return []
        self.battery_fired.update(t for t in BATTERY_LOW if pct <= t)
        return [f"Mac battery {pct:.0f}%, on battery. Plug the Mac in soon."]

    def _heat(self, thermal: str | None) -> list[str]:
        if thermal in HOT and not self.hot:
            self.hot = True
            return ["The Mac is hot and may slow down."]
        if thermal == "nominal":
            self.hot = False
        return []

    def _lid(self, lid: dict) -> list[str]:
        state, reason = lid["state"], lid["reason"]
        before, self.lid_state, self.lid_reason = self.lid_state, state, reason
        if state == before:
            return []
        if state == "refused":
            return [_with_reason("Lid-closed play didn't start", reason)]
        if state == "stopping":
            return [_with_reason("Lid-closed play stops; the Mac will sleep with the lid closed",
                                 reason)]
        return []


def _with_reason(text: str, reason: str | None) -> str:
    return f"{text}: {reason}." if reason else f"{text}."


class MacStatus:
    """The last reading and when it was taken, so the panel and the watch loop share one
    fetch. `view()` is what the panel gets."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.address: str | None = None
        self.reading: dict | None = None
        self.at: float | None = None

    def due(self, address: str, every: float) -> bool:
        return (address != self.address or self.at is None
                or self.clock() - self.at >= every)

    def store(self, address: str, reading: dict | None):
        self.address, self.reading, self.at = address, reading, self.clock()

    def clear(self) -> bool:
        """Forget everything (the lease is gone). True if there was something to forget."""
        had = self.address is not None
        self.address = self.reading = self.at = None
        return had

    def view(self) -> dict | None:
        if self.address is None:
            return None
        return {"ok": self.reading is not None, **(self.reading or {})}
