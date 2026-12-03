#!/usr/bin/env python3
"""The test build as a temporary launchd job in the user's own domain: socket activation, idle exit,
restart after kill -9. Fake pmset, no root. Removes the job at the end."""
import os, plistlib, re, shutil, signal, socket, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = sys.argv[1]
UID = os.getuid()
DOMAIN = None  # gui/ in a login session; user/ as a fallback
LABEL = f"io.github.deckwire.lidawake.test.{os.getpid()}"
failures = []

d = tempfile.mkdtemp(prefix="ll.", dir="/tmp")
sock = os.path.join(d, "s.sock")
for name, text in (("state", "1"), ("sensors", "ac 80 0"), ("lid", "0 1")):
    with open(os.path.join(d, name), "w") as f: f.write(text)
plist = os.path.join(d, "job.plist")
plistlib.dump({
    "Label": LABEL,
    "ProgramArguments": [BIN, "--uid", str(UID)],
    "EnvironmentVariables": {
        "LIDAWAKE_TEST_PMSET": os.path.join(HERE, "fake-pmset.sh"), "LIDAWAKE_FAKE_DIR": d,
        "LIDAWAKE_TEST_STATE_FILE": os.path.join(d, "state"), "LIDAWAKE_TEST_SENSORS": os.path.join(d, "sensors"),
        "LIDAWAKE_TEST_LID": os.path.join(d, "lid"), "LIDAWAKE_TEST_IDLE_EXIT_MS": "1000",
        "LIDAWAKE_TEST_TICK_MS": "50", "LIDAWAKE_TEST_START_SLEEP_DELAY_MS": "300", "LIDAWAKE_TEST_SLEEP_DELAY_MS": "300",
        "LIDAWAKE_TEST_FOLLOWUP_MS": "300", "LIDAWAKE_TEST_SLEPT_FILE": os.path.join(d, "slept"),
    },
    "RunAtLoad": True,
    "KeepAlive": {"SuccessfulExit": False},
    "Sockets": {"Listeners": {"SockPathName": sock, "SockPathMode": 0o600}},
    "StandardErrorPath": os.path.join(d, "stderr"),
}, open(plist, "wb"))


def log():
    try: return open(os.path.join(d, "stderr")).read()
    except FileNotFoundError: return ""


def state(): return open(os.path.join(d, "state")).read().strip()


def job():
    r = subprocess.run(["launchctl", "print", f"{DOMAIN}/{LABEL}"], capture_output=True, text=True)
    st = re.search(r"^\s*state = (.+)$", r.stdout, re.M)
    pid = re.search(r"^\s*pid = (\d+)$", r.stdout, re.M)
    return (st.group(1) if st else None), (int(pid.group(1)) if pid else None)


def until(cond, timeout, what):
    end = time.time() + timeout
    while time.time() < end:
        if cond(): return
        time.sleep(0.05)
    raise AssertionError("timed out: " + what)


def eq(got, want, what):
    if got != want: raise AssertionError(f"{what}: got {got!r}, want {want!r}")


def step(fn):
    try:
        fn()
        print("ok  ", fn.__name__)
    except Exception as e:
        failures.append(fn.__name__)
        print("FAIL", fn.__name__, "-", e)
        print(log()[-2000:])


def hold():
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect(sock)
    s.settimeout(20)
    s.sendall(b"hold\n")
    f = s.makefile("r")
    return s, f.readline().strip()


def bootstrap():
    global DOMAIN
    errors = []
    for dom in (f"gui/{UID}", f"user/{UID}"):
        r = subprocess.run(["launchctl", "bootstrap", dom, plist], capture_output=True, text=True)
        if r.returncode == 0:
            DOMAIN = dom
            return None
        errors.append(f"{dom}: {r.stderr.strip().splitlines()[0] if r.stderr.strip() else r.returncode}")
    return "; ".join(errors)


def run_at_load_resets_then_exits():
    until(lambda: os.path.exists(sock), 5, "launchd made the socket")
    until(lambda: "socket from launchd" in log(), 5, "started at load, took the launchd socket")
    eq(state(), "0", "start reset (it was 1)")
    until(lambda: "idle exit" in log(), 8, "idle exit after the start lid check")
    until(lambda: job()[0] == "not running", 5, "launchd: not running")
    eq(os.path.exists(sock), True, "socket kept: launchd owns it")


def connect_starts_it():
    s, line = hold()
    eq(line, "on", "connect started the helper, hold served")
    eq(state(), "1", "on")
    eq(job()[0], "running", "running")
    eq(log().count("start uid="), 2, "second start")
    s.close()
    until(lambda: state() == "0", 2, "off after release")
    until(lambda: log().count("idle exit") == 2, 5, "idle exit again")
    until(lambda: job()[0] == "not running", 5, "not running")


def kill9_restarts_and_resets():
    s, line = hold()
    eq(line, "on", "hold")
    pid = job()[1]
    eq(pid is not None, True, "pid")
    os.kill(pid, signal.SIGKILL)
    eq(s.recv(64), b"", "client sees EOF")
    s.close()
    eq(state(), "1", "nothing ran after SIGKILL")
    until(lambda: log().count("start uid=") == 4, 15, "KeepAlive restarted it (non-zero exit)")
    until(lambda: state() == "0", 5, "restart reset to 0")


def no_hold_lost_around_idle_exit():
    # Idle exit comes 1 s after a ping-only close, and 0.3 s + 1 s after a release. Connect around it.
    gaps = [0.9, 0.95, 1.0, 1.02, 1.04, 1.06, 1.08, 1.1, 1.15, 1.2, 1.25, 1.3, 1.32, 1.34, 1.36, 1.4]
    lost = []
    exits0 = log().count("idle exit")
    for i, gap in enumerate(gaps):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(20)
        try:
            s.connect(sock)
            if i % 2:
                s.sendall(b"hold\n")
                line = s.makefile("r").readline().strip()
                if line != "on": lost.append((gap, "hold", line))
            else:
                s.sendall(b"ping\n")
                line = s.makefile("r").readline().strip()
                if line != "off idle": lost.append((gap, "ping", line))
        except OSError as e:
            lost.append((gap, "error", str(e)))
        finally:
            s.close()
        until(lambda: state() == "0", 3, "off after each close")
        time.sleep(gap)
    eq(lost, [], "every connect served")
    crossed = log().count("idle exit") - exits0
    print(f"      {len(gaps)} connects, {crossed} idle exits in between")
    eq(crossed > 0, True, "the loop crossed idle exits")


def sigterm_exits_0_and_stays_down():
    s, line = hold()
    eq(line, "on", "hold")
    os.kill(job()[1], signal.SIGTERM)
    s.close()
    until(lambda: job()[0] == "not running", 5, "stopped")
    eq(state(), "0", "SIGTERM set 0")
    starts = log().count("start uid=")
    time.sleep(12)
    eq(log().count("start uid="), starts, "exit 0: no restart without a connect")


why = bootstrap()
if why:
    shutil.rmtree(d, ignore_errors=True)
    print(f"launchd: SKIPPED (this session cannot bootstrap a job: {why})")
    sys.exit(3)
try:
    for fn in (run_at_load_resets_then_exits, connect_starts_it, kill9_restarts_and_resets, no_hold_lost_around_idle_exit,
               sigterm_exits_0_and_stays_down):
        step(fn)
        if failures: break
finally:
    subprocess.run(["launchctl", "bootout", f"{DOMAIN}/{LABEL}"], capture_output=True)
    end = time.time() + 10
    while time.time() < end and subprocess.run(["launchctl", "print", f"{DOMAIN}/{LABEL}"], capture_output=True).returncode == 0:
        time.sleep(0.2)
    shutil.rmtree(d, ignore_errors=True)

print("launchd (%s): %s" % (DOMAIN, "all passed" if not failures else "FAILED: " + ", ".join(failures)))
sys.exit(1 if failures else 0)
