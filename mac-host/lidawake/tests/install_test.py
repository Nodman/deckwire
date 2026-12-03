#!/usr/bin/env python3
"""--install / --uninstall of the test build against a fake prefix, fake launchctl and fake pmset. No root."""
import os, plistlib, shutil, stat, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = sys.argv[1]
REL = sys.argv[2] if len(sys.argv) > 2 else None
LABEL = "io.github.deckwire.lidawake"
UID = os.getuid()
failures = []


class Box:
    def __init__(self, state="0"):
        # Short path: the socket lives under the prefix.
        self.dir = tempfile.mkdtemp(prefix="li.", dir="/tmp")
        self.prefix = os.path.join(self.dir, "p")
        os.mkdir(self.prefix)
        self.write("state", state)

    def path(self, name): return os.path.join(self.dir, name)

    def write(self, name, text=""):
        with open(self.path(name), "w") as f: f.write(text)

    def read(self, name):
        try:
            with open(self.path(name)) as f: return f.read()
        except FileNotFoundError: return ""

    def under(self, p): return self.prefix + p

    @property
    def bin(self): return self.under("/Library/PrivilegedHelperTools/deckwire-lidawake")

    @property
    def plist(self): return self.under(f"/Library/LaunchDaemons/{LABEL}.plist")

    @property
    def sock(self): return self.under("/var/run/deckwire/lidawake.sock")

    def run(self, *args, binary=None, env_extra=None, umask=None):
        env = {**os.environ, "LIDAWAKE_TEST_PREFIX": self.prefix,
               "LIDAWAKE_TEST_LAUNCHCTL": os.path.join(HERE, "fake-launchctl.sh"),
               "LIDAWAKE_TEST_PMSET": os.path.join(HERE, "fake-pmset.sh"), "LIDAWAKE_FAKE_DIR": self.dir,
               "LIDAWAKE_TEST_STATE_FILE": self.path("state"), **(env_extra or {})}
        pre = (lambda: os.umask(umask)) if umask is not None else None
        r = subprocess.run([binary or BIN, *args], env=env, capture_output=True, timeout=60, preexec_fn=pre)
        return r.returncode, r.stdout.decode(), r.stderr.decode()

    def lc(self): return self.read("launchctl.calls").splitlines()

    def pm(self): return self.read("calls").splitlines()

    def close(self): shutil.rmtree(self.dir, ignore_errors=True)


def eq(got, want, what):
    if got != want: raise AssertionError(f"{what}: got {got!r}, want {want!r}")


def test(fn):
    b = Box()
    try:
        fn(b)
        print("ok  ", fn.__name__)
    except Exception as e:
        failures.append(fn.__name__)
        print("FAIL", fn.__name__, "-", e)
    finally:
        b.close()
    return fn


@test
def fresh_install(b):
    rc, out, err = b.run("--install", "--uid", str(UID), "--bundle-id", "org.example.host")
    eq(rc, 0, f"exit ({err})")
    eq(out.strip().splitlines()[-1], f"deckwire-lidawake: installed deckwire-lidawake 2 for uid {UID}", "last line")
    with open(BIN, "rb") as a, open(b.bin, "rb") as c: eq(a.read() == c.read(), True, "binary copied byte for byte")
    eq(oct(stat.S_IMODE(os.stat(b.bin).st_mode)), "0o755", "binary mode")
    eq(oct(stat.S_IMODE(os.stat(b.plist).st_mode)), "0o644", "plist mode")
    p = plistlib.load(open(b.plist, "rb"))
    eq(p["Label"], LABEL, "label")
    eq(p["ProgramArguments"], [b.bin, "--uid", str(UID)], "arguments")
    eq(p["RunAtLoad"], True, "RunAtLoad")
    eq(p["KeepAlive"], {"SuccessfulExit": False}, "KeepAlive")
    eq(p["Sockets"], {"Listeners": {"SockPathName": b.sock, "SockPathMode": 0o600, "SockPathOwner": UID}}, "Sockets")
    eq(p["AssociatedBundleIdentifiers"], "org.example.host", "bundle id from the argument")
    eq(b.lc(), ["print system/" + LABEL, "print system/" + LABEL, "enable system/" + LABEL, "bootstrap system " + b.plist],
       "launchctl calls")
    eq(stat.S_ISSOCK(os.lstat(b.sock).st_mode), True, "socket from launchd")
    eq(b.pm(), [], "install does not touch pmset")
    eq([f for f in os.listdir(os.path.dirname(b.bin))], ["deckwire-lidawake"], "no .new left")


@test
def install_without_bundle_id_and_with_floor(b):
    rc, _, err = b.run("--install", "--uid", str(UID), "--battery-floor", "90")
    eq(rc, 0, f"exit ({err})")
    p = plistlib.load(open(b.plist, "rb"))
    eq("AssociatedBundleIdentifiers" in p, False, "no bundle id key")
    eq(p["ProgramArguments"], [b.bin, "--uid", str(UID), "--battery-floor", "90"], "floor passed on")


@test
def update_over_loaded_helper(b):
    eq(b.run("--install", "--uid", str(UID))[0], 0, "first install")
    open(b.bin, "wb").write(b"old")
    rc, out, err = b.run("--install", "--uid", str(UID))
    eq(rc, 0, f"update ({err})")
    eq(b.lc()[4:], ["print system/" + LABEL, "print system/" + LABEL, "bootout system/" + LABEL, "print system/" + LABEL,
                    "enable system/" + LABEL, "bootstrap system " + b.plist], "bootout before bootstrap")
    eq("stopping the installed helper" in out, True, "said so")
    eq(open(b.bin, "rb").read() != b"old", True, "binary replaced")
    eq(stat.S_ISSOCK(os.lstat(b.sock).st_mode), True, "stale socket replaced")


@test
def install_refused_during_stream(b):
    eq(b.run("--install", "--uid", str(UID))[0], 0, "first install")
    open(b.bin, "wb").write(b"old")
    b.write("state", "1")
    b.write("running")
    rc, _, err = b.run("--install", "--uid", str(UID))
    eq(rc, 75, "exit 75")
    eq("a stream holds the Mac awake" in err, True, "message")
    eq(open(b.bin, "rb").read(), b"old", "nothing replaced")
    eq("bootout" in " ".join(b.lc()), False, "no bootout")


@test
def install_state_1_but_not_loaded(b):
    b.write("state", "1")
    eq(b.run("--install", "--uid", str(UID))[0], 0, "no daemon loaded: install goes on")


@test
def install_stale_1_loaded_not_running(b):
    eq(b.run("--install", "--uid", str(UID))[0], 0, "first install")
    b.write("state", "1")
    rc, _, err = b.run("--install", "--uid", str(UID))
    eq(rc, 0, f"stale 1, no pid: update goes on ({err})")


@test
def uninstall_stale_1_loaded_not_running(b):
    eq(b.run("--install", "--uid", str(UID))[0], 0, "install")
    b.write("state", "1")
    rc, _, err = b.run("--uninstall")
    eq(rc, 0, f"stale 1, no pid: uninstall goes on ({err})")
    eq(b.pm(), ["-a disablesleep 0", "-a disablesleep 0"], "and sets 0")
    eq(b.read("state").strip(), "0", "state 0")


@test
def install_under_umask_077(b):
    rc, _, err = b.run("--install", "--uid", str(UID), umask=0o077)
    eq(rc, 0, f"exit ({err})")
    for p in (os.path.dirname(b.sock), os.path.dirname(b.bin)):
        eq(oct(stat.S_IMODE(os.stat(p).st_mode)), "0o755", f"{p} reachable by the user")
    eq(oct(stat.S_IMODE(os.stat(b.bin).st_mode)), "0o755", "binary mode")
    eq(oct(stat.S_IMODE(os.stat(b.plist).st_mode)), "0o644", "plist mode")


@test
def install_fixes_existing_0700_socket_folder(b):
    os.makedirs(os.path.dirname(b.sock))
    os.chmod(os.path.dirname(b.sock), 0o700)
    rc, _, err = b.run("--install", "--uid", str(UID))
    eq(rc, 0, f"exit ({err})")
    eq(oct(stat.S_IMODE(os.stat(os.path.dirname(b.sock)).st_mode)), "0o755", "folder made reachable")


@test
def shared_folder_mode_kept(b):
    pht = os.path.dirname(b.bin)
    os.makedirs(pht)
    os.chmod(pht, 0o1755)
    rc, _, err = b.run("--install", "--uid", str(UID), umask=0o077)
    eq(rc, 0, f"exit ({err})")
    eq(oct(stat.S_IMODE(os.stat(pht).st_mode)), "0o1755", "sticky bit kept on an existing shared folder")
    eq(oct(stat.S_IMODE(os.stat(os.path.dirname(b.sock)).st_mode)), "0o755", "socket folder 755")


@test
def refused_when_state_running_without_pid(b):
    eq(b.run("--install", "--uid", str(UID))[0], 0, "install")
    b.write("state", "1")
    b.write("running-nopid")
    eq(b.run("--install", "--uid", str(UID))[0], 75, "install: state = running counts")
    eq(b.run("--uninstall")[0], 75, "uninstall: state = running counts")


@test
def refused_when_launchctl_output_unreadable(b):
    eq(b.run("--install", "--uid", str(UID))[0], 0, "install")
    b.write("state", "1")
    b.write("garbled")
    eq(b.run("--install", "--uid", str(UID))[0], 75, "install: unknown format with 1 fails closed")
    eq(b.run("--uninstall")[0], 75, "uninstall: unknown format with 1 fails closed")
    eq(b.pm(), [], "nothing changed")
    b.write("state", "0")
    eq(b.run("--install", "--uid", str(UID))[0], 0, "unknown format with 0: goes on")


@test
def refused_when_launchctl_print_errors(b):
    eq(b.run("--install", "--uid", str(UID))[0], 0, "install")
    b.write("state", "1")
    b.write("print-fail")
    eq(b.run("--install", "--uid", str(UID))[0], 75, "install: exit 5 is not 'not loaded'")
    eq(b.run("--uninstall")[0], 75, "uninstall: exit 5 is not 'not loaded'")
    eq(b.pm(), [], "nothing changed")


@test
def refused_when_launchctl_print_times_out(b):
    b.write("state", "1")
    b.write("print-hang")
    rc, _, err = b.run("--uninstall")
    eq(rc, 75, f"a 10 s timeout is not 'not loaded' ({err})")
    eq(b.pm(), [], "nothing changed")


@test
def refused_when_launchctl_cannot_start(b):
    b.write("state", "1")
    missing = {"LIDAWAKE_TEST_LAUNCHCTL": os.path.join(b.dir, "no-such-launchctl")}
    eq(b.run("--install", "--uid", str(UID), env_extra=missing)[0], 75, "install: spawn failure")
    eq(b.run("--uninstall", env_extra=missing)[0], 75, "uninstall: spawn failure")


@test
def install_refuses_writable_self(b):
    loose = os.path.join(b.dir, "loose")
    os.mkdir(loose)
    os.chmod(loose, 0o777)
    shutil.copy(BIN, os.path.join(loose, "h"))
    rc, _, err = b.run("--install", "--uid", str(UID), binary=os.path.join(loose, "h"))
    eq(rc, 73, "folder writable by others")
    eq("not writable by group or others" in err, True, "message")
    tight = os.path.join(b.dir, "tight")
    os.mkdir(tight, 0o755)
    shutil.copy(BIN, os.path.join(tight, "h"))
    os.chmod(os.path.join(tight, "h"), 0o775)
    eq(b.run("--install", "--uid", str(UID), binary=os.path.join(tight, "h"))[0], 73, "binary writable by group")
    eq(b.lc(), [], "refused before anything ran")


@test
def failed_update_sets_0(b):
    eq(b.run("--install", "--uid", str(UID))[0], 0, "first install")
    b.write("fail-bootstrap")
    rc, _, err = b.run("--install", "--uid", str(UID))
    eq(rc, 70, "bootstrap fails after the old helper was stopped")
    eq(b.pm(), ["-a disablesleep 0"], "set 0 before the exit")


@test
def failed_fresh_install_no_pmset(b):
    b.write("no-socket")
    eq(b.run("--install", "--uid", str(UID))[0], 70, "socket missing")
    eq(b.pm(), [], "nothing was stopped: no pmset")


@test
def install_bootout_stuck(b):
    eq(b.run("--install", "--uid", str(UID))[0], 0, "first install")
    b.write("stuck")
    rc, _, err = b.run("--install", "--uid", str(UID))
    eq(rc, 70, f"exit 70 ({err})")
    eq(b.pm(), ["-a disablesleep 0"], "set 0 before the exit")


@test
def install_bootstrap_fails(b):
    b.write("fail-bootstrap")
    rc, _, err = b.run("--install", "--uid", str(UID))
    eq(rc, 70, "exit 70")
    eq(b.lc().count("bootstrap system " + b.plist), 5, "five tries")


@test
def install_socket_missing(b):
    b.write("no-socket")
    rc, _, err = b.run("--install", "--uid", str(UID))
    eq(rc, 70, "exit 70")
    eq("did not appear" in err, True, "message")


@test
def install_socket_wrong_mode(b):
    rc, _, err = b.run("--install", "--uid", str(UID), env_extra={"LIDAWAKE_FAKE_SOCK_MODE": str(0o666)})
    eq(rc, 70, "exit 70")
    eq("mode 666" in err, True, "message")


@test
def install_non_socket_in_the_way(b):
    os.makedirs(os.path.dirname(b.sock))
    b.write("x")
    shutil.copy(b.path("x"), b.sock)
    rc, _, err = b.run("--install", "--uid", str(UID))
    eq(rc, 73, "exit 73")
    eq("is not a socket" in err, True, "message")


@test
def usage_errors(b):
    for args in (["--install"], ["--install", "--uid"], ["--install", "--uid", "0"], ["--install", "--uid", "abc"],
                 ["--install", "--uid", "-5"], ["--install", "--uid", "501", "--bundle-id", "a<b"],
                 ["--install", "--uid", "501", "--bundle-id", ""], ["--install", "--uid", "501", "--battery-floor", "4"],
                 ["--install", "--uid", "501", "--battery-floor", "101"], ["--install", "--uid", "501", "--what", "x"],
                 ["--uninstall", "--uid", "501"]):
        eq(b.run(*args)[0], 64, f"exit 64 for {args}")
    eq(b.lc(), [], "nothing ran")


@test
def uninstall(b):
    eq(b.run("--install", "--uid", str(UID))[0], 0, "install")
    rc, out, err = b.run("--uninstall")
    eq(rc, 0, f"exit ({err})")
    eq(out.strip().splitlines()[-1], "deckwire-lidawake: removed", "last line")
    for p in (b.bin, b.plist, b.sock, os.path.dirname(b.sock)):
        eq(os.path.lexists(p), False, f"{p} gone")
    eq(b.pm(), ["-a disablesleep 0", "-a disablesleep 0"], "0 before and after")
    eq("bootout system/" + LABEL in b.lc(), True, "bootout")


@test
def uninstall_refused_during_stream(b):
    eq(b.run("--install", "--uid", str(UID))[0], 0, "install")
    b.write("state", "1")
    b.write("running")
    eq(b.run("--uninstall")[0], 75, "exit 75")
    eq(os.path.exists(b.bin), True, "kept")
    eq(b.pm(), [], "no pmset")


@test
def uninstall_when_not_installed(b):
    eq(b.run("--uninstall")[0], 0, "idempotent")


@test
def uninstall_pmset_fails(b):
    eq(b.run("--install", "--uid", str(UID))[0], 0, "install")
    b.write("fail0")
    rc, _, err = b.run("--uninstall")
    eq(rc, 71, "exit 71")
    eq(os.path.exists(b.bin), False, "files removed anyway")


@test
def test_build_refuses_real_paths(b):
    for extra in ({"LIDAWAKE_TEST_PREFIX": ""}, {"LIDAWAKE_TEST_PREFIX": "/"}, {"LIDAWAKE_TEST_LAUNCHCTL": "/bin/launchctl"}):
        eq(b.run("--install", "--uid", str(UID), env_extra=extra)[0], 69, f"exit 69 with {extra}")
        eq(b.run("--uninstall", env_extra=extra)[0], 69, f"uninstall exit 69 with {extra}")


@test
def release_build_needs_root(b):
    if not REL: return
    for args in (["--install", "--uid", "501"], ["--uninstall"]):
        r = subprocess.run([REL, *args], capture_output=True, timeout=10, env={})
        eq(r.returncode, 77, f"exit 77 for {args}")
    r = subprocess.run([REL, "--version"], capture_output=True, timeout=10, env={})
    eq((r.returncode, r.stdout.decode()), (0, "deckwire-lidawake 2\n"), "release --version without root")


print("install: %s" % ("all passed" if not failures else "FAILED: " + ", ".join(failures)))
sys.exit(1 if failures else 0)
