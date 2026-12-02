"""Options are validated wherever they enter (the CLI, the daemon's stdin),
so a malformed value falls back to its default instead of raising later, e.g. in the Deck
reader thread."""
import pytest

from sdcd.options import DEFAULT_OPTIONS, validate


def test_defaults_are_valid():
    assert validate(DEFAULT_OPTIONS) == DEFAULT_OPTIONS
    assert DEFAULT_OPTIONS["mouse_back_buttons"] is False  # paddles stay controller buttons


@pytest.mark.parametrize("key,bad", [
    ("pointer_speed", "fast"), ("pointer_speed", None), ("pointer_speed", float("nan")),
    ("pointer_speed", True), ("scroll_invert", 1), ("scroll_invert", "yes"),
    ("pad_mode", "trackball"), ("toggle_chord", "steam"), ("usb_speed", "full-speed"),
    ("usb_identity", "apple"), ("usb_functions", "rndis"), ("usb_functions", 3),
    ("connection", "wifi"), ("profile", 7), ("usb_net", "no"),
    ("usb_mtu", 9000), ("usb_mtu", 1000), ("usb_mtu", "7986"), ("usb_mtu", True), ("usb_mtu", None),
])
def test_malformed_values_fall_back(key, bad):
    assert validate({key: bad}) == {key: DEFAULT_OPTIONS[key]}


def test_good_values_kept_and_unknown_dropped():
    out = validate({"pointer_speed": 2, "pad_mode": "mouse", "usb_functions": "mousekbd,ncm",
                    "toggle_chord": "off", "nonsense": 1})
    assert out == {"pointer_speed": 2.0, "pad_mode": "mouse", "usb_functions": "ncm,mousekbd",
                   "toggle_chord": "off"}


def test_usb_mtu():
    assert DEFAULT_OPTIONS["usb_mtu"] == 0  # unset: nothing written, the kernel's 1500
    assert validate({"usb_mtu": 7986}) == {"usb_mtu": 7986}
