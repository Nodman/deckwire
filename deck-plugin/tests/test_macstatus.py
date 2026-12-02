"""sdcd.macstatus: the Mac's status over the cable (fetch, parse, toasts, cache)."""
import http.server
import json
import threading
import time

import pytest

from sdcd import macstatus as ms

EXAMPLE = {"v": 1, "battery": {"pct": 75, "charging": False, "on_ac": True, "minutes_left": None},
           "cpu_pct": 5.8, "gpu_pct": 48.0, "thermal": "nominal", "chip_c": 43.5,
           "battery_c": 35.1, "lid_closed": False,
           "lid_awake": {"setting": False, "state": "off", "reason": None},
           "sessions": 1, "host_version": "0.48.0", "patches": 20}


def status(pct=75, on_ac=True, charging=False, thermal="nominal", lid="off", reason=None):
    raw = json.loads(json.dumps(EXAMPLE))
    raw["battery"].update(pct=pct, on_ac=on_ac, charging=charging)
    raw["thermal"] = thermal
    raw["lid_awake"].update(setting=lid != "off", state=lid, reason=reason)
    return ms.parse(json.dumps(raw))


# ---- address ------------------------------------------------------------------------

def test_address_only_while_leased():
    assert ms.mac_address(None) is None
    assert ms.mac_address({"leased": False, "client_ip": "192.0.2.2"}) is None
    assert ms.mac_address({"leased": True, "up": False, "client_ip": "192.0.2.2"}) is None
    assert ms.mac_address({"leased": True, "up": True, "client_ip": "192.0.2.2",
                           "mac_ip": "192.0.2.9"}) == "192.0.2.2"
    # a cable service older than 0.4.0 writes no client_ip
    assert ms.mac_address({"leased": True, "mac_ip": "192.0.2.9"}) == "192.0.2.9"
    assert ms.mac_address({"leased": True}) is None


# ---- parse --------------------------------------------------------------------------

def test_parse_the_contract_example():
    s = ms.parse(json.dumps(EXAMPLE))
    assert s == {
        "battery": {"pct": 75.0, "charging": False, "on_ac": True, "minutes_left": None},
        "cpu_pct": 5.8, "gpu_pct": 48.0, "thermal": "nominal", "chip_c": 43.5,
        "battery_c": 35.1, "lid_closed": False,
        "lid_awake": {"setting": False, "state": "off", "reason": None},
        "sessions": 1, "host_version": "0.48.0", "patches": 20}


def test_parse_nulls_extras_and_bad_types():
    raw = {**EXAMPLE, "cpu_pct": None, "gpu_pct": "48", "chip_c": True, "battery_c": float("nan"),
           "thermal": "toasty", "sessions": 1.5, "extra": {"x": 1},
           "battery": {"pct": None, "on_ac": "yes"},
           "lid_awake": {"state": "sleeping", "reason": "battery\n19\x00 floor 20"}}
    s = ms.parse(json.dumps(raw))
    assert s["cpu_pct"] is s["gpu_pct"] is s["chip_c"] is s["battery_c"] is None
    assert s["thermal"] is None and s["sessions"] is None and "extra" not in s
    assert s["battery"] == {"pct": None, "charging": None, "on_ac": None, "minutes_left": None}
    assert s["lid_awake"] == {"setting": None, "state": None, "reason": "battery 19  floor 20"}
    assert ms.parse(json.dumps({"v": 1}))["battery"]["pct"] is None


@pytest.mark.parametrize("body", [b"", b"not json", b"[]", b'"x"', b'{"v": 0}', b'{"cpu_pct": 1}',
                                  b'{"v": "1"}', b"\xff\xfe"])
def test_parse_refuses_what_is_not_a_status(body):
    assert ms.parse(body) is None


def test_parse_takes_a_newer_version():
    assert ms.parse(json.dumps({**EXAMPLE, "v": 2}))["cpu_pct"] == 5.8


# ---- fetch over a fake host ---------------------------------------------------------

class Host:
    """A local HTTP server standing in for the Mac host's status endpoint."""

    def __init__(self):
        self.code, self.body, self.delay, self.paths = 200, json.dumps(EXAMPLE).encode(), 0.0, []
        host = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                host.paths.append(self.path)
                time.sleep(host.delay)
                self.send_response(host.code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                try:
                    self.wfile.write(host.body)
                except OSError:
                    pass

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def host():
    h = Host()
    yield h
    h.close()


def test_fetch_reads_the_status(host, monkeypatch):
    monkeypatch.setenv("http_proxy", "http://192.0.2.1:9")  # must be ignored
    s = ms.fetch("127.0.0.1", host.port)
    assert s["gpu_pct"] == 48.0 and host.paths == [ms.PATH]


def test_fetch_gives_none_for_errors(host):
    host.code = 404
    assert ms.fetch("127.0.0.1", host.port) is None
    host.code, host.body = 200, b"<html>old host</html>"
    assert ms.fetch("127.0.0.1", host.port) is None
    host.body = b"{" + b" " * ms.MAX_BODY + b"}"
    assert ms.fetch("127.0.0.1", host.port) is None


def test_fetch_gives_up_after_the_timeout(host):
    host.delay = 3.0
    start = time.monotonic()
    assert ms.fetch("127.0.0.1", host.port, timeout=0.3) is None
    assert time.monotonic() - start < 2.0


def test_fetch_with_nobody_listening():
    h = Host()
    port = h.port
    h.close()
    assert ms.fetch("127.0.0.1", port, timeout=0.5) is None


# ---- toasts -------------------------------------------------------------------------

def test_battery_toasts_once_per_crossing_with_hysteresis():
    a = ms.Alerts()
    seen = [(pct, a.update(status(pct=pct, on_ac=False))) for pct in
            (30, 25, 24, 16, 15, 14, 18, 19, 20, 15, 24, 31, 25)]
    toasted = [pct for pct, out in seen if out]
    assert toasted == [25, 15, 15, 25]
    assert seen[1][1] == ["Mac battery 25%, on battery. Plug the Mac in soon."]


def test_battery_quiet_on_power_and_rearmed_by_it():
    a = ms.Alerts()
    assert a.update(status(pct=10, on_ac=True)) == []
    assert len(a.update(status(pct=10, on_ac=False))) == 1  # both thresholds, one toast
    assert a.update(status(pct=10, on_ac=False)) == []
    assert a.update(status(pct=10, on_ac=True)) == []  # plugged in: re-armed
    assert len(a.update(status(pct=10, on_ac=False))) == 1
    assert a.update(status(pct=10, on_ac=None)) == []  # unknown power source: no toast
    s = status(on_ac=False)
    s["battery"]["pct"] = None
    assert a.update(s) == []


def test_heat_toasts_once_until_back_to_nominal():
    a = ms.Alerts()
    out = [a.update(status(thermal=t)) for t in
           ("fair", "serious", "critical", "fair", "serious", "nominal", "critical")]
    assert [bool(x) for x in out] == [False, True, False, False, False, False, True]
    assert out[1] == ["The Mac is hot and may slow down."]
    assert a.update(status(thermal=None)) == []


def test_lid_awake_refused_stopping_and_silence():
    a = ms.Alerts()
    assert a.update(status(lid="off")) == []
    assert a.update(status(lid="refused", reason="battery 15 floor 20")) == [
        "Lid-closed play didn't start: battery 15 floor 20."]
    assert a.update(status(lid="refused", reason="battery 15 floor 20")) == []
    assert a.update(status(lid="on")) == []
    out = a.update(status(lid="stopping", reason="thermal serious"))
    assert len(out) == 1 and out[0].endswith(": thermal serious.")
    assert a.update(None) == ["The Mac went silent after: thermal serious."]
    assert a.update(None) == []


def test_no_answer_alone_is_quiet():
    a = ms.Alerts()
    assert a.update(None) == []
    assert a.update(status(lid="on")) == []
    assert a.update(None) == []
    assert a.update(status(lid="no-helper")) == []


# ---- cache --------------------------------------------------------------------------

def test_cache_is_due_by_age_and_address():
    now = [100.0]
    c = ms.MacStatus(clock=lambda: now[0])
    assert c.view() is None and c.due("192.0.2.2", 2)
    c.store("192.0.2.2", None)
    assert c.view() == {"ok": False}
    assert not c.due("192.0.2.2", 2) and c.due("192.0.2.3", 2)
    now[0] += 2
    assert c.due("192.0.2.2", 2)
    c.store("192.0.2.2", status())
    assert c.view()["ok"] is True and c.view()["cpu_pct"] == 5.8
    assert c.clear() and not c.clear() and c.view() is None
