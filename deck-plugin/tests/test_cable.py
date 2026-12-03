"""sdcd.service.Cable: the plugin drives deckwire-cable.service. Fake systemctl, fake /etc,
/var/lib, /run, configfs, sysfs and /proc (fake_systemd)."""
import itertools
import json
import os
import stat

import pytest

from fake_systemd import FakeSystemd, make_paths, make_source
from fakes import OtherOwner
from sdcd import service
from sdcd.service import OLD_UNIT, UNIT_NAME, Cable, CableError


@pytest.fixture
def env(tmp_path):
    paths = make_paths(str(tmp_path / "root"))
    source = make_source(str(tmp_path / "plugin"))
    fake = FakeSystemd(paths)
    now = [1000.0]
    cable = Cable(source, paths, run=fake, plugin_file=f"{source}/plugin.json", owner=None,
                  clock=lambda: now[0])
    return cable, fake, paths, now


def is_off(cable: Cable, fake: FakeSystemd) -> bool:
    """Off means off, checked against the fake system itself, not only Cable's own view."""
    p = cable.paths
    u = fake.units[UNIT_NAME]
    return (u["active"] == "inactive" and not u["enabled"]
            and not os.listdir(p.proc)
            and not os.path.exists(f"{p.configfs}/usb_gadget/deckwire")
            and not os.path.exists(p.firewall_file) and not os.path.exists(p.nm_conf)
            and not os.path.exists(p.state_file) and not os.path.exists(p.owner_file)
            and cable.leftovers() == [])


def test_fresh_install_is_off_and_writes_nothing(env):
    cable, fake, p, _ = env
    assert cable.on_load() == "nothing to do"
    s = cable.status()
    assert s["state"] == "off" and s["leftovers"] == [] and s["link"] is None
    assert s["config"]["mode"] == "network" and s["config"]["boot"] is False
    assert not os.path.exists(p.unit_file) and not os.path.exists(p.config_file)
    assert not os.path.exists(p.app_dir)
    assert fake.verbs() == []
    assert is_off(cable, fake)


def test_turn_on_installs_and_starts_network_only(env):
    cable, fake, p, _ = env
    cable.turn_on()
    assert fake.verbs() == [("daemon-reload", "daemon-reload"), ("disable", UNIT_NAME),
                            ("start", UNIT_NAME)]
    unit = open(p.unit_file).read()
    assert f"ConditionPathExists={cable.source}/plugin.json" in unit
    assert f"{p.app_dir}/bin/deckwire-gadget up $DECKWIRE_UP_ARGS" in unit
    assert service.parse_config(open(p.config_file).read()) == ["--functions", "ncm"]
    assert os.path.isfile(f"{p.app_dir}/bin/deckwire-gadget")
    for path in [p.app_dir, *(os.path.join(d, f) for d, _, fs in os.walk(p.app_dir) for f in fs)]:
        assert not os.stat(path).st_mode & (stat.S_IWGRP | stat.S_IWOTH), path
    s = cable.status()
    assert s["state"] == "on" and s["running"]["mode"] == "network"
    assert s["link"]["udc_state"] == "configured" and s["code"]["update_waiting"] is False
    assert not fake.units[UNIT_NAME]["enabled"]  # "Start with the Deck" is off by default


@pytest.mark.parametrize("large,boot,crash", list(itertools.product((False, True), (False, True),
                                                                   (False, True))))
def test_off_means_off(env, large, boot, crash):
    """Whatever ran and however it ended: after turn_off the unit is stopped and disabled,
    no process of ours, no gadget, firewall change undone, no files, no DHCP (it lives in
    the process)."""
    cable, fake, p, _ = env
    cable.set_large(large)
    cable.set_boot(boot)
    cable.turn_on()
    assert fake.units[UNIT_NAME]["enabled"] is boot
    fake.crash_on_stop = crash
    assert cable.turn_off() == []
    assert is_off(cable, fake)
    assert fake.downs == (1 if crash else 0)  # remains of a crash are cleaned up
    assert cable.status()["state"] == "off"


def test_turn_off_twice_and_when_never_installed(env):
    cable, fake, _, _ = env
    assert cable.turn_off() == []
    cable.turn_on()
    assert cable.turn_off() == [] and cable.turn_off() == []
    assert is_off(cable, fake)


def test_start_with_the_deck_only_while_on(env):
    cable, fake, p, _ = env
    cable.set_boot(True)  # off: stays disabled
    assert not fake.units[UNIT_NAME]["enabled"] and ("enable", UNIT_NAME) not in fake.verbs()
    cable.turn_on()
    assert fake.units[UNIT_NAME]["enabled"]
    cable.set_boot(False)
    assert not fake.units[UNIT_NAME]["enabled"] and fake.units[UNIT_NAME]["active"] == "active"
    cable.set_boot(True)
    assert fake.units[UNIT_NAME]["enabled"]
    cable.turn_off()
    assert not fake.units[UNIT_NAME]["enabled"]
    assert cable.status()["config"]["boot"] is True  # the wish is kept for the next turn_on
    cable.turn_on()
    assert fake.units[UNIT_NAME]["enabled"]


def test_large_change_while_on_restarts_with_new_args(env):
    cable, fake, _, _ = env
    cable.turn_on()
    fake.calls.clear()
    cable.set_large(True)
    assert [v for v in fake.verbs() if v[0] in ("stop", "start")] == [("stop", UNIT_NAME),
                                                                      ("start", UNIT_NAME)]
    assert cable.status()["running"] == {"mode": "network", "large": True,
                                         "args": "--functions ncm --mtu 7986"}
    fake.calls.clear()
    cable.set_large(True)  # the same again: nothing
    assert fake.verbs() == []


def test_large_change_while_off_only_writes_the_config(env):
    cable, fake, p, _ = env
    cable.set_large(True)
    assert fake.verbs() == [] and not os.path.exists(p.unit_file)
    assert cable.status()["config"]["large"] is True


def test_large_packets_switch_on_network_only(env):
    cable, fake, p, _ = env
    config = lambda: service.parse_config(open(p.config_file).read())  # noqa: E731
    cable.set_large(True)  # off: only the config
    assert fake.verbs() == []
    assert config() == ["--functions", "ncm", "--mtu", "7986"]
    c = cable.status()["config"]
    assert (c["mode"], c["large"]) == ("network", True)
    cable.set_large(False)
    assert config() == ["--functions", "ncm"]

def test_large_packets_change_while_on_restarts(env):
    cable, fake, _, _ = env
    cable.turn_on()
    fake.calls.clear()
    cable.set_large(True)
    assert [v for v in fake.verbs() if v[0] in ("stop", "start")] == [("stop", UNIT_NAME),
                                                                      ("start", UNIT_NAME)]
    r = cable.status()["running"]
    assert (r["mode"], r["large"], r["args"]) == ("network", True, "--functions ncm --mtu 7986")
    fake.calls.clear()
    cable.set_large(True)  # the same again: nothing
    assert fake.verbs() == []


def test_large_packets_turn_an_old_mode_into_network_only(env):
    cable, _, p, _ = env
    service.write_file(p.config_file, service.config_text(
        "--functions ncm,dualsense --shared --mask l4,r4,l5,r5", True))
    cable.set_large(True)
    assert service.parse_config(open(p.config_file).read()) == ["--functions", "ncm", "--mtu", "7986"]
    assert cable.status()["config"]["boot"] is True


@pytest.mark.parametrize("old,new", [
    ("--functions ncm,dualsense --shared --mask l4,r4,l5,r5 --mtu 7986", "--functions ncm --mtu 7986"),
    ("--functions ncm,dualsense --shared", "--functions ncm"),
    ("--functions ncm --speed high-speed", "--functions ncm"),
    ("--functions ncm,dualsense,mousekbd --grab", "--functions ncm"),
    ("--functions ncm --mtu 7986", "--functions ncm --mtu 7986"),
])
def test_load_moves_a_stored_mode_to_network_only(env, old, new):
    """0.5.1: the panel has no modes. Boot setting kept; nothing started or stopped."""
    cable, fake, p, _ = env
    service.write_file(p.config_file, service.config_text(old, False))
    result = cable.on_load()
    assert service.parse_config(open(p.config_file).read()) == new.split()
    assert service.parse_boot(open(p.config_file).read()) is False
    assert ("network only" in result) is (old != new)
    assert fake.verbs() == []


def test_load_leaves_a_running_old_mode_running(env):
    """The script's install or a zip unpacked over the old folder: no restart without a click."""
    cable, fake, p, _ = env
    write_script_install(cable, fake, "--functions ncm,dualsense --shared")
    assert "network only" in cable.on_load()
    s = cable.status()
    assert s["running"]["mode"] == "custom" and s["config"]["mode"] == "network"
    assert fake.verbs() == [] and fake.units[UNIT_NAME]["enabled"]
    cable.restart()  # the panel's restart
    assert cable.status()["running"]["mode"] == "network"

def write_script_install(cable: Cable, fake: FakeSystemd, args: str = "--functions ncm"):
    """What scripts/deckwire-service.py install left on the owner's Deck: enabled, running,
    no "Start with the Deck" key, a unit without the plugin's start condition, an older copy."""
    p = cable.paths
    service.write_file(p.config_file, service.config_text(args))
    service.write_file(p.unit_file, service.unit_text(p.app_dir, p.config_file, p.python))
    service.copy_app(cable.source, p.app_dir, None)
    with open(f"{p.app_dir}/py_modules/sdcd/__init__.py", "w") as f:
        f.write("# older\n")
    fake.systemctl(["daemon-reload"])
    fake.systemctl(["enable", UNIT_NAME])
    fake.systemctl(["start", UNIT_NAME])
    fake.calls.clear()


def test_takes_over_the_script_install_without_touching_it(env):
    cable, fake, p, _ = env
    write_script_install(cable, fake)
    unit_before = open(p.unit_file).read()
    assert cable.on_load() == "nothing to do"
    s = cable.status()
    assert s["state"] == "on" and s["config"]["boot"] is True  # its real enablement
    assert s["running"]["mode"] == "network" and s["outside"] == []
    assert s["code"]["update_waiting"] is True
    assert fake.verbs() == [] and open(p.unit_file).read() == unit_before
    cable.restart()  # the panel's "Restart the cable": the update reaches the copy
    s = cable.status()
    assert s["code"]["update_waiting"] is False and s["code"]["copy"] == s["code"]["plugin"]
    assert "ConditionPathExists" in open(p.unit_file).read()
    assert fake.units[UNIT_NAME]["enabled"]


def test_takes_over_a_stopped_disabled_install_and_updates_its_files(env):
    cable, fake, p, _ = env
    write_script_install(cable, fake)
    fake.systemctl(["disable", "--now", UNIT_NAME])
    assert cable.on_load() == "updated the stopped service's files"
    assert cable.status()["code"]["copy"] == cable.source_stamp
    assert ("start", UNIT_NAME) not in fake.verbs() and ("enable", UNIT_NAME) not in fake.verbs()


def test_a_cable_started_by_hand_is_shown_and_left_alone(env):
    cable, fake, p, _ = env
    with OtherOwner(p.owner_file, "deckwire-gadget") as other:
        s = cable.status()
        assert s["outside"] == [{"kind": "owner", "pid": other.pid, "who": "deckwire-gadget"}]
        with pytest.raises(CableError, match="outside the plugin"):
            cable.turn_on()
        cable.turn_off()
        assert other.proc.poll() is None and fake.downs == 0  # not killed without a click
        cable.stop_outside()
        assert fake.downs == 1


def test_the_old_transient_unit_blocks_and_can_be_stopped(env):
    cable, fake, _, _ = env
    fake.units[OLD_UNIT].update(active="active", sub="running", pid=77)
    with pytest.raises(CableError, match=OLD_UNIT):
        cable.turn_on()
    cable.stop_outside()
    assert ("stop", OLD_UNIT) in fake.verbs() and cable.status()["outside"] == []


def test_deck_as_controller_on_the_port_is_named(env):
    cable, _, p, _ = env
    service.write_file(f"{p.configfs}/usb_gadget/deck_as_controller/UDC", "fe800000.usb\n")
    assert "Deck as Controller" in cable.status()["conflicts"][0]
    with pytest.raises(CableError, match="Deck as Controller"):
        cable.turn_on()


def test_a_gadget_on_another_port_is_no_conflict(env):
    cable, _, p, _ = env
    service.write_file(f"{p.configfs}/usb_gadget/other/UDC", "dummy_udc.1\n")
    assert cable.status()["conflicts"] == []
    service.write_file(f"{p.configfs}/usb_gadget/other/UDC", "fe800000.usb\n")
    assert "(other)" in cable.status()["conflicts"][0]


def test_a_unit_still_stopping_is_waited_for(env, monkeypatch):
    cable, fake, p, _ = env
    monkeypatch.setattr(service, "STOP_WAIT", 0.3)
    cable.turn_on()
    fake.stop_hangs = True
    cable.turn_off()
    with pytest.raises(CableError, match="still running"):
        cable.turn_on()


def dac_daemon(p, pid=900, folder="deck-as-controller"):
    service.write_file(f"{p.proc}/{pid}/cmdline", "/usr/bin/python3\0-m\0sdcd\0--settings-dir\0x\0")
    service.write_file(f"{p.proc}/{pid}/environ",
                       f"PYTHONPATH=/home/deck/homebrew/plugins/{folder}/py_modules\0")


def test_deck_as_controller_running_blocks_start_and_is_not_ours(env):
    """Its daemon is also `python3 -m sdcd`: not counted as ours, never cleaned up by us."""
    cable, fake, p, _ = env
    dac_daemon(p)
    s = cable.status()
    assert s["conflicts"] == ["Deck as Controller (pid 900) is in use. deckwire doesn't start "
                              "while it is, and leaves its USB port and controller alone."]
    assert s["leftovers"] == [] and cable.processes() == []
    with pytest.raises(CableError, match="Deck as Controller"):
        cable.turn_on()
    assert cable.turn_off() == [] and fake.downs == 0
    assert os.path.exists(f"{p.proc}/900/cmdline")


def test_deck_as_controller_gadget_even_unbound_blocks_start(env):
    cable, _, p, _ = env
    os.makedirs(f"{p.configfs}/usb_gadget/deck_as_controller")
    with pytest.raises(CableError, match="its USB gadget exists"):
        cable.turn_on()


def test_an_old_deckwire_daemon_is_not_deck_as_controller(env):
    cable, _, p, _ = env
    dac_daemon(p, folder="deckwire")
    assert cable.status()["conflicts"] == []


def test_usb_mode_off_refuses_to_start(tmp_path):
    paths = make_paths(str(tmp_path / "root"), udc=False)
    cable = Cable(make_source(str(tmp_path / "src")), paths, run=FakeSystemd(paths), owner=None)
    with pytest.raises(CableError, match="USB mode is off"):
        cable.turn_on()
    assert cable.status()["usb_mode"] is False


def test_a_failing_start_shows_why(env):
    cable, fake, _, _ = env
    fake.fail_start = "USB mode is off. Turn it on in the plugin"
    cable.turn_on()
    s = cable.status()
    assert s["state"] == "retrying" and s["error"].startswith("USB mode is off")
    assert cable.turn_off() == [] and is_off(cable, fake)


def test_update_restores_what_ran_as_network_only(env, tmp_path):
    """Decky runs _uninstall before every update, then the new version's _main."""
    cable, fake, p, now = env
    write_script_install(cable, fake, "--functions ncm,dualsense --shared --mask l4,r4,l5,r5 --mtu 7986")
    assert cable.status()["running"]["mode"] == "custom"  # an old mode, running
    assert cable.on_uninstall() == []
    assert is_off(cable, fake)
    assert not os.path.exists(p.unit_file) and not os.path.exists(p.var_dir)
    assert not os.path.exists(p.config_dir)
    now[0] += 30
    new = Cable(cable.source, p, run=fake, plugin_file=cable.plugin_file, owner=None,
                clock=lambda: now[0])
    assert new.on_load() == "restored after an update: on"
    s = new.status()
    assert s["state"] == "on" and fake.units[UNIT_NAME]["enabled"]
    assert (s["running"]["mode"], s["running"]["large"]) == ("network", True)
    assert not os.path.exists(p.handover_file)

def test_update_of_a_cable_that_was_off_stays_off(env):
    cable, fake, p, now = env
    service.write_file(p.config_file, service.config_text("--functions ncm,dualsense --shared"))
    cable.turn_on()
    cable.turn_off()
    cable.on_uninstall()
    assert cable.on_load() == "restored after an update: off"
    assert cable.status()["config"]["mode"] == "network" and is_off(cable, fake)

def test_uninstall_leaves_nothing_running_or_enabled(env):
    cable, fake, p, now = env
    cable.set_boot(True)
    cable.turn_on()
    cable.on_uninstall()
    assert is_off(cable, fake)
    for path in (p.unit_file, p.app_dir, p.config_file):
        assert not os.path.exists(path)
    # only the handover note stays, in /run (gone at the next boot); a later install ignores it
    assert json.load(open(p.handover_file))["on"] is True
    now[0] += 3600
    assert cable.on_load() == "nothing to do" and is_off(cable, fake)


def test_uninstall_when_the_unit_does_not_stop_in_time(env, monkeypatch):
    cable, fake, p, _ = env
    monkeypatch.setattr(service, "UNINSTALL_BUDGET", 1.0)
    cable.turn_on()
    fake.stop_hangs = True
    left = cable.on_uninstall()
    assert "still stopping" in left[0]
    assert not fake.units[UNIT_NAME]["enabled"]  # never starts again at boot
    assert os.path.exists(p.unit_file)  # its ExecStop still needs the copy


def test_uninstall_of_nothing(env):
    cable, fake, p, _ = env
    assert cable.on_uninstall() == [] and not os.path.exists(p.handover_file)


def test_describe_args():
    assert service.describe_args(["--functions", "ncm"]) == {
        "mode": "network", "large": False, "args": "--functions ncm"}
    assert service.describe_args(["--functions", "ncm", "--mtu", "7986"])["mode"] == "network"
    assert service.describe_args(["--functions", "ncm", "--speed", "high-speed"])["mode"] == "custom"
    d = service.describe_args(["--functions", "ncm,dualsense", "--shared", "--mtu", "7986"])
    assert (d["mode"], d["large"]) == ("custom", True)  # a mode from before 0.5.1
    assert service.describe_args(["--functions", "ncm"])["large"] is False
    assert service.LARGE_ARGS == ["--mtu", "7986"]
    assert service.with_large(["--functions", "ncm", "--mtu", "4000"], True) == \
        ["--functions", "ncm", "--mtu", "7986"]
    assert service.with_large(["--mtu", "7986", "--functions", "ncm"], False) == ["--functions", "ncm"]


def test_config_keeps_the_boot_key():
    text = service.config_text("--functions ncm", True)
    assert service.parse_config(text) == ["--functions", "ncm"] and service.parse_boot(text) is True
    assert service.parse_boot(service.config_text("--functions ncm")) is None


def test_run_command_never_raises():
    assert service.run_command(["/nonexistent/tool"])[0] == 127
    code, out = service.run_command(["sh", "-c", "echo $LD_LIBRARY_PATH; exit 3"])
    assert code == 3 and out.strip() == ""


@pytest.mark.parametrize("active,sub,state", [
    ("activating", "auto-restart", "retrying"), ("activating", "auto-restart-queued", "retrying"),
    ("failed", "failed-before-auto-restart", "retrying"),
    ("inactive", "dead-before-auto-restart", "retrying"),
    ("activating", "start", "starting"), ("failed", "failed", "failed"),
    ("inactive", "dead", "off")])
def test_states_from_systemd(env, active, sub, state):
    cable, fake, _, _ = env
    fake.loaded = True
    fake.units[UNIT_NAME].update(active=active, sub=sub)
    s = cable.status()
    assert s["state"] == state and s["unit"]["on"] is (state in ("retrying", "starting"))


def test_off_after_a_failure_is_plain_off(env):
    cable, fake, _, _ = env
    cable.turn_on()
    fake.fail_on_stop = True
    assert cable.turn_off() == []
    assert cable.status()["state"] == "off" and ("reset-failed", UNIT_NAME) in fake.verbs()


def test_start_with_the_deck_off_disables_a_unit_stopped_elsewhere(env):
    """Stopped by `systemctl stop` or a console `down`: still enabled at boot until changed."""
    cable, fake, _, _ = env
    cable.set_boot(True)
    cable.turn_on()
    fake.systemctl(["stop", UNIT_NAME])
    assert fake.units[UNIT_NAME]["enabled"]
    cable.set_boot(False)
    assert not fake.units[UNIT_NAME]["enabled"]


def test_load_never_changes_an_enabled_unit(env):
    """At boot Decky can load before systemd starts the unit."""
    cable, fake, p, _ = env
    write_script_install(cable, fake)
    fake.systemctl(["stop", UNIT_NAME])  # stopped, still enabled: as just before boot start
    before = cable.copy_stamp()
    assert cable.on_load() == "nothing to do"
    assert cable.copy_stamp() == before


def test_a_failed_restore_after_an_update_is_tried_again(env):
    cable, fake, p, now = env
    cable.turn_on()
    cable.on_uninstall()
    fake.units[OLD_UNIT].update(active="active", sub="running", pid=77)
    with pytest.raises(CableError):
        cable.on_load()
    assert os.path.exists(p.handover_file)
    fake.units[OLD_UNIT].update(active="inactive", sub="dead", pid=None)
    assert cable.on_load() == "restored after an update: on"


def test_turn_off_stops_a_unit_whose_file_is_gone(env):
    cable, fake, p, _ = env
    cable.turn_on()
    fake.loaded = False  # file removed and systemd reloaded; the unit still runs
    fake.units[UNIT_NAME]["active"] = "active"
    fake.calls.clear()
    cable.turn_off()
    assert ("stop", UNIT_NAME) in fake.verbs()


# ---- "Check the cable" ------------------------------------------------------------------

PING_OK = ("2 packets transmitted, 2 received, 0% packet loss, time 1001ms\n"
           "rtt min/avg/max/mdev = 0.512/0.800/1.088/0.288 ms")
NET = {"leased": True, "mac_ip": "10.77.90.2", "mtu": 7986, "mtu_asked": 7986}


class Pinger:
    """Answers pings up to `largest` bytes of payload."""

    def __init__(self, largest: int):
        self.largest, self.calls = largest, []

    def __call__(self, argv, timeout=30.0):
        self.calls.append((argv, timeout))
        assert argv[:3] == ["ping", "-M", "do"] and timeout <= 5
        if int(argv[argv.index("-s") + 1]) > self.largest:
            return 1, "2 packets transmitted, 0 received, 100% packet loss"
        return 0, PING_OK


def test_check_link_works_with_large_packets():
    run = Pinger(7958)
    r = service.check_link(True, NET, run)
    assert r == {"ok": True, "rtt_ms": 0.8,
                 "lines": ["Link works (0.8 ms).", "Large packets work (7986)."]}
    assert [c[0] for c in run.calls] == [
        ["ping", "-M", "do", "-s", "1472", "-c", "2", "-W", "1", "10.77.90.2"],
        ["ping", "-M", "do", "-s", "7958", "-c", "2", "-W", "1", "10.77.90.2"]]


def test_check_link_mac_still_at_1500():
    r = service.check_link(True, NET, Pinger(1472))
    assert not r["ok"] and r["lines"] == ["Link works (0.8 ms).", service.NO_LARGE]


def test_check_link_no_answer():
    run = Pinger(0)
    r = service.check_link(True, NET, run)
    assert r == {"ok": False, "rtt_ms": None, "lines": ["No answer from the Mac."]}
    assert len(run.calls) == 1


def test_check_link_normal_size_only_without_active_large_packets():
    for net in ({**NET, "mtu": 1500, "mtu_asked": None},
                {**NET, "mtu": 1500}):  # asked, but the kernel kept 1500: the warning says so
        run = Pinger(1472)
        r = service.check_link(True, net, run)
        assert r["ok"] and r["lines"] == ["Link works (0.8 ms)."] and len(run.calls) == 1


def test_check_link_needs_the_cable_and_a_lease(env):
    run = Pinger(9000)
    assert service.check_link(False, None, run)["lines"] == ["The cable is off."]
    assert service.check_link(True, {**NET, "leased": False}, run)["lines"] == [
        "The Mac has no address from the cable yet."]
    assert service.check_link(True, None, run)["ok"] is False
    assert run.calls == []
    cable, fake, _, _ = env
    assert cable.check_link()["lines"] == ["The cable is off."]
    cable.turn_on()
    assert cable.check_link()["lines"] == ["The Mac has no address from the cable yet."]


def test_turn_on_starts_an_old_or_hand_edited_config_as_network_only(env):
    cable, fake, p, _ = env
    service.write_file(p.config_file, service.config_text("--functions ncm --bogus --mtu 7986", True))
    cable.turn_on()
    assert service.parse_config(open(p.config_file).read()) == ["--functions", "ncm", "--mtu", "7986"]
    assert cable.status()["running"]["args"] == "--functions ncm --mtu 7986"
    assert fake.units[UNIT_NAME]["enabled"]  # Start with the Deck kept


def test_bad_arguments_fail_once_and_the_panel_says_why(env):
    """A cable.env the unit can't parse (e.g. edited by hand, started at boot before the plugin
    loads): `up` exits 2, RestartPreventExitStatus=2 stops the retries, the panel names it."""
    cable, fake, p, _ = env
    assert "RestartPreventExitStatus=2" in service.unit_text().splitlines()
    fake.loaded = True
    fake.units[UNIT_NAME].update(active="failed", sub="failed", result="exit-code")
    fake.journal = ("usage: deckwire-gadget [-h] {up,down,status,usb-mode} ...\n"
                    "deckwire-gadget up: error: unrecognized arguments: --bogus\n"
                    "deckwire-cable.service: Main process exited, code=exited, status=2/INVALIDARGUMENT\n"
                    "deckwire-cable.service: Failed with result 'exit-code'.\n")
    s = cable.status()
    assert s["state"] == "failed" and s["unit"]["on"] is False
    assert s["error"] == (f"The settings in {p.config_file} are not valid: unrecognized "
                          "arguments: --bogus. Switch the cable off and on to reset them.")
    fake.journal = ("deckwire-gadget: USB mode is off. Turn it on in the plugin\n"
                    "deckwire-cable.service: Failed with result 'exit-code'.\n")
    assert cable.status()["error"] == "USB mode is off. Turn it on in the plugin"
