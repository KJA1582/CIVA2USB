#!/usr/bin/env python3
"""HID Descriptor Builder.

Assemble HID report descriptors (input, output and feature reports) in a GUI,
visualise the bit layout and export C code for the ST Custom HID class.
Usage names, types and requirements come from HID Usage Tables 1.7.
"""

import ctypes
import json
import os
import re
import sys
import time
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
DIRECTIONS = ("Input", "Output", "Feature")
MAIN_TAG = {"Input": 0x8, "Output": 0x9, "Feature": 0xB}

PAGES = {
    0x01: "Generic Desktop",
    0x02: "Simulation Controls",
    0x06: "Generic Device Controls",
    0x07: "Keyboard/Keypad",
    0x08: "LED",
    0x09: "Button",
    0x0A: "Ordinal",
    0x0C: "Consumer",
    0x0D: "Digitizers",
    0x14: "Auxiliary Display",
    0x84: "Power",
    0x85: "Battery System",
    0xFF00: "Vendor Defined",
}
PAGE_VALUES = [f"{n} (0x{p:04X})" for p, n in PAGES.items()]

# Usage name and usage type per page (HID Usage Tables 1.7).
# Only usages that this tool can build completely are listed.
USAGES = {
    0x01: {
        0x01: ("Pointer", "CP"), 0x02: ("Mouse", "CA"), 0x04: ("Joystick", "CA"),
        0x05: ("Gamepad", "CA"), 0x06: ("Keyboard", "CA"), 0x07: ("Keypad", "CA"),
        0x08: ("Multi-axis Controller", "CA"), 0x30: ("X", "DV"), 0x31: ("Y", "DV"),
        0x32: ("Z", "DV"), 0x33: ("Rx", "DV"), 0x34: ("Ry", "DV"), 0x35: ("Rz", "DV"),
        0x36: ("Slider", "DV"), 0x37: ("Dial", "DV"), 0x38: ("Wheel", "DV"),
        0x39: ("Hat Switch", "DV"), 0x3D: ("Start", "OOC"), 0x3E: ("Select", "OOC"),
        0x80: ("System Control", "CA"), 0x81: ("System Power Down", "OSC"),
        0x82: ("System Sleep", "OSC"), 0x83: ("System Wake Up", "OSC"),
        0x84: ("System Context Menu", "OSC"), 0x85: ("System Main Menu", "OSC"),
        0x86: ("System App Menu", "OSC"), 0x87: ("System Menu Help", "OSC"),
        0x88: ("System Menu Exit", "OSC"), 0x89: ("System Menu Select", "OSC"),
        0x8A: ("System Menu Right", "RTC"), 0x8B: ("System Menu Left", "RTC"),
        0x8C: ("System Menu Up", "RTC"), 0x8D: ("System Menu Down", "RTC"),
    },
    0x08: {
        0x01: ("Num Lock", "OOC"), 0x02: ("Caps Lock", "OOC"), 0x03: ("Scroll Lock", "OOC"),
        0x04: ("Compose", "OOC"), 0x05: ("Kana", "OOC"), 0x06: ("Power", "OOC"),
        0x07: ("Shift", "OOC"), 0x08: ("Do Not Disturb", "OOC"), 0x09: ("Mute", "OOC"),
        0x0A: ("Tone Enable", "OOC"), 0x0B: ("High Cut Filter", "OOC"),
        0x0C: ("Low Cut Filter", "OOC"), 0x0D: ("Equalizer Enable", "OOC"),
        0x0E: ("Sound Field On", "OOC"), 0x0F: ("Surround On", "OOC"), 0x10: ("Repeat", "OOC"),
        0x11: ("Stereo", "OOC"), 0x12: ("Sampling Rate Detect", "OOC"), 0x13: ("Spinning", "OOC"),
        0x14: ("CAV", "OOC"), 0x15: ("CLV", "OOC"), 0x16: ("Recording Format Detect", "OOC"),
        0x17: ("Off-Hook", "OOC"), 0x18: ("Ring", "OOC"), 0x19: ("Message Waiting", "OOC"),
        0x1A: ("Data Mode", "OOC"), 0x1B: ("Battery Operation", "OOC"),
        0x1C: ("Battery OK", "OOC"), 0x1D: ("Battery Low", "OOC"), 0x1E: ("Speaker", "OOC"),
        0x1F: ("Headset", "OOC"), 0x20: ("Hold", "OOC"), 0x21: ("Microphone", "OOC"),
        0x22: ("Coverage", "OOC"), 0x23: ("Night Mode", "OOC"), 0x24: ("Send Calls", "OOC"),
        0x25: ("Call Pickup", "OOC"), 0x26: ("Conference", "OOC"), 0x27: ("Stand-by", "OOC"),
        0x28: ("Camera On", "OOC"), 0x29: ("Camera Off", "OOC"), 0x2A: ("On-Line", "OOC"),
        0x2B: ("Off-Line", "OOC"), 0x2C: ("Busy", "OOC"), 0x2D: ("Ready", "OOC"),
        0x2E: ("Paper-Out", "OOC"), 0x2F: ("Paper-Jam", "OOC"), 0x30: ("Remote", "OOC"),
        0x31: ("Forward", "OOC"), 0x32: ("Reverse", "OOC"), 0x33: ("Stop", "OOC"),
        0x34: ("Rewind", "OOC"), 0x35: ("Fast Forward", "OOC"), 0x36: ("Play", "OOC"),
        0x37: ("Pause", "OOC"), 0x38: ("Record", "OOC"), 0x39: ("Error", "OOC"),
        0x3A: ("Usage Selected Indicator", "US"), 0x3B: ("Usage In Use Indicator", "US"),
        0x4B: ("Generic Indicator", "OOC"), 0x4C: ("System Suspend", "OOC"),
        0x4D: ("External Power Connected", "OOC"), 0x50: ("Good Status", "OOC"),
        0x51: ("Warning Status", "OOC"), 0x52: ("RGB LED", "CL"), 0x53: ("Red LED Channel", "DV"),
        0x54: ("Blue LED Channel", "DV"), 0x55: ("Green LED Channel", "DV"),
        0x56: ("LED Intensity", "DV"), 0x57: ("System Microphone Mute", "OOC"),
        0x60: ("Player Indicator", "NAry"), 0x61: ("Player 1", "Sel"), 0x62: ("Player 2", "Sel"),
        0x63: ("Player 3", "Sel"), 0x64: ("Player 4", "Sel"), 0x65: ("Player 5", "Sel"),
        0x66: ("Player 6", "Sel"), 0x67: ("Player 7", "Sel"), 0x68: ("Player 8", "Sel"),
    },
    0x0C: {
        0x30: ("Power", "OOC"), 0x32: ("Sleep", "OSC"), 0x40: ("Menu", "OOC"),
        0x41: ("Menu Pick", "OSC"), 0x42: ("Menu Up", "OSC"), 0x43: ("Menu Down", "OSC"),
        0x44: ("Menu Left", "OSC"), 0x45: ("Menu Right", "OSC"), 0x46: ("Menu Escape", "OSC"),
        0x47: ("Menu Value Increase", "OSC"), 0x48: ("Menu Value Decrease", "OSC"),
        0x6F: ("Display Brightness Increment", "RTC"),
        0x70: ("Display Brightness Decrement", "RTC"), 0xB0: ("Play", "OOC"),
        0xB1: ("Pause", "OOC"), 0xB2: ("Record", "OOC"), 0xB3: ("Fast Forward", "OOC"),
        0xB4: ("Rewind", "OOC"), 0xB5: ("Scan Next Track", "OSC"),
        0xB6: ("Scan Previous Track", "OSC"), 0xB7: ("Stop", "OSC"), 0xB8: ("Eject", "OSC"),
        0xCD: ("Play/Pause", "OSC"), 0xE2: ("Mute", "OOC"), 0xE9: ("Volume Increment", "RTC"),
        0xEA: ("Volume Decrement", "RTC"), 0x223: ("AC Home", "Sel"), 0x224: ("AC Back", "Sel"),
    },
    0x14: {
        0x01: ("Alphanumeric Display", "CA"), 0x02: ("Auxiliary Display", "CA"),
        0x20: ("Display Attributes Report", "CL"), 0x21: ("ASCII Character Set", "SF"),
        0x22: ("Data Read Back", "SF"), 0x24: ("Display Control Report", "CL"),
        0x25: ("Clear Display", "DF"), 0x26: ("Display Enable", "DF"),
        0x27: ("Screen Saver Delay", "SV/DV"), 0x28: ("Screen Saver Enable", "DF"),
        0x29: ("Vertical Scroll", "SF/DF"), 0x2A: ("Horizontal Scroll", "SF/DF"),
        0x2B: ("Character Report", "CL"), 0x2C: ("Display Data", "DV"),
        0x2D: ("Display Status", "NAry"), 0x2E: ("Stat Not Ready", "Sel"),
        0x2F: ("Stat Ready", "Sel"), 0x32: ("Cursor Position Report", "CL"), 0x33: ("Row", "DV"),
        0x34: ("Column", "DV"), 0x35: ("Rows", "SV"), 0x36: ("Columns", "SV"),
        0x38: ("Cursor Mode", "DF"), 0x39: ("Cursor Enable", "DF"), 0x3A: ("Cursor Blink", "DF"),
        0x42: ("Font 7-Segment", "SF"), 0x43: ("7-Segment Direct Map", "SF"),
        0x44: ("Font 14-Segment", "SF"), 0x45: ("14-Segment Direct Map", "SF"),
        0x46: ("Display Brightness", "DV"), 0x47: ("Display Contrast", "DV"),
        0x80: ("Bitmap Size X", "SV"), 0x81: ("Bitmap Size Y", "SV"),
        0x82: ("Max Blit Size", "SV"), 0x83: ("Bit Depth Format", "SV"),
        0x8A: ("Blit Report", "CL"), 0x8B: ("Blit Rectangle X1", "SV"),
        0x8C: ("Blit Rectangle Y1", "SV"), 0x8D: ("Blit Rectangle X2", "SV"),
        0x8E: ("Blit Rectangle Y2", "SV"), 0x8F: ("Blit Data", "Buffered Bytes"),
        0xCC: ("Display Data Extensions", "SF"),
    },
}

COLL_TYPES = {"CA", "CL", "CP", "US", "UM", "NAry"}
FLAG_TYPES = {"SF", "DF", "OOC", "MC", "OSC", "RTC"}

# Default field settings per usage.
FIELD_EXTRA = {
    (0x08, 0x56): dict(size=8, logic="manual", lmin=0, lmax=100),
    (0x14, 0x27): dict(size=16),
    (0x14, 0x2C): dict(size=8, count=8),
    (0x14, 0x80): dict(size=16),
    (0x14, 0x81): dict(size=16),
    (0x14, 0x82): dict(size=16),
    (0x14, 0x8B): dict(size=16),
    (0x14, 0x8C): dict(size=16),
    (0x14, 0x8D): dict(size=16),
    (0x14, 0x8E): dict(size=16),
    (0x14, 0x8F): dict(size=8, count=16),
}

# Requirements from the spec. Collection usage -> what it must contain.
REQ_COLL = {
    (0x08, 0x52): dict(leaves=[(0x08, 0x53), (0x08, 0x55), (0x08, 0x54)],
                       text="RGB LED shall contain a red, green and blue channel (11.7)"),
    (0x08, 0x60): dict(sel=(0x08, 0x61, 0x68), sel_min=2, sel_default=4,
                       text="Player Indicator shall contain two or more Player selectors (11.8)"),
    (0x14, 0x2D): dict(sel=(0x14, 0x2E, 0x2F), sel_min=2, sel_default=2,
                       text="Display Status needs a selector for each status (22.1.5)"),
}
# Application usage -> reports that must exist.
REQ_APP = {
    (0x14, 0x02): [
        dict(coll=(0x14, 0x20), dir="Feature", level="err",
             leaves=[(0x14, 0x80), (0x14, 0x81), (0x14, 0x83)],
             text="Auxiliary Display needs a Display Attributes Report (feature) "
                  "with Bitmap Size X, Y and Bit Depth Format (22.2.1)"),
        dict(coll=(0x14, 0x8A), dir="Output", level="err", leaves=[(0x14, 0x8F)],
             text="Auxiliary Display needs a Blit Report (output) with Blit Data (22.2.4)"),
    ],
    (0x14, 0x01): [
        dict(coll=(0x14, 0x2B), dir="Output", level="warn", leaves=[(0x14, 0x2C)],
             text="Alphanumeric Display should have a Character Report (output) with "
                  "Display Data (22.1.4). The spec does not force it, but nothing can be shown without it"),
    ],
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
# Usage helpers
# ---------------------------------------------------------------------------

def hx(v):
    if v <= 0xFF:
        return f"0x{v:02X}"
    if v <= 0xFFFF:
        return f"0x{v:04X}"
    return f"0x{v:08X}"


def usage_name(page, u):
    if page == 0x09:
        return "No Button" if u == 0 else f"Button {u}"
    if page == 0x0A:
        return f"Instance {u}"
    return USAGES.get(page, {}).get(u, ("", ""))[0]


def usage_type(page, u):
    return USAGES.get(page, {}).get(u, ("", ""))[1]


def is_coll_type(t):
    return t.split("/")[0] in COLL_TYPES


def usage_label(page, u):
    n = usage_name(page, u)
    return f"{hx(u)} {n}" if n else hx(u)


def usage_display(page, u):
    n = usage_name(page, u)
    return f"{n} ({hx(u)})" if n else hx(u)


def page_label(p):
    if p in PAGES:
        return f"{hx(p)} {PAGES[p]}"
    if p >= 0xFF00:
        return f"{hx(p)} Vendor Defined"
    return hx(p)


def page_display(p):
    if p in PAGES:
        return f"{PAGES[p]} (0x{p:04X})"
    if p >= 0xFF00:
        return f"Vendor Defined (0x{p:04X})"
    return f"0x{p:04X}"


def usage_values(page, want):
    """Dropdown entries. want: leaf, coll (report collection) or app (top level)."""
    if page in (0x09, 0x0A):
        if want != "leaf":
            return []
        label, top = ("Button", 32) if page == 0x09 else ("Instance", 16)
        return [f"{label} {i} (0x{i:02X})" for i in range(1, top + 1)]
    out = []
    for u, (n, t) in USAGES.get(page, {}).items():
        c = is_coll_type(t)
        is_app = t.split("/")[0] == "CA"
        if (want == "leaf" and not c) or (want == "app" and is_app) or (want == "coll" and c and not is_app):
            out.append(f"{n} ({hx(u)})")
    return out


def parse_int(text):
    t = str(text).strip()
    m = re.search(r"0[xX][0-9A-Fa-f]+", t)
    if m:
        return int(m.group(0), 16)
    return int(t, 10)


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
    const: bool = False
    buffered: bool = False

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
        return ((0x01 if self.const else 0) | (0x00 if self.array else 0x02)
                | (0x04 if self.relative else 0) | (0x100 if self.buffered else 0))


@dataclass
class Report:
    direction: str = "Input"    # Input | Output | Feature
    rid: int = 1
    name: str = ""
    fields: list = dc_field(default_factory=list)
    coll_page: int = 0          # 0 = no collection around the report
    coll_usage: int = 0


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


def default_field(page, u, name=None):
    """New field for a usage, using the defaults of its usage type."""
    nm, ty = USAGES.get(page, {}).get(u, ("", ""))
    t0 = ty.split("/")[0]
    f = Field(name=name or nm or f"Usage {hx(u)}", usage_page=page, usage=u)
    apply_type_defaults(f)
    for k, v in FIELD_EXTRA.get((page, u), {}).items():
        setattr(f, k, v)
    return f


def apply_type_defaults(f):
    t0 = usage_type(f.usage_page, f.usage_min if f.range_mode else f.usage).split("/")[0]
    if t0 in FLAG_TYPES:
        f.size = 1
    f.const = t0 in ("SV", "SF")
    f.buffered = t0 == "Buffered Bytes"
    if t0 == "Buffered Bytes":
        f.size = 8
        f.count = max(f.count, 16)
    if t0 in ("SV", "DV") and f.size == 1:
        f.size = 8
    if f.logic == "manual" and t0 in FLAG_TYPES:
        f.logic = "unsigned"


def preset_raw(n):
    m = Model(title="Raw vendor data", use_ids=False)
    m.reports.append(Report("Input", 1, "To host", [Field("Data in", usage=1, size=8, count=n)]))
    m.reports.append(Report("Output", 1, "From host", [Field("Data out", usage=2, size=8, count=n)]))
    return m


def preset_cdu():
    """CDU interface. One report per data source. The display and label 001 reports mirror the ARINC
    words, so the firmware can assemble or split a word with a single report.
    Usage = report ID * 0x10 + n on the vendor page."""
    V = 0xFF00

    def rng(name, lo, n, page=V, **kw):
        return Field(name, usage_page=page, range_mode=True, usage_min=lo, usage_max=lo + n - 1,
                     size=1, count=n, **kw)

    def one(name, u, size, **kw):
        return Field(name, usage_page=V, usage=u, size=size, count=1, **kw)

    pad = lambda n: Field("Pad", kind="padding", size=1, count=n)

    def left(ids):
        return [Field("Digits 5..1 (nibble 0 = digit 5)", usage_page=V, usage=ids + 1, size=4, count=5),
                pad(2), rng("NORTH SOUTH", ids + 2, 2)]

    def right(ids):
        return [Field("Digits 6..2 (nibble 0 = digit 6)", usage_page=V, usage=ids + 1, size=4, count=5),
                one("Digit 1 (0 1 8 blank)", ids + 2, 2), rng("EAST WEST", ids + 3, 2)]

    m = Model(title="CDU interface", use_ids=True)
    m.reports += [
        Report("Input", 1, "CDU status", [
            Field("Keypad 0-9 and TEST key (ARINC) (Button 1..11)", usage_page=0x09, range_mode=True,
                  usage_min=1, usage_max=11, size=1, count=11),
            rng("HOLD REMOTE WPT_CHG AUTO_MAN (Button 12..15)", 12, 4, page=0x09),
            pad(1),
            one("WPT SEL (0-9)", 0x15, 4, logic="manual", lmin=0, lmax=9),
            one("DATA SEL (0-7)", 0x16, 3),
        ]),
        Report("Input", 2, "ARINC label 004 left insert display", left(0x20)),
        Report("Input", 3, "ARINC label 002 right insert display", right(0x30)),
        Report("Input", 4, "Board switches", [
            one("TEST switch (28 V line)", 0x41, 1),
            one("MSU position (0 OFF .. 4 ATT, 5-7 invalid)", 0x42, 3),
        ]),
        Report("Input", 5, "Fan status", [one("Fan RPM", 0x51, 16)]),
        Report("Output", 6, "ARINC label 001", [
            rng("REMOTE BLOCK_INSERT_IN_POS EXIT_INSERT HOLD INSERT ALERT", 0x61, 6),
            pad(2),
            one("TO digit", 0x67, 4),
            one("FROM digit", 0x68, 4),
        ]),
        Report("Output", 7, "ARINC label 004 left display", left(0x70)),
        Report("Output", 8, "ARINC label 002 right display", right(0x80)),
        Report("Output", 9, "Board outputs", [
            rng("BAT1 BAT2 WARN READY_NAV", 0x91, 4),
            one("PS_ON", 0x95, 1),
            pad(3),
            one("Backlight", 0x96, 8),
            one("Fan PWM (0-100 %)", 0x97, 8, logic="manual", lmin=0, lmax=100),
        ]),
        Report("Feature", 10, "System", [one("Enter bootloader", 0xA1, 1)]),
    ]
    return m


# ---------------------------------------------------------------------------
# Descriptor generation
# ---------------------------------------------------------------------------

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
    t = ["Const" if f & 1 else "Data", "Var" if f & 2 else "Array", "Rel" if f & 4 else "Abs"]
    if f & 0x100:
        t.append("Buffered")
    return ",".join(t)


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
    """Interrupt IN size, interrupt OUT size and the largest host-to-device report (SET_REPORT buffer)."""
    ins = [report_bytes(m, r) for r in m.reports if r.direction == "Input"]
    outs = [report_bytes(m, r) for r in m.reports if r.direction == "Output"]
    feats = [report_bytes(m, r) for r in m.reports if r.direction == "Feature"]
    return max(ins, default=0), max(outs, default=0), max(outs + feats, default=0)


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
        wrapped = r.coll_page != 0
        if wrapped:
            set_page(r.coll_page)
            add(short(0x0, LOCAL, enc_u(r.coll_usage)), f"Usage ({usage_label(r.coll_page, r.coll_usage)})")
            physical = usage_type(r.coll_page, r.coll_usage).split("/")[0] == "CP"
            add(short(0xA, MAIN, b"\x00" if physical else b"\x02"),
                "Collection (Physical)" if physical else "Collection (Logical)")
            depth[0] = 2
        if m.use_ids:
            glob("rid", 0x8, enc_u(r.rid), f"Report ID ({r.rid})", r.rid)
        for f in fl:
            if f.kind == "padding":
                note(f"{f.name} ({f.size * f.count} bit)")
                glob("lmin", 0x1, enc_s(0), "Logical Minimum (0)", 0)
                glob("lmax", 0x2, enc_s(0), "Logical Maximum (0)", 0)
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
            payload = bytes([fb]) if fb < 0x100 else fb.to_bytes(2, "little")
            add(short(MAIN_TAG[r.direction], MAIN, payload), f"{r.direction} ({flag_text(fb)})")
        if wrapped:
            depth[0] = 1
            add(short(0xC, MAIN), "End Collection")
    depth[0] = 0
    add(short(0xC, MAIN), "End Collection")
    return items


# ---------------------------------------------------------------------------
# Validation and requirements
# ---------------------------------------------------------------------------

def next_rid(m):
    return min(max([r.rid for r in m.reports], default=0) + 1, 255)


def covered(r):
    """Set of (page, usage) used by the data fields of a report."""
    out = set()
    for f in r.fields:
        if f.kind != "data":
            continue
        if f.range_mode:
            for u in range(f.usage_min, min(f.usage_max, f.usage_min + 2000) + 1):
                out.add((f.usage_page, u))
        else:
            out.add((f.usage_page, f.usage))
    return out


def label_of(m, r):
    idp = f" {r.rid}" if m.use_ids else ""
    return f"{r.direction}{idp}" + (f" '{r.name}'" if r.name else "")


def validate(m):
    """Return list of (level, text, fix). fix is None or a callable that repairs the model."""
    out = []

    def err(t, fix=None):
        out.append(("err", t, fix))

    def warn(t, fix=None):
        out.append(("warn", t, fix))

    if not m.reports:
        warn("No reports defined.")
    if not (0 <= m.page <= 0xFFFF and 0 <= m.usage <= 0xFFFF):
        err("Collection usage page or usage out of range.")
    tt = usage_type(m.page, m.usage)
    if tt and tt.split("/")[0] != "CA":
        err(f"Top level usage {usage_label(m.page, m.usage)} is not an application collection usage.")

    for d in DIRECTIONS:
        rs = [r for r in m.reports if r.direction == d]
        if not m.use_ids and len(rs) > 1:
            err(f"More than one {d} report requires report IDs.")
        if m.use_ids:
            ids = [r.rid for r in rs]
            for r in rs:
                if not 1 <= r.rid <= 255:
                    err(f"{d} report ID {r.rid} outside 1..255.")
            if len(set(ids)) != len(ids):
                err(f"Duplicate {d} report IDs.")

    # Application level requirements
    for need in REQ_APP.get((m.page, m.usage), []):
        cp, cu = need["coll"]
        hit = [r for r in m.reports if r.direction == need["dir"] and (r.coll_page, r.coll_usage) == need["coll"]]
        add_out = err if need["level"] == "err" else warn
        if not hit:
            add_out(need["text"] + ". Missing.", lambda n=need: fix_app_need(m, n, n["leaves"]))
        else:
            cov = set().union(*(covered(r) for r in hit))
            miss = [(p, u) for p, u in need["leaves"] if (p, u) not in cov]
            if miss:
                names = ", ".join(usage_name(p, u) for p, u in miss)
                add_out(f"{usage_name(cp, cu)} is missing: {names}.", lambda n=need, mi=miss: fix_app_need(m, n, mi))

    for r in m.reports:
        tag = label_of(m, r)
        els, bits, fl = layout(m, r)
        nb = (bits + 7) // 8
        if r.direction != "Feature" and nb > MAX_EP_BYTES:
            err(f"{tag}: {nb} bytes exceeds the {MAX_EP_BYTES} byte FS endpoint.")
        if not r.fields:
            warn(f"{tag}: report has no fields.")
        if not m.autopad and sum(f.size * f.count for f in r.fields) % 8:
            warn(f"{tag}: not byte aligned, add padding.")

        # Report collection
        if r.coll_page:
            ct = usage_type(r.coll_page, r.coll_usage)
            if ct and not is_coll_type(ct):
                err(f"{tag}: {usage_name(r.coll_page, r.coll_usage)} is not a collection usage.")
            elif ct.split("/")[0] == "CA":
                err(f"{tag}: application collection usage {usage_name(r.coll_page, r.coll_usage)} "
                    f"cannot wrap a report.")
            need = REQ_COLL.get((r.coll_page, r.coll_usage))
            if need:
                cov = covered(r)
                if "leaves" in need:
                    miss = [(p, u) for p, u in need["leaves"] if (p, u) not in cov]
                    if miss:
                        names = ", ".join(usage_name(p, u) for p, u in miss)
                        err(f"{tag}: {need['text']}. Missing: {names}.",
                            lambda rr=r, mi=miss: [rr.fields.append(default_field(p, u)) for p, u in mi])
                if "sel" in need:
                    page, lo, hi = need["sel"]
                    have = [u for p, u in cov if p == page and lo <= u <= hi]
                    if len(have) < need["sel_min"]:
                        fix = None
                        if not have:
                            fix = lambda rr=r, nd=need: rr.fields.append(selector_field(rr, nd))
                        err(f"{tag}: {need['text']}.", fix)

        for f in r.fields:
            if not 1 <= f.size <= 32 or f.count < 1:
                err(f"{tag}/{f.name}: size 1..32 and count >= 1 required.")
                continue
            if f.kind != "data":
                continue
            if not 0 <= f.usage_page <= 0xFFFF:
                err(f"{tag}/{f.name}: usage page out of range.")
            if f.range_mode:
                if not 0 <= f.usage_min <= f.usage_max <= 0xFFFF:
                    err(f"{tag}/{f.name}: usage range invalid.")
            elif not 0 <= f.usage <= 0xFFFF:
                err(f"{tag}/{f.name}: usage out of range.")
            lo, hi = f.logical()
            if lo > hi:
                err(f"{tag}/{f.name}: logical min > max.")
            elif f.logic == "manual":
                fits = hi < (1 << f.size) if lo >= 0 else (
                    lo >= -(1 << (f.size - 1)) and hi < (1 << (f.size - 1)))
                if not fits:
                    warn(f"{tag}/{f.name}: logical range does not fit {f.size} bit.")
            for e in (e for e in els if e["fi"] == fl.index(f) and e["kind"] == "data"):
                if e["n"] > 1 and (e["start"] % 8 + e["n"] > 8 if e["n"] < 8 else e["start"] % 8):
                    warn(f"{tag}/{f.name}: crosses a byte boundary, add padding before it.")
                    break
            if f.range_mode and not f.array and f.usage_max - f.usage_min + 1 != f.count:
                warn(f"{tag}/{f.name}: usage range size differs from count.")
            # usage type checks
            u0 = f.usage_min if f.range_mode else f.usage
            ty = usage_type(f.usage_page, u0)
            t0 = ty.split("/")[0]
            if ty and is_coll_type(ty):
                err(f"{tag}/{f.name}: {usage_name(f.usage_page, u0)} is a collection usage ({ty}). "
                    f"Use it as report collection.")
            elif "/" not in ty:
                if t0 in ("SV", "SF") and not f.const:
                    warn(f"{tag}/{f.name}: {t0} usage should be a constant field.")
                if t0 in ("DV", "DF") and f.const:
                    warn(f"{tag}/{f.name}: {t0} usage should not be constant.")
                if t0 in FLAG_TYPES and f.size != 1:
                    warn(f"{tag}/{f.name}: {t0} usage is a single bit flag.")
                if t0 == "Buffered Bytes" and not (f.buffered and f.size == 8):
                    warn(f"{tag}/{f.name}: Buffered Bytes usage needs the buffered flag and 8 bit size.")
    return out


def fix_app_need(m, need, missing):
    hit = [r for r in m.reports if r.direction == need["dir"] and (r.coll_page, r.coll_usage) == need["coll"]]
    if hit:
        r = hit[0]
    else:
        r = Report(need["dir"], next_rid(m), usage_name(*need["coll"]), [])
        r.coll_page, r.coll_usage = need["coll"]
        m.reports.append(r)
    for p, u in missing:
        r.fields.append(default_field(p, u))


def selector_field(r, need):
    page, lo, hi = need["sel"]
    k = need["sel_default"]
    return Field(name=f"{usage_name(r.coll_page, r.coll_usage)} selectors", usage_page=page,
                 range_mode=True, usage_min=lo, usage_max=lo + k - 1, size=8, count=1,
                 logic="manual", lmin=1, lmax=k, array=True)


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
    ins, outs, setbuf = ep_sizes(m)
    ins, outs, setbuf = max(ins, 1), max(outs, 1), max(setbuf, 1)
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
        f"#define USBD_CUSTOMHID_OUTREPORT_BUF_SIZE  {setbuf}",
        f"#define CUSTOM_HID_EPIN_SIZE               {ins}",
        f"#define CUSTOM_HID_EPOUT_SIZE              {outs}",
    ]
    if any(r.direction == "Feature" for r in m.reports):
        lines += [
            "/* Feature reports use the control endpoint. OUTREPORT_BUF_SIZE above covers the largest",
            " * SET_REPORT. For GET_REPORT define USBD_CUSTOMHID_CTRL_REQ_GET_REPORT_ENABLED and add",
            " * the GetReport callback to USBD_CUSTOM_HID_ItfTypeDef. */",
        ]
    lines += [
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
        try:
            if ICON_PATH.exists():
                self.iconbitmap(default=str(ICON_PATH))
        except Exception:
            pass
        self.minsize(1000, 640)
        self.settings = load_settings()
        try:
            self.geometry(self.settings.get("geometry", "1300x860"))
        except tk.TclError:
            self.geometry("1300x860")

        self.model = preset_cdu()
        self.path = None
        self._loading = False
        self._job = None
        self._lay_i = 0
        self._hl_fi = None
        self._fixes = []
        self._undo, self._redo = [], []
        self._cur = self._dump()
        self._saved = self._cur
        self._last_key, self._last_t = None, 0.0

        self._build_vars()
        self._build_menu()
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.rebuild_tree("root")
        self.refresh()
        self._update_title()

    # -- history, dirty state ----------------------------------------------

    def _dump(self):
        return json.dumps(model_to_dict(self.model), sort_keys=True)

    @property
    def dirty(self):
        return self._cur != self._saved

    def _update_title(self):
        name = Path(self.path).name if self.path else "Untitled"
        self.title(f"{'*' if self.dirty else ''}{name} - {APP_TITLE}")

    def _commit(self, key=None):
        """Record the current model as a new history state. Edits with the same key within 1 s are merged."""
        new = self._dump()
        if new == self._cur:
            return
        now = time.monotonic()
        merge = key is not None and key == self._last_key and now - self._last_t < 1.0
        if not merge:
            self._undo.append(self._cur)
            del self._undo[:-200]
        self._redo.clear()
        self._cur = new
        self._last_key, self._last_t = key, now
        self._update_title()

    def _reset_history(self):
        self._undo.clear()
        self._redo.clear()
        self._cur = self._dump()
        self._saved = self._cur
        self._last_key = None
        self._update_title()

    def _restore(self, state):
        sel = self.tree.selection()
        self.model = model_from_dict(json.loads(state))
        self._cur = state
        self._last_key = None
        self.rebuild_tree(sel[0] if sel else "root")
        self.refresh()
        self._update_title()

    def undo(self, _=None):
        if self._undo:
            self._redo.append(self._cur)
            self._restore(self._undo.pop())
        return "break"

    def redo(self, _=None):
        if self._redo:
            self._undo.append(self._cur)
            self._restore(self._redo.pop())
        return "break"

    # -- construction -------------------------------------------------------

    def _build_vars(self):
        S, B = tk.StringVar, tk.BooleanVar
        self.v_title, self.v_dpage, self.v_dusage = S(), S(), S()
        self.v_ids, self.v_autopad = B(), B()
        self.v_dir, self.v_rid, self.v_rname, self.v_rinfo = S(), S(), S(), S()
        self.v_cpage, self.v_cusage = S(), S()
        self.v_fname, self.v_kind, self.v_fpage = S(), S(), S()
        self.v_range, self.v_usage, self.v_umin, self.v_umax = B(), S(), S(), S()
        self.v_size, self.v_count, self.v_logic = S(), S(), S()
        self.v_lmin, self.v_lmax = S(), S()
        self.v_array, self.v_rel, self.v_finfo = S(), S(), S()
        self.v_const, self.v_buf = B(), B()
        self.status = S()
        self.hint = S(value="Hover a field in the layout for details.")
        for v in (self.v_title, self.v_dpage, self.v_dusage, self.v_ids, self.v_autopad,
                  self.v_dir, self.v_rid, self.v_rname, self.v_cpage, self.v_cusage,
                  self.v_fname, self.v_kind, self.v_fpage, self.v_range, self.v_usage,
                  self.v_umin, self.v_umax, self.v_size, self.v_count, self.v_logic,
                  self.v_lmin, self.v_lmax, self.v_array, self.v_rel, self.v_const, self.v_buf):
            v.trace_add("write", self._edited)

    def _build_menu(self):
        mb = tk.Menu(self)
        fm = tk.Menu(mb, tearoff=False)
        fm.add_command(label="New (empty)", accelerator="Ctrl+N", command=self.new_project)
        fm.add_command(label="Open project...", accelerator="Ctrl+O", command=self.open_project)
        fm.add_command(label="Save", accelerator="Ctrl+S", command=self.save_project)
        fm.add_command(label="Save as...", accelerator="Ctrl+Shift+S", command=self.save_project_as)
        fm.add_separator()
        fm.add_command(label="Exit", command=self.on_close)
        mb.add_cascade(label="File", menu=fm)
        em = tk.Menu(mb, tearoff=False)
        em.add_command(label="Undo", accelerator="Ctrl+Z", command=self.undo)
        em.add_command(label="Redo", accelerator="Ctrl+Y", command=self.redo)
        mb.add_cascade(label="Edit", menu=em)
        pm = tk.Menu(mb, tearoff=False)
        pm.add_command(label="Raw vendor IN/OUT...", command=self.preset_raw_dialog)
        pm.add_command(label="CDU interface starter", command=lambda: self.replace_model(preset_cdu()))
        mb.add_cascade(label="Presets", menu=pm)
        self.config(menu=mb)
        self.bind_all("<Control-z>", self.undo)
        self.bind_all("<Control-y>", self.redo)
        self.bind_all("<Control-Z>", self.redo)
        self.bind_all("<Control-s>", lambda e: self.save_project())
        self.bind_all("<Control-S>", lambda e: self.save_project_as())
        self.bind_all("<Control-o>", lambda e: self.open_project())
        self.bind_all("<Control-n>", lambda e: self.new_project())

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
            ("+ Feature report", lambda: self.add_report("Feature")),
            ("+ Field", lambda: self.add_field("data")),
            ("+ Padding", lambda: self.add_field("padding")),
            ("Duplicate", self.duplicate),
            ("Delete", self.delete),
            ("Move up", lambda: self.move(-1)),
            ("Move down", lambda: self.move(1)),
        ]
        for i, (t, c) in enumerate(buttons):
            ttk.Button(bf, text=t, command=c).grid(row=i // 3, column=i % 3, sticky="ew", padx=2, pady=2)
            bf.columnconfigure(i % 3, weight=1)

        self.props = ttk.LabelFrame(left, text="Properties", padding=8)
        self.props.grid(row=2, column=0, sticky="ew")
        self.props.columnconfigure(0, weight=1)
        self.props.rowconfigure(0, weight=1)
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

        rf = ttk.LabelFrame(right, text="Checks and requirements (double-click to fix)", padding=4)
        rf.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        rf.columnconfigure(0, weight=1)
        self.lst = tk.Listbox(rf, height=5, activestyle="none", font=("Segoe UI", 9))
        ls = ttk.Scrollbar(rf, orient="vertical", command=self.lst.yview)
        self.lst.configure(yscrollcommand=ls.set)
        self.lst.grid(row=0, column=0, sticky="ew")
        ls.grid(row=0, column=1, sticky="ns")
        self.lst.bind("<Double-Button-1>", lambda e: self.fix_selected())
        bb = ttk.Frame(rf)
        bb.grid(row=0, column=2, sticky="n", padx=(6, 0))
        ttk.Button(bb, text="Fix selected", command=self.fix_selected).pack(fill="x", pady=1)
        ttk.Button(bb, text="Fix all", command=self.fix_all).pack(fill="x", pady=1)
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
        f.grid(row=0, column=0, sticky="nsew")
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
        self._combo(f, 0, "Direction", self.v_dir, DIRECTIONS)
        self.e_rid = self._entry(f, 1, "Report ID", self.v_rid)
        self._entry(f, 2, "Name", self.v_rname)
        self._combo(f, 3, "Collection page", self.v_cpage, ["(none)"] + PAGE_VALUES, readonly=False)
        self.cb_cusage = self._combo(f, 4, "Collection usage", self.v_cusage, [], readonly=False)
        ttk.Label(f, textvariable=self.v_rinfo, foreground="#555555").grid(row=5, column=0, columnspan=2, sticky="w")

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
        w["const"] = ttk.Checkbutton(f, text="Constant", variable=self.v_const)
        w["const"].grid(row=14, column=0, sticky="w")
        w["buf"] = ttk.Checkbutton(f, text="Buffered bytes", variable=self.v_buf)
        w["buf"].grid(row=14, column=1, sticky="w")
        w["defaults"] = ttk.Button(f, text="Apply usage type defaults", command=self.apply_defaults)
        w["defaults"].grid(row=15, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        ttk.Label(f, textvariable=self.v_finfo, foreground="#555555").grid(row=16, column=0, columnspan=2, sticky="w")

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
            frame = {"root": self.frm_dev, "report": self.frm_rep, "field": self.frm_fld}[kind]
            if kind == "root":
                self.v_title.set(m.title)
                self.v_dpage.set(page_display(m.page))
                self.v_dusage.set(usage_display(m.page, m.usage))
                self.cb_dusage["values"] = usage_values(m.page, "app")
                self.v_ids.set(m.use_ids)
                self.v_autopad.set(m.autopad)
            elif kind == "report":
                r = m.reports[ri]
                self.v_dir.set(r.direction)
                self.v_rid.set(str(r.rid))
                self.v_rname.set(r.name)
                self.v_cpage.set(page_display(r.coll_page) if r.coll_page else "(none)")
                self.v_cusage.set(usage_display(r.coll_page, r.coll_usage) if r.coll_page else "")
                self.cb_cusage["values"] = usage_values(r.coll_page, "coll") if r.coll_page else []
                self.e_rid.configure(state="normal" if m.use_ids else "disabled")
            else:
                f = m.reports[ri].fields[fi]
                self.v_fname.set(f.name)
                self.v_kind.set(f.kind)
                self.v_fpage.set(page_display(f.usage_page))
                self.v_range.set(f.range_mode)
                self.v_usage.set(usage_display(f.usage_page, f.usage))
                self.v_umin.set(usage_display(f.usage_page, f.usage_min))
                self.v_umax.set(usage_display(f.usage_page, f.usage_max))
                self._usage_lists(f)
                self.v_size.set(str(f.size))
                self.v_count.set(str(f.count))
                self.v_logic.set(f.logic)
                self.v_array.set("Array" if f.array else "Variable")
                self.v_rel.set("Relative" if f.relative else "Absolute")
                self.v_const.set(f.const)
                self.v_buf.set(f.buffered)
                self._sync_logic(f)
                self._field_states(f)
            frame.tkraise()
        finally:
            self._loading = False
        self._update_info()

    def _usage_lists(self, f):
        vals = usage_values(f.usage_page, "leaf")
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
        st(self.w["const"], data)
        st(self.w["buf"], data)
        st(self.w["defaults"], data)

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
            self.cb_dusage["values"] = usage_values(m.page, "app")
        elif kind == "report":
            r = m.reports[ri]
            r.direction = self.v_dir.get() or r.direction
            r.name = self.v_rname.get()
            v = self._num(self.v_rid, 0, 255)
            if v is not None:
                r.rid = v
            ctext = self.v_cpage.get().strip()
            if not ctext or ctext.startswith("(none)"):
                r.coll_page, r.coll_usage = 0, 0
                self.cb_cusage["values"] = []
            else:
                v = self._num(self.v_cpage, 1, 0xFFFF)
                if v is not None:
                    r.coll_page = v
                    self.cb_cusage["values"] = usage_values(v, "coll")
                v = self._num(self.v_cusage, 0, 0xFFFF)
                if v is not None:
                    r.coll_usage = v
        else:
            f = m.reports[ri].fields[fi]
            f.name = self.v_fname.get()
            f.kind = self.v_kind.get() or f.kind
            f.range_mode = self.v_range.get()
            f.logic = self.v_logic.get() or f.logic
            f.array = self.v_array.get() == "Array"
            f.relative = self.v_rel.get() == "Relative"
            f.const = self.v_const.get()
            f.buffered = self.v_buf.get()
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
        self.update_labels()
        self._update_info()
        self._commit((kind, ri, fi))
        self.schedule_refresh()

    def apply_defaults(self):
        kind, ri, fi = self.sel()
        if kind != "field":
            return
        apply_type_defaults(self.model.reports[ri].fields[fi])
        self._commit()
        self.rebuild_tree(f"r{ri}f{fi}")
        self.refresh()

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

    def _changed(self, select):
        self._commit()
        self.rebuild_tree(select)
        self.refresh()

    def add_report(self, direction):
        m = self.model
        m.reports.append(Report(direction, next_rid(m), "", []))
        self._changed(f"r{len(m.reports) - 1}")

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
        self._changed(f"r{ri}f{pos}")

    def duplicate(self):
        k, ri, fi = self.sel()
        m = self.model
        if k == "field":
            m.reports[ri].fields.insert(fi + 1, deepcopy(m.reports[ri].fields[fi]))
            self._changed(f"r{ri}f{fi + 1}")
        elif k == "report":
            r = deepcopy(m.reports[ri])
            r.rid = next_rid(m)
            m.reports.insert(ri + 1, r)
            self._changed(f"r{ri + 1}")

    def delete(self):
        k, ri, fi = self.sel()
        m = self.model
        if k == "field":
            lst = m.reports[ri].fields
            del lst[fi]
            nxt = f"r{ri}f{fi}" if fi < len(lst) else (f"r{ri}f{len(lst) - 1}" if lst else f"r{ri}")
        elif k == "report":
            del m.reports[ri]
            n = len(m.reports)
            nxt = f"r{ri}" if ri < n else (f"r{n - 1}" if n else "root")
        else:
            return
        self._changed(nxt)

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
        self._changed(f"r{ri}f{j}" if k == "field" else f"r{j}")

    # -- requirements -------------------------------------------------------

    def fix_selected(self):
        sel = self.lst.curselection()
        if not sel or self._fixes[sel[0]] is None:
            return
        self._fixes[sel[0]]()
        self._after_fix()

    def fix_all(self):
        done = False
        for _ in range(5):
            fixes = [f for f in self._fixes if f is not None]
            if not fixes:
                break
            fixes[0]()
            done = True
            self._fixes = [f for _, _, f in validate(self.model)]
        if done:
            self._after_fix()

    def _after_fix(self):
        sel = self.tree.selection()
        self._commit()
        self.rebuild_tree(sel[0] if sel else "root")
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

        ins, outs, _ = ep_sizes(m)
        self.status.set(f"Descriptor {total} bytes | IN endpoint {ins} B | OUT endpoint {outs} B")
        probs = validate(m)
        self._fixes = [p[2] for p in probs]
        self.lst.delete(0, "end")
        if not probs:
            self.lst.insert("end", "No issues.")
            self.lst.itemconfig(0, foreground="#1b7f2a")
        for i, (level, text, fix) in enumerate(probs):
            tag = ("Error: " if level == "err" else "Warning: ")
            self.lst.insert("end", ("[fix] " if fix else "") + tag + text)
            self.lst.itemconfig(i, foreground="#b00020" if level == "err" else "#a05a00")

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

    def replace_model(self, m):
        """Replace the whole model as an undoable edit."""
        self.model = m
        self._lay_i = 0
        self._hl_fi = None
        self._commit()
        self.rebuild_tree("root")
        self.refresh()

    def confirm_discard(self):
        if not self.dirty:
            return True
        name = Path(self.path).name if self.path else "Untitled"
        ans = messagebox.askyesnocancel(APP_TITLE, f"Save changes to {name}?", parent=self)
        if ans is None:
            return False
        return self.save_project() if ans else True

    def new_project(self):
        if not self.confirm_discard():
            return
        self.path = None
        self.model = Model()
        self._lay_i = 0
        self._reset_history()
        self.rebuild_tree("root")
        self.refresh()

    def preset_raw_dialog(self):
        n = simpledialog.askinteger(APP_TITLE, "Bytes per report (1..64):", initialvalue=64,
                                    minvalue=1, maxvalue=64, parent=self)
        if n:
            self.replace_model(preset_raw(n))

    def read_file(self, fn):
        with open(fn, "r", encoding="utf-8") as f:
            d = json.load(f)
        self.model = model_from_dict(d.get("model", d))
        self.path = fn
        self._lay_i = 0
        self._reset_history()
        self.rebuild_tree("root")
        self.refresh()

    def open_project(self):
        if not self.confirm_discard():
            return
        fn = filedialog.askopenfilename(parent=self, title="Open project",
                                        filetypes=[("HID project", "*.json"), ("All files", "*.*")])
        if not fn:
            return
        try:
            self.read_file(fn)
        except Exception as e:
            messagebox.showerror(APP_TITLE, f"Could not open project:\n{e}", parent=self)

    def write_file(self, fn):
        with open(fn, "w", encoding="utf-8") as f:
            json.dump({"format": FORMAT_NAME, "version": 2, "model": model_to_dict(self.model)}, f, indent=2)
        self.path = fn
        self._saved = self._cur
        self._update_title()
        self.status.set(f"Saved {fn}")

    def save_project(self):
        """Save to the current file. Returns True when saved."""
        if not self.path:
            return self.save_project_as()
        try:
            self.write_file(self.path)
        except Exception as e:
            messagebox.showerror(APP_TITLE, f"Could not save project:\n{e}", parent=self)
            return False
        return True

    def save_project_as(self):
        fn = filedialog.asksaveasfilename(parent=self, title="Save project as", defaultextension=".json",
                                          initialfile=Path(self.path).name if self.path else "hid_descriptor.json",
                                          filetypes=[("HID project", "*.json")])
        if not fn:
            return False
        try:
            self.write_file(fn)
        except Exception as e:
            messagebox.showerror(APP_TITLE, f"Could not save project:\n{e}", parent=self)
            return False
        return True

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
        if not self.confirm_discard():
            return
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