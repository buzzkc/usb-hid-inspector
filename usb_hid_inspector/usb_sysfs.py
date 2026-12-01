"""Read USB + HID information straight from Linux sysfs (no root needed)."""
from __future__ import annotations

import glob
import hashlib
import os
import re
from typing import Dict, List, Optional

from .hid_usages import usb_class_name

SYSFS = os.environ.get("USBHI_SYSFS_ROOT", "/sys")
DEVROOT = os.environ.get("USBHI_DEV_ROOT", "/dev")
USB_DEVICES = os.path.join(SYSFS, "bus/usb/devices")

EP_TYPES = {0: "Control", 1: "Isochronous", 2: "Bulk", 3: "Interrupt"}
DEVICE_NAME_RE = re.compile(r"^\d+-[\d.]+$")


def _read(path: str, default: str = "") -> str:
    try:
        with open(path, "rb") as fh:
            return fh.read().decode("utf-8", "replace").strip()
    except OSError:
        return default


def _read_bytes(path: str) -> bytes:
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except OSError:
        return b""


def list_usb_devices() -> List[str]:
    """Return sysfs names (e.g. '1-1.2') of all non-root-hub USB devices."""
    try:
        names = os.listdir(USB_DEVICES)
    except OSError:
        return []
    return sorted(n for n in names if DEVICE_NAME_RE.match(n))


def device_dir(name: str) -> str:
    return os.path.join(USB_DEVICES, name)


def quick_identity(name: str) -> Dict[str, str]:
    d = device_dir(name)
    return {
        "port": name,
        "vid": _read(f"{d}/idVendor"),
        "pid": _read(f"{d}/idProduct"),
        "manufacturer": _read(f"{d}/manufacturer"),
        "product": _read(f"{d}/product"),
        "serial": _read(f"{d}/serial"),
        "class": _read(f"{d}/bDeviceClass"),
    }


def identity_key(ident: Dict[str, str]) -> str:
    serial = re.sub(r"[^A-Za-z0-9_-]", "", ident.get("serial") or "") or "noserial"
    return f"{ident.get('vid', '0000')}_{ident.get('pid', '0000')}_{serial[:40]}"


def interval_text(speed: str, ep_type: int, binterval: int) -> str:
    if ep_type not in (1, 3) or binterval == 0:
        return ""
    try:
        sp = float(speed)
    except ValueError:
        sp = 12
    exp = 2 ** (max(1, min(binterval, 16)) - 1)
    if sp >= 480:                       # high/super speed: 125 us micro-frames
        return f"{125 * exp / 1000:g} ms"
    if ep_type == 1:                    # full-speed isochronous
        return f"{exp} ms"
    return f"{binterval} ms"            # low/full-speed interrupt


def parse_raw_descriptors(raw: bytes, speed: str = "12") -> Dict:
    """Parse the sysfs 'descriptors' blob: device descriptor + every configuration."""
    out: Dict = {"device": {}, "configurations": [], "errors": []}
    if len(raw) < 18:
        out["errors"].append("device descriptor missing")
        return out
    d = raw[:18]
    out["device"] = {
        "bcdUSB": f"{d[3]:x}.{d[2]:02x}",
        "class": d[4], "subclass": d[5], "protocol": d[6], "max_packet0": d[7],
        "vid": f"{d[9]:02x}{d[8]:02x}", "pid": f"{d[11]:02x}{d[10]:02x}",
        "bcdDevice": f"{d[13]:x}.{d[12]:02x}", "num_configurations": d[17],
    }
    i = 18
    cfg = None
    iface = None
    while i + 2 <= len(raw):
        blen, btype = raw[i], raw[i + 1]
        if blen < 2:
            out["errors"].append(f"bad descriptor length at {i}")
            break
        b = raw[i:i + blen]
        if btype == 0x02 and blen >= 9:
            power_unit = 8 if float(speed or 12) >= 5000 else 2
            cfg = {"value": b[5], "attributes": b[7], "self_powered": bool(b[7] & 0x40),
                   "remote_wakeup": bool(b[7] & 0x20), "max_power_ma": b[8] * power_unit,
                   "num_interfaces": b[4], "interfaces": [], "iads": []}
            out["configurations"].append(cfg)
            iface = None
        elif btype == 0x04 and blen >= 9 and cfg is not None:
            iface = {"number": b[2], "alt": b[3], "num_endpoints": b[4], "class": b[5],
                     "subclass": b[6], "protocol": b[7],
                     "class_name": usb_class_name(b[5], b[6], b[7]),
                     "endpoints": [], "hid": None, "extra_descriptors": 0}
            cfg["interfaces"].append(iface)
        elif btype == 0x05 and blen >= 7 and iface is not None:
            addr, attr = b[2], b[3]
            ep_type = attr & 3
            iface["endpoints"].append({
                "address": f"0x{addr:02X}", "direction": "IN" if addr & 0x80 else "OUT",
                "type": EP_TYPES[ep_type], "max_packet": (b[4] | (b[5] << 8)) & 0x7FF,
                "interval": b[6], "interval_text": interval_text(speed, ep_type, b[6])})
        elif btype == 0x21 and blen >= 9 and iface is not None:
            iface["hid"] = {"bcdHID": f"{b[3]:x}.{b[2]:02x}", "country": b[4],
                            "num_descriptors": b[5], "report_length": b[7] | (b[8] << 8)}
        elif btype == 0x0B and blen >= 8 and cfg is not None:
            cfg["iads"].append({"first": b[2], "count": b[3],
                                "class_name": usb_class_name(b[4], b[5], b[6])})
        elif iface is not None:
            iface["extra_descriptors"] += 1
        i += blen
    return out


def hid_nodes(name: str) -> List[Dict]:
    """HID functions (hidraw + input event nodes) below a USB device."""
    d = device_dir(name)
    nodes = []
    for hid_dir in sorted(glob.glob(f"{d}/{name}:*/*:*:*.*")):
        if not os.path.exists(os.path.join(hid_dir, "report_descriptor")):
            continue
        intf_dir = os.path.dirname(hid_dir)
        m = re.search(r":(\d+)\.(\d+)$", intf_dir)
        hidraws = sorted(os.path.basename(p) for p in glob.glob(f"{hid_dir}/hidraw/hidraw*"))
        events = sorted(os.path.basename(p) for p in glob.glob(f"{hid_dir}/input/input*/event*"))
        nodes.append({
            "interface": int(m.group(2)) if m else -1,
            "config": int(m.group(1)) if m else -1,
            "hid_id": os.path.basename(hid_dir),
            "hidraw": hidraws[0] if hidraws else None,
            "hidraw_path": os.path.join(DEVROOT, hidraws[0]) if hidraws else None,
            "event_paths": [os.path.join(DEVROOT, "input", e) for e in events],
            "report_descriptor": _read_bytes(os.path.join(hid_dir, "report_descriptor")).hex(),
        })
    return nodes


def interface_runtime(name: str) -> Dict[int, Dict]:
    d = device_dir(name)
    out = {}
    for intf_dir in glob.glob(f"{d}/{name}:*"):
        m = re.search(r":(\d+)\.(\d+)$", intf_dir)
        if not m:
            continue
        drv = os.path.realpath(os.path.join(intf_dir, "driver"))
        out[int(m.group(2))] = {
            "driver": os.path.basename(drv) if os.path.exists(os.path.join(intf_dir, "driver")) else "",
            "string": _read(f"{intf_dir}/interface"),
            "alt_active": _read(f"{intf_dir}/bAlternateSetting"),
        }
    return out


def child_devices(name: str) -> List[str]:
    return [n for n in list_usb_devices() if n.startswith(name + ".")]


def snapshot(name: str) -> Dict:
    """Everything we can learn about a USB device without talking to it."""
    d = device_dir(name)
    speed = _read(f"{d}/speed", "12")
    raw = _read_bytes(f"{d}/descriptors")
    ident = quick_identity(name)
    parsed = parse_raw_descriptors(raw, speed)
    hid = hid_nodes(name)
    h = hashlib.sha256(raw)
    for n in sorted(hid, key=lambda x: x["interface"]):
        h.update(bytes.fromhex(n["report_descriptor"]))
    return {
        "identity": ident,
        "key": identity_key(ident),
        "port": name,
        "speed_mbps": speed,
        "version": _read(f"{d}/version"),
        "bcdDevice": _read(f"{d}/bcdDevice"),
        "active_config": _read(f"{d}/bConfigurationValue"),
        "num_configurations": _read(f"{d}/bNumConfigurations"),
        "max_power": _read(f"{d}/bMaxPower"),
        "removable": _read(f"{d}/removable"),
        "raw_descriptors": raw.hex(),
        "parsed": parsed,
        "runtime_interfaces": {str(k): v for k, v in interface_runtime(name).items()},
        "hid": hid,
        "children": child_devices(name),
        "fingerprint": h.hexdigest()[:16],
    }


def display_name(ident: Dict[str, str]) -> str:
    prod = ident.get("product") or "Unknown product"
    man = ident.get("manufacturer")
    if man and man.lower() not in prod.lower():
        return f"{man} {prod}"
    return prod
