"""One inspection session for one USB device: guided steps + long monitoring."""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

from . import hid_parser as hp
from . import report, usb_sysfs as us
from .hid_io import HidRaw
from .observer import InterfaceObserver, fmt_t

INFO, NOTE, WARN = 0, 1, 2


@dataclass
class Step:
    name: str
    title: str
    text: str
    seconds: Optional[float] = None   # None = wait for Enter


def build_steps(observers: Dict[int, InterfaceObserver], mode: str, idle_s: float, monitor_s: float) -> List[Step]:
    kinds = set()
    nbuttons = 0
    for o in observers.values():
        for e in o.elements.values():
            kinds.add(e.kind)
            nbuttons += e.kind == "button"
        for a in o.arrays.values():
            kinds.add(a.kind + "-array")
    steps = [Step("idle", "Hands off",
                  f"Don't touch the device for {int(idle_s)} seconds. Anything that changes now is "
                  "changing by itself (sensors, drift, timers, or something hidden).", idle_s)]
    if mode == "full":
        if nbuttons or "button-array" in kinds:
            steps.append(Step("buttons", "Buttons",
                              f"Press and release EACH button one at a time ({nbuttons or 'some'} declared). "
                              "Include triggers, stick clicks, Start/Select/Home, side and hidden buttons. "
                              "Watch the grid fill in. Press Enter when done."))
        if "key-array" in kinds or "modifier" in kinds or "key" in kinds:
            steps.append(Step("keys", "Keys",
                              "Type on the device: letters, numbers, Shift/Ctrl/Alt/GUI, F-keys, Fn combos. "
                              "Keystrokes are captured and (if protection is on) blocked from this computer. "
                              "Press Enter (on YOUR keyboard) when done."))
        if "axis" in kinds:
            steps.append(Step("axes", "Sticks, sliders, dials, triggers",
                              "Slowly move every stick/slider/dial/wheel/analog trigger to BOTH ends of its travel, "
                              "then let go so it returns to rest. Press Enter when done."))
        if "hat" in kinds:
            steps.append(Step("hat", "Hat switch / D-pad",
                              "Press the D-pad / hat in all 8 directions (up, up-right, right, ...). Press Enter when done."))
        if "consumer" in kinds or "consumer-array" in kinds or "system" in kinds:
            steps.append(Step("media", "Media and special keys",
                              "Press volume, mute, play/pause, sleep/power and any other special keys. Press Enter when done."))
        if "digitizer" in kinds:
            steps.append(Step("touch", "Touch / pen",
                              "Touch, drag and tap the surface with one and several fingers or the pen. Press Enter when done."))
        steps.append(Step("other", "Everything else",
                          "Try anything not covered yet: mode/turbo/profile/DPI switches, LEDs buttons, holding buttons "
                          "for 5+ seconds, button combinations, tilting/shaking. Press Enter when done."))
    steps.append(Step("monitor", "Long monitoring",
                      f"Watching for {int(monitor_s // 60)} min {int(monitor_s % 60)} s. Leave it plugged in. "
                      "You can leave it alone or use it normally - anything NEW (new reports, re-connects, "
                      "new interfaces, settings that change, typing by itself) is flagged. Press Enter to stop early.",
                      monitor_s))
    return steps


class Session:
    def __init__(self, port: str, store, opts, grab_cb: Callable[[str], None]):
        self.port = port
        self.store = store
        self.opts = opts
        self.grab_cb = grab_cb
        self.t0 = time.time()
        self.snap = us.snapshot(port)
        self.key = self.snap["key"]
        self.name = us.display_name(self.snap["identity"])
        self.known = store.lookup(self.key)
        fp = store.lookup_fingerprint(self.snap["fingerprint"])
        self.fp_match = fp if fp and fp[0] != self.key else None
        self.state = "confirm"
        self.mode = ""
        self.log: deque = deque(maxlen=400)
        self.events: List[dict] = []
        self.observers: Dict[int, InterfaceObserver] = {}
        self.readers: Dict[int, HidRaw] = {}
        self.descs: Dict[int, str] = {}
        self.open_errors: Dict[int, str] = {}
        self.steps: List[Step] = []
        self.step_idx = -1
        self.step_t0 = 0.0
        self.steps_done: List[str] = []
        self.connected = True
        self.disconnect_t: Optional[float] = None
        self.extra_snapshots: List[dict] = []
        self.behavior = {"reenumerations": 0, "self_reenumerations": 0, "child_devices": [],
                         "descriptor_changed": False}
        self.known_children = set(self.snap["children"])
        self.question: Optional[dict] = None
        self.last_scan = 0.0
        self.last_feature = 0.0
        self.recent: Dict[str, float] = {}
        self.result: Optional[dict] = None
        self.logfile = open(store.log_path(self.key), "a", encoding="utf-8")
        self.confirm_deadline = time.time() + (5 if opts.auto else 120)
        self._log(f"Device connected on port {port}: {self.name} "
                  f"[{self.snap['identity']['vid']}:{self.snap['identity']['pid']}]", NOTE)
        if self.known:
            self._log(f"KNOWN DEVICE - first seen {self.known.get('first_seen')}, last seen "
                      f"{self.known.get('last_seen')}, seen {self.known.get('times_seen', 1)} time(s)", NOTE)
            store.mark_seen(self.key, self.name, self.snap["fingerprint"])
        elif self.fp_match:
            self._log(f"Descriptors match a known device stored as {self.fp_match[1].get('name')} "
                      f"(different serial/ID)", NOTE)
        else:
            self._log("NEW DEVICE - not seen before", NOTE)
        self._open_hid(self.snap)
        for n, err in self.open_errors.items():
            self._log(f"Cannot read live data from interface {n}: {err}", WARN)

    # ---------------------------------------------------------------- utils
    def t(self) -> float:
        return time.time() - self.t0

    def _log(self, text: str, level: int = INFO):
        e = {"t": fmt_t(self.t()), "when": time.strftime("%H:%M:%S"), "text": text, "level": level}
        self.log.append(e)
        self.events.append(e)
        try:
            self.logfile.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} +{e['t']} {'  !'[level]} {text}\n")
            self.logfile.flush()
        except (OSError, ValueError):
            pass

    @property
    def step(self) -> Optional[Step]:
        return self.steps[self.step_idx] if 0 <= self.step_idx < len(self.steps) else None

    @property
    def phase(self) -> str:
        return self.step.name if self.step else self.state

    # ---------------------------------------------------------------- HID
    def _open_hid(self, snap):
        for node in snap["hid"]:
            n = node["interface"]
            if n in self.readers:
                continue
            desc = node["report_descriptor"]
            if n in self.descs and self.descs[n] != desc:
                self._log(f"!! Interface {n} now presents a DIFFERENT report descriptor", WARN)
                self.behavior["descriptor_changed"] = True
            if n not in self.observers or self.descs.get(n) != desc:
                self.observers[n] = InterfaceObserver(n, hp.parse(bytes.fromhex(desc)))
                self.descs[n] = desc
            if node["hidraw_path"]:
                try:
                    self.readers[n] = HidRaw(node["hidraw_path"])
                    self.open_errors.pop(n, None)
                    if not self.readers[n].writable:
                        self._log(f"Interface {n}: read-only access, feature reports can't be read", INFO)
                except OSError as exc:
                    self.open_errors[n] = (f"{exc.strerror} ({node['hidraw_path']}) - "
                                           "run install.sh and log out/in to get permission")
            else:
                self.open_errors[n] = "no hidraw node (kernel hidraw support missing?)"

    def close_readers(self):
        for r in self.readers.values():
            r.close()
        self.readers.clear()

    def reader_fds(self) -> Dict[int, int]:
        return {r.fileno(): n for n, r in self.readers.items()}

    def on_readable(self, iface: int):
        r = self.readers.get(iface)
        if r is None:
            return
        try:
            reports = r.read_all()
        except OSError:
            r.close()
            self.readers.pop(iface, None)
            return
        obs = self.observers[iface]
        now = self.t()
        for rep in reports:
            for f in obs.feed(rep, now, self.phase):
                lvl = WARN if f.startswith("!!") else NOTE if f.startswith("!") else INFO
                self._log(f"[if{iface}] {f.lstrip('! ')}", lvl)
        if reports:
            self.recent_update(iface, obs)

    def recent_update(self, iface, obs):
        now = time.time()
        for st in obs.elements.values():
            if st.last is not None and st.first is not None and st.last != st.first:
                self.recent[f"{iface}:{st.key}"] = now

    def read_features(self):
        if self.opts.no_feature_reads:
            return
        for n, obs in self.observers.items():
            r = self.readers.get(n)
            if not r or not r.writable:
                continue
            for rid in obs.feature_ids():
                # hidraw always returns the report-number byte first (0 for unnumbered reports)
                data = r.get_feature(rid, obs.rd.report_length("feature", rid, with_id=False) + 1)
                if data is not None and not obs.rd.uses_report_ids:
                    data = data[1:]
                for f in obs.record_feature(rid, data, self.t(), self.phase):
                    self._log(f"[if{n}] {f.lstrip('! ')}", WARN if f.startswith("!") else INFO)

    # ---------------------------------------------------------------- control
    def start(self, mode: str):
        self.mode = mode
        self.state = "running"
        self.steps = build_steps(self.observers, mode, self.opts.idle_seconds, self.opts.monitor_minutes * 60)
        self._log(f"Starting {'guided test' if mode == 'full' else 'monitoring'}: "
                  f"{len(self.steps)} step(s)", NOTE)
        self.read_features()
        self.last_feature = time.time()
        self.next_step()

    def next_step(self, skipped: bool = False):
        if self.step:
            if not skipped:
                self.steps_done.append(self.step.name)
            for n, o in self.observers.items():
                if o.typed and self.step.name == "keys":
                    self._log(f"[if{n}] typed so far: {o.typed[-120:]!r}", INFO)
        self.step_idx += 1
        self.step_t0 = time.time()
        if self.step is None:
            self.finish()
        else:
            self._log(f"STEP {self.step_idx + 1}/{len(self.steps)}: {self.step.title}", INFO)

    def on_key(self, ch: str):
        if self.question:
            if ch.lower() in ("y", "n"):
                self.question["cb"](ch.lower() == "y")
                self.question = None
            return
        if self.state == "confirm":
            if ch in ("\r", "\n"):
                self.start("full")
            elif ch == "m":
                self.start("monitor")
            elif ch == "s":
                self.steps = []
                self.finish()
            return
        if self.state == "running":
            if ch in ("\r", "\n"):
                self.next_step()
            elif ch == "s":
                self.next_step(skipped=True)
            elif ch == "q":
                self._log("Session ended early by user", INFO)
                self.finish()
            elif ch == "f":
                self.read_features()

    def tick(self):
        now = time.time()
        if self.state == "confirm" and now > self.confirm_deadline:
            self._log("No answer - starting monitor-only mode automatically", INFO)
            self.start("full" if self.opts.auto == "full" else "monitor")
        if self.question and now > self.question["deadline"]:
            q, self.question = self.question, None
            q["cb"](q["default"])
        if self.state == "running":
            st = self.step
            if st and st.seconds is not None and now - self.step_t0 >= st.seconds:
                self.next_step()
            if self.connected and now - self.last_scan > (0.5 if self.t() < 10 else 2.0):
                self.last_scan = now
                self.rescan()
            if self.connected and now - self.last_feature > 60:
                self.last_feature = now
                self.read_features()

    def rescan(self):
        if not self.connected:
            return
        try:
            nodes = us.hid_nodes(self.port)
        except OSError:
            return
        self.grab_cb(self.port)
        for node in nodes:
            n = node["interface"]
            if n not in self.descs:
                self._log(f"!! NEW HID interface {n} appeared while connected", WARN)
                snap = us.snapshot(self.port)
                self.extra_snapshots.append(snap)
                self._open_hid(snap)
            elif node["report_descriptor"] != self.descs[n]:
                snap = us.snapshot(self.port)
                self.extra_snapshots.append(snap)
                self.readers.pop(n, None)
                self._open_hid(snap)
            elif n not in self.readers and node["hidraw_path"] and n not in self.open_errors:
                self._open_hid({"hid": [node]})
        for child in us.child_devices(self.port):
            if child not in self.known_children:
                self.known_children.add(child)
                ident = us.quick_identity(child)
                self.behavior["child_devices"].append(ident)
                self._log(f"!! Extra USB device appeared BEHIND this one (built-in hub): "
                          f"{ident['vid']}:{ident['pid']} {ident['product']}", WARN)

    # ---------------------------------------------------------------- hotplug
    def on_removed(self):
        if not self.connected:
            return
        self.connected = False
        self.disconnect_t = time.time()
        self.close_readers()
        self._log("Device DISCONNECTED. Plug it back in to continue, or press q to save and finish.", NOTE)

    def on_reconnected(self, port: str):
        gap = time.time() - (self.disconnect_t or time.time())
        self.connected = True
        self.port = port
        snap = us.snapshot(port)
        self.behavior["reenumerations"] += 1
        ident, old = snap["identity"], self.snap["identity"]
        msg = f"Device RE-CONNECTED after {gap:.1f} s on port {port}"
        if (ident["vid"], ident["pid"]) != (old["vid"], old["pid"]):
            self._log(f"!! {msg} as a DIFFERENT device {ident['vid']}:{ident['pid']} {ident['product']}", WARN)
        else:
            self._log(msg, NOTE)
        if snap["fingerprint"] != self.snap["fingerprint"]:
            self.behavior["descriptor_changed"] = True
            self._log("!! Its descriptors are DIFFERENT from the first connection", WARN)
        self.extra_snapshots.append(snap)
        self._open_hid(snap)

        def answer(user_did_it: bool):
            if user_did_it:
                self._log("You unplugged/re-plugged it yourself (not counted as device behaviour)", INFO)
            else:
                self.behavior["self_reenumerations"] += 1
                self._log("!! Counted as a SELF re-enumeration (the device reconnected by itself)", WARN)

        if gap < 0.8:
            answer(False)
        else:
            self.question = {"text": "Did YOU unplug/re-plug the device just now?  y = yes, n = no "
                                     "(defaults to 'no' in 20 s)", "cb": answer,
                             "deadline": time.time() + 20, "default": False}

    def matches(self, port: str) -> bool:
        if port == self.port:
            return True
        ident = us.quick_identity(port)
        return us.identity_key(ident) == self.key

    # ---------------------------------------------------------------- finish
    def finish(self):
        if self.state == "done":
            return
        self.state = "done"
        self.close_readers()
        dur = fmt_t(self.t())
        meta = {"start": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.t0)), "duration": dur,
                "mode": self.mode or "info-only", "steps_done": self.steps_done}
        rec = report.build_record(self.snap, self.observers, self.events, self.extra_snapshots,
                                  self.behavior, meta)
        written, new_caps, folder = self.store.save(rec)
        self.result = {"written": written, "new": new_caps, "folder": folder, "known": bool(self.known)}
        if written and self.known:
            self._log(f"NEW capabilities found ({len(new_caps)}) - files updated, old versions in history/", WARN)
            for c in new_caps[:30]:
                self._log(f"  + {c}", NOTE)
        elif written:
            self._log(f"Files written for new device ({len(new_caps)} capabilities recorded)", NOTE)
        else:
            self._log("Nothing new found - files left unchanged", NOTE)
        self._log(f"Folder: {folder}", INFO)
        try:
            self.logfile.close()
        except OSError:
            pass
