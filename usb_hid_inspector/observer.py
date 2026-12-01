"""Tracks live HID reports and turns them into findings."""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

from . import hid_parser as hp
from .hid_usages import usage_name


_US_SHIFT = dict(zip("1234567890-=[]\\;'`,./", "!@#$%^&*()_+{}|:\"~<>?"))
_SPECIAL = {0x28: "\n", 0x2B: "\t", 0x2C: " ", 0x2A: "⌫", 0x29: "⎋", 0x58: "\n"}


def key_char(code: int, shift: bool) -> Optional[str]:
    """US-layout character for a keyboard usage code (None for non-printing keys)."""
    if 0x04 <= code <= 0x1D:
        c = chr(ord("a") + code - 0x04)
        return c.upper() if shift else c
    if code in _SPECIAL:
        return _SPECIAL[code]
    from .hid_usages import KEYBOARD
    name = KEYBOARD.get(code)
    if name and len(name) == 1:
        return _US_SHIFT.get(name, name) if shift else name
    if name and name.startswith("Keypad ") and len(name) == 8:
        return name[-1]
    if name and (name.startswith("F") and name[1:].isdigit() or name in (
            "Left GUI", "Right GUI", "Delete", "Escape", "Application")):
        return f"<{name}>"
    return None


def fmt_t(seconds: float) -> str:
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


@dataclass
class ElementStat:
    key: str
    name: str
    kind: str
    rtype: str
    report_id: int
    size: int
    logical_min: int
    logical_max: int
    has_null: bool
    relative: bool
    first: Optional[int] = None
    last: Optional[int] = None
    min: Optional[int] = None
    max: Optional[int] = None
    changes: int = 0
    first_change: Optional[float] = None
    phases: Set[str] = field(default_factory=set)
    values: Set[int] = field(default_factory=set)

    @property
    def active(self) -> bool:
        return self.changes > 0

    def to_dict(self):
        return {"name": self.name, "kind": self.kind, "report": f"{self.rtype} {self.report_id}",
                "rest_value": self.first, "observed_min": self.min, "observed_max": self.max,
                "changes": self.changes, "first_change_s": None if self.first_change is None
                else round(self.first_change, 1), "phases": sorted(self.phases),
                "declared_range": [self.logical_min, self.logical_max],
                "distinct_values": len(self.values)}


@dataclass
class ArrayStat:
    key: str
    name: str
    kind: str
    report_id: int
    slots: int
    capacity: int
    seen: Dict[int, dict] = field(default_factory=dict)  # usage -> {t, phase}
    max_simultaneous: int = 0


class InterfaceObserver:
    def __init__(self, iface: int, rd: hp.ReportDescriptor):
        self.iface = iface
        self.rd = rd
        self.elements: Dict[str, ElementStat] = {}
        self.arrays: Dict[str, ArrayStat] = {}
        for key, (f, i) in hp.element_index(rd).items():
            if f.report_type != "input":
                continue
            if i >= 0:
                self.elements[key] = ElementStat(
                    key, f.element_name(i), f.kind(i), f.report_type, f.report_id, f.size,
                    f.logical_min, f.logical_max, f.has_null, f.is_relative)
            else:
                lo, hi = f.array_usage_span()
                name = f"{usage_name(lo)} .. {usage_name(hi)}" if lo is not None else "Array"
                self.arrays[key] = ArrayStat(key, name, f.kind(0), f.report_id, f.count,
                                             f.array_capacity())
        self._dedupe_names()
        self.report_counts: Dict[int, int] = {}
        self.first_report: Dict[int, float] = {}
        self.last_report: Dict[int, float] = {}
        self.deltas: Dict[int, List[float]] = {}
        self.undeclared: Dict[int, dict] = {}
        self.bad_length: Dict[int, Set[int]] = {}
        self.first_raw: Dict[int, str] = {}
        self.feature_first: Dict[int, str] = {}
        self.feature_last: Dict[int, str] = {}
        self.feature_changes: Dict[int, int] = {}
        self.feature_unreadable: Set[int] = set()
        self.typed = ""
        self.unprompted_keys = 0
        self._prev_keys: Set[int] = set()
        self._shift_keys = []
        self._var_key_usage: Dict[str, int] = {}
        for key, (f, i) in hp.element_index(rd).items():
            if i >= 0 and f.report_type == "input":
                u = f.element_usage(i) or 0
                if u in (0x0700E1, 0x0700E5):
                    self._shift_keys.append(key)
                elif (u >> 16) == 0x07 and not (0xE0 <= (u & 0xFFFF) <= 0xE7):
                    self._var_key_usage[key] = u & 0xFFFF

    def _dedupe_names(self):
        seen: Dict[str, int] = {}
        for st in self.elements.values():
            seen[st.name] = seen.get(st.name, 0) + 1
        counter: Dict[str, int] = {}
        for st in self.elements.values():
            if seen[st.name] > 1 and st.kind not in ("button",):
                counter[st.name] = counter.get(st.name, 0) + 1
                st.name = f"{st.name} #{counter[st.name]}"

    # ------------------------------------------------------------ input reports
    def feed(self, report: bytes, t: float, phase: str) -> List[str]:
        findings: List[str] = []
        if not report:
            return findings
        rid, _payload = hp.split_report(self.rd, report)
        self.report_counts[rid] = self.report_counts.get(rid, 0) + 1
        if rid in self.last_report:
            d = self.deltas.setdefault(rid, [])
            d.append(t - self.last_report[rid])
            if len(d) > 400:
                del d[:200]
        self.last_report[rid] = t
        if ("input", rid) not in self.rd.report_bits:
            u = self.undeclared.setdefault(rid, {"count": 0, "first_t": t, "phase": phase,
                                                 "lengths": set(), "sample": report.hex()})
            u["count"] += 1
            u["lengths"].add(len(report))
            if u["count"] == 1:
                findings.append(f"!! Report ID {rid} received but NOT declared in the descriptor "
                                f"({len(report)} bytes): {report[:16].hex(' ')}")
            return findings
        expected = self.rd.report_length("input", rid)
        if len(report) != expected:
            bl = self.bad_length.setdefault(rid, set())
            if len(report) not in bl:
                bl.add(len(report))
                findings.append(f"! Report {rid} is {len(report)} bytes, descriptor says {expected}")
        first_of_rid = rid not in self.first_report
        if first_of_rid:
            self.first_report[rid] = t
            self.first_raw[rid] = report.hex()
        _rid, values, arrays = hp.decode_report(self.rd, "input", report)
        for key, v in values.items():
            st = self.elements.get(key)
            if st is None:
                continue
            if len(st.values) < 64:
                st.values.add(v)
            if st.first is None:
                st.first = st.last = st.min = st.max = v
                continue
            st.min = min(st.min, v)
            st.max = max(st.max, v)
            if v != st.last:
                st.changes += 1
                st.phases.add(phase)
                if st.changes == 1:
                    st.first_change = t
                    findings.append(self._first_change_text(st, v, phase))
            st.last = v
        self._track_typing(values, arrays, phase, findings)
        for key, act in arrays.items():
            ast = self.arrays.get(key)
            if ast is None:
                continue
            ast.max_simultaneous = max(ast.max_simultaneous, len(act))
            for u in act:
                if u not in ast.seen:
                    ast.seen[u] = {"t": round(t, 1), "phase": phase}
                    tag = " (without user prompt)" if phase in ("idle", "monitor") else ""
                    findings.append(f"{ast.kind.capitalize()}: {usage_name(u)} seen{tag}")
        return findings

    def _track_typing(self, values, arrays, phase, findings):
        """Rebuild the text a keyboard-type device 'types' (US layout)."""
        if not self._shift_keys and not any(a.kind == "key" for a in self.arrays.values()):
            return
        shift = any(values.get(k) for k in self._shift_keys)
        pressed: Set[int] = set()
        for key, act in arrays.items():
            a = self.arrays.get(key)
            if a and a.kind == "key":
                pressed |= {u & 0xFFFF for u in act}
        for key, v in values.items():
            st = self.elements.get(key)
            if st and st.kind == "key" and v:
                pressed.add(self._var_key_usage.get(key, 0))
        new = pressed - self._prev_keys
        self._prev_keys = pressed
        for code in sorted(new):
            ch = key_char(code, shift)
            if ch is None:
                continue
            self.typed += ch
            self.typed = self.typed[-4000:]
            if phase in ("idle", "monitor"):
                self.unprompted_keys += 1
                if self.unprompted_keys == 1:
                    findings.append("!! Device is TYPING KEYSTROKES with nobody prompting it")

    def _first_change_text(self, st: ElementStat, v: int, phase: str) -> str:
        where = f" [report {st.report_id}]" if self.rd.uses_report_ids else ""
        if st.kind == "button" and st.size == 1:
            txt = f"{st.name} pressed{where}"
        elif st.kind == "hat":
            txt = f"{st.name} moved: {st.first} -> {v}{where}"
        else:
            txt = f"{st.name} ({st.kind}) changed: rest {st.first} -> {v}{where}"
        if phase == "idle":
            txt = "! " + txt + "  (changed while untouched)"
        elif phase == "monitor":
            txt = "! " + txt + "  (first seen during monitoring)"
        return txt

    # ------------------------------------------------------------ feature reports
    def feature_ids(self) -> List[int]:
        return self.rd.report_ids("feature")

    def record_feature(self, rid: int, data: Optional[bytes], t: float, phase: str) -> List[str]:
        if data is None:
            self.feature_unreadable.add(rid)
            return []
        hx = data.hex()
        if rid not in self.feature_first:
            self.feature_first[rid] = self.feature_last[rid] = hx
            return [f"Feature report {rid} default: {data[:24].hex(' ')}"]
        if hx != self.feature_last[rid]:
            self.feature_changes[rid] = self.feature_changes.get(rid, 0) + 1
            old = bytes.fromhex(self.feature_last[rid])
            self.feature_last[rid] = hx
            diff = [i for i in range(min(len(old), len(data))) if old[i] != data[i]]
            return [f"! Feature report {rid} changed by itself at bytes {diff[:8]}: "
                    f"{data[:24].hex(' ')}"]
        return []

    def decode_feature(self, rid: int) -> List[str]:
        hx = self.feature_first.get(rid)
        if not hx:
            return []
        _r, values, arrays = hp.decode_report(self.rd, "feature", bytes.fromhex(hx))
        idx = hp.element_index(self.rd)
        out = []
        for key, v in values.items():
            f, i = idx[key]
            out.append(f"{f.element_name(i)} = {v}")
        for key, us in arrays.items():
            out.append(f"{idx[key][0].element_name(0)} = {[usage_name(u) for u in us]}")
        return out

    # ------------------------------------------------------------ summaries
    def report_rate(self, rid: int) -> Optional[float]:
        d = self.deltas.get(rid)
        if not d or len(d) < 10:
            return None
        return statistics.median(d)

    def active(self) -> List[ElementStat]:
        return [e for e in self.elements.values() if e.active]

    def to_dict(self) -> dict:
        return {
            "report_counts": {str(k): v for k, v in self.report_counts.items()},
            "initial_reports": {str(k): v for k, v in self.first_raw.items()},
            "median_report_interval_ms": {str(r): round(self.report_rate(r) * 1000, 2)
                                          for r in self.report_counts if self.report_rate(r)},
            "elements": {k: e.to_dict() for k, e in self.elements.items() if e.first is not None},
            "arrays": {k: {"name": a.name, "kind": a.kind, "slots": a.slots,
                           "max_simultaneous": a.max_simultaneous,
                           "seen": {usage_name(u): v for u, v in a.seen.items()},
                           "seen_usages": sorted(a.seen)} for k, a in self.arrays.items()},
            "undeclared_reports": {str(k): {"count": v["count"], "first_t": round(v["first_t"], 1),
                                            "phase": v["phase"], "lengths": sorted(v["lengths"]),
                                            "sample": v["sample"][:128]}
                                   for k, v in self.undeclared.items()},
            "length_mismatch": {str(k): sorted(v) for k, v in self.bad_length.items()},
            "feature_defaults": {str(k): v for k, v in self.feature_first.items()},
            "feature_changes": {str(k): v for k, v in self.feature_changes.items()},
            "feature_unreadable": sorted(self.feature_unreadable),
            "typed_text": self.typed[-2000:],
            "unprompted_keys": self.unprompted_keys,
        }
