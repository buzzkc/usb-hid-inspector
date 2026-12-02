"""Full-screen terminal app: waits for USB devices and runs inspection sessions."""
from __future__ import annotations

import argparse
import errno
import os
import re
import select
import signal
import sys
import termios
import time
import traceback
import tty
from collections import deque
from typing import Dict, List, Optional

from rich.console import Console, Group
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from . import __version__
from . import config
from . import hid_parser as hp
from . import report
from . import usb_sysfs as us
from .hid_io import EventGrab
from .session import INFO, NOTE, WARN, Session
from .store import Store

LEVEL_STYLE = {INFO: "white", NOTE: "cyan", WARN: "bold red"}
PORT_RE = re.compile(r"/(\d+-[\d.]+):\d+\.\d+/")


# ======================================================================= hotplug
class Hotplug:
    """udev netlink monitor, with a sysfs polling fallback."""

    def __init__(self):
        self.mon = None
        self.known = set(us.list_usb_devices())
        self.last_poll = 0.0
        if os.environ.get("USBHI_SYSFS_ROOT"):
            return
        try:
            import pyudev
            ctx = pyudev.Context()
            mon = pyudev.Monitor.from_netlink(ctx)
            mon.filter_by("usb", "usb_device")
            mon.filter_by("hidraw")
            mon.filter_by("input")
            mon.start()
            self.mon = mon
        except Exception:  # noqa: BLE001 - fall back to polling
            self.mon = None

    @property
    def mode(self) -> str:
        return "udev" if self.mon else "polling"

    def fileno(self) -> Optional[int]:
        return self.mon.fileno() if self.mon else None

    def poll(self) -> List[tuple]:
        """Returns list of (action, kind, port)."""
        out = []
        if self.mon:
            while True:
                dev = self.mon.poll(timeout=0)
                if dev is None:
                    break
                if dev.subsystem == "usb":
                    if us.DEVICE_NAME_RE.match(dev.sys_name):
                        out.append((dev.action, "usb", dev.sys_name))
                else:
                    ports = PORT_RE.findall(dev.sys_path)
                    if ports and dev.action == "add":
                        out.append(("add", dev.subsystem, ports[-1]))
            return out
        now = time.time()
        if now - self.last_poll < 0.25:
            return out
        self.last_poll = now
        cur = set(us.list_usb_devices())
        for p in sorted(cur - self.known):
            out.append(("add", "usb", p))
        for p in sorted(self.known - cur):
            out.append(("remove", "usb", p))
        self.known = cur
        return out


# ======================================================================= keyboard
class Keys:
    def __init__(self):
        self.tty = sys.stdin.isatty()
        self.old = None
        if self.tty:
            self.old = termios.tcgetattr(sys.stdin.fileno())
            tty.setcbreak(sys.stdin.fileno())

    def fileno(self):
        return sys.stdin.fileno() if self.tty else None

    def read(self) -> str:
        try:
            return os.read(sys.stdin.fileno(), 32).decode("utf-8", "ignore")
        except OSError:
            return ""

    def restore(self):
        if self.old:
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, self.old)


# ======================================================================= app
class App:
    def __init__(self, opts):
        self.opts = opts
        self.store = Store(opts.data_dir)
        self.console = Console()
        self.hot = Hotplug()
        self.session: Optional[Session] = None
        self.pending: Dict[str, float] = {}       # port -> time first seen
        self.queue: List[str] = []
        self.grabs: Dict[str, Dict[str, EventGrab]] = {}
        self.grab_fail: Dict[str, str] = {}
        self.grab_retry: Dict[str, float] = {}
        self.log: deque = deque(maxlen=50)
        self.connected = us.list_usb_devices()
        self.done_at: Optional[float] = None
        self.quit = False
        self._last_key, self._last_key_t = "", 0.0
        self.ports: List[str] = list(opts.ports or [])
        self.ignored: set = set()
        self.say(f"Hotplug detection: {self.hot.mode}. Data folder: {self.store.root}")
        if self.ports:
            self.say(f"Only watching test port(s): {', '.join(self.ports)} - other ports are ignored", NOTE)
        if opts.no_grab:
            self.say("Input protection is OFF (--no-grab): keystrokes from tested devices reach this computer.", WARN)

    def say(self, text, level=INFO):
        self.log.append((time.strftime("%H:%M:%S"), text, level))

    def allowed(self, port: str) -> bool:
        return config.port_allowed(port, self.ports)

    # ---------------------------------------------------------------- grabbing
    def grab(self, port: str):
        if self.opts.no_grab:
            return
        g = self.grabs.setdefault(port, {})
        for node in us.hid_nodes(port):
            for ev in node["event_paths"]:
                if ev in g or ev in self.grab_fail:
                    continue
                try:
                    g[ev] = EventGrab(ev)
                    self.grab_retry.pop(ev, None)
                except OSError as exc:
                    # udev sets the node's group/permissions a moment AFTER the node appears,
                    # so early failures are normal: keep retrying for a few seconds.
                    first = self.grab_retry.setdefault(ev, time.time())
                    if time.time() - first < 5:
                        continue
                    self.grab_retry.pop(ev, None)
                    self.grab_fail[ev] = exc.strerror or str(exc)
                    hint = ("another program already holds it (e.g. spacenavd or a game launcher)"
                            if exc.errno == errno.EBUSY else
                            "check 'groups' lists input, then log out/in")
                    msg = (f"Could NOT block input from {ev} ({self.grab_fail[ev]}): this device can type/click "
                           f"on this computer - {hint}.")
                    (self.session._log(msg, WARN) if self.session else self.say(msg, WARN))

    def retry_grabs(self):
        """Keep retrying grabs that failed only because udev hadn't finished yet."""
        for port in list(self.grabs):
            if os.path.isdir(us.device_dir(port)):
                self.grab(port)
        if not self.grabs:
            self.grab_retry.clear()

    def release(self, port: Optional[str] = None):
        for p in ([port] if port else list(self.grabs)):
            for g in self.grabs.pop(p, {}).values():
                g.release()
        if port is None:
            self.grab_fail.clear()

    def grab_fds(self) -> Dict[int, EventGrab]:
        return {g.fileno(): g for d in self.grabs.values() for g in d.values()}

    # ---------------------------------------------------------------- events
    def handle_hotplug(self):
        for action, kind, port in self.hot.poll():
            if kind == "usb" and action == "add":
                if self.session and self.session.state != "done" and not self.session.connected \
                        and self.session.matches(port):
                    self.grab(port)
                    self.session.on_reconnected(port)
                elif self.session and self.session.state != "done" and port.startswith(self.session.port + "."):
                    self.session.rescan()
                elif not self.allowed(port):
                    if port not in self.ignored:
                        self.ignored.add(port)
                        self.say(f"Device on port {port} ignored (not a test port)", INFO)
                else:
                    self.pending[port] = time.time()
                    self.say(f"USB device connected on port {port}", NOTE)
            elif kind == "usb" and action == "remove":
                self.ignored.discard(port)
                self.pending.pop(port, None)
                if port in self.queue:
                    self.queue.remove(port)
                for p in list(self.grabs):
                    if p == port or p.startswith(port + "."):
                        self.release(p)
                if self.session and port == self.session.port:
                    if self.session.state == "done":
                        self.session = None
                        self.say(f"Device on {port} unplugged", INFO)
                    else:
                        self.session.on_removed()
                elif self.allowed(port):
                    self.say(f"USB device removed from port {port}", INFO)
            elif action == "add" and kind in ("input", "hidraw"):
                if port in self.pending or (self.session and port == self.session.port):
                    self.grab(port)
                    if self.session and port == self.session.port and kind == "hidraw":
                        self.session.rescan()

    def promote_pending(self):
        now = time.time()
        for port, t in list(self.pending.items()):
            self.grab(port)
            if now - t < self.opts.settle:
                continue
            del self.pending[port]
            ident = us.quick_identity(port)
            if not ident["vid"]:
                continue
            if ident["class"] == "09":
                self.say(f"USB hub on {port} ignored ({ident['product']})", INFO)
                continue
            if self.session is None or self.session.state == "done":
                self.start_session(port)
            elif port not in self.queue:
                self.queue.append(port)
                self.session._log(f"Another device ({ident['product'] or port}) connected - queued", INFO)

    def start_session(self, port: str):
        if self.session and self.session.state != "done":
            return
        self.grab(port)
        try:
            self.session = Session(port, self.store, self.opts, self.grab)
        except OSError as exc:
            self.say(f"Could not read device on {port}: {exc}", WARN)
            return
        self.done_at = None
        if self.opts.auto:
            self.session.confirm_deadline = time.time() + 3

    def handle_key(self, ch: str):
        # Ignore a repeat of the same command key within 0.3 s: mechanical (GPIO) buttons can
        # bounce and register twice, which would otherwise skip a whole test step.
        now = time.time()
        if ch in ("\r", "\n", "s", "f", "m") and ch == self._last_key and now - self._last_key_t < 0.3:
            return
        self._last_key, self._last_key_t = ch, now
        s = self.session
        if s and s.state != "done":
            s.on_key(ch)
            if ch == "g":
                if self.grabs.get(s.port):
                    self.release(s.port)
                    s._log("Input protection released for this device", NOTE)
                else:
                    self.grab_fail.clear()
                    self.grab(s.port)
                    s._log("Input protection re-enabled for this device", NOTE)
            return
        if ch == "q":
            self.quit = True
        elif ch in ("\r", "\n") and s and s.state == "done":
            self.session = None
        elif ch == "r":
            self.release()
            self.say("Released all devices back to the system", NOTE)
        elif ch.isdigit() and ch != "0":
            devs = self.inspectable()
            i = int(ch) - 1
            if i < len(devs):
                self.session = None
                self.start_session(devs[i])

    def inspectable(self) -> List[str]:
        return [p for p in us.list_usb_devices()
                if us.quick_identity(p)["class"] != "09" and self.allowed(p)][:9]

    # ---------------------------------------------------------------- loop
    def run(self):
        # On shutdown/logout (SIGTERM/SIGHUP) finish and save the current session, like Ctrl+C.
        def _stop(_sig, _frm):
            raise KeyboardInterrupt
        for sig in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, _stop)
        keys = Keys()
        if self.opts.inspect:
            self.start_session(self.opts.inspect)
        try:
            with Live(self.render(), console=self.console, screen=True, auto_refresh=False,
                      transient=False) as live:
                last_draw = 0.0
                errors = 0
                while not self.quit:
                    try:
                        self._iteration(keys)
                        errors = 0
                    except KeyboardInterrupt:
                        raise
                    except Exception:  # noqa: BLE001 - keep running, but record it
                        errors += 1
                        with open(os.path.join(self.store.root, "errors.log"), "a") as fh:
                            fh.write(time.strftime("%Y-%m-%d %H:%M:%S ") + traceback.format_exc() + "\n")
                        self.say(f"Internal error logged to {self.store.root}/errors.log", WARN)
                        if errors > 20:
                            raise
                    if time.time() - last_draw > 0.15:
                        live.update(self.render(), refresh=True)
                        last_draw = time.time()
        except KeyboardInterrupt:
            pass
        finally:
            keys.restore()
            self.release()
            if self.session and self.session.state not in ("done",):
                self.session.finish()
        if self.session and self.session.result:
            r = self.session.result
            print(f"Last session: {'files updated' if r['written'] else 'no new capabilities'} -> {r['folder']}")

    def _iteration(self, keys):
        fds = {}
        if self.hot.fileno() is not None:
            fds[self.hot.fileno()] = ("hot", None)
        if keys.fileno() is not None:
            fds[keys.fileno()] = ("key", None)
        if self.session and self.session.state == "running":
            for fd, n in self.session.reader_fds().items():
                fds[fd] = ("hid", n)
        for fd in self.grab_fds():
            fds[fd] = ("grab", fd)
        try:
            ready, _, _ = select.select(list(fds), [], [], 0.1)
        except (OSError, ValueError):
            ready = []
        for fd in ready:
            kind, arg = fds[fd]
            if kind == "key":
                for ch in keys.read():
                    self.handle_key(ch)
            elif kind == "hid" and self.session:
                self.session.on_readable(arg)
            elif kind == "grab":
                g = self.grab_fds().get(arg)
                if g:
                    g.drain()
        self.handle_hotplug()
        self.promote_pending()
        if self.grab_retry:
            self.retry_grabs()
        if self.session:
            self.session.tick()
            if self.session.state == "done":
                if self.done_at is None:
                    self.done_at = time.time()
                    if self.opts.once:
                        self.quit = True
                elif self.queue and time.time() - self.done_at > 5:
                    self.session = None
        # Start the next queued device once nothing is being inspected (also after the
        # user pressed Enter on the results screen or unplugged the previous device).
        while self.session is None and self.queue and not self.quit:
            nxt = self.queue.pop(0)
            if os.path.isdir(us.device_dir(nxt)):
                self.start_session(nxt)

    # ---------------------------------------------------------------- rendering
    def render(self):
        h = self.console.size.height
        s = self.session
        head = Text.assemble(("USB HID Inspector ", "bold"), (f"v{__version__}", "dim"), "   ",
                             (time.strftime("%H:%M:%S"), "dim"), "   ",
                             ("protection ON" if not self.opts.no_grab else "protection OFF",
                              "green" if not self.opts.no_grab else "red"), "   ",
                             (f"ports: {', '.join(self.ports)}" if self.ports else "ports: all", "cyan"))
        parts = [head]
        if s is None:
            parts += self.render_waiting(h)
        else:
            parts += self.render_session(s, h)
        return Group(*parts)

    def render_waiting(self, h):
        t = Table(title="Connected USB devices", expand=True, title_justify="left")
        for c in ("#", "Port", "VID:PID", "Name", "Interfaces", "Status"):
            t.add_column(c, overflow="fold")
        inspect = self.inspectable()
        for p in us.list_usb_devices():
            ident = us.quick_identity(p)
            raw = us._read_bytes(os.path.join(us.device_dir(p), "descriptors"))
            parsed = us.parse_raw_descriptors(raw)
            classes = sorted({i["class_name"] for c in parsed["configurations"] for i in c["interfaces"]})
            known = self.store.lookup(us.identity_key(ident))
            num = str(inspect.index(p) + 1) if p in inspect else ""
            status = "known" if known else "[yellow]new[/]"
            if not self.allowed(p):
                status = "[dim]not a test port[/]"
            t.add_row(num, p, f"{ident['vid']}:{ident['pid']}", us.display_name(ident),
                      ", ".join(classes)[:60], status)
        where = (f"into test port {', '.join(self.ports)} " if self.ports else "")
        waiting = Panel(Text(f"Plug a USB device {where}to inspect it.\n"
                             "Press 1-9 to inspect a device that is already connected.  "
                             "r = release blocked devices   q = quit", style="bold"),
                        title="Waiting for a device", border_style="green")
        logt = Text()
        for when, txt, lvl in list(self.log)[-max(3, h - 22):]:
            logt.append(f"{when}  {txt}\n", style=LEVEL_STYLE[lvl])
        return [waiting, t, Panel(logt, title="Log", border_style="dim")]

    def render_session(self, s: Session, h):
        ident = s.snap["identity"]
        info = Text()
        info.append(f"{s.name}", style="bold")
        info.append(f"   {ident['vid']}:{ident['pid']}   port {s.port}   serial {ident['serial'] or '-'}\n")
        for cfg in s.snap["parsed"].get("configurations", []):
            for itf in cfg["interfaces"]:
                info.append(f"  cfg {cfg['value']} if {itf['number']}.{itf['alt']}: {itf['class_name']}")
                hid = [n for n in s.snap["hid"] if n["interface"] == itf["number"]]
                if hid:
                    rd = s.observers.get(itf["number"])
                    apps = ", ".join(dict.fromkeys(rd.rd.applications)) if rd else ""
                    info.append(f"  [{apps}] {hid[0]['hidraw'] or ''}", style="cyan")
                info.append("\n")
        waiting = self.queue + [p for p in self.pending if p != s.port]
        if waiting:
            names = ", ".join(us.display_name(us.quick_identity(p)) + f" ({p})" for p in waiting[:4])
            info.append(f"Waiting their turn ({len(waiting)}): {names}"
                        f"{' ...' if len(waiting) > 4 else ''}\n", style="magenta")
        if s.known:
            info.append(f"KNOWN device (first seen {s.known.get('first_seen')}, seen "
                        f"{s.known.get('times_seen', 1)}x). Files update only if something new is found.",
                        style="green")
        else:
            info.append("NEW device - files will be created when the session ends.", style="yellow")
        grabbed = len(self.grabs.get(s.port, {}))
        failed = [ev for n in s.snap["hid"] for ev in n["event_paths"] if ev in self.grab_fail]
        if grabbed:
            info.append(f"\nInput blocked from this computer ({grabbed} node(s)) - press g to toggle", style="dim")
        if failed and not self.opts.no_grab:
            info.append(f"\nInput NOT blocked for {len(failed)} node(s) ({self.grab_fail[failed[0]]}) - "
                        "this device's keystrokes/clicks reach the computer", style="bold red")
        parts = [Panel(info, title=Text(f"Device - {'connected' if s.connected else 'DISCONNECTED'}"),
                       border_style="cyan" if s.connected else "red")]

        if s.question:
            parts.append(Panel(Text(s.question["text"], style="bold yellow"), border_style="yellow",
                               title="Question"))
        if s.state == "confirm":
            left = int(max(0, s.confirm_deadline - time.time()))
            msg = ("Enter = start guided test (I'll prompt you to press buttons etc.)\n"
                   "m     = monitor only (no prompts)\n"
                   "s     = skip - just save the descriptor information\n"
                   f"(starts monitor-only automatically in {left} s)")
            parts.append(Panel(Text(msg, style="bold"), title="What next?", border_style="yellow"))
        elif s.state == "running" and s.step:
            st = s.step
            el = time.time() - s.step_t0
            tl = (f"  {int(st.seconds - el)} s left" if st.seconds and st.seconds < 120 else
                  f"  {int((st.seconds - el) // 60)}:{int((st.seconds - el) % 60):02d} left" if st.seconds else "")
            parts.append(Panel(Text(st.text, style="bold"),
                               title=f"STEP {s.step_idx + 1}/{len(s.steps)}: {st.title}{tl}",
                               border_style="yellow", subtitle="Enter = next   s = skip step   q = finish & save"))
            parts.append(self.render_live(s, h))
        elif s.state == "done" and s.result:
            r = s.result
            txt = Text()
            if r["written"] and r["known"]:
                txt.append(f"NEW CAPABILITIES FOUND: {len(r['new'])} - files updated (old versions kept in history/)\n",
                           style="bold red")
                for c in r["new"][:12]:
                    txt.append(f"  + {c}\n")
            elif r["written"]:
                txt.append(f"New device recorded: {len(r['new'])} capabilities.\n", style="bold green")
            else:
                txt.append("Known device, nothing new found - files left unchanged.\n", style="bold green")
            txt.append(f"Files: {r['folder']}\n")
            txt.append("Unplug the device or press Enter to continue.", style="dim")
            if self.queue:
                txt.append(f"  ({len(self.queue)} more device(s) queued)", style="dim")
            parts.append(Panel(txt, title="Session complete", border_style="green"))
        logt = Text()
        nlog = max(4, h - sum(self._height(p) for p in parts) - 4)
        for e in list(s.log)[-nlog:]:
            logt.append(f"+{e['t']} ", style="dim")
            logt.append(f"{e['text']}\n", style=LEVEL_STYLE[e["level"]])
        parts.append(Panel(logt, title="Findings", border_style="dim"))
        return parts

    @staticmethod
    def _height(p) -> int:
        try:
            r = getattr(p, "renderable", None)
            if isinstance(r, Text):
                return str(r).count("\n") + 3
        except Exception:  # noqa: BLE001
            pass
        return 8

    def render_live(self, s: Session, h):
        rows = []
        now = time.time()
        if not s.observers:
            return Panel(Text("No HID interfaces: watching for re-enumeration, new interfaces and extra "
                              "devices only.", style="dim"), title="Live")
        for n, o in s.observers.items():
            if n in s.open_errors:
                rows.append(Text(f"if{n}: {s.open_errors[n]}", style="red"))
                continue
            btns = [e for e in o.elements.values() if e.kind == "button" and e.size == 1]
            if btns:
                t = Text(f"if{n} buttons ({sum(1 for b in btns if b.active)}/{len(btns)}): ")
                for b in btns:
                    label = b.name.replace("Button ", "")
                    style = ("reverse bold green" if b.last and b.last != b.first else
                             "cyan" if b.active else "dim")
                    t.append(f" {label} ", style=style)
                rows.append(t)
            for e in [e for e in o.elements.values() if e.kind in ("axis", "hat", "digitizer")][:12]:
                t = Text(f"if{n} {e.name:<12} ")
                if e.last is None:
                    t.append("no data yet", style="dim")
                elif e.kind == "hat":
                    dirs = report.HAT8
                    v = e.last - e.logical_min
                    t.append(dirs[v] if 0 <= v < 8 and e.logical_max - e.logical_min == 7 else
                             ("centre" if v < 0 or v > e.logical_max - e.logical_min else str(e.last)),
                             style="bold green" if e.last != e.first else "")
                else:
                    span = max(1, e.logical_max - e.logical_min)
                    pos = int(20 * (e.last - e.logical_min) / span)
                    pos = max(0, min(20, pos))
                    t.append("[" + "=" * pos + "|" + " " * (20 - pos) + "] ",
                             style="green" if e.last != e.first else "dim")
                    t.append(f"{e.last:>6}  seen {e.min}..{e.max}  (declared {e.logical_min}..{e.logical_max})")
                rows.append(t)
            keys = [a for a in o.arrays.values() if a.seen]
            for a in keys[:3]:
                names = ", ".join(hp.usage_name(u) for u in list(a.seen)[-12:])
                rows.append(Text(f"if{n} {a.kind} seen ({len(a.seen)}): {names}"))
            if o.typed:
                rows.append(Text(f"if{n} typed: {o.typed[-90:]!r}",
                                 style="bold red" if o.unprompted_keys else "white"))
            other = [e for e in o.elements.values() if e.active and e.kind not in ("button", "axis", "hat", "digitizer")]
            other.sort(key=lambda e: -s.recent.get(f"{n}:{e.key}", 0))
            for e in other[:6]:
                rows.append(Text(f"if{n} {e.name} ({e.kind}): {e.last}  range seen {e.min}..{e.max}",
                                 style="green" if now - s.recent.get(f"{n}:{e.key}", 0) < 1.5 else ""))
            cnt = sum(o.report_counts.values())
            rows.append(Text(f"if{n} reports received: {cnt}", style="dim"))
        return Panel(Group(*rows), title="Live data", border_style="green")


# ======================================================================= CLI helpers
def load_descriptor_file(path: str) -> bytes:
    data = open(path, "rb").read()
    try:
        text = data.decode("ascii")
    except UnicodeDecodeError:
        return data
    text = re.sub(r"//.*|/\*.*?\*/|#.*", " ", text, flags=re.S)
    tokens = re.findall(r"0x([0-9A-Fa-f]{1,2})\b|\b([0-9A-Fa-f]{2})\b", text)
    if not tokens:
        return data
    return bytes(int(a or b, 16) for a, b in tokens)


def analyze_file(path: str, out_dir: str, name: Optional[str]):
    raw = load_descriptor_file(path)
    rd = hp.parse(raw)
    nm = name or os.path.splitext(os.path.basename(path))[0]
    snap = {"identity": {"vid": "0000", "pid": "0000", "manufacturer": "", "product": nm, "serial": ""},
            "key": f"file_{nm}", "port": "-", "speed_mbps": "12", "version": "", "bcdDevice": "",
            "active_config": "", "num_configurations": "", "parsed": {"device": {}, "configurations": []},
            "runtime_interfaces": {}, "hid": [{"interface": 0, "hidraw": None,
                                                "report_descriptor": raw.hex()}],
            "fingerprint": report.sha12(raw.hex()), "children": []}
    rec = report.build_record(snap, {}, [], [], {}, {"start": report.now_str(), "duration": "-",
                                                    "mode": "file", "steps_done": []})
    rec["first_seen"] = report.now_str()
    os.makedirs(out_dir, exist_ok=True)
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", nm)
    p1 = os.path.join(out_dir, f"{base}_summary.txt")
    p2 = os.path.join(out_dir, f"{base}_hid_descriptor.h")
    with open(p1, "w") as fh:
        fh.write(report.summary_text(rec))
    with open(p2, "w") as fh:
        fh.write(report.arduino_header(rec))
    print(f"{len(raw)} bytes parsed, {len(rd.errors)} problem(s). Wrote:\n  {p1}\n  {p2}")


def list_known(store: Store):
    if not store.index:
        print("No devices recorded yet.")
        return
    print(f"{'VID:PID / serial':<34} {'Name':<34} {'Seen':>4}  Last seen            Last update")
    for k, v in sorted(store.index.items(), key=lambda x: x[1].get("last_seen", ""), reverse=True):
        print(f"{k:<34} {v.get('name', '')[:34]:<34} {v.get('times_seen', 1):>4}  "
              f"{v.get('last_seen', ''):<20} {v.get('last_update', '')}")
    print(f"\nFiles are in {store.devices}")


def learn_ports() -> int:
    """Interactive helper: plug devices into the socket(s) to learn their port names."""
    hot = Hotplug()
    print("LEARN TEST PORTS\n")
    print("Plug a USB device into each socket you want to use for testing.")
    print(" - A blue USB 3 socket has two names (one for USB 2 devices, one for USB 3 devices).")
    print("   Plug in both kinds, or plug in a USB 3 hub, which shows up under both names at once.")
    print(" - To use a hub as a multi-port test station, plug in the hub itself; every port")
    print("   behind it is included automatically.")
    print(" - Devices already plugged in are not counted: plug in (or replug) after this message.")
    print("\nPress Enter when done, Ctrl+C to cancel.\n")
    learned: List[str] = []
    try:
        while True:
            fds = [sys.stdin]
            if hot.fileno() is not None:
                fds.append(hot.fileno())
            ready, _, _ = select.select(fds, [], [], 0.25)
            if sys.stdin in ready:
                sys.stdin.readline()
                break
            for action, kind, port in hot.poll():
                if kind != "usb" or action != "add":
                    continue
                if any(port == q or port.startswith(q + ".") for q in learned):
                    continue
                time.sleep(0.3)
                ident = us.quick_identity(port)
                speed = us._read(os.path.join(us.device_dir(port), "speed"), "?")
                kind_txt = "hub" if ident["class"] == "09" else "device"
                learned = [q for q in learned if not q.startswith(port + ".")] + [port]
                print(f"  found port {port:<10} {kind_txt}: {us.display_name(ident)}  ({speed} Mbit/s)")
    except KeyboardInterrupt:
        print("\nCancelled - nothing saved.")
        return 1
    if not learned:
        print("No new devices were plugged in - nothing saved.")
        return 1
    print(f"\nTest port(s): {', '.join(learned)}")
    ans = input("Save these so the inspector only watches them? [Y/n] ").strip().lower()
    if ans in ("", "y", "yes"):
        path = config.save_ports(learned)
        print(f"Saved to {path}.\nRun 'usb-hid-inspector --clear-ports' to go back to watching all ports.")
    else:
        print("Not saved. You can use them for one run with: "
              + " ".join(f"--port {q}" for q in learned))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="usb-hid-inspector",
                                 description="Capture, decode and monitor USB (HID) devices as they are plugged in.")
    ap.add_argument("--data-dir", default=os.environ.get("USBHI_DATA", "~/usb-hid-inspector-data"),
                    help="where device files are stored (default ~/usb-hid-inspector-data)")
    ap.add_argument("--monitor-minutes", type=float, default=10, help="length of the long monitoring step (default 10)")
    ap.add_argument("--idle-seconds", type=float, default=10, help="length of the hands-off step (default 10)")
    ap.add_argument("--settle", type=float, default=1.5, help="seconds to wait after plug-in before reading (default 1.5)")
    ap.add_argument("--no-grab", action="store_true", help="don't block keystrokes/clicks from tested devices")
    ap.add_argument("--no-feature-reads", action="store_true", help="never send GET_REPORT(Feature) requests")
    ap.add_argument("--auto", choices=["monitor", "full"], help="start sessions without waiting for a key press")
    ap.add_argument("--once", action="store_true", help="exit after the first session")
    ap.add_argument("--inspect", metavar="PORT", help="inspect an already-connected device, e.g. 1-1.2")
    ap.add_argument("--analyze-file", metavar="FILE", help="decode a saved report descriptor (binary or hex text) and exit")
    ap.add_argument("--name", help="device name to use with --analyze-file")
    ap.add_argument("--out", default=".", help="output folder for --analyze-file")
    ap.add_argument("--list", action="store_true", help="list recorded devices and exit")
    ap.add_argument("--port", action="append", metavar="PORT", dest="ports",
                    help="only watch this USB port and anything behind it (repeatable, e.g. --port 1-1.3 "
                         "--port 2-1). Default: all ports, or the ports saved with --learn-ports")
    ap.add_argument("--all-ports", action="store_true", help="watch all ports, ignoring saved test ports")
    ap.add_argument("--learn-ports", action="store_true",
                    help="learn and save test port(s) by plugging devices into them, then exit")
    ap.add_argument("--clear-ports", action="store_true", help="forget saved test ports (watch all ports) and exit")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    opts = ap.parse_args(argv)
    if opts.analyze_file:
        analyze_file(opts.analyze_file, opts.out, opts.name)
        return 0
    if opts.list:
        list_known(Store(opts.data_dir))
        return 0
    if opts.clear_ports:
        path = config.save_ports([])
        print(f"Saved test ports cleared ({path}). All ports will be watched.")
        return 0
    try:
        if opts.ports:
            opts.ports = config.parse_ports(",".join(opts.ports))
        elif opts.all_ports:
            opts.ports = []
        else:
            opts.ports = config.load_ports()
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if not os.path.isdir(us.USB_DEVICES):
        print(f"{us.USB_DEVICES} not found - this needs Linux with USB support.", file=sys.stderr)
        return 1
    if opts.learn_ports:
        return learn_ports()
    App(opts).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
