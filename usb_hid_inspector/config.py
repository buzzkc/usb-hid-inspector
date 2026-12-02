"""Small settings file: ~/.config/usb-hid-inspector/config.ini"""
from __future__ import annotations

import configparser
import os
import re
from typing import List

PORT_RE = re.compile(r"^\d+-\d+(\.\d+)*$")


def config_path() -> str:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "usb-hid-inspector", "config.ini")


def _read() -> configparser.ConfigParser:
    cp = configparser.ConfigParser()
    cp.read(config_path())
    if not cp.has_section("inspector"):
        cp.add_section("inspector")
    return cp


def parse_ports(text: str) -> List[str]:
    ports = [p.strip() for p in re.split(r"[,\s]+", text or "") if p.strip()]
    bad = [p for p in ports if not PORT_RE.match(p)]
    if bad:
        raise ValueError(f"not a USB port name: {', '.join(bad)} (expected e.g. 1-1.3 or 2-1)")
    return list(dict.fromkeys(ports))


def load_ports() -> List[str]:
    return parse_ports(_read().get("inspector", "ports", fallback=""))


def save_ports(ports: List[str]) -> str:
    cp = _read()
    cp.set("inspector", "ports", ", ".join(ports))
    path = config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write("# USB HID Inspector settings\n"
                 "# ports: only watch these USB ports (and anything plugged in behind them).\n"
                 "#        Empty = watch all ports. Set with: usb-hid-inspector --learn-ports\n")
        cp.write(fh)
    return path


def port_allowed(port: str, ports: List[str]) -> bool:
    if not ports:
        return True
    return any(port == p or port.startswith(p + ".") for p in ports)
