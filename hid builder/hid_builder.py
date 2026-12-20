#!/usr/bin/env python3
"""HID Descriptor Builder.

Assemble HID report descriptors (input and output reports) in a GUI,
visualise the bit layout and export C code for the ST Custom HID class.
"""

import ctypes
import json
import os
import re
import sys
from copy import deepcopy
from dataclasses import asdict, dataclass, fields as dc_fields
from dataclasses import field as dc_field
from datetime import datetime
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

APP_TITLE = "HID Descriptor Builder"
FORMAT_NAME = "HID Descriptor Builder project"
MAX_EP_BYTES = 64

PAGES = {
    0x01: "Generic Desktop",
    0x02: "Simulation Controls",
    0x06: "Generic Device Controls",
    0x07: "Keyboard/Keypad",
    0x08: "LEDs",
    0x09: "Button",
    0x0A: "Ordinal",
    0x0C: "Consumer",
    0x0D: "Digitizer",
    0x14: "Alphanumeric Display",
    0x84: "Power Device",
    0x85: "Battery System",
    0xFF00: "Vendor Defined",
}
PAGE_VALUES = [f"{n} (0x{p:04X})" for p, n in PAGES.items()]

USAGES = {
    0x01: {0x01: "Pointer", 0x02: "Mouse", 0x04: "Joystick", 0x05: "Game Pad", 0x06: "Keyboard",
           0x07: "Keypad", 0x08: "Multi-axis Controller", 0x30: "X", 0x31: "Y", 0x32: "Z",
           0x33: "Rx", 0x34: "Ry", 0x35: "Rz", 0x36: "Slider", 0x37: "Dial", 0x38: "Wheel",
           0x39: "Hat Switch", 0x3A: "Counted Buffer", 0x3B: "Byte Count", 0x3C: "Motion Wakeup",
           0x3D: "Start", 0x3E: "Select", 0x40: "Vx", 0x41: "Vy", 0x42: "Vz", 0x43: "Vbrx",
           0x44: "Vbry", 0x45: "Vbrz", 0x46: "Vno", 0x80: "System Control", 0x81: "System Power Down",
           0x82: "System Sleep", 0x83: "System Wake Up", 0x84: "System Context Menu",
           0x85: "System Main Menu", 0x86: "System App Menu", 0x87: "System Menu Help",
           0x88: "System Menu Exit", 0x89: "System Menu Select", 0x8A: "System Menu Right",
           0x8B: "System Menu Left", 0x8C: "System Menu Up", 0x8D: "System Menu Down"},
    0x08: {0x01: "Num Lock", 0x02: "Caps Lock", 0x03: "Scroll Lock", 0x04: "Compose", 0x05: "Kana",
           0x06: "Power", 0x07: "Shift", 0x08: "Do Not Disturb", 0x09: "Mute", 0x0A: "Tone Enable",
           0x0B: "High Cut Filter", 0x0C: "Low Cut Filter", 0x0D: "Equalizer Enable",
           0x0E: "Sound Field On", 0x0F: "Surround On", 0x10: "Repeat", 0x11: "Stereo",
           0x12: "Sampling Rate Detect", 0x13: "Spinning", 0x14: "CAV", 0x15: "CLV",
           0x16: "Recording Format Detect", 0x17: "Off-Hook", 0x18: "Ring", 0x19: "Message Waiting",
           0x1A: "Data Mode", 0x1B: "Battery Operation", 0x1C: "Battery OK", 0x1D: "Battery Low",
           0x1E: "Speaker", 0x1F: "Head Set", 0x20: "Hold", 0x21: "Microphone", 0x22: "Coverage",
           0x23: "Night Mode", 0x24: "Send Calls", 0x25: "Call Pickup", 0x26: "Conference",
           0x27: "Stand-by", 0x28: "Camera On", 0x29: "Camera Off", 0x2A: "On-Line", 0x2B: "Off-Line",
           0x2C: "Busy", 0x2D: "Ready", 0x2E: "Paper-Out", 0x2F: "Paper-Jam", 0x30: "Remote",
           0x31: "Forward", 0x32: "Reverse", 0x33: "Stop", 0x34: "Rewind", 0x35: "Fast Forward",
           0x36: "Play", 0x37: "Pause", 0x38: "Record", 0x39: "Error",
           0x3A: "Usage Selected Indicator", 0x3B: "Usage In Use Indicator",
           0x3C: "Usage Multi Mode Indicator", 0x3D: "Indicator On", 0x3E: "Indicator Flash",
           0x3F: "Indicator Slow Blink", 0x40: "Indicator Fast Blink", 0x41: "Indicator Off",
           0x42: "Flash On Time", 0x43: "Slow Blink On Time", 0x44: "Slow Blink Off Time",
           0x45: "Fast Blink On Time", 0x46: "Fast Blink Off Time", 0x47: "Usage Indicator Color",
           0x48: "Indicator Red", 0x49: "Indicator Green", 0x4A: "Indicator Amber",
           0x4B: "Generic Indicator", 0x4C: "System Suspend", 0x4D: "External Power Connected"},
    0x0C: {0x01: "Consumer Control", 0x30: "Power", 0x32: "Sleep", 0x40: "Menu", 0x41: "Menu Pick",
           0x42: "Menu Up", 0x43: "Menu Down", 0x44: "Menu Left", 0x45: "Menu Right",
           0x46: "Menu Escape", 0x47: "Menu Value Increase", 0x48: "Menu Value Decrease",
           0x6F: "Brightness Increment", 0x70: "Brightness Decrement", 0xB0: "Play", 0xB1: "Pause",
           0xB2: "Record", 0xB3: "Fast Forward", 0xB4: "Rewind", 0xB5: "Scan Next Track",
           0xB6: "Scan Previous Track", 0xB7: "Stop", 0xB8: "Eject", 0xCD: "Play/Pause",
           0xE2: "Mute", 0xE9: "Volume Increment", 0xEA: "Volume Decrement",
           0x223: "AC Home", 0x224: "AC Back"},
}
PALETTE = ["#a6cee3", "#b2df8a", "#fdbf6f", "#cab2d6", "#fb9a99",
           "#ffff99", "#8dd3c7", "#bebada", "#fccde5", "#d9d9d9"]

MAIN, GLOBAL, LOCAL = 0, 1, 2


def appdata_dir():
    root = os.environ.get("APPDATA")
    p = Path(root) / "HID Descriptor Builder" if root else Path.home() / ".hid_descriptor_builder"
    p.mkdir(parents=True, exist_ok=True)
    return p


def resource_path(name):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / name


CONFIG_PATH = appdata_dir() / "settings.json"
ICON_PATH = resource_path("app.ico")


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------

@dataclass
class Field:
    name: str = "Field"
    kind: str = "data"          # data | padding
    usage_page: int = 0xFF00
    range_mode: bool = False
    usage: int = 1
    usage_min: int = 1
    usage_max: int = 8
    size: int = 8
    count: int = 1
    logic: str = "unsigned"     # unsigned | signed | manual
    lmin: int = 0
    lmax: int = 255
    array: bool = False
    relative: bool = False

    def logical(self):
        if self.kind == "padding":
            return 0, 0
        if self.logic == "signed":
            return -(1 << (self.size - 1)), (1 << (self.size - 1)) - 1
        if self.logic == "manual":
            return self.lmin, self.lmax
        return 0, (1 << self.size) - 1

    def flags(self):
        if self.kind == "padding":
            return 0x03
        return (0x00 if self.array else 0x02) | (0x04 if self.relative else 0x00)


@dataclass
class Report:
    direction: str = "Input"    # Input | Output
    rid: int = 1
    name: str = ""
    fields: list = dc_field(default_factory=list)


@dataclass
class Model:
    title: str = "Custom HID"
    page: int = 0xFF00
    usage: int = 1
    use_ids: bool = True
    autopad: bool = True
    reports: list = dc_field(default_factory=list)


def model_to_dict(m):
    return asdict(m)


def model_from_dict(d):
    def pick(cls, src, skip=()):
        keys = {f.name for f in dc_fields(cls)} - set(skip)
        return {k: v for k, v in src.items() if k in keys}

    m = Model(**pick(Model, d, ("reports",)))
    for rd in d.get("reports", []):
        r = Report(**pick(Report, rd, ("fields",)))
        r.fields = [Field(**pick(Field, fd)) for fd in rd.get("fields", [])]
        m.reports.append(r)
    return m


def preset_raw(n):
    m = Model(title="Raw vendor data", use_ids=False)
    m.reports.append(Report("Input", 1, "To host", [Field("Data in", usage=1, size=8, count=n)]))
    m.reports.append(Report("Output", 1, "From host", [Field("Data out", usage=2, size=8, count=n)]))
    return m


def preset_cdu():
    m = Model(title="CDU interface", use_ids=True)
    m.reports.append(Report("Input", 1, "Switches", [
        Field("MSU V W e f", range_mode=True, usage_min=1, usage_max=4, size=1, count=4),
        Field("TEST", usage=5, size=1, count=1),
        Field("Pad", kind="padding", size=1, count=3),
        Field("Fan tach", usage=6, size=16, count=1),
    ]))
    m.reports.append(Report("Output", 2, "Lamps and fan", [
        Field("BAT1 BAT2 WARN READY_NAV", range_mode=True, usage_min=1, usage_max=4, size=1, count=4),
        Field("PS_ON", usage=5, size=1, count=1),
        Field("Pad", kind="padding", size=1, count=3),
        Field("Backlight", usage=6, size=8, count=1),
        Field("Fan PWM", usage=7, size=8, count=1),
    ]))
    return m


# ---------------------------------------------------------------------------
# Descriptor generation
# ---------------------------------------------------------------------------

def hx(v):
    if v <= 0xFF:
        return f"0x{v:02X}"
    if v <= 0xFFFF:
        return f"0x{v:04X}"
    return f"0x{v:08X}"


def page_label(p):
    if p in PAGES:
        return f"{hx(p)} {PAGES[p]}"
    if p >= 0xFF00:
        return f"{hx(p)} Vendor Defined"
    return hx(p)


def usage_name(page, u):
    if page == 0x09:
        return "No Button" if u == 0 else f"Button {u}"
    if page == 0x0A:
        return f"Instance {u}"
    return USAGES.get(page, {}).get(u, "")


def usage_label(page, u):
    n = usage_name(page, u)
    return f"{hx(u)} {n}" if n else hx(u)


def usage_values(page):
    if page == 0x09:
        return [f"Button {i} (0x{i:02X})" for i in range(1, 33)]
    if page == 0x0A:
        return [f"Instance {i} (0x{i:02X})" for i in range(1, 17)]
    return [f"{n} ({hx(u)})" for u, n in USAGES.get(page, {}).items()]


def enc_u(v):
    n = 1 if v <= 0xFF else 2 if v <= 0xFFFF else 4
    return v.to_bytes(n, "little")


def enc_s(v):
    for n in (1, 2, 4):
        if -(1 << (8 * n - 1)) <= v < (1 << (8 * n - 1)):
            return v.to_bytes(n, "little", signed=True)
    return (v & 0xFFFFFFFF).to_bytes(4, "little")


def short(tag, typ, payload=b""):
    code = {0: 0, 1: 1, 2: 2, 4: 3}[len(payload)]
    return bytes([(tag << 4) | (typ << 2) | code]) + payload


def flag_text(f):
    return ",".join(["Const" if f & 1 else "Data",
                     "Var" if f & 2 else "Array",
                     "Rel" if f & 4 else "Abs"])


def effective_fields(m, r):
    fl = list(r.fields)
    bits = sum(f.size * f.count for f in fl)
    if m.autopad and bits % 8:
        fl.append(Field("Auto padding", kind="padding", size=1, count=8 - bits % 8))
    return fl


def layout(m, r):
    """Return (elements, total_bits, effective_fields). Bit positions include the report ID byte."""
    fl = effective_fields(m, r)
    els = []
    pos = 0
    if m.use_ids:
        els.append(dict(label=f"Report ID {r.rid}", start=0, n=8, fi=-1, j=0, kind="id"))
        pos = 8
    for fi, f in enumerate(fl):
        if f.kind == "padding":
            els.append(dict(label="pad", start=pos, n=f.size * f.count, fi=fi, j=0, kind="padding"))
            pos += f.size * f.count
            continue
        for j in range(f.count):
            label = f.name if f.count == 1 else f"[{j}] {f.name}"
            els.append(dict(label=label, start=pos, n=f.size, fi=fi, j=j, kind="data"))
            pos += f.size
    return els, pos, fl


def report_bytes(m, r):
    return (layout(m, r)[1] + 7) // 8


def ep_sizes(m):
    ins = [report_bytes(m, r) for r in m.reports if r.direction == "Input"]
    outs = [report_bytes(m, r) for r in m.reports if r.direction == "Output"]
    return max(ins, default=0), max(outs, default=0)


def span_text(start, n):
    end = start + n - 1
    b0, o0, b1, o1 = start // 8, start % 8, end // 8, end % 8
    if b0 == b1:
        if n == 1:
            return f"buf[{b0}] bit {o0}"
        return f"buf[{b0}] bits {o0}-{o1}"
    return f"buf[{b0}] bit {o0} .. buf[{b1}] bit {o1}"


def build_items(m):
    """Return list of (bytes, text, kind, depth); kind 'i' item, 'n' note."""
    items = []
    g = {}
    depth = [0]

    def add(raw, text):
        items.append((raw, text, "i", depth[0]))

    def note(text):
        items.append((b"", text, "n", depth[0]))

    def glob(key, tag, payload, text, val):
        if g.get(key) != val:
            g[key] = val
            add(short(tag, GLOBAL, payload), text)

    def set_page(p):
        glob("page", 0x0, enc_u(p), f"Usage Page ({page_label(p)})", p)

    note(m.title or "HID device")
    set_page(m.page)
    add(short(0x0, LOCAL, enc_u(m.usage)), f"Usage ({usage_label(m.page, m.usage)})")
    add(short(0xA, MAIN, b"\x01"), "Collection (Application)")
    depth[0] = 1
    for r in m.reports:
        els, bits, fl = layout(m, r)
        title = f"{r.direction} report"
        if m.use_ids:
            title += f" ID {r.rid}"
        if r.name:
            title += f" - {r.name}"
        note(f"{title}, {(bits + 7) // 8} bytes")
        if m.use_ids:
            glob("rid", 0x8, enc_u(r.rid), f"Report ID ({r.rid})", r.rid)
        main_tag = 0x8 if r.direction == "Input" else 0x9
        for f in fl:
            if f.kind == "padding":
                note(f"{f.name} ({f.size * f.count} bit)")
            else:
                note(f"{f.name} ({f.size} bit x {f.count})")
                set_page(f.usage_page)
                if f.range_mode:
                    add(short(0x1, LOCAL, enc_u(f.usage_min)), f"Usage Minimum ({usage_label(f.usage_page, f.usage_min)})")
                    add(short(0x2, LOCAL, enc_u(f.usage_max)), f"Usage Maximum ({usage_label(f.usage_page, f.usage_max)})")
                else:
                    add(short(0x0, LOCAL, enc_u(f.usage)), f"Usage ({usage_label(f.usage_page, f.usage)})")
                lo, hi = f.logical()
                glob("lmin", 0x1, enc_s(lo), f"Logical Minimum ({lo})", lo)
                glob("lmax", 0x2, enc_s(hi), f"Logical Maximum ({hi})", hi)
            glob("size", 0x7, enc_u(f.size), f"Report Size ({f.size})", f.size)
            glob("count", 0x9, enc_u(f.count), f"Report Count ({f.count})", f.count)
            fb = f.flags()
            add(short(main_tag, MAIN, bytes([fb])), f"{r.direction} ({flag_text(fb)})")
    depth[0] = 0
    add(short(0xC, MAIN), "End Collection")
    return items


def validate(m):
    out = []
    if not m.reports:
        out.append(("warn", "No reports defined."))
    if not (0 <= m.page <= 0xFFFF and 0 <= m.usage <= 0xFFFF):
        out.append(("err", "Collection usage page or usage out of range."))
    for d in ("Input", "Output"):
        rs = [r for r in m.reports if r.direction == d]
        if not m.use_ids and len(rs) > 1:
            out.append(("err", f"More than one {d} report requires report IDs."))
        if m.use_ids:
            ids = [r.rid for r in rs]
            for r in rs:
                if not 1 <= r.rid <= 255:
                    out.append(("err", f"{d} report ID {r.rid} outside 1..255."))
            if len(set(ids)) != len(ids):
                out.append(("err", f"Duplicate {d} report IDs."))
    for r in m.reports:
        tag = f"{r.direction} {r.rid}" if m.use_ids else r.direction
        els, bits, fl = layout(m, r)
        nb = (bits + 7) // 8
        if nb > MAX_EP_BYTES:
            out.append(("err", f"{tag}: {nb} bytes exceeds the {MAX_EP_BYTES} byte FS endpoint."))
        if not r.fields:
            out.append(("warn", f"{tag}: report has no fields."))
        if not m.autopad and sum(f.size * f.count for f in r.fields) % 8:
            out.append(("warn", f"{tag}: not byte aligned, add padding."))
        for f in r.fields:
            if not 1 <= f.size <= 32 or f.count < 1:
                out.append(("err", f"{tag}/{f.name}: size 1..32 and count >= 1 required."))
                continue
            if f.kind != "data":
                continue
            if not 0 <= f.usage_page <= 0xFFFF:
                out.append(("err", f"{tag}/{f.name}: usage page out of range."))
            if f.range_mode:
                if not 0 <= f.usage_min <= f.usage_max <= 0xFFFF:
                    out.append(("err", f"{tag}/{f.name}: usage range invalid."))
            elif not 0 <= f.usage <= 0xFFFF:
                out.append(("err", f"{tag}/{f.name}: usage out of range."))
            lo, hi = f.logical()
            if lo > hi:
                out.append(("err", f"{tag}/{f.name}: logical min > max."))
            elif f.logic == "manual":
                fits = hi < (1 << f.size) if lo >= 0 else (
                    lo >= -(1 << (f.size - 1)) and hi < (1 << (f.size - 1)))
                if not fits:
                    out.append(("warn", f"{tag}/{f.name}: logical range does not fit {f.size} bit."))
            if f.range_mode and not f.array and f.usage_max - f.usage_min + 1 != f.count:
                out.append(("warn", f"{tag}/{f.name}: usage range size differs from count."))
    return out


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------

def layout_comment(m):
    out = ["/* Report layout (buf[] as sent on the wire, bits LSB first)"]
    for r in m.reports:
        els, bits, fl = layout(m, r)
        head = f" * {r.direction} report"
        if m.use_ids:
            head += f" ID {r.rid}"
        if r.name:
            head += f" '{r.name}'"
        out.append(f"{head}, {(bits + 7) // 8} bytes")
        if m.use_ids:
            out.append(f" *   {'buf[0]':<34}Report ID")
        for fi, f in enumerate(fl):
            mine = [e for e in els if e["fi"] == fi]
            start = mine[0]["start"]
            n = sum(e["n"] for e in mine)
            what = "padding" if f.kind == "padding" else f.name
            if f.kind == "data" and f.count > 1:
                what += f" ({f.size} bit x {f.count})"
            out.append(f" *   {span_text(start, n):<34}{what}")
    out.append(" */")
    return out


def export_text(m, items):
    raw = b"".join(i[0] for i in items)
    ins, outs = ep_sizes(m)
    ins, outs = max(ins, 1), max(outs, 1)
    col = 30
    lines = [
        f"/* HID report descriptor: {m.title} */",
        f"/* Generated by {APP_TITLE} on {datetime.now().strftime('%d.%m.%Y %H:%M')} */",
        "",
        "/* 1. usbd_conf.h",
        " * Set report descriptor size and OUT report buffer size in CubeMX (USB_DEVICE, Custom HID).",
        " * CUSTOM_HID_EPIN_SIZE and CUSTOM_HID_EPOUT_SIZE are not CubeMX parameters:",
        " * define them in the USER CODE BEGIN INCLUDE block of usbd_conf.h.",
        " * OutEvent() only receives buf[0] and buf[1] unless USBD_CUSTOMHID_REPORT_BUFFER_EVENT_ENABLED",
        " * is defined (the callback then takes uint8_t *report_buffer). */",
        f"#define USBD_CUSTOM_HID_REPORT_DESC_SIZE   {len(raw)}",
        f"#define USBD_CUSTOMHID_OUTREPORT_BUF_SIZE  {outs}",
        f"#define CUSTOM_HID_EPIN_SIZE               {ins}",
        f"#define CUSTOM_HID_EPOUT_SIZE              {outs}",
        "",
        "/* 2. usbd_custom_hid_if.c: replace the report descriptor array */",
        "__ALIGN_BEGIN static uint8_t CUSTOM_HID_ReportDesc_FS[USBD_CUSTOM_HID_REPORT_DESC_SIZE] __ALIGN_END =",
        "{",
        "  /* USER CODE BEGIN 0 */",
    ]
    body = items[:-1]
    first = True
    for b, text, kind, depth in body:
        ind = "  " * (1 + depth)
        if kind == "n":
            if not first:
                lines.append("")
            lines.append(f"{ind}/* {text} */")
        else:
            hexs = (", ".join(f"0x{x:02X}" for x in b) + ",").ljust(col)
            lines.append(f"{ind}{hexs}/* {text} */")
        first = False
    lines.append("  /* USER CODE END 0 */")
    last = items[-1]
    lines.append(f"  {('0x%02X' % last[0][0]).ljust(col)}/* {last[1]} */")
    lines.append("};")
    lines.append("")
    lines.append("/* 3. Firmware reference */")
    lines.extend(layout_comment(m))
    return "\n".join(lines) + "\n"


def array_only(items):
    return ", ".join(f"0x{x:02X}" for x in b"".join(i[0] for i in items))


def listing_lines(items):
    off = 0
    out = []
    first = True
    for raw, text, kind, depth in items:
        ind = "  " * depth
        if kind == "n":
            if not first:
                out.append(("", "note"))
            out.append((f"{'':22}{ind}; {text}", "note"))
        else:
            hexs = " ".join(f"{x:02X}" for x in raw)
            is_main = ((raw[0] >> 2) & 3) == 0
            out.append((f"{off:04X}  {hexs:<15} {ind}{text}", "main" if is_main else "item"))
            off += len(raw)
        first = False
    return out, off


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def parse_int(text):
    t = str(text).strip()
    m = re.search(r"0[xX][0-9A-Fa-f]+", t)
    if m:
        return int(m.group(0), 16)
    return int(t, 10)


def blend(color, amount=0.45):
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    r, g, b = (int(c + (255 - c) * amount) for c in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def set_dpi_awareness():
    if sys.platform != "win32":
        return
    for fn in (lambda: ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)),
               lambda: ctypes.windll.shcore.SetProcessDpiAwareness(2),
               lambda: ctypes.windll.user32.SetProcessDPIAware()):
        try:
            fn()
            return
        except Exception:
            pass


def load_settings():
    try:
        with CONFIG_PATH.open("r", encoding="utf-8") as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except Exception:
        return {}


# ---------------------------------------------------------------------------
# GUI
# ---------------------------------------------------------------------------

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        try:
            if ICON_PATH.exists():
                self.iconbitmap(default=str(ICON_PATH))
        except Exception:
            pass
        self.minsize(1000, 620)
        self.settings = load_settings()
        try:
            self.geometry(self.settings.get("geometry", "1300x840"))
        except tk.TclError:
            self.geometry("1300x840")

        self.model = preset_cdu()
        self.path = None
        self._loading = False
        self._job = None
        self._lay_i = 0
        self._hl_fi = None

        self._build_vars()
        self._build_menu()
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.rebuild_tree("root")
        self.refresh()

    # -- construction -------------------------------------------------------

    def _build_vars(self):
        S, B = tk.StringVar, tk.BooleanVar
        self.v_title, self.v_dpage, self.v_dusage = S(), S(), S()
        self.v_ids, self.v_autopad = B(), B()
        self.v_dir, self.v_rid, self.v_rname, self.v_rinfo = S(), S(), S(), S()
        self.v_fname, self.v_kind, self.v_fpage = S(), S(), S()
        self.v_range, self.v_usage, self.v_umin, self.v_umax = B(), S(), S(), S()
        self.v_size, self.v_count, self.v_logic = S(), S(), S()
        self.v_lmin, self.v_lmax = S(), S()
        self.v_array, self.v_rel, self.v_finfo = S(), S(), S()
        self.status = S()
        self.hint = S(value="Hover a field in the layout for details.")
        for v in (self.v_title, self.v_dpage, self.v_dusage, self.v_ids, self.v_autopad,
                  self.v_dir, self.v_rid, self.v_rname, self.v_fname, self.v_kind,
                  self.v_fpage, self.v_range, self.v_usage, self.v_umin, self.v_umax,
                  self.v_size, self.v_count, self.v_logic, self.v_lmin, self.v_lmax,
                  self.v_array, self.v_rel):
            v.trace_add("write", self._edited)

    def _build_menu(self):
        mb = tk.Menu(self)
        fm = tk.Menu(mb, tearoff=False)
        fm.add_command(label="New (empty)", command=self.new_project)
        fm.add_command(label="Open project...", command=self.open_project)
        fm.add_command(label="Save project...", command=self.save_project)
        fm.add_separator()
        fm.add_command(label="Exit", command=self.on_close)
        mb.add_cascade(label="File", menu=fm)
        pm = tk.Menu(mb, tearoff=False)
        pm.add_command(label="Raw vendor IN/OUT...", command=self.preset_raw_dialog)
        pm.add_command(label="CDU interface starter", command=lambda: self.set_model(preset_cdu()))
        mb.add_cascade(label="Presets", menu=pm)
        self.config(menu=mb)

    def _build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        pw = ttk.Panedwindow(self, orient=tk.HORIZONTAL)
        pw.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)

        left = ttk.Frame(pw)
        pw.add(left, weight=1)
        left.rowconfigure(0, weight=1)
        left.columnconfigure(0, weight=1)

        tf = ttk.Frame(left)
        tf.grid(row=0, column=0, sticky="nsew")
        tf.rowconfigure(0, weight=1)
        tf.columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(tf, show="tree", selectmode="browse")
        ys = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ys.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        bf = ttk.Frame(left)
        bf.grid(row=1, column=0, sticky="ew", pady=(6, 6))
        buttons = [
            ("+ Input report", lambda: self.add_report("Input")),
            ("+ Output report", lambda: self.add_report("Output")),
            ("+ Field", lambda: self.add_field("data")),
            ("+ Padding", lambda: self.add_field("padding")),
            ("Duplicate", self.duplicate),
            ("Delete", self.delete),
            ("Move up", lambda: self.move(-1)),
            ("Move down", lambda: self.move(1)),
        ]
        for i, (t, c) in enumerate(buttons):
            ttk.Button(bf, text=t, command=c).grid(row=i // 4, column=i % 4, sticky="ew", padx=2, pady=2)
            bf.columnconfigure(i % 4, weight=1)

        self.props = ttk.LabelFrame(left, text="Properties", padding=8)
        self.props.grid(row=2, column=0, sticky="ew")
        self.props.columnconfigure(0, weight=1)
        self._build_dev_frame()
        self._build_rep_frame()
        self._build_fld_frame()

        right = ttk.Frame(pw)
        pw.add(right, weight=3)
        right.rowconfigure(0, weight=1)
        right.columnconfigure(0, weight=1)
        nb = ttk.Notebook(right)
        nb.grid(row=0, column=0, sticky="nsew")
        self._build_layout_tab(nb)
        self.txt_list = self._text_tab(nb, "Descriptor")
        self.txt_list.tag_configure("note", foreground="#777777")
        self.txt_list.tag_configure("main", font=("Consolas", 10, "bold"))
        self.txt_exp = self._text_tab(nb, "Export (C)", buttons=True)

        self.issues = tk.Text(right, height=4, state="disabled", font=("Segoe UI", 9), wrap="word")
        self.issues.tag_configure("err", foreground="#b00020")
        self.issues.tag_configure("warn", foreground="#a05a00")
        self.issues.tag_configure("ok", foreground="#1b7f2a")
        self.issues.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        ttk.Label(right, textvariable=self.status).grid(row=2, column=0, sticky="w", pady=(4, 0))

    def _entry(self, parent, row, label, var, width=14):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=2)
        e = ttk.Entry(parent, textvariable=var, width=width)
        e.grid(row=row, column=1, sticky="ew", pady=2)
        return e

    def _combo(self, parent, row, label, var, values, readonly=True, width=14):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=2)
        c = ttk.Combobox(parent, textvariable=var, values=values, width=width,
                         state="readonly" if readonly else "normal")
        c.grid(row=row, column=1, sticky="ew", pady=2)
        return c

    def _frame(self):
        f = ttk.Frame(self.props)
        f.grid(row=0, column=0, sticky="ew")
        f.columnconfigure(1, weight=1)
        return f

    def _build_dev_frame(self):
        f = self.frm_dev = self._frame()
        self._entry(f, 0, "Title", self.v_title)
        self._combo(f, 1, "Usage page", self.v_dpage, PAGE_VALUES, readonly=False)
        self.cb_dusage = self._combo(f, 2, "Usage", self.v_dusage, [], readonly=False)
        ttk.Checkbutton(f, text="Use report IDs", variable=self.v_ids).grid(row=3, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(f, text="Auto-pad reports to whole bytes", variable=self.v_autopad).grid(
            row=4, column=0, columnspan=2, sticky="w")

    def _build_rep_frame(self):
        f = self.frm_rep = self._frame()
        self._combo(f, 0, "Direction", self.v_dir, ("Input", "Output"))
        self.e_rid = self._entry(f, 1, "Report ID", self.v_rid)
        self._entry(f, 2, "Name", self.v_rname)
        ttk.Label(f, textvariable=self.v_rinfo, foreground="#555555").grid(row=3, column=0, columnspan=2, sticky="w")

    def _build_fld_frame(self):
        f = self.frm_fld = self._frame()
        w = self.w = {}
        self._entry(f, 0, "Name", self.v_fname)
        self._combo(f, 1, "Type", self.v_kind, ("data", "padding"))
        w["page"] = self._combo(f, 2, "Usage page", self.v_fpage, PAGE_VALUES, readonly=False)
        w["range"] = ttk.Checkbutton(f, text="Usage range", variable=self.v_range)
        w["range"].grid(row=3, column=0, columnspan=2, sticky="w")
        w["usage"] = self._combo(f, 4, "Usage", self.v_usage, [], readonly=False)
        w["umin"] = self._combo(f, 5, "Usage min", self.v_umin, [], readonly=False)
        w["umax"] = self._combo(f, 6, "Usage max", self.v_umax, [], readonly=False)
        ttk.Label(f, text="Size (bit)").grid(row=7, column=0, sticky="w", pady=2)
        ttk.Spinbox(f, from_=1, to=32, textvariable=self.v_size, width=8).grid(row=7, column=1, sticky="w", pady=2)
        ttk.Label(f, text="Count").grid(row=8, column=0, sticky="w", pady=2)
        ttk.Spinbox(f, from_=1, to=512, textvariable=self.v_count, width=8).grid(row=8, column=1, sticky="w", pady=2)
        w["logic"] = self._combo(f, 9, "Logical range", self.v_logic, ("unsigned", "signed", "manual"))
        w["lmin"] = self._entry(f, 10, "Logical min", self.v_lmin)
        w["lmax"] = self._entry(f, 11, "Logical max", self.v_lmax)
        w["array"] = self._combo(f, 12, "Kind", self.v_array, ("Variable", "Array"))
        w["rel"] = self._combo(f, 13, "Value", self.v_rel, ("Absolute", "Relative"))
        ttk.Label(f, textvariable=self.v_finfo, foreground="#555555").grid(row=14, column=0, columnspan=2, sticky="w")

    def _build_layout_tab(self, nb):
        fr = ttk.Frame(nb, padding=6)
        nb.add(fr, text="Layout")
        fr.rowconfigure(1, weight=1)
        fr.columnconfigure(0, weight=1)
        top = ttk.Frame(fr)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        top.columnconfigure(1, weight=1)
        ttk.Label(top, text="Report:").grid(row=0, column=0, padx=(0, 6))
        self.lay_combo = ttk.Combobox(top, state="readonly")
        self.lay_combo.grid(row=0, column=1, sticky="ew")
        self.lay_combo.bind("<<ComboboxSelected>>", self._lay_selected)
        self.canvas = tk.Canvas(fr, background="white", highlightthickness=1, highlightbackground="#bbbbbb")
        ys = ttk.Scrollbar(fr, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=ys.set)
        self.canvas.grid(row=1, column=0, sticky="nsew")
        ys.grid(row=1, column=1, sticky="ns")
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-e.delta / 120), "units"))
        ttk.Label(fr, textvariable=self.hint).grid(row=2, column=0, sticky="w", pady=(4, 0))

    def _text_tab(self, nb, title, buttons=False):
        fr = ttk.Frame(nb, padding=6)
        nb.add(fr, text=title)
        fr.rowconfigure(1 if buttons else 0, weight=1)
        fr.columnconfigure(0, weight=1)
        r = 0
        if buttons:
            bf = ttk.Frame(fr)
            bf.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
            ttk.Button(bf, text="Copy all", command=lambda: self.copy_text(self.export_str)).pack(side="left", padx=(0, 6))
            ttk.Button(bf, text="Copy array bytes", command=lambda: self.copy_text(self.array_str)).pack(side="left", padx=(0, 6))
            ttk.Button(bf, text="Save...", command=self.save_export).pack(side="left")
            r = 1
        t = tk.Text(fr, wrap="none", font=("Consolas", 10), state="disabled")
        ys = ttk.Scrollbar(fr, orient="vertical", command=t.yview)
        xs = ttk.Scrollbar(fr, orient="horizontal", command=t.xview)
        t.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        t.grid(row=r, column=0, sticky="nsew")
        ys.grid(row=r, column=1, sticky="ns")
        xs.grid(row=r + 1, column=0, sticky="ew")
        return t

    # -- tree ---------------------------------------------------------------

    def report_label(self, r):
        idp = f" ID {r.rid}" if self.model.use_ids else ""
        nm = f" - {r.name}" if r.name else ""
        return f"{r.direction}{idp}{nm}  ({report_bytes(self.model, r)} B)"

    @staticmethod
    def field_label(f):
        if f.kind == "padding":
            return f"{f.name}  [padding {f.size * f.count} bit]"
        return f"{f.name}  [{f.size} bit x {f.count}]"

    def rebuild_tree(self, select="root"):
        t = self.tree
        t.delete(*t.get_children())
        t.insert("", "end", iid="root", text=f"Application collection: {self.model.title}", open=True)
        for i, r in enumerate(self.model.reports):
            t.insert("root", "end", iid=f"r{i}", text=self.report_label(r), open=True)
            for j, f in enumerate(r.fields):
                t.insert(f"r{i}", "end", iid=f"r{i}f{j}", text=self.field_label(f))
        if not t.exists(select):
            select = "root"
        t.selection_set(select)
        t.focus(select)
        t.see(select)

    def update_labels(self):
        t = self.tree
        t.item("root", text=f"Application collection: {self.model.title}")
        for i, r in enumerate(self.model.reports):
            t.item(f"r{i}", text=self.report_label(r))
            for j, f in enumerate(r.fields):
                t.item(f"r{i}f{j}", text=self.field_label(f))

    def sel(self):
        s = self.tree.selection()
        if not s or s[0] == "root":
            return ("root", None, None)
        m = re.fullmatch(r"r(\d+)(?:f(\d+))?", s[0])
        ri = int(m.group(1))
        if m.group(2) is None:
            return ("report", ri, None)
        return ("field", ri, int(m.group(2)))

    def _on_select(self, _=None):
        kind, ri, fi = self.sel()
        self._load_editor(kind, ri, fi)
        if ri is not None:
            self._lay_i = ri
        self._hl_fi = fi
        if ri is not None and ri < len(self.model.reports):
            self.lay_combo.current(ri)
        self.draw_layout()

    # -- editor -------------------------------------------------------------

    def _load_editor(self, kind, ri, fi):
        m = self.model
        self._loading = True
        try:
            for fr in (self.frm_dev, self.frm_rep, self.frm_fld):
                fr.grid_remove()
            if kind == "root":
                self.v_title.set(m.title)
                self.v_dpage.set(f"{page_label(m.page)}")
                self.v_dusage.set(usage_label(m.page, m.usage))
                self.cb_dusage["values"] = usage_values(m.page)
                self.v_ids.set(m.use_ids)
                self.v_autopad.set(m.autopad)
                self.frm_dev.grid()
            elif kind == "report":
                r = m.reports[ri]
                self.v_dir.set(r.direction)
                self.v_rid.set(str(r.rid))
                self.v_rname.set(r.name)
                self.e_rid.configure(state="normal" if m.use_ids else "disabled")
                self.frm_rep.grid()
            else:
                f = m.reports[ri].fields[fi]
                self.v_fname.set(f.name)
                self.v_kind.set(f.kind)
                self.v_fpage.set(page_label(f.usage_page))
                self.v_range.set(f.range_mode)
                self.v_usage.set(usage_label(f.usage_page, f.usage))
                self.v_umin.set(usage_label(f.usage_page, f.usage_min))
                self.v_umax.set(usage_label(f.usage_page, f.usage_max))
                self._usage_lists(f)
                self.v_size.set(str(f.size))
                self.v_count.set(str(f.count))
                self.v_logic.set(f.logic)
                self.v_array.set("Array" if f.array else "Variable")
                self.v_rel.set("Relative" if f.relative else "Absolute")
                self._sync_logic(f)
                self._field_states(f)
                self.frm_fld.grid()
        finally:
            self._loading = False
        self._update_info()

    def _usage_lists(self, f):
        vals = usage_values(f.usage_page)
        for k in ("usage", "umin", "umax"):
            self.w[k]["values"] = vals

    def _sync_logic(self, f):
        lo, hi = f.logical()
        self.v_lmin.set(str(lo))
        self.v_lmax.set(str(hi))

    def _field_states(self, f):
        data = f.kind == "data"

        def st(w, on, ro=False):
            w.configure(state=("readonly" if ro else "normal") if on else "disabled")

        st(self.w["page"], data)
        st(self.w["range"], data)
        st(self.w["usage"], data and not f.range_mode)
        st(self.w["umin"], data and f.range_mode)
        st(self.w["umax"], data and f.range_mode)
        st(self.w["logic"], data, ro=True)
        st(self.w["lmin"], data and f.logic == "manual")
        st(self.w["lmax"], data and f.logic == "manual")
        st(self.w["array"], data, ro=True)
        st(self.w["rel"], data, ro=True)

    def _num(self, var, lo, hi):
        try:
            v = parse_int(var.get())
        except ValueError:
            return None
        return v if lo <= v <= hi else None

    def _edited(self, *_):
        if self._loading:
            return
        kind, ri, fi = self.sel()
        m = self.model
        if kind == "root":
            m.title = self.v_title.get()
            m.use_ids = self.v_ids.get()
            m.autopad = self.v_autopad.get()
            for attr, var in (("page", self.v_dpage), ("usage", self.v_dusage)):
                v = self._num(var, 0, 0xFFFF)
                if v is not None:
                    setattr(m, attr, v)
        elif kind == "report":
            r = m.reports[ri]
            r.direction = self.v_dir.get() or r.direction
            r.name = self.v_rname.get()
            v = self._num(self.v_rid, 0, 255)
            if v is not None:
                r.rid = v
        else:
            f = m.reports[ri].fields[fi]
            f.name = self.v_fname.get()
            f.kind = self.v_kind.get() or f.kind
            f.range_mode = self.v_range.get()
            f.logic = self.v_logic.get() or f.logic
            f.array = self.v_array.get() == "Array"
            f.relative = self.v_rel.get() == "Relative"
            for attr, var, lo, hi in (
                    ("usage_page", self.v_fpage, 0, 0xFFFF), ("usage", self.v_usage, 0, 0xFFFF),
                    ("usage_min", self.v_umin, 0, 0xFFFF), ("usage_max", self.v_umax, 0, 0xFFFF),
                    ("size", self.v_size, 1, 32), ("count", self.v_count, 1, 512)):
                v = self._num(var, lo, hi)
                if v is not None:
                    setattr(f, attr, v)
            if f.logic == "manual":
                for attr, var in (("lmin", self.v_lmin), ("lmax", self.v_lmax)):
                    v = self._num(var, -(1 << 31), (1 << 32) - 1)
                    if v is not None:
                        setattr(f, attr, v)
            else:
                self._loading = True
                self._sync_logic(f)
                self._loading = False
            self._usage_lists(f)
            self._field_states(f)
        if kind == "root":
            self.cb_dusage["values"] = usage_values(m.page)
        self.update_labels()
        self._update_info()
        self.schedule_refresh()

    def _update_info(self):
        m = self.model
        kind, ri, fi = self.sel()
        if kind == "report":
            r = m.reports[ri]
            els, bits, _ = layout(m, r)
            self.v_rinfo.set(f"{(bits + 7) // 8} bytes on the wire, {bits} bits")
        elif kind == "field":
            els, bits, _ = layout(m, m.reports[ri])
            mine = [e for e in els if e["fi"] == fi]
            if mine:
                n = sum(e["n"] for e in mine)
                self.v_finfo.set(f"{span_text(mine[0]['start'], n)}  ({n} bit)")
            else:
                self.v_finfo.set("")

    # -- structure operations -----------------------------------------------

    def add_report(self, direction):
        m = self.model
        rid = max([r.rid for r in m.reports], default=0) + 1
        m.reports.append(Report(direction, min(rid, 255), "", []))
        self.rebuild_tree(f"r{len(m.reports) - 1}")
        self.refresh()

    def add_field(self, kind):
        k, ri, fi = self.sel()
        m = self.model
        if ri is None:
            if not m.reports:
                messagebox.showinfo(APP_TITLE, "Add a report first.", parent=self)
                return
            ri = len(m.reports) - 1
        r = m.reports[ri]
        pos = len(r.fields) if fi is None else fi + 1
        n = len(r.fields) + 1
        if kind == "padding":
            f = Field("Pad", kind="padding", size=1, count=1)
        else:
            f = Field(f"Field {n}", usage_page=m.page, usage=n, size=8, count=1)
        r.fields.insert(pos, f)
        self.rebuild_tree(f"r{ri}f{pos}")
        self.refresh()

    def duplicate(self):
        k, ri, fi = self.sel()
        m = self.model
        if k == "field":
            m.reports[ri].fields.insert(fi + 1, deepcopy(m.reports[ri].fields[fi]))
            self.rebuild_tree(f"r{ri}f{fi + 1}")
        elif k == "report":
            r = deepcopy(m.reports[ri])
            r.rid = min(max(x.rid for x in m.reports) + 1, 255)
            m.reports.insert(ri + 1, r)
            self.rebuild_tree(f"r{ri + 1}")
        else:
            return
        self.refresh()

    def delete(self):
        k, ri, fi = self.sel()
        m = self.model
        if k == "field":
            del m.reports[ri].fields[fi]
            self.rebuild_tree(f"r{ri}")
        elif k == "report":
            del m.reports[ri]
            self.rebuild_tree("root")
        else:
            return
        self.refresh()

    def move(self, d):
        k, ri, fi = self.sel()
        m = self.model
        if k == "field":
            lst, i = m.reports[ri].fields, fi
        elif k == "report":
            lst, i = m.reports, ri
        else:
            return
        j = i + d
        if not 0 <= j < len(lst):
            return
        lst[i], lst[j] = lst[j], lst[i]
        self.rebuild_tree(f"r{ri}f{j}" if k == "field" else f"r{j}")
        self.refresh()

    # -- outputs ------------------------------------------------------------

    def schedule_refresh(self):
        if self._job is None:
            self._job = self.after(40, self.refresh)

    def _set_text(self, widget, lines):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        for text, tag in lines:
            widget.insert("end", text + "\n", tag)
        widget.configure(state="disabled")

    def refresh(self):
        if self._job is not None:
            self.after_cancel(self._job)
            self._job = None
        m = self.model
        items = build_items(m)
        lines, total = listing_lines(items)
        self._set_text(self.txt_list, lines)
        self.export_str = export_text(m, items)
        self.array_str = array_only(items)
        self._set_text(self.txt_exp, [(l, "") for l in self.export_str.rstrip("\n").split("\n")])

        self.lay_combo["values"] = [self.report_label(r) for r in m.reports]
        if m.reports:
            self._lay_i = min(self._lay_i, len(m.reports) - 1)
            self.lay_combo.current(self._lay_i)
        else:
            self.lay_combo.set("")
        self.draw_layout()

        ins, outs = ep_sizes(m)
        self.status.set(f"Descriptor {total} bytes | IN endpoint {ins} B | OUT endpoint {outs} B")
        probs = validate(m)
        self.issues.configure(state="normal")
        self.issues.delete("1.0", "end")
        if not probs:
            self.issues.insert("end", "No issues.", "ok")
        for level, text in probs:
            self.issues.insert("end", ("Error: " if level == "err" else "Warning: ") + text + "\n", level)
        self.issues.configure(state="disabled")

    def _lay_selected(self, _=None):
        self._lay_i = self.lay_combo.current()
        self._hl_fi = None
        self.draw_layout()

    def draw_layout(self):
        c = self.canvas
        c.delete("all")
        m = self.model
        if not m.reports:
            c.create_text(20, 20, anchor="nw", text="No reports.")
            return
        r = m.reports[min(self._lay_i, len(m.reports) - 1)]
        els, bits, fl = layout(m, r)
        nbytes = (bits + 7) // 8
        left, top, cw, rh = 70, 28, 52, 28
        for col in range(8):
            c.create_text(left + col * cw + cw / 2, top / 2, text=f"bit {7 - col}", fill="#555555",
                          font=("Segoe UI", 8))
        for b in range(nbytes):
            y = top + b * rh
            c.create_text(left - 8, y + rh / 2, text=f"buf[{b}]", anchor="e", font=("Consolas", 9))
            for col in range(8):
                c.create_rectangle(left + col * cw, y, left + (col + 1) * cw, y + rh,
                                   outline="#e0e0e0", fill="#fafafa")
        for k, e in enumerate(els):
            if e["kind"] == "id":
                color = "#cfcfcf"
            elif e["kind"] == "padding":
                color = "#ececec"
            else:
                color = PALETTE[e["fi"] % len(PALETTE)]
                if e["j"] % 2:
                    color = blend(color)
            hl = self._hl_fi is not None and e["fi"] == self._hl_fi
            tag = f"e{k}"
            tip = f"{e['label']}: {span_text(e['start'], e['n'])} ({e['n']} bit)"
            p, end, first = e["start"], e["start"] + e["n"], True
            while p < end:
                byte, lo = p // 8, p % 8
                nb = min(8 - lo, end - p)
                hi = lo + nb - 1
                x0, x1 = left + (7 - hi) * cw, left + (8 - lo) * cw
                y0 = top + byte * rh
                c.create_rectangle(x0, y0, x1, y0 + rh, fill=color, tags=tag,
                                   outline="#cc0000" if hl else "#666666", width=3 if hl else 1)
                label = e["label"] if first else "..."
                maxc = max(1, int((x1 - x0) / 6.5))
                if len(label) > maxc:
                    label = label[:max(1, maxc - 1)] + "\u2026"
                c.create_text((x0 + x1) / 2, y0 + rh / 2, text=label, tags=tag, font=("Segoe UI", 8))
                first = False
                p += nb
            c.tag_bind(tag, "<Enter>", lambda ev, t=tip: self.hint.set(t))
        c.configure(scrollregion=(0, 0, left + 8 * cw + 12, top + nbytes * rh + 12))

    # -- file operations ----------------------------------------------------

    def set_model(self, m):
        self.model = m
        self._lay_i = 0
        self._hl_fi = None
        self.rebuild_tree("root")
        self.refresh()

    def new_project(self):
        self.path = None
        self.set_model(Model())

    def preset_raw_dialog(self):
        n = simpledialog.askinteger(APP_TITLE, "Bytes per report (1..64):", initialvalue=64,
                                    minvalue=1, maxvalue=64, parent=self)
        if n:
            self.set_model(preset_raw(n))

    def open_project(self):
        fn = filedialog.askopenfilename(parent=self, title="Open project",
                                        filetypes=[("HID project", "*.json"), ("All files", "*.*")])
        if not fn:
            return
        try:
            with open(fn, "r", encoding="utf-8") as f:
                d = json.load(f)
            self.set_model(model_from_dict(d.get("model", d)))
            self.path = fn
        except Exception as e:
            messagebox.showerror(APP_TITLE, f"Could not open project:\n{e}", parent=self)

    def save_project(self):
        fn = filedialog.asksaveasfilename(parent=self, title="Save project", defaultextension=".json",
                                          initialfile="hid_descriptor.json",
                                          filetypes=[("HID project", "*.json")])
        if not fn:
            return
        with open(fn, "w", encoding="utf-8") as f:
            json.dump({"format": FORMAT_NAME, "version": 1, "model": model_to_dict(self.model)}, f, indent=2)
        self.path = fn
        self.status.set(f"Saved {fn}")

    def copy_text(self, text):
        self.clipboard_clear()
        self.clipboard_append(text)
        self.status.set("Copied to clipboard.")

    def save_export(self):
        fn = filedialog.asksaveasfilename(parent=self, title="Save C export", defaultextension=".h",
                                          initialfile="hid_report_desc.h",
                                          filetypes=[("C header", "*.h"), ("Text", "*.txt")])
        if fn:
            with open(fn, "w", encoding="utf-8", newline="\n") as f:
                f.write(self.export_str)
            self.status.set(f"Saved {fn}")

    def on_close(self):
        try:
            if self.state() == "normal":
                self.settings["geometry"] = self.geometry()
            with CONFIG_PATH.open("w", encoding="utf-8") as f:
                json.dump(self.settings, f, indent=2)
        except Exception:
            pass
        self.destroy()


def main():
    set_dpi_awareness()
    App().mainloop()


if __name__ == "__main__":
    main()