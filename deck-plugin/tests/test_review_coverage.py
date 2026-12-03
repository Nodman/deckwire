"""`deckwire-gadget down` and restore(): paths a review showed no test noticed reverting."""
import importlib.machinery
import importlib.util
import os

import pytest

from fakes import OtherOwner
from sdcd import net, wired

CLI = os.path.join(os.path.dirname(__file__), "..", "bin", "deckwire-gadget")


@pytest.fixture(scope="module")
def cli():
    loader = importlib.machinery.SourceFileLoader("deckwire_gadget_cov", CLI)
    spec = importlib.util.spec_from_loader("deckwire_gadget_cov", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class FakeGadget:
    def __init__(self):
        self.torn = 0

    def teardown(self):
        self.torn += 1
        return True


def test_restore_leaves_a_live_owner_alone(monkeypatch, tmp_path):
    gadget = FakeGadget()
    usbnet = net.UsbNet("", run=lambda *a: (0, ""), nm_conf_dir=str(tmp_path / "nm"))
    with OtherOwner(wired.OWNER_FILE, "deckwire-gadget"):
        assert wired.restore(gadget=gadget, usbnet=usbnet) is False
        assert gadget.torn == 0
    assert wired.restore(gadget=gadget, usbnet=usbnet) is True  # its owner is gone now
    assert gadget.torn == 1


# ---- `deckwire-gadget down` ----------------------------------------------------------------

def test_down_stops_the_owner_and_waits_for_it_to_exit(cli, monkeypatch):
    restored = []
    monkeypatch.setattr(cli.wired, "restore", lambda: restored.append(1))
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    other = OtherOwner(wired.OWNER_FILE, "deckwire-gadget")
    try:
        assert cli.main(["down"]) == 0
        assert other.proc.poll() is not None  # it exited (SIGTERM), not just let go
        assert restored == [1]
    finally:
        other.kill()


def test_down_leaves_an_owner_that_does_not_stop(cli, monkeypatch, capsys):
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(cli, "DOWN_WAIT", 0.5)
    restored = []
    monkeypatch.setattr(cli.wired, "restore", lambda: restored.append(1))
    with OtherOwner(wired.OWNER_FILE, "deckwire-gadget", ignore_term=True) as other:
        assert cli.main(["down"]) == 1
        assert "didn't stop; leaving its gadget alone" in capsys.readouterr().err
        assert other.proc.poll() is None and restored == []


def test_down_with_nobody_running_cleans_up(cli, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    calls = []
    monkeypatch.setattr(cli.wired, "restore", lambda: calls.append(1))
    assert cli.main(["down"]) == 0
    assert calls == [1]
