"""Builds the device record, its capability set, the summary text and the Arduino header."""
from __future__ import annotations

import hashlib
import re
import time
from typing import Dict, List, Optional, Tuple

from . import __version__
from . import hid_parser as hp
from .hid_usages import page_name, usage_name, USB_CLASSES
from .usb_sysfs import display_name

HAT8 = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
SPEEDS = {"1.5": "Low Speed (1.5 Mbit/s)", "12": "Full Speed (12 Mbit/s)",
          "480": "High Speed (480 Mbit/s)", "5000": "SuperSpeed (5 Gbit/s)",
          "10000": "SuperSpeed+ (10 Gbit/s)", "20000": "SuperSpeed+ (20 Gbit/s)"}


def sha12(hexstr: str) -> str:
    return hashlib.sha256(bytes.fromhex(hexstr)).hexdigest()[:12]


def now_str() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


# =========================================================== record building

def build_record(snap: Dict, observers: Dict[int, object], events: List[dict],
                 extra_snapshots: List[Dict], behavior: Dict, session_meta: Dict) -> Dict:
    hid = {}
    for node in snap["hid"]:
        n = node["interface"]
        obs = observers.get(n)
        hid[str(n)] = {"report_descriptor": node["report_descriptor"],
                       "hidraw": node["hidraw"],
                       "observed": obs.to_dict() if obs else {}}
    for s in extra_snapshots:  # interfaces that only appeared later
        for node in s["hid"]:
            k = str(node["interface"])
            if k not in hid:
                obs = observers.get(node["interface"])
                hid[k] = {"report_descriptor": node["report_descriptor"], "hidraw": node["hidraw"],
                          "observed": obs.to_dict() if obs else {}, "appeared_later": True}
            elif node["report_descriptor"] != hid[k]["report_descriptor"]:
                hid[k].setdefault("descriptor_variants", [])
                if node["report_descriptor"] not in hid[k]["descriptor_variants"]:
                    hid[k]["descriptor_variants"].append(node["report_descriptor"])
    rec = {
        "tool_version": __version__,
        "key": snap["key"],
        "name": display_name(snap["identity"]),
        "identity": snap["identity"],
        "snapshot": {k: v for k, v in snap.items() if k != "hid"},
        "later_snapshots": [{"identity": s["identity"], "fingerprint": s["fingerprint"],
                             "parsed": s["parsed"], "port": s["port"]} for s in extra_snapshots],
        "hid": hid,
        "behavior": behavior,
        "sessions": [session_meta],
        "events": events[-400:],
    }
    rec["capabilities"] = capabilities(rec)
    return rec


def capabilities(rec: Dict) -> Dict[str, str]:
    caps: Dict[str, str] = {}
    ident = rec["identity"]
    caps[f"usb:{ident['vid']}:{ident['pid']}"] = f"USB identity {ident['vid']}:{ident['pid']}"
    snaps = [rec["snapshot"]] + rec.get("later_snapshots", [])
    for s in snaps:
        i2 = s["identity"]
        caps[f"usb:{i2['vid']}:{i2['pid']}"] = f"USB identity {i2['vid']}:{i2['pid']} ({i2.get('product','')})"
        for cfg in s["parsed"].get("configurations", []):
            caps[f"config:{cfg['value']}"] = f"Configuration {cfg['value']}"
            for itf in cfg["interfaces"]:
                caps[f"iface:{cfg['value']}:{itf['number']}.{itf['alt']}:{itf['class']:02x}"] = (
                    f"Interface {itf['number']} alt {itf['alt']}: {itf['class_name']}")
    for n, h in rec["hid"].items():
        caps[f"rdesc:if{n}:{sha12(h['report_descriptor'])}"] = f"HID report descriptor on interface {n}"
        for v in h.get("descriptor_variants", []):
            caps[f"rdesc:if{n}:{sha12(v)}"] = f"Alternate HID report descriptor on interface {n}"
        o = h.get("observed", {})
        for rid in o.get("report_counts", {}):
            if rid in o.get("undeclared_reports", {}):
                continue
            caps[f"report:if{n}:{rid}"] = f"Input report {rid} on interface {n} is used"
        for rid in o.get("undeclared_reports", {}):
            caps[f"undeclared:if{n}:{rid}"] = f"UNDECLARED report ID {rid} on interface {n}"
        for key, e in o.get("elements", {}).items():
            if e["changes"] > 0:
                caps[f"active:if{n}:{key}"] = f"{e['name']} ({e['kind']}) responds"
            if "idle" in e["phases"]:
                caps[f"idle:if{n}:{key}"] = f"{e['name']} changes without user input"
        for key, a in o.get("arrays", {}).items():
            for u in a.get("seen_usages", []):
                caps[f"usage:if{n}:{key}:{u:x}"] = f"{a['kind']} {usage_name(u)}"
        if o.get("unprompted_keys"):
            caps[f"behavior:typing-unprompted:if{n}"] = f"Interface {n} types keystrokes by itself"
        changed = o.get("feature_changes", {})
        for rid, hx in o.get("feature_defaults", {}).items():
            if rid in changed:
                caps[f"feature-volatile:if{n}:{rid}"] = f"Feature report {rid} changes over time"
            else:
                caps[f"feature:if{n}:{rid}:{hashlib.sha1(hx.encode()).hexdigest()[:8]}"] = (
                    f"Feature report {rid} value {hx[:32]}")
    b = rec.get("behavior", {})
    if b.get("self_reenumerations"):
        caps["behavior:self-reenumeration"] = "Device disconnects/re-enumerates by itself"
    for c in b.get("child_devices", []):
        caps[f"child:{c['vid']}:{c['pid']}"] = f"Extra USB device behind it: {c['vid']}:{c['pid']} {c.get('product','')}"
    if b.get("descriptor_changed"):
        caps["behavior:descriptor-change"] = "Descriptors changed while connected"
    return caps


def merge_records(old: Dict, new: Dict) -> Dict:
    """Union of everything learned. 'new' snapshot is kept as current."""
    merged = dict(new)
    merged["first_seen"] = old.get("first_seen", new.get("first_seen"))
    merged["sessions"] = (old.get("sessions", []) + new.get("sessions", []))[-50:]
    caps = dict(old.get("capabilities", {}))
    caps.update(new["capabilities"])
    merged["capabilities"] = caps
    known_fp = {old["snapshot"]["fingerprint"]} | {s["fingerprint"] for s in old.get("later_snapshots", [])}
    if new["snapshot"]["fingerprint"] not in known_fp:
        merged.setdefault("previous_fingerprints", list(old.get("previous_fingerprints", [])))
        merged["previous_fingerprints"].append(old["snapshot"]["fingerprint"])
    later = list(old.get("later_snapshots", []))
    for s in new.get("later_snapshots", []):
        if s["fingerprint"] not in {x["fingerprint"] for x in later}:
            later.append(s)
    merged["later_snapshots"] = later
    b = dict(old.get("behavior", {}))
    nb = new.get("behavior", {})
    b["self_reenumerations"] = b.get("self_reenumerations", 0) + nb.get("self_reenumerations", 0)
    b["reenumerations"] = b.get("reenumerations", 0) + nb.get("reenumerations", 0)
    b["descriptor_changed"] = b.get("descriptor_changed") or nb.get("descriptor_changed")
    kids = {(c["vid"], c["pid"]): c for c in b.get("child_devices", [])}
    for c in nb.get("child_devices", []):
        kids[(c["vid"], c["pid"])] = c
    b["child_devices"] = list(kids.values())
    merged["behavior"] = b
    hid = {}
    for n in set(old.get("hid", {})) | set(new.get("hid", {})):
        o, w = old.get("hid", {}).get(n), new.get("hid", {}).get(n)
        if not o or not w:
            hid[n] = w or o
            continue
        h = dict(w)
        h["observed"] = _merge_observed(o.get("observed", {}), w.get("observed", {}))
        variants = set(o.get("descriptor_variants", [])) | set(w.get("descriptor_variants", []))
        if o["report_descriptor"] != w["report_descriptor"]:
            variants.add(o["report_descriptor"])
        variants.discard(w["report_descriptor"])
        if variants:
            h["descriptor_variants"] = sorted(variants)
        hid[n] = h
    merged["hid"] = hid
    merged["events"] = (old.get("events", []) + new.get("events", []))[-600:]
    return merged


def _merge_observed(o: Dict, w: Dict) -> Dict:
    m = dict(w)
    m["report_counts"] = {k: o.get("report_counts", {}).get(k, 0) + w.get("report_counts", {}).get(k, 0)
                          for k in set(o.get("report_counts", {})) | set(w.get("report_counts", {}))}
    els = dict(o.get("elements", {}))
    for k, e in w.get("elements", {}).items():
        if k not in els:
            els[k] = e
            continue
        a = dict(els[k])
        for fld, fn in (("observed_min", min), ("observed_max", max)):
            vals = [v for v in (a.get(fld), e.get(fld)) if v is not None]
            a[fld] = fn(vals) if vals else None
        a["changes"] = a.get("changes", 0) + e.get("changes", 0)
        a["phases"] = sorted(set(a.get("phases", [])) | set(e.get("phases", [])))
        if a.get("first_change_s") is None:
            a["first_change_s"] = e.get("first_change_s")
        els[k] = a
    m["elements"] = els
    arrs = dict(o.get("arrays", {}))
    for k, a in w.get("arrays", {}).items():
        if k not in arrs:
            arrs[k] = a
            continue
        b = dict(arrs[k])
        b["seen_usages"] = sorted(set(b.get("seen_usages", [])) | set(a.get("seen_usages", [])))
        b["seen"] = {**a.get("seen", {}), **b.get("seen", {})}
        b["max_simultaneous"] = max(b.get("max_simultaneous", 0), a.get("max_simultaneous", 0))
        arrs[k] = b
    m["arrays"] = arrs
    m["undeclared_reports"] = {**o.get("undeclared_reports", {}), **w.get("undeclared_reports", {})}
    fc = dict(o.get("feature_changes", {}))
    for k, v in w.get("feature_changes", {}).items():
        fc[k] = fc.get(k, 0) + v
    m["feature_changes"] = fc
    m["unprompted_keys"] = o.get("unprompted_keys", 0) + w.get("unprompted_keys", 0)
    if o.get("unprompted_keys") and not w.get("unprompted_keys"):
        m["typed_text"] = o.get("typed_text", "")
    hist = dict(o.get("feature_default_history", {}))
    for k, v in o.get("feature_defaults", {}).items():
        if w.get("feature_defaults", {}).get(k) not in (None, v):
            hist.setdefault(k, [])
            if v not in hist[k]:
                hist[k].append(v)
    if hist:
        m["feature_default_history"] = hist
    m["feature_defaults"] = {**o.get("feature_defaults", {}), **w.get("feature_defaults", {})}
    return m


# =========================================================== text helpers

def bit_span(start: int, length: int, id_offset: int) -> str:
    s = start + id_offset
    e = s + length - 1
    if s % 8 == 0 and length % 8 == 0:
        b0, b1 = s // 8, e // 8
        return f"byte {b0}" if b0 == b1 else f"bytes {b0}-{b1}"
    if s // 8 == e // 8:
        return (f"byte {s // 8} bit {s % 8}" if length == 1
                else f"byte {s // 8} bits {s % 8}-{e % 8}")
    return f"bits {s}-{e}"


def field_desc(f: hp.Field) -> str:
    if f.is_constant:
        return f"padding/constant ({f.size * f.count} bits)"
    if not f.is_variable:
        lo, hi = f.array_usage_span()
        span = f"{usage_name(lo)} .. {usage_name(hi)}" if lo is not None else "?"
        return f"array of {f.count} x {f.size}-bit indexes -> {span}"
    names = [f.element_name(i) for i in range(f.count)]
    if f.count == 1:
        nm = names[0]
    elif len(set(names)) == 1:
        nm = f"{names[0]} x{f.count}"
    elif f.count > 4:
        nm = f"{names[0]} .. {names[-1]}"
    else:
        nm = ", ".join(names)
    each = f"{f.count} x {f.size} bit" if f.count > 1 else f"{f.size} bit"
    rng = f"{f.logical_min}..{f.logical_max}"
    return f"{nm}  ({each}, {rng}{', relative' if f.is_relative else ''})"


def report_layout(rd: hp.ReportDescriptor, rtype: str, rid: int) -> List[str]:
    lines = []
    idoff = 8 if rd.uses_report_ids else 0
    if rd.uses_report_ids:
        lines.append(f"byte 0                 Report ID = {rid}")
    for f in rd.fields_for(rtype, rid):
        lines.append(f"{bit_span(f.bit_offset, f.size * f.count, idoff):<22} {field_desc(f)}")
    return lines


def unit_text(f: hp.Field) -> str:
    if not f.unit:
        return ""
    u = hp.decode_unit(f.unit).split(": ", 1)[-1]
    if f.unit_exp:
        u += f" x10^{f.unit_exp}"
    return u


def _hat_text(f: hp.Field, st: Optional[dict]) -> str:
    n = f.logical_max - f.logical_min + 1
    t = f"Hat switch, {f.size}-bit, values {f.logical_min}..{f.logical_max}"
    if n == 8:
        t += " = " + ",".join(HAT8)
    elif n == 4:
        t += " = N,E,S,W"
    if f.unit:
        t += f" ({f.physical_min}..{f.physical_max} {unit_text(f)})"
    t += "; centered = " + ("any value outside the range (Null State)" if f.has_null else "not defined")
    if st:
        t += f"; rest value {st.get('rest_value')}"
        if st.get("changes"):
            t += f"; observed {st.get('distinct_values')} distinct positions"
        else:
            t += "; NOT exercised"
    return t


def describe_report(rd: hp.ReportDescriptor, rtype: str, rid: int, obs: Dict,
                    live: bool = True) -> List[str]:
    els = obs.get("elements", {})
    arrs = obs.get("arrays", {})
    out: List[str] = []
    buttons, pressed = [], []
    for f in rd.fields_for(rtype, rid):
        if f.is_constant:
            continue
        if f.is_variable and f.count > 4 and f.kind(0) not in ("button", "hat", "modifier", "axis") \
                and len({f.element_name(i) for i in range(f.count)}) == 1:
            line = (f"{f.element_name(0)} x{f.count}  {f.kind(0)}, {f.size}-bit each, "
                    f"{f.logical_min}..{f.logical_max}")
            if rtype == "input" and live:
                sts = [els.get(f.element_key(i)) for i in range(f.count)]
                active = sum(1 for st in sts if st and st.get("changes"))
                if any(sts):
                    line += f"; {active} of {f.count} values changed during testing"
            out.append(line)
            continue
        if f.is_variable:
            for i in range(f.count):
                k, name, key = f.kind(i), f.element_name(i), f.element_key(i)
                st = els.get(key)
                if k == "button" and f.size == 1:
                    buttons.append(name)
                    if st and st.get("changes"):
                        pressed.append(name)
                elif k == "hat":
                    out.append(_hat_text(f, st))
                elif k in ("modifier",):
                    if i == 0:
                        out.append(f"Keyboard modifier keys: {f.count} bits "
                                   f"({f.element_name(0)} .. {f.element_name(f.count - 1)})")
                else:
                    line = f"{name:<22} {k:<10} {f.size:>2}-bit {'signed' if f.signed else 'unsigned'} " \
                           f"{f.logical_min}..{f.logical_max}"
                    if f.unit:
                        line += f"  phys {f.physical_min}..{f.physical_max} {unit_text(f)}".rstrip()
                    if f.is_relative:
                        line += "  (relative/delta)"
                    if st and rtype == "input":
                        line += f"  rest={st.get('rest_value')}"
                        if st.get("changes"):
                            line += f"  seen {st.get('observed_min')}..{st.get('observed_max')}"
                            omin, omax = st.get("observed_min"), st.get("observed_max")
                            if omin is not None and (omin < f.logical_min or omax > f.logical_max):
                                line += "  !! OUTSIDE declared range"
                        else:
                            line += "  (not exercised)"
                    out.append(line)
        else:
            k = f.kind(0)
            lo, hi = f.array_usage_span()
            a = arrs.get(f.array_key(), {})
            seen = a.get("seen_usages", [])
            label = {"key": "Keyboard keys", "consumer": "Consumer/media controls",
                     "button": "Buttons (array)"}.get(k, f"{k} selector")
            line = (f"{label}: {f.count} simultaneous slot(s), selects from "
                    f"{usage_name(lo) if lo is not None else '?'} .. {usage_name(hi) if hi is not None else '?'}"
                    f" ({f.array_capacity()} possible)")
            if k == "key":
                line += f"  -> {f.count}-key rollover"
            if rtype == "input" and live:
                line += f"; seen {len(seen)}"
                if seen:
                    shown = ", ".join(usage_name(u) for u in seen[:20])
                    line += f": {shown}{' ...' if len(seen) > 20 else ''}"
            out.append(line)
    if buttons:
        head = f"Buttons: {len(buttons)}  ({buttons[0]} .. {buttons[-1]}), 1 bit each, 0 = released, 1 = pressed"
        if rtype == "input" and live:
            if pressed:
                head += f"\n    confirmed working: {len(pressed)}/{len(buttons)}"
            missing = [b for b in buttons if b not in pressed]
            if missing and pressed:
                head += f"; never pressed: {', '.join(missing[:24])}{' ...' if len(missing) > 24 else ''}"
            elif not pressed:
                head += "\n    (none pressed during testing)"
        if rtype == "output":
            head = head.replace("Buttons", "Output bits")
        out.insert(0, head)
    return out


def _names_flags(rec: Dict) -> Tuple[List[str], List[str]]:
    """'At a glance' lines and 'notable / non-default' lines."""
    glance, notable = [], []
    snap = rec["snapshot"]
    parsed = snap["parsed"]
    cfgs = parsed.get("configurations", [])
    classes = []
    for cfg in cfgs:
        for itf in cfg["interfaces"]:
            classes.append(itf["class"])
            if itf["alt"] != 0:
                notable.append(f"Interface {itf['number']} has alternate setting {itf['alt']} "
                               f"({itf['class_name']}) - can switch modes")
    if len(cfgs) > 1:
        notable.append(f"Device offers {len(cfgs)} configurations (most devices have 1); "
                       f"active configuration is {snap.get('active_config')}")
    uniq = sorted(set(classes))
    if len(uniq) > 1:
        notable.append("Composite device: " + " + ".join(USB_CLASSES.get(c, hex(c)) for c in uniq))
    for c in uniq:
        if c in (0x08,) and 0x03 in uniq:
            notable.append("!! HID + Mass Storage: could be a 'keyboard + drive' (typical of keystroke-injection tools)")
        if c in (0x02, 0x0A, 0xE0) and 0x03 in uniq:
            notable.append("!! HID + serial/network interface: device can also act as a modem/network adapter")
        if c == 0xFF:
            notable.append("Vendor-specific USB interface present (custom driver/protocol)")
        if c == 0xFE:
            notable.append("Firmware-update (DFU) or application-specific interface present")
    for cfg in cfgs:
        if cfg["max_power_ma"] > 500:
            notable.append(f"Requests {cfg['max_power_ma']} mA (above the 500 mA USB 2.0 limit)")
        if cfg["remote_wakeup"]:
            glance.append("Supports remote wake-up (can wake the computer)")
        for itf in cfg["interfaces"]:
            for ep in itf["endpoints"]:
                if ep["type"] == "Interrupt" and ep["direction"] == "IN" and itf["class"] == 3:
                    glance.append(f"Interface {itf['number']} polling interval: {ep['interval_text']}"
                                  f" (max {ep['max_packet']} bytes)")
            if itf["class"] == 3 and itf["subclass"] == 1:
                glance.append(f"Interface {itf['number']} supports the BIOS boot protocol")
    for n, h in sorted(rec["hid"].items()):
        rd = hp.parse(bytes.fromhex(h["report_descriptor"]))
        o = h.get("observed", {})
        kinds: Dict[str, int] = {}
        for f in rd.fields:
            if f.report_type != "input" or f.is_constant:
                continue
            if f.is_variable:
                for i in range(f.count):
                    kinds[f.kind(i)] = kinds.get(f.kind(i), 0) + 1
            else:
                kinds[f.kind(0) + "-array"] = kinds.get(f.kind(0) + "-array", 0) + f.count
        parts = []
        for k, label in (("button", "buttons"), ("axis", "axes"), ("hat", "hat switch(es)"),
                         ("modifier", "modifier keys"), ("key-array", "key slots"),
                         ("consumer", "media keys"), ("consumer-array", "media key slots"),
                         ("digitizer", "digitizer values"), ("system", "system controls"),
                         ("vendor", "vendor-defined values"), ("vendor-array", "vendor array slots")):
            if kinds.get(k):
                parts.append(f"{kinds[k]} {label}")
        apps = ", ".join(dict.fromkeys(rd.applications)) or "HID"
        glance.append(f"HID interface {n}: {apps}" + (f" - {', '.join(parts)}" if parts else ""))
        outs = rd.report_ids("output")
        if outs:
            glance.append(f"HID interface {n}: accepts output report{'s ' + str(outs) if rd.uses_report_ids else ''}"
                          " (LEDs/rumble/commands)")
        feats = rd.report_ids("feature")
        if feats:
            notable.append(f"HID interface {n}: feature report(s) {feats} - usually device settings/configuration")
        vendor_pages = sorted({(f.element_usage(0) or 0) >> 16 for f in rd.fields
                               if f.kind(0) == "vendor"})
        if vendor_pages:
            notable.append(f"HID interface {n}: vendor-defined usage page(s) "
                           f"{', '.join(f'0x{p:04X}' for p in vendor_pages)} - custom/undocumented data")
        if any(f.kind(0) == "fido" for f in rd.fields):
            glance.append(f"HID interface {n}: FIDO/U2F security-key interface")
        if rd.errors:
            notable.append(f"HID interface {n}: descriptor problems: {'; '.join(rd.errors)}")
        if h.get("appeared_later"):
            notable.append(f"!! HID interface {n} appeared AFTER the device was first connected")
        if h.get("descriptor_variants"):
            notable.append(f"!! HID interface {n} has presented {len(h['descriptor_variants']) + 1} different report descriptors")
        for rid, u in o.get("undeclared_reports", {}).items():
            notable.append(f"!! Interface {n} sent report ID {rid} that is NOT in its descriptor "
                           f"({u['count']}x, first at {u['first_t']}s during '{u['phase']}')")
        for rid, lens in o.get("length_mismatch", {}).items():
            notable.append(f"Interface {n} report {rid} arrived with unexpected length(s) {lens}")
        idle = [e["name"] for e in o.get("elements", {}).values() if "idle" in e.get("phases", [])]
        if idle:
            notable.append(f"Interface {n}: values change with nobody touching it: {', '.join(idle[:12])}"
                           " (sensors, analog drift, counters or timers)")
        late = [e["name"] for e in o.get("elements", {}).values()
                if e.get("phases") == ["monitor"]]
        if late:
            notable.append(f"!! Interface {n}: first activity only during long monitoring: {', '.join(late[:12])}")
        if o.get("unprompted_keys"):
            notable.append(f"!! Interface {n} TYPED {o['unprompted_keys']} keystroke(s) with nobody prompting it: "
                           f"{o.get('typed_text', '')[-200:]!r}")
        for rid, c in o.get("feature_changes", {}).items():
            notable.append(f"!! Interface {n}: feature report {rid} changed by itself {c} time(s)")
        for rid, hist in o.get("feature_default_history", {}).items():
            notable.append(f"Interface {n}: feature report {rid} had a different value in an earlier session "
                           f"(settings changed between plug-ins)")
    b = rec.get("behavior", {})
    if b.get("self_reenumerations"):
        notable.append(f"!! Device disconnected and re-connected by itself {b['self_reenumerations']} time(s)")
    if b.get("descriptor_changed"):
        notable.append("!! Device descriptors changed while it was connected (possible mode switching / cloaking)")
    for c in b.get("child_devices", []):
        notable.append(f"!! Has a built-in hub: extra device {c['vid']}:{c['pid']} {c.get('product','')}")
    for s in rec.get("later_snapshots", []):
        i2 = s["identity"]
        if (i2["vid"], i2["pid"]) != (rec["identity"]["vid"], rec["identity"]["pid"]):
            notable.append(f"!! Re-appeared as a DIFFERENT device {i2['vid']}:{i2['pid']} {i2.get('product','')}")
    return glance, notable


# =========================================================== summary file

def summary_text(rec: Dict) -> str:
    snap = rec["snapshot"]
    ident = rec["identity"]
    parsed = snap["parsed"]
    dev = parsed.get("device", {})
    cfgs = parsed.get("configurations", [])
    L: List[str] = []
    bar = "=" * 78
    L += [bar, f" USB DEVICE SUMMARY  -  {rec['name']}", f" Generated {now_str()} by usb-hid-inspector {__version__}", bar, ""]
    from_file = snap.get("port") == "-"
    if from_file:
        L += ["SOURCE", "  Report descriptor loaded from a file - no live USB information.", ""]
        L += _file_body(rec)
        return "\n".join(L) + "\n"
    L.append("DEVICE")
    L.append(f"  Name ............. {rec['name']}")
    L.append(f"  Manufacturer ..... {ident.get('manufacturer') or '(not reported)'}")
    L.append(f"  Product .......... {ident.get('product') or '(not reported)'}")
    L.append(f"  Vendor:Product ID  {ident['vid'].upper()}:{ident['pid'].upper()}   device release {snap.get('bcdDevice')}")
    L.append(f"  Serial number .... {ident.get('serial') or '(none)'}")
    L.append(f"  USB version ...... {dev.get('bcdUSB', snap.get('version'))}   "
             f"{SPEEDS.get(snap.get('speed_mbps', ''), snap.get('speed_mbps', '') + ' Mbit/s')}")
    L.append(f"  Device class ..... {USB_CLASSES.get(dev.get('class', 0), dev.get('class'))}")
    for cfg in cfgs:
        L.append(f"  Configuration {cfg['value']} .. {cfg['max_power_ma']} mA, "
                 f"{'self' if cfg['self_powered'] else 'bus'}-powered, remote wake-up "
                 f"{'yes' if cfg['remote_wakeup'] else 'no'}, {cfg['num_interfaces']} interface(s)")
    L.append(f"  Configurations ... {len(cfgs)} (active: {snap.get('active_config')})")
    L.append(f"  Fingerprint ...... {snap.get('fingerprint')}")
    L.append(f"  First seen ....... {rec.get('first_seen', '')}    Sessions recorded: {len(rec.get('sessions', []))}")
    L.append("")

    glance, notable = _names_flags(rec)
    L.append("AT A GLANCE")
    L += [f"  * {g}" for g in glance] or ["  (nothing)"]
    L.append("")
    L.append("NOTABLE / NON-DEFAULT ITEMS   ('!!' = worth a closer look)")
    L += [f"  - {x}" for x in notable] or ["  None. Looks like an ordinary, single-purpose device."]
    L.append("")

    L.append("USB INTERFACES")
    rt = snap.get("runtime_interfaces", {})
    for cfg in cfgs:
        for itf in cfg["interfaces"]:
            drv = rt.get(str(itf["number"]), {}).get("driver", "") if str(cfg["value"]) == str(snap.get("active_config")) else ""
            s = rt.get(str(itf["number"]), {}).get("string", "")
            extra = ("  driver=" + drv if drv else "") + ('  "' + s + '"' if s else "")
            L.append(f"  Config {cfg['value']} / Interface {itf['number']} alt {itf['alt']}: "
                     f"{itf['class_name']}{extra}")
            for ep in itf["endpoints"]:
                iv = f", every {ep['interval_text']}" if ep["interval_text"] else ""
                L.append(f"      endpoint {ep['address']} {ep['direction']:<3} {ep['type']:<11} "
                         f"{ep['max_packet']} bytes{iv}")
            if itf.get("hid"):
                L.append(f"      HID {itf['hid']['bcdHID']}, report descriptor {itf['hid']['report_length']} bytes, "
                         f"country code {itf['hid']['country']}")
    L.append("")

    for n, h in sorted(rec["hid"].items(), key=lambda x: int(x[0])):
        raw = bytes.fromhex(h["report_descriptor"])
        rd = hp.parse(raw)
        o = h.get("observed", {})
        L.append("-" * 78)
        L.append(f"HID INTERFACE {n}   ({len(raw)}-byte report descriptor"
                 f"{', ' + h['hidraw'] if h.get('hidraw') else ''})")
        L.append(f"  Top-level purpose: {', '.join(dict.fromkeys(rd.applications)) or 'unknown'}")
        L.append(f"  Uses report IDs: {'yes' if rd.uses_report_ids else 'no'}")
        if o.get("typed_text"):
            L.append(f"  Text typed by/on the device during testing (US layout): {o['typed_text'][-400:]!r}")
        for rtype in ("input", "output", "feature"):
            for rid in rd.report_ids(rtype):
                ln = rd.report_length(rtype, rid)
                L.append("")
                L.append(f"  {rtype.upper()} REPORT{' ' + str(rid) if rd.uses_report_ids else ''}"
                         f"  ({ln} bytes{' incl. report ID' if rd.uses_report_ids else ''})")
                for d in describe_report(rd, rtype, rid, o):
                    L.append("    " + d)
                if rtype == "input":
                    cnt = o.get("report_counts", {}).get(str(rid))
                    iv = o.get("median_report_interval_ms", {}).get(str(rid))
                    if cnt:
                        L.append(f"    received {cnt} report(s)" + (f", median interval {iv} ms" if iv else ""))
                    init = o.get("initial_reports", {}).get(str(rid))
                    if init:
                        L.append(f"    first/default report: {bytes.fromhex(init).hex(' ')}")
                    elif not cnt:
                        L.append("    never received during testing")
                if rtype == "feature":
                    fd = o.get("feature_defaults", {}).get(str(rid))
                    if fd:
                        L.append(f"    value read from device: {bytes.fromhex(fd).hex(' ')}")
                        frd = _feature_values(rd, rid, fd)
                        if frd:
                            L.append(f"    decoded: {frd}")
                    elif rid in o.get("feature_unreadable", []) or str(rid) in map(str, o.get("feature_unreadable", [])):
                        L.append("    (device refused GET_REPORT for this feature report)")
                L.append("    layout:")
                L += ["      " + x for x in report_layout(rd, rtype, rid)]
        L.append("")

    L.append("-" * 78)
    L.append("SESSIONS")
    for s in rec.get("sessions", [])[-10:]:
        L.append(f"  {s.get('start', '')}  duration {s.get('duration', '')}  mode {s.get('mode', '')}"
                 f"  steps: {', '.join(s.get('steps_done', []))}")
    L.append("")
    L.append("EVENT TIMELINE (most recent first, important events only)")
    imp = [e for e in rec.get("events", []) if e.get("level", 0) >= 1]
    for e in list(reversed(imp))[:60]:
        L.append(f"  {e.get('when', '')}  +{e.get('t', '')}  {e.get('text', '')}")
    if not imp:
        L.append("  (none)")
    L.append("")
    L.append("=" * 78)
    L.append("APPENDIX: DECODED REPORT DESCRIPTOR(S)")
    for n, h in sorted(rec["hid"].items(), key=lambda x: int(x[0])):
        rd = hp.parse(bytes.fromhex(h["report_descriptor"]))
        L.append(f"\n  Interface {n}:")
        L.append("  offs  bytes            item")
        L.append(hp.format_listing(rd))
        for i, v in enumerate(h.get("descriptor_variants", []), 1):
            L.append(f"\n  Interface {n} - alternate descriptor #{i} seen in another session/re-enumeration:")
            L.append(hp.format_listing(hp.parse(bytes.fromhex(v))))
    L.append("")
    L.append("CAPABILITY CHECKLIST (used to decide whether files need updating)")
    for k, v in sorted(rec.get("capabilities", {}).items()):
        L.append(f"  [{k}]  {v}")
    return "\n".join(L) + "\n"


def _feature_values(rd: hp.ReportDescriptor, rid: int, hx: str) -> str:
    _r, values, arrays = hp.decode_report(rd, "feature", bytes.fromhex(hx))
    idx = hp.element_index(rd)
    parts = []
    names = [idx[k][0].element_name(idx[k][1]) for k in values]
    if names and len(set(names)) == 1:
        return f"{names[0]} values: " + ", ".join(str(v) for v in values.values())
    for key, v in values.items():
        f, i = idx[key]
        parts.append(f"{f.element_name(i)}={v}")
    if len(parts) > 16:
        parts = parts[:16] + ["..."]
    return ", ".join(parts)


# =========================================================== Arduino header

def c_ident(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_").upper()
    if not s or s[0].isdigit():
        s = "DEV_" + s
    return s[:40]


def c_bytes(data: bytes, per_line: int = 12, indent: str = "  ") -> str:
    rows = []
    for i in range(0, len(data), per_line):
        rows.append(indent + ", ".join(f"0x{b:02X}" for b in data[i:i + per_line]))
    return ",\n".join(rows)


def arduino_header(rec: Dict) -> str:
    ident = rec["identity"]
    base = c_ident(ident.get("product") or f"USB_{ident['vid']}_{ident['pid']}")
    guard = f"{base}_HID_DESCRIPTOR_H"
    L = [
        "/*",
        f" * HID report descriptor(s) for: {rec['name']}",
        f" * USB VID:PID {ident['vid'].upper()}:{ident['pid'].upper()}   serial: {ident.get('serial') or '(none)'}",
        f" * Generated {now_str()} by usb-hid-inspector {__version__}",
        " *",
        " * Paste-ready for Arduino. Works with:",
        " *   - Arduino HID / PluggableUSB (Leonardo, Micro, Pro Micro, Due, Zero):",
        " *       #include <HID.h>",
        " *       static HIDSubDescriptor node(<NAME>_REPORT_DESCRIPTOR, sizeof(<NAME>_REPORT_DESCRIPTOR));",
        " *       HID().AppendDescriptor(&node);",
        " *       HID().SendReport(<report id>, data, len);   // data WITHOUT the report-ID byte",
        " *     NOTE: Arduino's HID library always sends a report-ID byte. If this descriptor",
        " *     has no Report IDs, add 0x85, 0x01 right after the first Collection(Application).",
        " *   - Adafruit TinyUSB (RP2040, ESP32-S2/S3, SAMD, nRF52):",
        " *       Adafruit_USBD_HID usb_hid;",
        " *       usb_hid.setReportDescriptor(<NAME>_REPORT_DESCRIPTOR, sizeof(<NAME>_REPORT_DESCRIPTOR));",
        " *       usb_hid.setPollInterval(<NAME>_POLL_INTERVAL_MS);",
        " *       usb_hid.begin();",
        " *       usb_hid.sendReport(<report id or 0>, data, len);",
        " *     Feature/Output reports: usb_hid.setReportCallback(get_report_cb, set_report_cb);",
        " *",
        " * The VID/PID below are the original device's. They belong to that vendor - use your",
        " * own (or your board's default) for anything you distribute.",
        " */",
        f"#ifndef {guard}",
        f"#define {guard}",
        "",
        "#include <stdint.h>",
        "#if defined(ARDUINO_ARCH_AVR)",
        "  #include <avr/pgmspace.h>",
        "#elif !defined(PROGMEM)",
        "  #define PROGMEM",
        "#endif",
        "",
        f"#define {base}_USB_VID 0x{ident['vid'].upper()}",
        f"#define {base}_USB_PID 0x{ident['pid'].upper()}",
    ]
    cfgs = rec["snapshot"]["parsed"].get("configurations", [])
    if not rec["hid"]:
        L += ["", "/* This device has no HID interfaces, so there is no report descriptor. */", "", f"#endif  // {guard}", ""]
        return "\n".join(L)
    for n, h in sorted(rec["hid"].items(), key=lambda x: int(x[0])):
        rd = hp.parse(bytes.fromhex(h["report_descriptor"]))
        name = f"{base}_IF{n}"
        o = h.get("observed", {})
        poll = None
        boot = 0
        for cfg in cfgs:
            for itf in cfg["interfaces"]:
                if str(itf["number"]) == str(n) and itf["class"] == 3:
                    for ep in itf["endpoints"]:
                        if ep["type"] == "Interrupt" and ep["direction"] == "IN":
                            poll = ep["interval"]
                    boot = itf["protocol"] if itf["subclass"] == 1 else 0
        L += ["", "/* " + "-" * 70, f" * Interface {n}: {', '.join(dict.fromkeys(rd.applications)) or 'HID'}"]
        for rtype in ("input", "output", "feature"):
            for rid in rd.report_ids(rtype):
                L.append(f" *")
                L.append(f" * {rtype.capitalize()} report{' ID ' + str(rid) if rd.uses_report_ids else ''}: "
                         f"{rd.report_length(rtype, rid)} bytes{' incl. ID' if rd.uses_report_ids else ''}")
                for ln in report_layout(rd, rtype, rid):
                    L.append(f" *   {ln}")
        L.append(" */")
        if poll:
            L.append(f"#define {name}_POLL_INTERVAL_MS {poll}")
        if boot:
            L.append(f"#define {name}_BOOT_PROTOCOL {boot}   // 1 = keyboard, 2 = mouse")
        for rtype in ("input", "output", "feature"):
            for rid in rd.report_ids(rtype):
                tag = f"{rtype.upper()}{rid}" if rd.uses_report_ids else rtype.upper()
                if rd.uses_report_ids:
                    L.append(f"#define {name}_REPORT_ID_{tag} {rid}")
                L.append(f"#define {name}_{tag}_LEN {rd.report_length(rtype, rid, with_id=False)}"
                         f"   // payload bytes, without report ID")
        L.append("")
        L.append(hp.format_c_array(rd, f"{name}_REPORT_DESCRIPTOR"))
        for rid_s, hx in sorted(o.get("initial_reports", {}).items()):
            data = bytes.fromhex(hx)
            if rd.uses_report_ids:
                data = data[1:]
            tag = f"INPUT{rid_s}" if rd.uses_report_ids else "INPUT"
            L += ["", f"// Input report as first received (resting state), without report ID:",
                  f"static const uint8_t {name}_{tag}_REST[{len(data)}] PROGMEM = {{", c_bytes(data), "};"]
        for rid_s, hx in sorted(o.get("feature_defaults", {}).items()):
            data = bytes.fromhex(hx)
            if rd.uses_report_ids:
                data = data[1:]
            tag = f"FEATURE{rid_s}" if rd.uses_report_ids else "FEATURE"
            L += ["", f"// Feature report value read from the device (its settings), without report ID.",
                  f"// Return this from your get_report callback to mimic the original.",
                  f"static const uint8_t {name}_{tag}_DEFAULT[{len(data)}] PROGMEM = {{", c_bytes(data), "};"]
        for i, v in enumerate(h.get("descriptor_variants", []), 1):
            L.append("")
            L.append(f"// Alternate descriptor #{i} presented by interface {n} at another time:")
            L.append(hp.format_c_array(hp.parse(bytes.fromhex(v)), f"{name}_REPORT_DESCRIPTOR_ALT{i}"))
    L += ["", f"#endif  // {guard}", ""]
    return "\n".join(L)


def _file_body(rec: Dict) -> List[str]:
    L: List[str] = []
    glance, notable = _names_flags(rec)
    L.append("AT A GLANCE")
    L += [f"  * {g}" for g in glance] or ["  (nothing)"]
    L += ["", "NOTABLE / NON-DEFAULT ITEMS"]
    L += [f"  - {x}" for x in notable] or ["  None."]
    for n, h in sorted(rec["hid"].items(), key=lambda x: int(x[0])):
        rd = hp.parse(bytes.fromhex(h["report_descriptor"]))
        L += ["", f"Top-level purpose: {', '.join(dict.fromkeys(rd.applications)) or 'unknown'}",
              f"Uses report IDs: {'yes' if rd.uses_report_ids else 'no'}"]
        for rtype in ("input", "output", "feature"):
            for rid in rd.report_ids(rtype):
                L.append("")
                L.append(f"{rtype.upper()} REPORT{' ' + str(rid) if rd.uses_report_ids else ''}"
                         f"  ({rd.report_length(rtype, rid)} bytes{' incl. report ID' if rd.uses_report_ids else ''})")
                L += ["  " + d for d in describe_report(rd, rtype, rid, {}, live=False)]
                L.append("  layout:")
                L += ["    " + x for x in report_layout(rd, rtype, rid)]
        L += ["", "DECODED REPORT DESCRIPTOR", "  offs  bytes            item", hp.format_listing(rd)]
        if rd.errors:
            L += ["", "PROBLEMS"] + [f"  - {e}" for e in rd.errors]
    return L
