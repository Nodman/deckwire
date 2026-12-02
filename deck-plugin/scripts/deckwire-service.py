#!/usr/bin/env python3
"""Install deckwire's cable as a system service that starts at boot, or remove it.

  sudo python3 scripts/deckwire-service.py install [--args "UP ARGS"]
  sudo python3 scripts/deckwire-service.py uninstall [--purge]
  python3 scripts/deckwire-service.py show

install copies bin/ and py_modules/ to APP_DIR (root-owned, survives SteamOS updates), writes
the unit and, if missing, the config file, then enables and starts the unit. Run it again to
update the copy. Change the `up` arguments in CONFIG_FILE, then
`sudo systemctl restart deckwire-cable`. uninstall stops and removes the unit and the copy;
--purge also removes the config file.
"""
import argparse
import os
import shutil
import subprocess
import sys

SOURCE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(SOURCE, "py_modules"))

from sdcd.service import (ARGS_KEY, DEFAULT_ARGS, OLD_UNIT, PYTHON, UNIT_NAME,  # noqa: E402,F401
                          check_args as _check_args, config_text, copy_app as _copy_app,
                          parse_config, unit_text as _unit_text, write_file as _write)

UNIT_FILE = f"/etc/systemd/system/{UNIT_NAME}"
CONFIG_DIR = "/etc/deckwire"
CONFIG_FILE = f"{CONFIG_DIR}/cable.env"
VAR_DIR = "/var/lib/deckwire"
APP_DIR = f"{VAR_DIR}/app"


def unit_text(app_dir: str = APP_DIR, config_file: str = CONFIG_FILE, python: str = PYTHON) -> str:
    return _unit_text(app_dir, config_file, python)


def copy_app(source: str = SOURCE, app_dir: str = APP_DIR, owner: tuple | None = (0, 0)):
    _copy_app(source, app_dir, owner)


def check_args(args: list[str], source: str = SOURCE) -> str | None:
    return _check_args(args, source)


def _systemctl(*args, check: bool = True):
    print("+ systemctl", *args)
    subprocess.run(["systemctl", *args], check=check)


def install(args_override: str | None) -> int:
    if args_override is not None:
        args = args_override.split()
    elif os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE) as f:
            args = parse_config(f.read())
    else:
        args = DEFAULT_ARGS.split()
    problem = check_args(args)
    if problem:
        print(f"deckwire-service: {problem}", file=sys.stderr)
        return 2
    _systemctl("stop", UNIT_NAME, check=False)  # never change the code under a running unit
    copy_app()
    if args_override is not None or not os.path.exists(CONFIG_FILE):
        _write(CONFIG_FILE, config_text(" ".join(args), True))
    _write(UNIT_FILE, unit_text())
    _systemctl("stop", OLD_UNIT, check=False)  # the manual systemd-run line, if it still runs
    _systemctl("daemon-reload")
    _systemctl("enable", UNIT_NAME)
    _systemctl("start", UNIT_NAME)
    print(f"installed: {UNIT_NAME} runs `deckwire-gadget up {' '.join(args)}` at every boot")
    print(f"  code {APP_DIR}, settings {CONFIG_FILE}")
    print(f"  log: journalctl -u {UNIT_NAME} -f")
    return 0


def uninstall(purge: bool) -> int:
    if os.path.exists(UNIT_FILE):
        _systemctl("disable", "--now", UNIT_NAME, check=False)
        os.remove(UNIT_FILE)
        _systemctl("daemon-reload")
    shutil.rmtree(APP_DIR, ignore_errors=True)
    if purge:
        shutil.rmtree(CONFIG_DIR, ignore_errors=True)
    print(f"removed {UNIT_NAME} and {APP_DIR}" + (f" and {CONFIG_DIR}" if purge else ""))
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="deckwire-service", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    ins = sub.add_parser("install", help="install or update, enable at boot and start")
    ins.add_argument("--args", help=f"arguments for `up` (default: the config file's, else "
                                    f"{DEFAULT_ARGS!r})")
    un = sub.add_parser("uninstall", help="stop and remove the service")
    un.add_argument("--purge", action="store_true", help=f"also remove {CONFIG_DIR}")
    sub.add_parser("show", help="print the unit and the config this would write")
    a = p.parse_args(argv)
    if a.command == "show":
        print(unit_text(), config_text(DEFAULT_ARGS), sep="\n")
        return 0
    if os.geteuid() != 0:
        print("deckwire-service: run as root (sudo)", file=sys.stderr)
        return 1
    return install(a.args) if a.command == "install" else uninstall(a.purge)


if __name__ == "__main__":
    sys.exit(main())
