#!/usr/bin/env python3
"""End-to-end tests: the real daemon binary (test build), a fake pmset, a temp socket. No root."""
import os, shutil, signal, socket, stat, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
FAKE = os.path.join(HERE, "fake-pmset.sh")
BIN = sys.argv[1]
TIMING = {"LIDAWAKE_TEST_TICK_MS": "20", "LIDAWAKE_TEST_CHECK_MS": "100",
          "LIDAWAKE_TEST_PING_TIMEOUT_MS": "1500", "LIDAWAKE_TEST_GRACE_MS": "500",
          "LIDAWAKE_TEST_SLEEP_DELAY_MS": "300",
          "LIDAWAKE_TEST_START_SLEEP_DELAY_MS": "800", "LIDAWAKE_TEST_FOLLOWUP_MS": "1500"}
failures = []


class Daemon:
    def __init__(self, sensors="ac 80 0", args=(), state="0", lid="0 1", fail0=False, extra=None):
        self.extra = extra or {}
        # Short path: sun_path is 104 bytes.
        self.dir = tempfile.mkdtemp(prefix="lw.", dir="/tmp")
        self.sock = os.path.join(self.dir, "run", "s.sock")
        self.write("sensors", sensors)
        self.write("state", state)
        self.write("lid", lid)
        if fail0: self.write("fail0", "")
        self.err = open(self.path("stderr"), "w")
        self.p = subprocess.Popen([BIN, "--socket", self.sock, *args], env=self.env(), stderr=self.err)
        until(lambda: os.path.exists(self.sock), 8, "socket appears")

    def path(self, name): return os.path.join(self.dir, name)

    def env(self):
        return dict(os.environ, LIDAWAKE_TEST_PMSET=FAKE, LIDAWAKE_FAKE_DIR=self.dir,
                    LIDAWAKE_TEST_STATE_FILE=self.path("state"), LIDAWAKE_TEST_SENSORS=self.path("sensors"),
                    LIDAWAKE_TEST_LID=self.path("lid"), LIDAWAKE_TEST_SLEPT_FILE=self.path("slept"),
                    **{**TIMING, **self.extra})

    def sleeps(self): return self.calls().count("sleepnow")

    def write(self, name, text):
        with open(self.path(name), "w") as f: f.write(text)

    def state(self):
        with open(self.path("state")) as f: return f.read().strip()

    def calls(self):
        try:
            with open(self.path("calls")) as f: return f.read().splitlines()
        except FileNotFoundError: return []

    def log(self):
        with open(self.path("stderr")) as f: return f.read()

    def client(self): return Client(self.sock)

    def stop(self):
        if self.p.poll() is None:
            self.p.kill()
            self.p.wait()
        self.err.close()
        shutil.rmtree(self.dir, ignore_errors=True)


class Client:
    def __init__(self, path):
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.s.connect(path)
        self.buf = b""

    def send(self, line): self.s.sendall((line + "\n").encode())

    def send_raw(self, data): self.s.sendall(data)

    def read(self, timeout=2.0):
        """Next line, '' on EOF, None on timeout."""
        self.s.settimeout(timeout)
        while b"\n" not in self.buf:
            try: chunk = self.s.recv(256)
            except socket.timeout: return None
            except ConnectionResetError: return ""
            if not chunk: return ""
            self.buf += chunk
        line, self.buf = self.buf.split(b"\n", 1)
        return line.decode()

    def cmd(self, line):
        self.send(line)
        return self.read()

    def close(self): self.s.close()


def until(cond, timeout, what):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if cond(): return True
        except OSError: pass
        time.sleep(0.01)
    raise AssertionError("timed out: " + what)


def eq(got, want, what):
    if got != want: raise AssertionError(f"{what}: got {got!r}, want {want!r}")


def test(fn):
    name = fn.__name__
    try:
        fn()
        print("ok  ", name)
    except Exception as e:
        failures.append(name)
        print("FAIL", name, "-", e)
    return fn


@test
def start_sets_0():
    d = Daemon(state="1")
    try:
        eq(d.calls()[:1], ["-a disablesleep 0"], "first call")
        eq(d.state(), "0", "state after start")
        mode = stat.S_IMODE(os.stat(d.sock).st_mode)
        eq(oct(mode), oct(0o600), "socket mode")
    finally: d.stop()


@test
def hold_on_eof_off():
    d = Daemon()
    try:
        c = d.client()
        eq(c.cmd("ping"), "off idle", "ping before hold")
        eq(d.state(), "0", "ping does not hold")
        eq(c.cmd("hold"), "on", "hold")
        eq(d.state(), "1", "state while held")
        eq(c.cmd("ping"), "on", "ping while held")
        t = time.time()
        c.close()
        until(lambda: d.state() == "0", 1, "off after EOF")
        print("      off after EOF in %.0f ms" % ((time.time() - t) * 1000))
    finally: d.stop()


@test
def ping_timeout_drops_hold():
    d = Daemon()
    try:
        c = d.client()
        eq(c.cmd("hold"), "on", "hold")
        eq(c.read(timeout=3), "off timeout no ping", "pushed on timeout")
        eq(c.read(timeout=1), "", "then closed")
        eq(d.state(), "0", "state after timeout")
    finally: d.stop()


@test
def pings_keep_it_on():
    d = Daemon()
    try:
        c = d.client()
        eq(c.cmd("hold"), "on", "hold")
        for _ in range(8):
            time.sleep(0.2)
            eq(c.cmd("ping"), "on", "ping")
        eq(d.state(), "1", "still on after 1.6 s of pings")
    finally: d.stop()


@test
def two_holds_refcount():
    d = Daemon()
    try:
        a, b = d.client(), d.client()
        eq(a.cmd("hold"), "on", "a")
        eq(b.cmd("hold"), "on", "b")
        a.close()
        time.sleep(0.2)
        eq(b.cmd("ping"), "on", "b still on")
        eq(d.state(), "1", "one hold left")
        b.close()
        until(lambda: d.state() == "0", 1, "off after both")
    finally: d.stop()


@test
def floor_at_hold_refused():
    d = Daemon(sensors="battery 4 0")
    try:
        c = d.client()
        eq(c.cmd("hold"), "refused battery 4% floor 5%", "hold")
        eq(c.cmd("ping"), "refused battery 4% floor 5%", "ping")
        time.sleep(0.3)
        eq("-a disablesleep 1" in d.calls(), False, "never set 1")
        d.write("sensors", "ac 4 0")
        eq(c.cmd("hold"), "refused battery 4% floor 5%", "weak charger: AC at 4% still refused")
        d.write("sensors", "ac 80 0")
        eq(c.cmd("hold"), "on", "retry on AC with charge")
    finally: d.stop()


@test
def raised_floor():
    d = Daemon(sensors="battery 40 0", args=["--battery-floor", "50"])
    try:
        eq(d.client().cmd("hold"), "refused battery 40% floor 50%", "raised")
    finally: d.stop()
    d = Daemon(sensors="battery 4 0", args=["--battery-floor", "1"])
    try:
        eq(d.client().cmd("hold"), "refused battery 4% floor 5%", "cannot lower")
    finally: d.stop()


@test
def floor_while_held_then_no_reon():
    d = Daemon(sensors="battery 50 0")
    try:
        a = d.client()
        eq(a.cmd("hold"), "on", "hold")
        d.write("sensors", "battery 3 0")
        eq(a.read(), "stopping battery 1 3% floor 5%", "stopping pushed")
        eq(d.state(), "1", "on during grace")
        d.write("sensors", "ac 80 0")
        eq(a.read(), "off battery 3% floor 5%", "off pushed after grace")
        eq(d.state(), "0", "state after grace")
        eq(a.cmd("hold"), "off battery 3% floor 5%", "same conn cannot re-hold")
        b = d.client()
        eq(b.cmd("hold"), "refused battery 3% floor 5%", "new conn refused while a dead hold lives")
        time.sleep(0.3)
        eq(d.state(), "0", "stays off")
        a.close()
        time.sleep(0.1)
        eq(b.cmd("hold"), "on", "on after all old holds are gone")
        eq(d.state(), "1", "state")
    finally: d.stop()


@test
def thermal_while_held():
    d = Daemon()
    try:
        c = d.client()
        eq(c.cmd("hold"), "on", "hold")
        d.write("sensors", "ac 80 2")
        eq(c.read(), "stopping thermal 1 serious", "stopping")
        eq(c.read(), "off thermal serious", "off")
        eq(d.state(), "0", "state")
    finally: d.stop()


@test
def critical_while_held_skips_grace():
    d = Daemon()
    try:
        c = d.client()
        eq(c.cmd("hold"), "on", "hold")
        d.write("sensors", "ac 80 3")
        eq(c.read(), "off thermal critical", "off at once, no stopping line")
        eq(d.state(), "0", "state")
    finally: d.stop()


@test
def weak_charger_while_held():
    d = Daemon()
    try:
        c = d.client()
        eq(c.cmd("hold"), "on", "hold")
        d.write("sensors", "ac 5 0")
        eq(c.read(), "stopping battery 1 5% floor 5%", "AC at the floor stops too")
        eq(c.read(), "off battery 5% floor 5%", "off")
    finally: d.stop()


@test
def thermal_at_hold_refused():
    d = Daemon(sensors="ac 80 3")
    try:
        eq(d.client().cmd("hold"), "refused thermal critical", "hold")
        eq(d.state(), "0", "state")
    finally: d.stop()


@test
def unreadable_sensors_refused():
    d = Daemon(sensors="garbage")
    try:
        eq(d.client().cmd("hold"), "refused battery unknown", "fail-safe")
    finally: d.stop()


def signal_test(sig):
    d = Daemon()
    try:
        c = d.client()
        eq(c.cmd("hold"), "on", "hold")
        d.p.send_signal(sig)
        eq(d.p.wait(timeout=5), 0, "exit code")
        eq(d.state(), "0", "state after signal")
        eq(c.read(), "off shutdown", "client told")
        eq(os.path.exists(d.sock), False, "socket removed")
    finally: d.stop()


@test
def sigterm_off():
    signal_test(signal.SIGTERM)


@test
def sigint_off():
    signal_test(signal.SIGINT)


@test
def sighup_off():
    signal_test(signal.SIGHUP)


@test
def kill9_then_restart_resets():
    d = Daemon()
    try:
        c = d.client()
        eq(c.cmd("hold"), "on", "hold")
        d.p.kill()
        d.p.wait()
        eq(c.read(), "", "client sees EOF")
        eq(d.state(), "1", "nothing ran after SIGKILL (launchd restarts the daemon)")
        d.err.close()
        d.err = open(d.path("stderr"), "a")
        d.p = subprocess.Popen([BIN, "--socket", d.sock], env=d.env(), stderr=d.err)
        until(lambda: d.state() == "0", 3, "restart sets 0")
        until(lambda: d.client().cmd("ping") == "off idle", 3, "restarted daemon answers")
    finally: d.stop()


@test
def power_on_failure_is_off():
    d = Daemon()
    try:
        d.write("fail1", "")
        c = d.client()
        eq(c.cmd("hold"), "off error power-on-failed", "hold")
        eq(d.state(), "0", "state")
        eq(d.calls()[-2:], ["-a disablesleep 1", "-a disablesleep 0"], "tried 1, then set 0")
    finally: d.stop()


@test
def readback_mismatch_on_set_is_off():
    d = Daemon()
    try:
        d.write("lie1", "")
        c = d.client()
        c.send("hold")
        eq(c.read(timeout=5), "off error power-on-failed", "hold (after the 2 s readback wait)")
        eq(d.state(), "0", "state")
    finally: d.stop()


@test
def power_off_failure_retries():
    d = Daemon()
    try:
        c = d.client()
        eq(c.cmd("hold"), "on", "hold")
        d.write("fail0", "")
        c.close()
        time.sleep(0.3)
        eq(d.state(), "1", "fake refuses 0")
        n = d.calls().count("-a disablesleep 0")
        eq(n > 3, True, f"retried ({n} calls)")
        eq("POWER OFF FAILED" in d.log(), True, "logged loudly")
        b = d.client()
        eq(b.cmd("hold"), "on", "a new hold may still turn on")
        b.close()
        os.remove(d.path("fail0"))
        until(lambda: d.state() == "0", 1, "off once pmset works")
    finally: d.stop()


@test
def external_change_corrected():
    d = Daemon()
    try:
        d.write("state", "1")
        until(lambda: d.state() == "0", 1, "idle: someone set 1, daemon sets 0")
        c = d.client()
        eq(c.cmd("hold"), "on", "hold")
        d.write("state", "0")
        eq(c.read(), "off error readback", "held: someone set 0, daemon stops")
        eq(d.state(), "0", "state")
    finally: d.stop()


@test
def bad_input():
    d = Daemon()
    try:
        c = d.client()
        eq(c.cmd("hodl"), "refused bad-command", "unknown command")
        eq(c.cmd("HOLD"), "on", "case-insensitive")
        c.send("x" * 300)
        eq(c.read(), "", "long line closes")
        until(lambda: d.state() == "0", 1, "and drops the hold")
    finally: d.stop()


@test
def connection_limit():
    d = Daemon()
    try:
        cs = [d.client() for _ in range(16)]
        for c in cs: eq(c.cmd("ping"), "off idle", "ping")
        extra = d.client()
        eq(extra.read(), "refused busy", "17th")
        eq(extra.read(), "", "closed")
    finally: d.stop()


@test
def two_lines_in_one_write():
    d = Daemon()
    try:
        c = d.client()
        c.send("hold\nping")
        eq([c.read(), c.read()], ["on", "on"], "one reply per line")
    finally: d.stop()


@test
def pmset_hangs_on_set_1():
    # Ping timeout above the 5 s hang: the client is silent during it, so 1.5 s would drop it before the next ping.
    d = Daemon(extra={"LIDAWAKE_TEST_PING_TIMEOUT_MS": "20000"})
    try:
        d.write("hang1", "")
        c = d.client()
        t = time.time()
        c.send("hold")
        eq(c.read(timeout=10), "off error power-on-failed", "hold")
        took = time.time() - t
        eq(4.5 < took < 8, True, f"gave up after the 5 s timeout ({took:.1f} s)")
        eq(d.state(), "0", "state")
        eq(c.cmd("ping"), "off error power-on-failed", "daemon still serves")
    finally: d.stop()


@test
def off_with_unreadable_readback():
    d = Daemon()
    try:
        c = d.client()
        eq(c.cmd("hold"), "on", "hold")
        d.write("garble0", "")
        c.close()
        until(lambda: "cannot read SleepDisabled back" in d.log(), 5, "logged after the 2 s read-back wait")
        n = d.calls().count("-a disablesleep 0")
        time.sleep(0.5)
        eq(d.calls().count("-a disablesleep 0"), n, "accepted once, no retry loop")
        os.remove(d.path("garble0"))
        b = d.client()
        eq(b.cmd("hold"), "on", "next hold works")
    finally: d.stop()


@test
def line_split_across_writes():
    d = Daemon()
    try:
        c = d.client()
        c.send_raw(b"ho")
        time.sleep(0.2)
        c.send_raw(b"ld\n")
        eq(c.read(), "on", "joined")
    finally: d.stop()


@test
def non_reading_client_dropped():
    d = Daemon()
    try:
        c = d.client()
        c.s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024)
        eq(c.cmd("hold"), "on", "hold")
        stop = threading.Event()
        def flood():
            try:
                while not stop.is_set(): c.s.sendall(b"ping\n" * 200)
            except OSError: pass
        t = threading.Thread(target=flood, daemon=True)
        t.start()
        until(lambda: d.state() == "0", 10, "dropped when its replies back up")
        stop.set()
        eq("write failed" in d.log() or "hold gone" in d.log(), True, "logged")
    finally: d.stop()


@test
def accept_flood_keeps_checks_running():
    d = Daemon()
    try:
        c = d.client()
        eq(c.cmd("hold"), "on", "hold")
        stop = threading.Event()
        def flood():
            while not stop.is_set():
                try:
                    x = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                    x.connect(d.sock)
                    x.close()
                except OSError: pass
        ts = [threading.Thread(target=flood, daemon=True) for _ in range(4)]
        for t in ts: t.start()
        time.sleep(0.3)
        d.write("sensors", "battery 3 0")
        eq(c.read(timeout=3), "stopping battery 1 3% floor 5%", "check ran during the flood")
        c.send("ping")
        lines = [c.read(timeout=3), c.read(timeout=3)]
        eq("off battery 3% floor 5%" in lines, True, f"off during the flood {lines}")
        stop.set()
        for t in ts: t.join()
        eq(d.state(), "0", "state")
    finally: d.stop()


def release_with_lid(d, at_hold="0 1", at_release="1 1"):
    """Power on with the lid as at_hold, then set the lid to at_release and release."""
    d.write("lid", at_hold)
    c = d.client()
    eq(c.cmd("hold"), "on", "hold")
    d.write("lid", at_release)
    c.close()
    until(lambda: d.state() == "0", 1, "off")


@test
def lid_closed_release_sleeps():
    d = Daemon(lid="1 1")
    try:
        time.sleep(0.9)
        eq(d.sleeps(), 0, "no sleep at start when it was 0")
        d.write("lid", "0 1")
        c = d.client()
        eq(c.cmd("hold"), "on", "hold")
        d.write("lid", "1 1")
        time.sleep(0.5)
        eq(d.sleeps(), 0, "no sleep while held")
        t = time.time()
        c.close()
        until(lambda: d.sleeps() == 1, 2, "sleep after release")
        took = time.time() - t
        eq(0.25 < took < 1.0, True, f"after the 300 ms delay ({took:.2f} s)")
        eq(d.calls()[-2:], ["-a disablesleep 0", "sleepnow"], "only after setting 0")
        eq("lid closed: requesting sleep (power off: no hold; deskMode=false causesSleep=true)" in d.log(), True, "logged with reason")
    finally: d.stop()


@test
def start_after_crash_sleeps_late():
    d = Daemon(lid="1 1", state="1")
    try:
        time.sleep(0.5)
        eq(d.sleeps(), 0, "not at the normal delay")
        until(lambda: d.sleeps() == 1, 2, "after the start delay")
        eq("power off: start, was on" in d.log(), True, "reason")
    finally: d.stop()


@test
def start_unreadable_counts_as_on():
    d = Daemon(lid="1 1", state="?")
    try:
        until(lambda: d.sleeps() == 1, 2, "unreadable at start: treated as on")
    finally: d.stop()


@test
def start_reconnect_cancels_sleep():
    d = Daemon(lid="1 1", state="1")
    try:
        c = d.client()
        eq(c.cmd("hold"), "on", "host reconnects inside the start delay")
        time.sleep(1.2)
        eq(d.sleeps(), 0, "no sleep mid-stream")
        eq(c.cmd("ping"), "on", "still held")
    finally: d.stop()


@test
def lid_open_no_sleep():
    d = Daemon(lid="0 1")
    try:
        release_with_lid(d, at_release="0 1")
        time.sleep(0.6)
        eq(d.sleeps(), 0, "no sleep with the lid open")
    finally: d.stop()


@test
def lid_opened_during_delay_no_sleep():
    d = Daemon(lid="1 1")
    try:
        release_with_lid(d)
        d.write("lid", "0 1")
        time.sleep(0.6)
        eq(d.sleeps(), 0, "lid read at the end of the delay")
    finally: d.stop()


@test
def sample_wins_over_live_flag():
    d = Daemon()
    try:
        release_with_lid(d, at_hold="0 1", at_release="1 0")
        until(lambda: d.sleeps() == 1, 2, "AC case: live flag No after close, still sleep")
        eq("deskMode=false causesSleep=false" in d.log(), True, "both values logged")
    finally: d.stop()


@test
def lid_closed_at_hold_no_sleep():
    d = Daemon()
    try:
        release_with_lid(d, at_hold="1 1", at_release="1 1")
        time.sleep(0.6)
        eq(d.sleeps(), 0, "real clamshell mode: no sleep")
        eq("lid closed, no sleep request: deskMode=true" in d.log(), True, "logged")
    finally: d.stop()


@test
def external_display_at_hold_no_sleep():
    d = Daemon()
    try:
        release_with_lid(d, at_hold="0 0", at_release="1 1")
        time.sleep(0.6)
        eq(d.sleeps(), 0, "external display on AC at hold: no sleep, even if live flag says Yes")
    finally: d.stop()


@test
def unreadable_at_hold_counts_as_not_desk():
    d = Daemon()
    try:
        release_with_lid(d, at_hold="garbage", at_release="1 0")
        until(lambda: d.sleeps() == 1, 2, "bag case wins")
        eq("desk mode false at power on (lid unreadable)" in d.log(), True, "logged")
    finally: d.stop()


@test
def new_power_on_resamples():
    d = Daemon()
    try:
        release_with_lid(d, at_hold="0 0", at_release="1 1")
        time.sleep(0.6)
        eq(d.sleeps(), 0, "first stream: desk mode")
        release_with_lid(d, at_hold="0 1", at_release="1 0")
        until(lambda: d.sleeps() == 1, 2, "second stream sampled again: not desk")
    finally: d.stop()


@test
def later_hold_does_not_resample():
    d = Daemon(lid="0 1")
    try:
        a = d.client()
        eq(a.cmd("hold"), "on", "first hold samples: not desk")
        d.write("lid", "0 0")
        b = d.client()
        eq(b.cmd("hold"), "on", "second hold while on")
        d.write("lid", "1 1")
        a.close(); b.close()
        until(lambda: d.sleeps() == 1, 2, "first sample kept")
        eq(d.log().count("desk mode"), 1, "sampled once")
    finally: d.stop()


@test
def rehold_in_delay_keeps_sample():
    d = Daemon(lid="0 1")
    try:
        a = d.client()
        eq(a.cmd("hold"), "on", "hold A, lid open")
        d.write("lid", "1 0")
        a.close()
        until(lambda: d.state() == "0", 1, "off")
        time.sleep(0.1)
        b = d.client()
        eq(b.cmd("hold"), "on", "hold B inside the delay, lid closed")
        eq("kept from the pending lid check" in d.log(), True, "sample kept, not taken again")
        b.close()
        until(lambda: d.sleeps() == 1, 2, "one sleep after B")
        time.sleep(0.4)
        eq(d.sleeps(), 1, "only one")
    finally: d.stop()


@test
def rehold_in_start_delay_not_desk():
    d = Daemon(lid="1 0", state="1")
    try:
        c = d.client()
        eq(c.cmd("hold"), "on", "host re-holds after a helper crash, lid closed, live No")
        eq("desk mode false at power on (kept from the pending lid check)" in d.log(), True, "start check gives false")
        c.close()
        until(lambda: d.sleeps() == 1, 2, "sleep at release")
    finally: d.stop()


@test
def failed_power_on_clears_start_rule():
    d = Daemon(lid="0 1", state="1", fail0=True)
    try:
        until(lambda: "power off at start failed" in d.log(), 3, "start reset failed")
        d.write("fail1", "")
        c = d.client()
        eq(c.cmd("hold"), "off error power-on-failed", "set 1 fails")
        d.write("lid", "1 0")
        os.remove(d.path("fail0"))
        until(lambda: d.state() == "0", 2, "off once 0 works")
        until(lambda: d.sleeps() == 1, 2, "ordinary rule with the power-on sample, not the start rule")
    finally: d.stop()


IGNORED = "sleepnow accepted but the Mac did not sleep"


@test
def followup_awake_retries_once():
    d = Daemon()
    try:
        release_with_lid(d)
        until(lambda: d.sleeps() == 1, 2, "first request")
        eq(IGNORED in d.log(), False, "no fault before the follow-up")
        until(lambda: d.sleeps() == 2, 3, "one retry after the follow-up delay")
        eq("ERROR " + IGNORED + "; requesting once more" in d.log(), True, "fault before the retry")
        until(lambda: "ERROR " + IGNORED + "; no more requests" in d.log(), 3, "final fault")
        time.sleep(2)
        eq(d.sleeps(), 2, "at most two requests per release")
    finally: d.stop()


@test
def followup_quiet_when_slept():
    d = Daemon()
    try:
        release_with_lid(d)
        until(lambda: d.sleeps() == 1, 2, "request")
        d.write("slept", "10")
        time.sleep(2.5)
        eq(d.sleeps(), 1, "no retry")
        eq(IGNORED in d.log(), False, "no fault")
    finally: d.stop()


@test
def followup_cancelled_by_hold():
    d = Daemon()
    try:
        release_with_lid(d)
        until(lambda: d.sleeps() == 1, 2, "request")
        c = d.client()
        eq(c.cmd("hold"), "on", "new hold before the follow-up")
        eq("desk mode false at power on (kept from the pending sleep follow-up)" in d.log(), True, "not desk mode")
        for _ in range(5):
            time.sleep(0.5)
            eq(c.cmd("ping"), "on", "still held")
        eq(d.sleeps(), 1, "no retry")
        eq(IGNORED in d.log(), False, "no fault")
    finally: d.stop()


@test
def followup_nothing_when_lid_opened():
    d = Daemon()
    try:
        release_with_lid(d)
        until(lambda: d.sleeps() == 1, 2, "request")
        d.write("lid", "0 1")
        time.sleep(2.5)
        eq(d.sleeps(), 1, "no retry")
        eq(IGNORED in d.log(), False, "no fault")
    finally: d.stop()


@test
def followup_unreadable_lid_loud():
    d = Daemon()
    try:
        release_with_lid(d)
        until(lambda: d.sleeps() == 1, 2, "request")
        d.write("lid", "garbage")
        until(lambda: "ERROR lid state unreadable; no sleep follow-up" in d.log(), 3, "loud")
        eq(d.sleeps(), 1, "no retry")
    finally: d.stop()


@test
def start_path_uses_live_flag():
    d = Daemon(lid="1 0", state="1")
    try:
        time.sleep(1.3)
        eq(d.sleeps(), 0, "start, live No: no sleep (residual on AC)")
        eq("ERROR lid closed, no sleep request: deskMode=none causesSleep=false" in d.log(), True, "logged as a fault")
    finally: d.stop()


@test
def lid_unreadable_no_sleep_loud():
    d = Daemon()
    try:
        release_with_lid(d, at_release="garbage")
        until(lambda: "ERROR lid state unreadable; no sleep request" in d.log(), 2, "loud log")
        eq(d.sleeps(), 0, "no sleep")
    finally: d.stop()


@test
def new_hold_in_delay_cancels_sleep():
    d = Daemon(lid="1 1")
    try:
        release_with_lid(d)
        b = d.client()
        eq(b.cmd("hold"), "on", "reconnect within the delay")
        time.sleep(0.6)
        eq(d.sleeps(), 0, "no sleep while held again")
        eq(b.cmd("ping"), "on", "hold still works")
    finally: d.stop()


@test
def hold_comes_and_goes_in_delay_sleeps_once():
    d = Daemon(lid="1 1")
    try:
        release_with_lid(d)
        release_with_lid(d)
        until(lambda: d.sleeps() == 1, 2, "sleep after the second off")
        time.sleep(0.5)
        eq(d.sleeps(), 1, "once")
    finally: d.stop()


@test
def refused_hold_in_delay_still_sleeps():
    d = Daemon(lid="1 1")
    try:
        release_with_lid(d)
        d.write("sensors", "battery 3 0")
        b = d.client()
        eq(b.cmd("hold"), "refused battery 3% floor 5%", "refused")
        until(lambda: d.sleeps() == 1, 2, "a refused hold does not block the sleep")
    finally: d.stop()


@test
def battery_stop_with_lid_closed_sleeps():
    d = Daemon(lid="0 1", sensors="battery 50 0")
    try:
        c = d.client()
        eq(c.cmd("hold"), "on", "hold")
        d.write("lid", "1 1")
        d.write("sensors", "battery 3 0")
        eq(c.read(), "stopping battery 1 3% floor 5%", "stopping")
        eq(d.sleeps(), 0, "no sleep during the grace")
        eq(c.read(), "off battery 3% floor 5%", "off")
        until(lambda: d.sleeps() == 1, 2, "sleep after the stop")
        eq("power off: battery 3% floor 5%" in d.log(), True, "reason logged")
    finally: d.stop()


@test
def thermal_stop_with_lid_closed_sleeps():
    d = Daemon(lid="0 1")
    try:
        c = d.client()
        eq(c.cmd("hold"), "on", "hold")
        d.write("lid", "1 1")
        d.write("sensors", "ac 80 3")
        eq(c.read(), "off thermal critical", "stop")
        until(lambda: d.sleeps() == 1, 2, "sleep after the stop")
    finally: d.stop()


@test
def ping_timeout_with_lid_closed_sleeps():
    d = Daemon(lid="0 1")
    try:
        c = d.client()
        eq(c.cmd("hold"), "on", "hold")
        d.write("lid", "1 1")
        eq(c.read(timeout=3), "off timeout no ping", "timeout")
        until(lambda: d.sleeps() == 1, 2, "sleep after the timeout")
    finally: d.stop()


@test
def sigterm_no_sleep():
    d = Daemon(lid="0 1")
    try:
        c = d.client()
        eq(c.cmd("hold"), "on", "hold")
        d.write("lid", "1 1")
        d.p.send_signal(signal.SIGTERM)
        eq(d.p.wait(timeout=5), 0, "exit")
        eq(d.state(), "0", "off")
        eq(d.sleeps(), 0, "shutdown never requests sleep")
    finally: d.stop()


@test
def no_sleep_without_readback_0():
    d = Daemon(lid="0 1")
    try:
        c = d.client()
        eq(c.cmd("hold"), "on", "hold")
        d.write("lid", "1 1")
        d.write("garble0", "")
        c.close()
        until(lambda: "readback=unknown" in d.log(), 5, "skip logged")
        eq("ERROR lid closed, no sleep request" in d.log(), True, "loudly")
        eq(d.sleeps(), 0, "no sleep request when 0 is not read back")
    finally: d.stop()


@test
def sleepnow_failure_logged():
    d = Daemon(lid="1 1")
    try:
        d.write("failsleep", "")
        release_with_lid(d)
        until(lambda: "pmset sleepnow failed (exit 1)" in d.log(), 2, "logged loudly")
        eq(d.client().cmd("hold"), "on", "daemon goes on")
    finally: d.stop()


@test
def sleepnow_hang_without_sleep_is_loud():
    d = Daemon(lid="1 1")
    try:
        d.write("hangsleep", "")
        release_with_lid(d)
        until(lambda: "ERROR pmset sleepnow gave no exit code" in d.log(), 8, "fault: the Mac did not sleep")
    finally: d.stop()


@test
def start_reset_failed_then_real_stream_sleeps():
    d = Daemon(lid="0 1", state="0", fail0=True)
    try:
        until(lambda: "power off at start failed" in d.log(), 3, "start reset failed")
        c = d.client()
        eq(c.cmd("hold"), "on", "hold before any off succeeded")
        d.write("lid", "1 1")
        os.remove(d.path("fail0"))
        c.close()
        until(lambda: d.state() == "0", 2, "off")
        until(lambda: d.sleeps() == 1, 2, "ordinary off rule: sleep after the normal delay")
    finally: d.stop()


@test
def held_again_not_loud():
    d = Daemon()
    try:
        release_with_lid(d, at_release="garbage")
        b = d.client()
        eq(b.cmd("hold"), "on", "hold within the delay")
        until(lambda: "no sleep request: a hold is active again" in d.log(), 2, "plain note")
        eq("lid state unreadable" in d.log(), False, "lid not read while held")
    finally: d.stop()


@test
def refuses_without_fake():
    env = {k: v for k, v in os.environ.items() if not k.startswith("LIDAWAKE_")}
    r = subprocess.run([BIN, "--socket", "/tmp/lw-never.sock"], env=env, capture_output=True, timeout=5)
    eq(r.returncode, 2, "test build without a fake pmset does not start")


# Idle exit: only with LIDAWAKE_TEST_IDLE_EXIT_MS (or a launchd socket), so the tests above never see it.
IDLE = {"LIDAWAKE_TEST_IDLE_EXIT_MS": "300"}


def alive(d): return d.p.poll() is None


def exits(d, within, what):
    until(lambda: not alive(d), within, what)
    eq(d.p.returncode, 0, "idle exit code")
    eq("idle exit after" in d.log(), True, "logged")


@test
def idle_exit_when_nothing_to_do():
    d = Daemon(extra=IDLE)
    try:
        exits(d, 3, "exits when idle")
        eq(os.path.exists(d.sock), False, "test build removes its own socket")
        eq(d.calls(), ["-a disablesleep 0"], "only the start reset")
    finally: d.stop()


@test
def no_idle_exit_while_held():
    d = Daemon(extra=IDLE)
    try:
        c = d.client()
        eq(c.cmd("hold"), "on", "hold")
        for _ in range(8):
            time.sleep(0.25)
            eq(c.cmd("ping"), "on", "ping")
        eq(alive(d), True, "held: no exit")
        c.close()
        exits(d, 3, "exits after the release")
        eq(d.state(), "0", "off before the exit")
    finally: d.stop()


@test
def no_idle_exit_with_dead_hold_open():
    d = Daemon(extra=IDLE, sensors="battery 50 0")
    try:
        c = d.client()
        eq(c.cmd("hold"), "on", "hold")
        d.write("sensors", "battery 3 0")
        eq(c.read(), "stopping battery 1 3% floor 5%", "stopping: no exit during the countdown")
        eq(alive(d), True, "alive in the grace")
        eq(c.read(), "off battery 3% floor 5%", "off")
        for _ in range(6):
            time.sleep(0.25)
            eq(c.cmd("ping"), "off battery 3% floor 5%", "dead hold pings")
        eq(alive(d), True, "an open connection blocks the exit")
    finally: d.stop()


@test
def no_idle_exit_while_lid_check_or_followup_pending():
    d = Daemon(extra={**IDLE, "LIDAWAKE_TEST_SLEEP_DELAY_MS": "1200", "LIDAWAKE_TEST_FOLLOWUP_MS": "1200"})
    try:
        release_with_lid(d)
        time.sleep(0.9)
        eq(alive(d), True, "lid check pending")
        until(lambda: d.sleeps() == 1, 2, "sleep request")
        d.write("slept", "10")
        time.sleep(0.6)
        eq(alive(d), True, "follow-up pending")
        exits(d, 4, "exits after the follow-up")
        eq(IGNORED in d.log(), False, "follow-up saw the sleep")
    finally: d.stop()


@test
def no_idle_exit_before_start_reset():
    d = Daemon(extra=IDLE, fail0=True)
    try:
        until(lambda: "power off at start failed" in d.log(), 3, "start reset failed")
        time.sleep(1)
        eq(alive(d), True, "start reset not done")
        os.remove(d.path("fail0"))
        exits(d, 3, "exits once the reset is done")
    finally: d.stop()


@test
def no_idle_exit_while_off_unverified():
    d = Daemon(extra=IDLE)
    try:
        c = d.client()
        eq(c.cmd("hold"), "on", "hold")
        d.write("fail0", "")
        c.close()
        time.sleep(1)
        eq(alive(d), True, "off not done")
        eq(d.state(), "1", "still 1")
        os.remove(d.path("fail0"))
        exits(d, 3, "exits after the verified off")
        eq(d.state(), "0", "off")
    finally: d.stop()


@test
def start_lid_check_blocks_idle_exit():
    d = Daemon(extra=IDLE, state="1", lid="1 1")
    try:
        time.sleep(0.6)
        eq(alive(d), True, "start lid check pending (800 ms)")
        until(lambda: d.sleeps() == 1, 2, "start lid check ran")
        d.write("slept", "10")
        exits(d, 4, "exits after the follow-up")
    finally: d.stop()


@test
def version_flag():
    r = subprocess.run([BIN, "--version"], capture_output=True, timeout=5, env={})
    eq((r.returncode, r.stdout.decode()), (0, "deckwire-lidawake 2\n"), "--version")


print("e2e: %s" % ("all passed" if not failures else "FAILED: " + ", ".join(failures)))
sys.exit(1 if failures else 0)
