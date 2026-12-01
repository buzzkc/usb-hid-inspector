"""HID report descriptor parser and report decoder."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .hid_usages import classify, page_name, usage_name

MAIN, GLOBAL, LOCAL = 0, 1, 2
REPORT_TYPES = {0x8: "input", 0x9: "output", 0xB: "feature"}
COLLECTION_TYPES = {0: "Physical", 1: "Application", 2: "Logical", 3: "Report",
                    4: "Named Array", 5: "Usage Switch", 6: "Usage Modifier"}
GLOBAL_NAMES = {0: "Usage Page", 1: "Logical Minimum", 2: "Logical Maximum",
                3: "Physical Minimum", 4: "Physical Maximum", 5: "Unit Exponent",
                6: "Unit", 7: "Report Size", 8: "Report ID", 9: "Report Count",
                0xA: "Push", 0xB: "Pop"}
LOCAL_NAMES = {0: "Usage", 1: "Usage Minimum", 2: "Usage Maximum", 3: "Designator Index",
               4: "Designator Minimum", 5: "Designator Maximum", 7: "String Index",
               8: "String Minimum", 9: "String Maximum", 0xA: "Delimiter"}
FLAG_BITS = [("Data", "Const"), ("Array", "Var"), ("Abs", "Rel"), ("No Wrap", "Wrap"),
             ("Linear", "Non-linear"), ("Preferred State", "No Preferred"),
             ("No Null Position", "Null State"), ("Non-volatile", "Volatile"),
             ("Bit Field", "Buffered Bytes")]
UNIT_SYSTEMS = {1: "SI Linear", 2: "SI Rotation", 3: "English Linear", 4: "English Rotation"}
UNIT_DIMS = [("length", {1: "cm", 2: "rad", 3: "in", 4: "deg"}),
             ("mass", {1: "g", 2: "g", 3: "slug", 4: "slug"}),
             ("time", {k: "s" for k in range(1, 5)}),
             ("temperature", {1: "K", 2: "K", 3: "°F", 4: "°F"}),
             ("current", {k: "A" for k in range(1, 5)}),
             ("luminous", {k: "cd" for k in range(1, 5)})]


def _signed(data: bytes) -> int:
    return int.from_bytes(data, "little", signed=True) if data else 0


def _unsigned(data: bytes) -> int:
    return int.from_bytes(data, "little", signed=False) if data else 0


def _nibble_signed(n: int) -> int:
    n &= 0xF
    return n - 16 if n & 0x8 else n


def decode_unit(unit: int) -> str:
    if unit == 0:
        return "none"
    system = unit & 0xF
    if system not in UNIT_SYSTEMS:
        return f"0x{unit:X}"
    parts = []
    for i, (_dim, names) in enumerate(UNIT_DIMS):
        exp = _nibble_signed(unit >> (4 * (i + 1)))
        if exp:
            sym = names.get(system, "?")
            parts.append(sym if exp == 1 else f"{sym}^{exp}")
    return f"{UNIT_SYSTEMS[system]}: {'·'.join(parts) or 'none'}"


def describe_flags(flags: int, rtype: str) -> str:
    out = []
    for bit, (zero, one) in enumerate(FLAG_BITS):
        is_set = bool(flags & (1 << bit))
        if bit == 7 and rtype == "input":
            continue
        if bit >= 3 and not is_set:
            continue  # only print non-default extended flags
        out.append(one if is_set else zero)
    return ",".join(out)


@dataclass
class Item:
    offset: int
    raw: bytes
    kind: int
    tag: int
    data: bytes
    depth: int
    comment: str = ""


@dataclass
class Field:
    report_type: str
    report_id: int
    bit_offset: int          # offset inside report payload (excluding report ID byte)
    size: int
    count: int
    flags: int
    usages: List[int]
    usage_min: Optional[int]
    usage_max: Optional[int]
    logical_min: int
    logical_max: int
    physical_min: int
    physical_max: int
    unit: int
    unit_exp: int
    collection_path: List[str]
    application: str

    @property
    def is_constant(self) -> bool:
        return bool(self.flags & 0x01)

    @property
    def is_variable(self) -> bool:
        return bool(self.flags & 0x02)

    @property
    def is_relative(self) -> bool:
        return bool(self.flags & 0x04)

    @property
    def has_null(self) -> bool:
        return bool(self.flags & 0x40)

    @property
    def signed(self) -> bool:
        return self.logical_min < 0

    def element_usage(self, i: int) -> Optional[int]:
        if self.usages:
            return self.usages[min(i, len(self.usages) - 1)]
        if self.usage_min is not None and self.usage_max is not None:
            u = self.usage_min + i
            return u if u <= self.usage_max else self.usage_max
        return None

    def array_usage(self, value: int) -> Optional[int]:
        """For array fields: convert an index value into a usage."""
        idx = value - self.logical_min
        if self.usages:
            return self.usages[idx] if 0 <= idx < len(self.usages) else None
        if self.usage_min is not None:
            u = self.usage_min + idx
            if self.usage_max is None or u <= self.usage_max:
                return u
        return None

    def kind(self, i: int = 0) -> str:
        u = self.element_usage(i)
        return classify(u, self.size, self.is_constant)

    def array_usage_span(self) -> Tuple[Optional[int], Optional[int]]:
        if self.usage_min is not None:
            return self.usage_min, self.usage_max
        if self.usages:
            return self.usages[0], self.usages[-1]
        return None, None

    def array_capacity(self) -> int:
        lo, hi = self.array_usage_span()
        if self.usages:
            return len(self.usages)
        if lo is not None and hi is not None:
            return hi - lo + 1
        return 0

    def element_key(self, i: int) -> str:
        return f"{self.report_type[0]}{self.report_id}.{self.bit_offset + i * self.size}"

    def array_key(self) -> str:
        return f"{self.report_type[0]}{self.report_id}.{self.bit_offset}a"

    def element_name(self, i: int) -> str:
        if self.is_constant:
            return "Padding"
        u = self.element_usage(i)
        return usage_name(u) if u is not None else "Undefined"


@dataclass
class ReportDescriptor:
    raw: bytes
    items: List[Item] = field(default_factory=list)
    fields: List[Field] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    applications: List[str] = field(default_factory=list)
    report_bits: Dict[Tuple[str, int], int] = field(default_factory=dict)

    @property
    def uses_report_ids(self) -> bool:
        return any(rid != 0 for (_t, rid) in self.report_bits)

    def report_ids(self, rtype: str) -> List[int]:
        return sorted(rid for (t, rid) in self.report_bits if t == rtype)

    def report_length(self, rtype: str, rid: int, with_id: bool = True) -> int:
        bits = self.report_bits.get((rtype, rid), 0)
        n = (bits + 7) // 8
        return n + (1 if with_id and self.uses_report_ids else 0)

    def fields_for(self, rtype: str, rid: int) -> List[Field]:
        return [f for f in self.fields if f.report_type == rtype and f.report_id == rid]


def parse(raw: bytes) -> ReportDescriptor:
    rd = ReportDescriptor(raw=bytes(raw))
    g = dict(usage_page=0, lmin=0, lmax=0, pmin=0, pmax=0, unit_exp=0, unit=0,
             size=0, rid=0, count=0)
    stack: List[dict] = []
    usages: List[int] = []
    umin: Optional[int] = None
    umax: Optional[int] = None
    collections: List[str] = []
    application = ""
    offsets: Dict[Tuple[str, int], int] = {}
    depth = 0
    i = 0
    n = len(raw)
    while i < n:
        prefix = raw[i]
        if prefix == 0xFE:  # long item
            if i + 2 >= n:
                rd.errors.append(f"Truncated long item at offset {i}")
                break
            size = raw[i + 1]
            rd.items.append(Item(i, raw[i:i + 3 + size], -1, raw[i + 2], raw[i + 3:i + 3 + size],
                                 depth, f"Long Item (tag 0x{raw[i + 2]:02X}, {size} bytes)"))
            i += 3 + size
            continue
        size = (0, 1, 2, 4)[prefix & 3]
        kind = (prefix >> 2) & 3
        tag = (prefix >> 4) & 0xF
        if i + 1 + size > n:
            rd.errors.append(f"Truncated item at offset {i}")
            rd.items.append(Item(i, raw[i:], kind, tag, b"", depth, "Truncated item"))
            break
        data = raw[i + 1:i + 1 + size]
        uval, sval = _unsigned(data), _signed(data)
        item = Item(i, raw[i:i + 1 + size], kind, tag, data, depth)
        i += 1 + size

        if kind == MAIN:
            if tag in REPORT_TYPES:
                rtype = REPORT_TYPES[tag]
                item.comment = f"{rtype.capitalize()} ({describe_flags(uval, rtype)})"
                key = (rtype, g["rid"])
                off = offsets.get(key, 0)
                lmin, lmax = g["lmin"], g["lmax"]
                pmin, pmax = g["pmin"], g["pmax"]
                if pmin == 0 and pmax == 0:
                    pmin, pmax = lmin, lmax
                f = Field(rtype, g["rid"], off, g["size"], g["count"], uval, list(usages),
                          umin, umax, lmin, lmax, pmin, pmax, g["unit"], g["unit_exp"],
                          list(collections), application)
                if g["size"] * g["count"] > 0:
                    rd.fields.append(f)
                offsets[key] = off + g["size"] * g["count"]
                rd.report_bits[key] = offsets[key]
            elif tag == 0xA:
                ctype = COLLECTION_TYPES.get(uval, f"Vendor 0x{uval:02X}")
                cname = usage_name(usages[0]) if usages else (
                    usage_name(umin) if umin is not None else "unnamed")
                item.comment = f"Collection ({ctype})"
                if ctype == "Application":
                    application = cname
                    rd.applications.append(cname)
                collections.append(f"{ctype}:{cname}")
                depth += 1
            elif tag == 0xC:
                depth = max(0, depth - 1)
                item.depth = depth
                item.comment = "End Collection"
                if collections:
                    collections.pop()
                else:
                    rd.errors.append(f"Unbalanced End Collection at offset {item.offset}")
            else:
                item.comment = f"Main item tag 0x{tag:X}"
            usages, umin, umax = [], None, None
        elif kind == GLOBAL:
            name = GLOBAL_NAMES.get(tag, f"Global tag 0x{tag:X}")
            if tag == 0:
                g["usage_page"] = uval
                item.comment = f"Usage Page ({page_name(uval)})"
            elif tag == 1:
                g["lmin"] = sval
                item.comment = f"{name} ({sval})"
            elif tag == 2:
                g["lmax"] = sval
                if g["lmin"] >= 0 and sval < 0:
                    g["lmax"] = uval
                item.comment = f"{name} ({g['lmax']})"
            elif tag == 3:
                g["pmin"] = sval
                item.comment = f"{name} ({sval})"
            elif tag == 4:
                g["pmax"] = sval if not (g["pmin"] >= 0 and sval < 0) else uval
                item.comment = f"{name} ({g['pmax']})"
            elif tag == 5:
                g["unit_exp"] = _nibble_signed(uval) if size == 1 else sval
                item.comment = f"{name} ({g['unit_exp']})"
            elif tag == 6:
                g["unit"] = uval
                item.comment = f"Unit ({decode_unit(uval)})"
            elif tag == 7:
                g["size"] = uval
                item.comment = f"{name} ({uval})"
            elif tag == 8:
                g["rid"] = uval
                item.comment = f"{name} ({uval})"
                if uval == 0:
                    rd.errors.append("Report ID 0 is reserved")
            elif tag == 9:
                g["count"] = uval
                item.comment = f"{name} ({uval})"
            elif tag == 0xA:
                stack.append(dict(g))
                item.comment = "Push"
            elif tag == 0xB:
                if stack:
                    g = stack.pop()
                else:
                    rd.errors.append(f"Pop without Push at offset {item.offset}")
                item.comment = "Pop"
            else:
                item.comment = f"{name} (0x{uval:X})"
        elif kind == LOCAL:
            name = LOCAL_NAMES.get(tag, f"Local tag 0x{tag:X}")
            full = uval if size == 4 else (g["usage_page"] << 16) | uval
            if tag == 0:
                usages.append(full)
                item.comment = f"Usage ({usage_name(full)})"
            elif tag == 1:
                umin = full
                item.comment = f"Usage Minimum ({usage_name(full)})"
            elif tag == 2:
                umax = full
                item.comment = f"Usage Maximum ({usage_name(full)})"
            else:
                item.comment = f"{name} ({uval})"
        else:
            item.comment = f"Reserved item type (tag 0x{tag:X})"
            rd.errors.append(f"Reserved item type at offset {item.offset}")
        rd.items.append(item)
    if collections:
        rd.errors.append(f"{len(collections)} collection(s) not closed")
    return rd


# ---------------------------------------------------------------- decoding

def extract(data: bytes, bit_offset: int, size: int, signed: bool) -> Optional[int]:
    if size <= 0 or (bit_offset + size + 7) // 8 > len(data):
        return None
    val = (int.from_bytes(data, "little") >> bit_offset) & ((1 << size) - 1)
    if signed and size > 1 and val & (1 << (size - 1)):
        val -= 1 << size
    return val


def split_report(rd: ReportDescriptor, report: bytes) -> Tuple[int, bytes]:
    if rd.uses_report_ids and report:
        return report[0], report[1:]
    return 0, report


def decode_report(rd: ReportDescriptor, rtype: str, report: bytes):
    """Return (report_id, {element_key: value}, {array_key: [usages]})."""
    rid, payload = split_report(rd, report)
    values: Dict[str, int] = {}
    arrays: Dict[str, List[int]] = {}
    for f in rd.fields_for(rtype, rid):
        if f.is_constant:
            continue
        if f.is_variable:
            for i in range(f.count):
                v = extract(payload, f.bit_offset + i * f.size, f.size, f.signed)
                if v is not None:
                    values[f.element_key(i)] = v
        else:
            act = []
            for i in range(f.count):
                v = extract(payload, f.bit_offset + i * f.size, f.size, f.signed)
                if v is None or v < f.logical_min or v > f.logical_max:
                    continue
                u = f.array_usage(v)
                if u is not None and (u & 0xFFFF) != 0 and u not in act:
                    act.append(u)
            arrays[f.array_key()] = act
    return rid, values, arrays


def element_index(rd: ReportDescriptor) -> Dict[str, Tuple[Field, int]]:
    out = {}
    for f in rd.fields:
        if f.is_constant:
            continue
        if f.is_variable:
            for i in range(f.count):
                out[f.element_key(i)] = (f, i)
        else:
            out[f.array_key()] = (f, -1)
    return out


# ---------------------------------------------------------------- formatting

def format_c_array(rd: ReportDescriptor, name: str, indent: str = "  ") -> str:
    lines = [f"static const uint8_t {name}[] PROGMEM = {{"]
    width = max((len(", ".join(f"0x{b:02X}" for b in it.raw)) for it in rd.items), default=10) + 1
    for idx, it in enumerate(rd.items):
        hexes = ", ".join(f"0x{b:02X}" for b in it.raw)
        last = idx == len(rd.items) - 1
        hexes = hexes + ("" if last else ",")
        lines.append(f"{indent}{hexes.ljust(width + 1)}// {'  ' * it.depth}{it.comment}")
    covered = sum(len(it.raw) for it in rd.items)
    if covered < len(rd.raw):
        rest = ", ".join(f"0x{b:02X}" for b in rd.raw[covered:])
        lines.append(f"{indent}{rest}  // unparsed trailing bytes")
    lines.append("};")
    lines.append(f"// {len(rd.raw)} bytes")
    return "\n".join(lines)


def format_listing(rd: ReportDescriptor) -> str:
    out = []
    for it in rd.items:
        hexes = " ".join(f"{b:02X}" for b in it.raw)
        out.append(f"  {it.offset:04d}  {hexes:<16} {'  ' * it.depth}{it.comment}")
    return "\n".join(out)
