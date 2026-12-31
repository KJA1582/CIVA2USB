#!/usr/bin/env python3
"""
PeakTech P1375 ARINC-561 rolling recorder - v7

Key fix for P1375 V2.2.0:
The SCPI SAMPLERATE field is stale / unreliable at slow timebases.
This version DOES NOT use it for timing.

Instead, it infers the real acquisition sample rate from CH1:
    sample_rate ~= median_samples_per_clock * known_ARINC_clock_rate

Observed bus clock from earlier captures:
    ~11.47 kHz (87.2 us/bit)

CH1 = CLOCK
CH2 = DATA
CH3 = SYNC

Workflow:
  1) Configure long memory and chosen timebase.
  2) RUN continuously. No waveform downloads while testing.
  3) Generate INSERT/events.
  4) Press ENTER to freeze.
  5) Download one frozen deep-memory record.
  6) Infer actual sample rate from CH1.
  7) Decode every SYNC-high ~32-clock word.

Install:
    py -m pip install pyusb libusb-package numpy

Recommended first run:
    py p1375_arinc561_rolling_v3.py --timebase 1s --debug --debug-phases --save-raw --once

Try slower timebases if the scope front panel still shows a high sample rate:
    --timebase 2s
    --timebase 5s
    --timebase 10s

The program will report the inferred true sample rate and effective history.
"""

import argparse
import csv
import json
import struct
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import usb.core
import usb.util

try:
    import libusb_package
except ImportError:
    libusb_package = None

VID = 0x5345
PID = 0x1234
EP_OUT = 0x03
EP_IN = 0x81


def get_backend():
    if libusb_package is not None:
        try:
            return libusb_package.get_libusb1_backend()
        except Exception:
            pass
    return None


class Scope:
    def __init__(self, timeout_ms=15000):
        self.timeout_ms = timeout_ms
        self.dev = usb.core.find(
            idVendor=VID,
            idProduct=PID,
            backend=get_backend(),
        )
        if self.dev is None:
            raise RuntimeError("P1375 5345:1234 not found")

        try:
            self.dev.set_configuration()
        except usb.core.USBError:
            pass

    def clear(self):
        for ep in (EP_IN, EP_OUT):
            try:
                self.dev.clear_halt(ep)
            except Exception:
                pass
        time.sleep(0.01)

    def write(self, cmd):
        self.clear()
        self.dev.write(
            EP_OUT,
            cmd.encode("ascii"),
            timeout=self.timeout_ms,
        )

    def query_text(self, cmd):
        self.clear()
        self.dev.write(
            EP_OUT,
            cmd.encode("ascii"),
            timeout=self.timeout_ms,
        )
        raw = bytes(
            self.dev.read(
                EP_IN,
                65536,
                timeout=self.timeout_ms,
            )
        )
        return raw.decode(
            "utf-8",
            errors="replace",
        ).strip("\x00\r\n ").replace("->", "").strip()

    def query_data(self, cmd):
        self.clear()
        self.dev.write(
            EP_OUT,
            cmd.encode("ascii"),
            timeout=self.timeout_ms,
        )

        first = bytes(
            self.dev.read(
                EP_IN,
                65536,
                timeout=self.timeout_ms,
            )
        )

        if len(first) < 4:
            raise RuntimeError("Short DATA response")

        total = struct.unpack("<I", first[:4])[0]

        if total <= 0 or total > 500_000_000:
            raise RuntimeError(
                f"Implausible DATA response length: {total}"
            )

        out = bytearray(first[4:])

        while len(out) < total:
            out.extend(
                bytes(
                    self.dev.read(
                        EP_IN,
                        min(
                            65536,
                            max(512, total-len(out)),
                        ),
                        timeout=self.timeout_ms,
                    )
                )
            )

        return bytes(out[:total])

    def deep_all(self):
        return parse_deep(
            self.query_data(
                ":DATA:WAVE:DEPMem:ALL?"
            )
        )

    def close(self):
        try:
            usb.util.dispose_resources(self.dev)
        except Exception:
            pass


def parse_deep(payload):
    jlen = struct.unpack("<I", payload[:4])[0]

    header = json.loads(
        payload[4:4+jlen].decode(
            "utf-8",
            errors="replace",
        ).strip("\x00\r\n ")
    )

    pos = 4 + jlen

    enabled = [
        c["NAME"]
        for c in header.get("CHANNEL", [])
        if c.get("DISPLAY") == "ON"
    ]

    channels = {}

    for name in enabled:
        nbytes = struct.unpack(
            "<I",
            payload[pos:pos+4],
        )[0]
        pos += 4

        raw = payload[pos:pos+nbytes]
        pos += nbytes

        if len(raw) % 2:
            raw = raw[:-1]

        channels[name] = np.frombuffer(
            raw,
            dtype=">i2",
        ).astype(np.float64)

    return header, channels, pos, len(payload)


def threshold_global(x):
    """
    Intended for CLOCK and SYNC only.
    """
    x = np.asarray(x, dtype=np.float64)

    step = max(1, len(x)//30000)
    y = x[::step]

    lo = float(np.percentile(y, 2))
    hi = float(np.percentile(y, 98))

    if hi <= lo:
        lo = float(np.min(y))
        hi = float(np.max(y))

    return lo, (lo+hi)/2.0, hi


def digitalize_global(x, invert=False):
    lo, th, hi = threshold_global(x)
    d = x > th
    if invert:
        d = ~d
    return d, (lo, th, hi)


def edges(d, which):
    if which == "rising":
        return np.flatnonzero(
            (~d[:-1]) & d[1:]
        ) + 1

    return np.flatnonzero(
        d[:-1] & (~d[1:])
    ) + 1


def clock_edges_and_period(clock_d, edge):
    ee = edges(clock_d, edge)

    if len(ee) < 3:
        return ee, None

    dt = np.diff(ee)

    # Reject gross outliers/glitches before median.
    med = float(np.median(dt))
    good = dt[
        (dt > med*0.7) &
        (dt < med*1.3)
    ]

    if len(good):
        med = float(np.median(good))

    return ee, med


def centers_from_edges(ee, period, phase, n):
    idx = np.rint(
        ee + phase*period
    ).astype(int)

    valid = (
        (idx >= 0)
        & (idx < n)
    )

    return ee[valid], idx[valid]


def rle(bits):
    if len(bits) == 0:
        return []

    out = []
    start = 0
    state = bool(bits[0])

    for i in range(1, len(bits)):
        s = bool(bits[i])

        if s != state:
            out.append(
                (
                    start,
                    i,
                    state,
                    i-start,
                )
            )
            start = i
            state = s

    out.append(
        (
            start,
            len(bits),
            state,
            len(bits)-start,
        )
    )

    return out


def robust_word_threshold(values):
    """
    Two-cluster threshold from only the 32 analog DATA samples of one word.
    """
    v = np.asarray(
        values,
        dtype=np.float64,
    )

    c0 = float(np.min(v))
    c1 = float(np.max(v))

    if abs(c1-c0) < 1e-9:
        return (
            (c0+c1)/2,
            c0,
            c1,
        )

    for _ in range(20):
        mid = (c0+c1)/2

        a = v[v <= mid]
        b = v[v > mid]

        if len(a) == 0 or len(b) == 0:
            break

        n0 = float(np.mean(a))
        n1 = float(np.mean(b))

        if (
            abs(n0-c0) < 0.01
            and abs(n1-c1) < 0.01
        ):
            c0, c1 = n0, n1
            break

        c0, c1 = n0, n1

    if c0 > c1:
        c0, c1 = c1, c0

    return (
        (c0+c1)/2,
        c0,
        c1,
    )


def decode_word(
    data_analog,
    clock_edges,
    period,
    start_bit,
    phase,
    invert_data,
):
    if start_bit + 32 > len(clock_edges):
        return None

    word_edges = clock_edges[
        start_bit:start_bit+32
    ]

    idx = np.rint(
        word_edges + phase*period
    ).astype(int)

    if (
        np.any(idx < 0)
        or np.any(idx >= len(data_analog))
    ):
        return None

    vals = data_analog[idx]

    th, low, high = robust_word_threshold(
        vals
    )

    bits = vals > th

    if invert_data:
        bits = ~bits

    return {
        "bits": bits.astype(np.uint8),
        "indices": idx,
        "values": vals,
        "threshold": th,
        "low": low,
        "high": high,
    }


def bit_string(bits):
    return "".join(
        "1" if int(b) else "0"
        for b in bits
    )


def numeric_bit1_lsb(bits):
    return sum(
        int(b) << i
        for i, b in enumerate(bits)
    )


def decode_arinc561_fields(bits):
    """
    ARINC 561 transmission convention used here:
      bits 1..8  : LABEL, MSB first
      bits 9..32 : DATA/fields, LSB first

    Return:
      label        = first 8 transmitted bits interpreted MSB-first
      data24       = transmitted bits 9..32 interpreted LSB-first
      raw32_mixed  = label in upper byte + LSB-first data in lower 24 bits
    """
    label_bits = bits[:8]
    data_bits = bits[8:32]

    label = int(bit_string(label_bits), 2)

    data24 = sum(
        int(b) << i
        for i, b in enumerate(data_bits)
    )

    raw32_mixed = (label << 24) | data24

    return label, data24, raw32_mixed


DATA_SELECTOR = {
    0b000: "POS",
    0b001: "WAY PT",
    0b010: "HDG/DA",
    0b011: "WIND",
    0b100: "DSRTK/STS",
    0b101: "TK/GS",
    0b111: "XTK/TKE",
    0b110: "DIS/TIME",
}

BUTTON_MATRIX = {
    0b000000: "No key pressed",
    0b010000: "TEST",
    0b100000: "0",
    0b100001: "1",
    0b100010: "2",
    0b100011: "3",
    0b100100: "4",
    0b100101: "5",
    0b100110: "6",
    0b100111: "7",
    0b101000: "8",
    0b101001: "9",
}


def bits_field(value, lo, hi):
    """Inclusive payload bit range; bit 0 is the first transmitted data bit."""
    width = hi - lo + 1
    return (value >> lo) & ((1 << width) - 1)


def decode_known_payload(label, data24):
    """
    Decode known ARINC-561 payload formats.

    Labels 001/003:
      Existing control/keypad packet layout from v3.

    Label 002:
      Right display contents:
        bits  0..3   DIGIT6 (BCD, L/R supported)
        bits  4..7   DIGIT5 (BCD)
        bits  8..11  DIGIT4 (BCD)
        bits 12..15  DIGIT3 (BCD)
        bits 16..19  DIGIT2 (BCD)
        bits 20..21  DIGIT1 special 2-bit display code
        bit  22      EAST
        bit  23      WEST

    Label 004:
      Left display contents:
        bits  0..3   DIGIT5 (BCD, L/R supported)
        bits  4..7   DIGIT4 (BCD)
        bits  8..11  DIGIT3 (BCD)
        bits 12..15  DIGIT2 (BCD)
        bits 16..19  DIGIT1 (BCD)
        bits 20..21  PAD
        bit  22      NORTH
        bit  23      SOUTH
    """

    if label in (0o001, 0o003):
        data_sel = bits_field(data24, 6, 8)
        button = bits_field(data24, 14, 19)

        return {
            "type": "control",
            "remote": bits_field(data24, 0, 0),
            "pad_01_02": bits_field(data24, 1, 2),
            "hold": bits_field(data24, 3, 3),
            "bit04": bits_field(data24, 4, 4),
            "auto_man": bits_field(data24, 5, 5),
            "data_sel_raw": data_sel,
            "data_sel": DATA_SELECTOR.get(data_sel, "UNKNOWN"),
            "wpt_sel": bits_field(data24, 9, 12),
            "wpt_chg": bits_field(data24, 13, 13),
            "button_raw": button,
            "button": BUTTON_MATRIX.get(button, "UNKNOWN"),
            "pad_20_23": bits_field(data24, 20, 23),
            "insert_bit02": bits_field(data24, 2, 2),
            "insert_bit04": bits_field(data24, 4, 4),
        }

    if label == 0o002:
        digit1_raw = bits_field(data24, 20, 21)
        digit1_map = {
            0b00: "0",
            0b01: "1",
            0b10: "8",
            0b11: "Blank",
        }

        return {
            "type": "display_right",
            "digit6": bits_field(data24, 0, 3),
            "digit5": bits_field(data24, 4, 7),
            "digit4": bits_field(data24, 8, 11),
            "digit3": bits_field(data24, 12, 15),
            "digit2": bits_field(data24, 16, 19),
            "digit1_raw": digit1_raw,
            "digit1": digit1_map[digit1_raw],
            "east": bits_field(data24, 22, 22),
            "west": bits_field(data24, 23, 23),
            "test_pattern": (data24 == 0x555555),
        }

    if label == 0o004:
        return {
            "type": "display_left",
            "digit5": bits_field(data24, 0, 3),
            "digit4": bits_field(data24, 4, 7),
            "digit3": bits_field(data24, 8, 11),
            "digit2": bits_field(data24, 12, 15),
            "digit1": bits_field(data24, 16, 19),
            "pad": bits_field(data24, 20, 21),
            "north": bits_field(data24, 22, 22),
            "south": bits_field(data24, 23, 23),
            "test_pattern": (data24 == 0x555555),
        }

    return {
        "type": "unknown",
    }


def format_known_payload(label, data24):
    d = decode_known_payload(label, data24)

    if d["type"] == "control":
        mode = "AUTO" if d["auto_man"] else "MAN"
        return (
            f"REMOTE={d['remote']} "
            f"HOLD={d['hold']} "
            f"A/M={mode} "
            f"DATASEL={d['data_sel']}({d['data_sel_raw']:03b}) "
            f"WPTSEL={d['wpt_sel']:X} "
            f"WPTCHG={d['wpt_chg']} "
            f"BUTTON={d['button']}({d['button_raw']:06b}) "
            f"BIT02={d['insert_bit02']} "
            f"BIT04={d['insert_bit04']}"
        )

    if d["type"] == "display_right":
        return (
            f"RIGHT DISPLAY "
            f"D1={d['digit1']} "
            f"D2={d['digit2']:X} "
            f"D3={d['digit3']:X} "
            f"D4={d['digit4']:X} "
            f"D5={d['digit5']:X} "
            f"D6={d['digit6']:X} "
            f"E={d['east']} W={d['west']}"
        )

    if d["type"] == "display_left":
        return (
            f"LEFT DISPLAY "
            f"D1={d['digit1']:X} "
            f"D2={d['digit2']:X} "
            f"D3={d['digit3']:X} "
            f"D4={d['digit4']:X} "
            f"D5={d['digit5']:X} "
            f"N={d['north']} S={d['south']}"
        )

    return f"RAW=0x{data24:06X}"


def format_known_payload_lines(label, data24, indent="        "):
    d = decode_known_payload(label, data24)

    if d["type"] == "control":
        mode = "AUTO" if d["auto_man"] else "MAN"
        return [
            f"{indent}REMOTE    : {d['remote']}",
            f"{indent}HOLD      : {d['hold']}",
            f"{indent}AUTO/MAN  : {mode}",
            f"{indent}DATA SEL  : {d['data_sel']} ({d['data_sel_raw']:03b})",
            f"{indent}WPT SEL   : 0x{d['wpt_sel']:X}",
            f"{indent}WPT CHG   : {d['wpt_chg']}",
            f"{indent}BUTTON    : {d['button']} ({d['button_raw']:06b})",
            f"{indent}BIT 02    : {d['insert_bit02']}",
            f"{indent}BIT 04    : {d['insert_bit04']}",
            f"{indent}PAD 01-02 : {d['pad_01_02']:02b}",
            f"{indent}PAD 20-23 : {d['pad_20_23']:04b}",
        ]

    if d["type"] == "display_right":
        lines = [
            f"{indent}RIGHT DISPLAY",
            f"{indent}DIGIT1    : {d['digit1']} ({d['digit1_raw']:02b})",
            f"{indent}DIGIT2    : {d['digit2']:X}",
            f"{indent}DIGIT3    : {d['digit3']:X}",
            f"{indent}DIGIT4    : {d['digit4']:X}",
            f"{indent}DIGIT5    : {d['digit5']:X}",
            f"{indent}DIGIT6    : {d['digit6']:X}",
            f"{indent}EAST      : {d['east']}",
            f"{indent}WEST      : {d['west']}",
        ]
        if d["test_pattern"]:
            lines.append(f"{indent}TEST      : 555555 pattern detected")
        return lines

    if d["type"] == "display_left":
        lines = [
            f"{indent}LEFT DISPLAY",
            f"{indent}DIGIT1    : {d['digit1']:X}",
            f"{indent}DIGIT2    : {d['digit2']:X}",
            f"{indent}DIGIT3    : {d['digit3']:X}",
            f"{indent}DIGIT4    : {d['digit4']:X}",
            f"{indent}DIGIT5    : {d['digit5']:X}",
            f"{indent}PAD       : {d['pad']:02b}",
            f"{indent}NORTH     : {d['north']}",
            f"{indent}SOUTH     : {d['south']}",
        ]
        if d["test_pattern"]:
            lines.append(f"{indent}TEST      : 555555 pattern detected")
        return lines

    return [
        f"{indent}RAW       : 0x{data24:06X}"
    ]


def mixedness(bits):
    ones = int(np.sum(bits))
    return min(
        ones,
        32-ones,
    )


def decode_capture(
    channels,
    args,
):
    for k in ("CH1", "CH2", "CH3"):
        if k not in channels:
            raise RuntimeError(
                f"{k} missing from capture"
            )

    n = min(
        len(channels["CH1"]),
        len(channels["CH2"]),
        len(channels["CH3"]),
    )

    ch1 = channels["CH1"][:n]
    ch2 = channels["CH2"][:n]
    ch3 = channels["CH3"][:n]

    clk, clk_levels = digitalize_global(
        ch1,
        args.invert_clock,
    )

    syn, syn_levels = digitalize_global(
        ch3,
        args.invert_sync,
    )

    ee, period = clock_edges_and_period(
        clk,
        args.clock_edge,
    )

    if period is None:
        return {
            "n": n,
            "period_samples": None,
            "estimated_rate": None,
            "words": [],
            "runs": [],
            "clk_levels": clk_levels,
            "syn_levels": syn_levels,
        }

    # THIS is the important v3 timing calculation.
    estimated_rate = (
        period * args.clock_hz
    )

    aligned_edges, sync_centers = centers_from_edges(
        ee,
        period,
        args.sync_phase,
        n,
    )

    sync_bits = syn[
        sync_centers
    ]

    runs = rle(
        sync_bits
    )

    word_starts = [
        (start, length)
        for start, end, state, length
        in runs
        if state and 30 <= length <= 34
    ]

    phases = (
        [0.25, 0.50, 0.75]
        if args.debug_phases
        else [args.data_phase]
    )

    words = []

    for start, sync_len in word_starts:
        candidates = []

        for phase in phases:
            result = decode_word(
                ch2,
                aligned_edges,
                period,
                start,
                phase,
                args.invert_data,
            )

            if result is None:
                continue

            result["phase"] = phase
            result["score"] = mixedness(
                result["bits"]
            )

            candidates.append(
                result
            )

        if not candidates:
            continue

        # Always decode using the requested DATA phase.
        # Other phases are diagnostic candidates only.
        best = min(
            candidates,
            key=lambda x: abs(x["phase"] - args.data_phase),
        )

        bits = best["bits"]
        label, data24, mixed_word = decode_arinc561_fields(bits)

        sample_index = int(
            best["indices"][0]
        )

        time_s = (
            sample_index
            / estimated_rate
        )

        words.append({
            "sample_index": sample_index,
            "time_s": time_s,
            "bits": bits,
            "text": bit_string(bits),
            "value": numeric_bit1_lsb(bits),
            "label": label,
            "data24": data24,
            "mixed_word": mixed_word,
            "decoded": decode_known_payload(label, data24),
            "decoded_text": format_known_payload(label, data24),
            "sync_len": sync_len,
            "phase": best["phase"],
            "threshold": best["threshold"],
            "low": best["low"],
            "high": best["high"],
            "candidates": candidates,
        })

    return {
        "n": n,
        "period_samples": period,
        "estimated_rate": estimated_rate,
        "words": words,
        "runs": runs,
        "clk_levels": clk_levels,
        "syn_levels": syn_levels,
    }


def safe_write(scope, cmd):
    try:
        scope.write(cmd)
        return True
    except Exception as e:
        print(
            f"WARNING: {cmd} failed: {e}"
        )
        return False


def safe_query(scope, cmd):
    try:
        return scope.query_text(cmd)
    except Exception as e:
        return f"<failed: {e}>"



# ---------------------------------------------------------------------------
# Tkinter GUI
# ---------------------------------------------------------------------------

import queue
import os
import sys
import ctypes

try:
    import winsound
except ImportError:
    winsound = None
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, colorchooser
from types import SimpleNamespace


APP_TITLE = "P1375 Carousel C/DU ARINC561 Receiver"

DETAIL_FIELD_WIDTH = 20

def detail_field(name, value, indent=""):
    """Format detail-pane fields with one consistent colon column."""
    return f"{indent}{name:<{DETAIL_FIELD_WIDTH - len(indent)}} : {value}"

def appdata_dir():
    root = os.environ.get("APPDATA")
    if root:
        p = Path(root) / "P1375 Carousel CDU"
    else:
        p = Path.home() / ".p1375_carousel_cdu"
    p.mkdir(parents=True, exist_ok=True)
    return p

def resource_path(name):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / name

CONFIG_PATH = appdata_dir() / "settings.json"
ICON_PATH = resource_path("app.ico")
DEFAULT_LABEL_COLORS = {
    "001": "#d6eaff",
    "002": "#ffe6cc",
    "003": "#d9f2d9",
    "004": "#f0ddff",
}


def set_windows_dpi_awareness():
    """
    Enable Per-Monitor-V2 DPI awareness before Tk creates any windows.

    Falls back through older Windows DPI APIs when the newest API is not
    available.
    """
    if sys.platform != "win32":
        return

    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 == (HANDLE)-4
        ctypes.windll.user32.SetProcessDpiAwarenessContext(
            ctypes.c_void_p(-4)
        )
        return
    except Exception:
        pass

    try:
        # PROCESS_PER_MONITOR_DPI_AWARE == 2
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass

    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def play_ready_bing():
    """Play the normal Windows notification/ding sound when capture is ready."""
    if sys.platform == "win32" and winsound is not None:
        try:
            # SystemAsterisk is the conventional Windows "ding" notification.
            winsound.PlaySound(
                "SystemAsterisk",
                winsound.SND_ALIAS | winsound.SND_ASYNC,
            )
            return
        except Exception:
            try:
                winsound.MessageBeep(winsound.MB_ICONASTERISK)
                return
            except Exception:
                pass


class Arinc561GUI(tk.Tk):
    def __init__(self):
        super().__init__()

        self.title(APP_TITLE)

        # Set the Tk window icon from the same ICO that is embedded in the EXE.
        # Do not manually send WM_SETICON: let Windows select the matching
        # resource from the multi-resolution icon group.
        try:
            if ICON_PATH.exists():
                self.iconbitmap(default=str(ICON_PATH))
        except Exception:
            pass
        self.minsize(900, 650)

        self.scope = None
        self.worker_active = False
        self.armed = False
        self.ready_to_capture = False
        self.capture_number = 0

        self.ui_queue = queue.Queue()
        self.packet_rows = []
        self.tree_to_packet = {}
        self.current_capture_meta = None
        self.settings = self._load_settings()

        # Restore the exact previous normal geometry, including coordinates
        # on secondary monitors (negative coordinates are intentionally kept).
        window_settings = self.settings.get("window", {})
        saved_geometry = window_settings.get("geometry")
        if isinstance(saved_geometry, str) and saved_geometry:
            try:
                self.geometry(saved_geometry)
            except tk.TclError:
                self.geometry("1180x820")
        else:
            self.geometry("1180x820")

        self._last_normal_geometry = self.geometry()

        self.label_colors = dict(DEFAULT_LABEL_COLORS)
        self.label_colors.update(self.settings.get("label_colors", {}))

        self._build_variables()
        self._build_ui()
        self._install_global_shortcuts()

        # Track only the normal (non-maximized) geometry so restoring from a
        # maximized launch returns to the user's previous normal size/location.
        self.bind("<Configure>", self._remember_window_geometry, add="+")

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(50, self._poll_ui_queue)

        # Apply maximized state after widgets/window are initialized.
        if window_settings.get("state") == "zoomed":
            self.after(0, lambda: self.state("zoomed"))

        self.log(f"Settings folder: {appdata_dir()}")
        self.log("Ready. Spacebar = Connect/Arm, Capture/Freeze, or Re-arm.")

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_variables(self):
        self.status_var = tk.StringVar(value="DISCONNECTED")
        self.idn_var = tk.StringVar(value="-")

        self.memory_var = tk.StringVar(value="10M")
        self.timebase_var = tk.StringVar(value="1.0s")
        self.clock_hz_var = tk.StringVar(value="11500.0")
        self.clock_edge_var = tk.StringVar(value="rising")
        self.sync_phase_var = tk.StringVar(value="0.50")
        self.data_phase_var = tk.StringVar(value="0.50")
        self.warmup_var = tk.StringVar(value="22.0")

        self.invert_clock_var = tk.BooleanVar(value=False)
        self.invert_data_var = tk.BooleanVar(value=False)
        self.invert_sync_var = tk.BooleanVar(value=False)
        self.debug_phases_var = tk.BooleanVar(value=False)

        self.save_raw_var = tk.BooleanVar(value=False)
        self.raw_dir_var = tk.StringVar(value="arinc561_raw")

        self.capture_button_text = tk.StringVar(value="Connect && Arm")

        self.capture_info_var = tk.StringVar(
            value="No capture loaded."
        )

    def _build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        self._build_menu()
        self._build_setup(self)
        self._build_main_panes(self)


    def _build_menu(self):
        menubar = tk.Menu(self)

        file_menu = tk.Menu(menubar, tearoff=False)
        file_menu.add_command(
            label="Export Protocol...",
            command=self.export_protocol,
        )
        file_menu.add_command(
            label="Import Protocol...",
            command=self.import_protocol,
        )
        file_menu.add_separator()
        file_menu.add_command(
            label="Exit",
            command=self.on_close,
        )
        menubar.add_cascade(
            label="File",
            menu=file_menu,
        )

        settings_menu = tk.Menu(menubar, tearoff=False)
        settings_menu.add_command(
            label="Label Colors...",
            command=self.open_color_settings,
        )
        settings_menu.add_separator()
        settings_menu.add_command(
            label="Reload Settings",
            command=self.reload_settings,
        )
        menubar.add_cascade(
            label="Settings",
            menu=settings_menu,
        )

        self.config(menu=menubar)

    def export_protocol(self):
        if not self.packet_rows:
            messagebox.showinfo(
                APP_TITLE,
                "There is no captured/imported protocol to export.",
                parent=self,
            )
            return

        default_name = (
            f"carousel_arinc561_capture_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        )

        filename = filedialog.asksaveasfilename(
            parent=self,
            title="Export ARINC561 Protocol",
            defaultextension=".json",
            initialfile=default_name,
            filetypes=[
                ("ARINC561 protocol capture", "*.json"),
                ("All files", "*.*"),
            ],
        )

        if not filename:
            return

        packets = []

        for row in self.packet_rows:
            word = row["word"]

            packet = {
                "capture_word": int(row["first_capture_word"]),
                "time_s": float(row["first_time_s"]),
                "delta_previous_s": (
                    None
                    if row.get("delta_previous_display_s") is None
                    else float(row["delta_previous_display_s"])
                ),
                "label_octal": f"{word['label']:03o}",
                "label": int(word["label"]),
                "data24": int(word["data24"]),
                "data24_hex": f"{word['data24']:06X}",
                "mixed_word": int(word["mixed_word"]),
                "mixed_word_hex": f"{word['mixed_word']:08X}",
                "raw_bits": word["text"],
                "phase": float(word["phase"]),
                "data_low": float(word["low"]),
                "data_high": float(word["high"]),
                "data_threshold": float(word["threshold"]),
            }

            packets.append(packet)

        payload = {
            "format": "P1375 Carousel C/DU ARINC561 Protocol",
            "format_version": 1,
            "exported_at": datetime.now().isoformat(timespec="seconds"),
            "capture_meta": self.current_capture_meta or {},
            "packets": packets,
        }

        try:
            with open(filename, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
        except Exception as e:
            messagebox.showerror(
                APP_TITLE,
                f"Could not export protocol:\n{e}",
                parent=self,
            )
            return

        self.log(
            f"Exported protocol: {filename} ({len(packets)} packets)"
        )

    def import_protocol(self):
        filename = filedialog.askopenfilename(
            parent=self,
            title="Import ARINC561 Protocol",
            filetypes=[
                ("ARINC561 protocol capture", "*.json"),
                ("All files", "*.*"),
            ],
        )

        if not filename:
            return

        try:
            with open(filename, "r", encoding="utf-8") as f:
                payload = json.load(f)
        except Exception as e:
            messagebox.showerror(
                APP_TITLE,
                f"Could not read protocol file:\n{e}",
                parent=self,
            )
            return

        if not isinstance(payload, dict):
            messagebox.showerror(
                APP_TITLE,
                "Invalid protocol file.",
                parent=self,
            )
            return

        if payload.get("format") != "P1375 Carousel C/DU ARINC561 Protocol":
            if not messagebox.askyesno(
                APP_TITLE,
                "This file does not identify itself as a P1375 Carousel C/DU "
                "ARINC561 protocol capture.\n\nTry importing it anyway?",
                parent=self,
            ):
                return

        raw_packets = payload.get("packets", [])

        if not isinstance(raw_packets, list):
            messagebox.showerror(
                APP_TITLE,
                "Invalid protocol file: packets must be a list.",
                parent=self,
            )
            return

        rows = []
        previous_time = None

        try:
            for index, packet in enumerate(raw_packets, 1):
                label = int(packet["label"])
                data24 = int(packet["data24"])
                t = float(packet.get("time_s", 0.0))

                raw_bits = packet.get("raw_bits")
                if not raw_bits or len(raw_bits) != 32:
                    # Reconstruct the transmitted representation:
                    # label bits MSB-first, payload bits LSB-first.
                    label_bits = f"{label:08b}"
                    data_bits = "".join(
                        "1" if (data24 >> bit) & 1 else "0"
                        for bit in range(24)
                    )
                    raw_bits = label_bits + data_bits

                bits = np.array(
                    [1 if ch == "1" else 0 for ch in raw_bits],
                    dtype=np.uint8,
                )

                decoded = decode_known_payload(label, data24)

                word = {
                    "sample_index": 0,
                    "time_s": t,
                    "bits": bits,
                    "text": raw_bits,
                    "value": numeric_bit1_lsb(bits),
                    "label": label,
                    "data24": data24,
                    "mixed_word": int(
                        packet.get(
                            "mixed_word",
                            (label << 24) | data24,
                        )
                    ),
                    "decoded": decoded,
                    "decoded_text": format_known_payload(label, data24),
                    "sync_len": 32,
                    "phase": float(packet.get("phase", 0.5)),
                    "threshold": float(packet.get("data_threshold", 0.0)),
                    "low": float(packet.get("data_low", 0.0)),
                    "high": float(packet.get("data_high", 0.0)),
                    "candidates": [],
                }

                delta = (
                    None
                    if previous_time is None
                    else t - previous_time
                )
                previous_time = t

                rows.append({
                    "count": 1,
                    "first_time_s": t,
                    "last_time_s": t,
                    "first_capture_word": int(
                        packet.get("capture_word", index)
                    ),
                    "last_capture_word": int(
                        packet.get("capture_word", index)
                    ),
                    "word": word,
                    "last_word": word,
                    "delta_previous_display_s": delta,
                })

        except Exception as e:
            messagebox.showerror(
                APP_TITLE,
                f"Protocol file contains invalid packet data:\n{e}",
                parent=self,
            )
            return

        meta = payload.get("capture_meta", {})
        if not isinstance(meta, dict):
            meta = {}

        meta = dict(meta)
        meta.setdefault("capture_number", "import")
        meta.setdefault("decoded_words", len(rows))
        meta.setdefault("displayed_runs", len(rows))
        meta.setdefault("history_s", (
            rows[-1]["first_time_s"] - rows[0]["first_time_s"]
            if len(rows) >= 2 else 0.0
        ))
        meta.setdefault("sample_rate", 0.0)

        self.show_packets(rows, meta)

        self.status_var.set("IMPORTED")
        self.capture_info_var.set(
            f"Imported protocol: {len(rows)} packets from {Path(filename).name}"
        )
        self.log(
            f"Imported protocol: {filename} ({len(rows)} packets)"
        )

    def _remember_window_geometry(self, event=None):
        """Remember the last non-maximized window geometry."""
        try:
            if self.state() == "normal":
                geometry = self.geometry()
                if geometry:
                    self._last_normal_geometry = geometry
        except tk.TclError:
            pass

    def _save_window_settings(self):
        """Persist size, position, and maximized state."""
        try:
            state = self.state()
        except tk.TclError:
            state = "normal"

        # Never persist minimized/iconic as the startup state.
        saved_state = "zoomed" if state == "zoomed" else "normal"

        geometry = getattr(self, "_last_normal_geometry", None)
        if not geometry:
            try:
                geometry = self.geometry()
            except tk.TclError:
                geometry = "1180x820"

        self.settings["window"] = {
            "geometry": geometry,
            "state": saved_state,
        }

    def _load_settings(self):
        try:
            if CONFIG_PATH.exists():
                with CONFIG_PATH.open("r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        return data
        except Exception:
            pass
        return {}

    def _save_settings(self):
        self._save_window_settings()

        data = dict(self.settings)
        data["label_colors"] = dict(self.label_colors)

        with CONFIG_PATH.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, sort_keys=True)

        self.settings = data
        self.log(f"Saved settings: {CONFIG_PATH.resolve()}")

    def reload_settings(self):
        self.settings = self._load_settings()
        self.label_colors = dict(DEFAULT_LABEL_COLORS)
        self.label_colors.update(
            self.settings.get("label_colors", {})
        )
        self._apply_all_label_tags()
        self.log(f"Reloaded settings from {CONFIG_PATH.resolve()}")

    def _label_tag(self, label):
        return f"label_{label:03o}"

    def _apply_all_label_tags(self):
        for label_text, color in self.label_colors.items():
            try:
                label_int = int(label_text, 8)
            except ValueError:
                continue
            self.packet_tree.tag_configure(
                self._label_tag(label_int),
                background=color,
            )

    def _color_for_label(self, label):
        label_text = f"{label:03o}"

        if label_text in self.label_colors:
            return self.label_colors[label_text]

        # Deterministic pastel from label number, so the same label always
        # gets the same color even before it is explicitly configured.
        hue = (label * 47) % 360
        sat = 42
        light = 88

        def hsl_to_rgb(h, s, l):
            h = h / 360.0
            s = s / 100.0
            l = l / 100.0

            if s == 0:
                r = g = b = l
            else:
                def hue2rgb(p, q, t):
                    if t < 0:
                        t += 1
                    if t > 1:
                        t -= 1
                    if t < 1/6:
                        return p + (q-p)*6*t
                    if t < 1/2:
                        return q
                    if t < 2/3:
                        return p + (q-p)*(2/3-t)*6
                    return p

                q = l * (1+s) if l < 0.5 else l+s-l*s
                p = 2*l-q
                r = hue2rgb(p, q, h+1/3)
                g = hue2rgb(p, q, h)
                b = hue2rgb(p, q, h-1/3)

            return (
                int(round(r*255)),
                int(round(g*255)),
                int(round(b*255)),
            )

        r, g, b = hsl_to_rgb(hue, sat, light)
        color = f"#{r:02x}{g:02x}{b:02x}"
        self.label_colors[label_text] = color

        self.packet_tree.tag_configure(
            self._label_tag(label),
            background=color,
        )

        return color

    def _set_label_color(self, label_text, color):
        self.label_colors[label_text] = color
        try:
            label_int = int(label_text, 8)
        except ValueError:
            return

        self.packet_tree.tag_configure(
            self._label_tag(label_int),
            background=color,
        )

        for item in self.packet_tree.get_children():
            vals = self.packet_tree.item(item, "values")
            if len(vals) >= 4 and vals[3] == label_text:
                self.packet_tree.item(
                    item,
                    tags=(self._label_tag(label_int),),
                )

    def open_color_settings(self):
        win = tk.Toplevel(self)
        win.title("Label Colors")
        win.transient(self)
        win.grab_set()
        win.resizable(False, False)

        frame = ttk.Frame(win, padding=10)
        frame.grid(row=0, column=0, sticky="nsew")

        ttk.Label(
            frame,
            text="Assign a persistent color to each ARINC label.",
        ).grid(
            row=0,
            column=0,
            columnspan=4,
            sticky="w",
            pady=(0, 8),
        )

        entries = {}

        labels = sorted(
            set(self.label_colors.keys())
            | {"001", "002", "003", "004"}
        )

        def choose(label_text):
            current = self.label_colors.get(
                label_text,
                "#ffffff",
            )
            chosen = colorchooser.askcolor(
                color=current,
                parent=win,
                title=f"Choose color for label {label_text}",
            )[1]
            if not chosen:
                return
            entries[label_text].set(chosen)
            preview = previews[label_text]
            preview.configure(background=chosen)

        previews = {}

        for row, label_text in enumerate(labels, start=1):
            ttk.Label(
                frame,
                text=f"Label {label_text}",
                width=12,
            ).grid(row=row, column=0, sticky="w", pady=2)

            var = tk.StringVar(
                value=self.label_colors.get(
                    label_text,
                    "#ffffff",
                )
            )
            entries[label_text] = var

            ent = ttk.Entry(
                frame,
                textvariable=var,
                width=12,
            )
            ent.grid(row=row, column=1, sticky="w", padx=(4, 6))

            swatch = tk.Label(
                frame,
                width=4,
                relief="solid",
                borderwidth=1,
                background=var.get(),
            )
            swatch.grid(row=row, column=2, sticky="w", padx=(0, 6))
            previews[label_text] = swatch

            ttk.Button(
                frame,
                text="Choose...",
                command=lambda lt=label_text: choose(lt),
                width=10,
            ).grid(row=row, column=3, sticky="w")

        extra_row = len(labels) + 1

        ttk.Separator(
            frame,
            orient="horizontal",
        ).grid(
            row=extra_row,
            column=0,
            columnspan=4,
            sticky="ew",
            pady=(10, 8),
        )

        ttk.Label(
            frame,
            text="Add label (octal):",
        ).grid(row=extra_row+1, column=0, sticky="w")

        new_label_var = tk.StringVar()

        ttk.Entry(
            frame,
            textvariable=new_label_var,
            width=8,
        ).grid(row=extra_row+1, column=1, sticky="w")

        def add_label():
            txt = new_label_var.get().strip().zfill(3)
            try:
                value = int(txt, 8)
            except ValueError:
                messagebox.showerror(
                    APP_TITLE,
                    "Label must be an octal value.",
                    parent=win,
                )
                return

            canonical = f"{value:03o}"
            if canonical in entries:
                messagebox.showinfo(
                    APP_TITLE,
                    f"Label {canonical} is already present.",
                    parent=win,
                )
                return

            self.label_colors[canonical] = "#ffffff"
            win.destroy()
            self.open_color_settings()

        ttk.Button(
            frame,
            text="Add",
            command=add_label,
            width=8,
        ).grid(row=extra_row+1, column=2, sticky="w")

        button_row = extra_row + 2

        def save_and_close():
            for label_text, var in entries.items():
                color = var.get().strip()
                if not re.fullmatch(
                    r"#[0-9A-Fa-f]{6}",
                    color,
                ):
                    messagebox.showerror(
                        APP_TITLE,
                        f"Invalid color for label {label_text}: {color}",
                        parent=win,
                    )
                    return
                self._set_label_color(
                    label_text,
                    color,
                )

            self._save_settings()
            win.destroy()

        ttk.Button(
            frame,
            text="Save",
            command=save_and_close,
            width=10,
        ).grid(
            row=button_row,
            column=2,
            sticky="e",
            pady=(12, 0),
        )

        ttk.Button(
            frame,
            text="Cancel",
            command=win.destroy,
            width=10,
        ).grid(
            row=button_row,
            column=3,
            sticky="e",
            pady=(12, 0),
        )

    def _build_setup(self, parent):
        box = ttk.LabelFrame(parent, text="Scope / Acquisition Setup", padding=8)
        box.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))

        for c in range(12):
            box.columnconfigure(c, weight=0)
        box.columnconfigure(11, weight=1)

        ttk.Label(box, text="Status:").grid(row=0, column=0, sticky="w")
        ttk.Label(
            box,
            textvariable=self.status_var,
            font=("TkDefaultFont", 9, "bold"),
        ).grid(row=0, column=1, columnspan=2, sticky="w", padx=(4, 16))

        ttk.Label(box, text="Scope:").grid(row=0, column=3, sticky="w")
        ttk.Label(box, textvariable=self.idn_var).grid(
            row=0, column=4, columnspan=7, sticky="w", padx=(4, 0)
        )

        r = 1

        ttk.Label(box, text="Memory").grid(row=r, column=0, sticky="w", pady=(8, 0))
        ttk.Combobox(
            box,
            textvariable=self.memory_var,
            values=("10K", "100K", "1M", "10M"),
            width=8,
            state="readonly",
        ).grid(row=r, column=1, sticky="w", pady=(8, 0))

        ttk.Label(box, text="Timebase/div").grid(row=r, column=2, sticky="e", padx=(12, 4), pady=(8, 0))
        ttk.Combobox(
            box,
            textvariable=self.timebase_var,
            values=("20ms", "50ms", "100ms", "200ms", "500ms",
                    "1.0s", "2.0s", "5.0s", "10s", "20s", "50s"),
            width=9,
        ).grid(row=r, column=3, sticky="w", pady=(8, 0))

        ttk.Label(box, text="Clock Hz").grid(row=r, column=4, sticky="e", padx=(12, 4), pady=(8, 0))
        ttk.Entry(box, textvariable=self.clock_hz_var, width=10).grid(
            row=r, column=5, sticky="w", pady=(8, 0)
        )

        ttk.Label(box, text="Clock edge").grid(row=r, column=6, sticky="e", padx=(12, 4), pady=(8, 0))
        ttk.Combobox(
            box,
            textvariable=self.clock_edge_var,
            values=("rising", "falling"),
            width=8,
            state="readonly",
        ).grid(row=r, column=7, sticky="w", pady=(8, 0))

        ttk.Label(box, text="Warmup s").grid(row=r, column=8, sticky="e", padx=(12, 4), pady=(8, 0))
        ttk.Entry(box, textvariable=self.warmup_var, width=7).grid(
            row=r, column=9, sticky="w", pady=(8, 0)
        )

        r = 2

        ttk.Label(box, text="SYNC phase").grid(row=r, column=0, sticky="w", pady=(5, 0))
        ttk.Entry(box, textvariable=self.sync_phase_var, width=8).grid(
            row=r, column=1, sticky="w", pady=(5, 0)
        )

        ttk.Label(box, text="DATA phase").grid(row=r, column=2, sticky="e", padx=(12, 4), pady=(5, 0))
        ttk.Entry(box, textvariable=self.data_phase_var, width=8).grid(
            row=r, column=3, sticky="w", pady=(5, 0)
        )

        ttk.Checkbutton(
            box, text="Invert clock", variable=self.invert_clock_var
        ).grid(row=r, column=4, sticky="w", padx=(12, 0), pady=(5, 0))

        ttk.Checkbutton(
            box, text="Invert data", variable=self.invert_data_var
        ).grid(row=r, column=5, sticky="w", padx=(8, 0), pady=(5, 0))

        ttk.Checkbutton(
            box, text="Invert sync", variable=self.invert_sync_var
        ).grid(row=r, column=6, sticky="w", padx=(8, 0), pady=(5, 0))

        ttk.Checkbutton(
            box, text="Phase diagnostics", variable=self.debug_phases_var
        ).grid(row=r, column=7, sticky="w", padx=(8, 0), pady=(5, 0))

        ttk.Checkbutton(
            box, text="Save raw .npz", variable=self.save_raw_var
        ).grid(row=r, column=8, sticky="w", padx=(12, 0), pady=(5, 0))

        ttk.Entry(box, textvariable=self.raw_dir_var, width=20).grid(
            row=r, column=9, columnspan=2, sticky="ew", padx=(4, 4), pady=(5, 0)
        )

        ttk.Button(
            box,
            text="Browse",
            command=self.choose_raw_dir,
            width=8,
        ).grid(row=r, column=11, sticky="w", pady=(5, 0))

        r = 3

        self.capture_button = ttk.Button(
            box,
            textvariable=self.capture_button_text,
            command=self.capture_button_clicked,
            width=20,
        )
        self.capture_button.grid(
            row=r, column=0, columnspan=2, sticky="ew", pady=(10, 0)
        )

        self.disconnect_button = ttk.Button(
            box,
            text="Disconnect",
            command=self.disconnect_clicked,
            width=12,
            state="disabled",
        )
        self.disconnect_button.grid(
            row=r, column=2, sticky="w", padx=(8, 0), pady=(10, 0)
        )

        ttk.Label(
            box,
            textvariable=self.capture_info_var,
        ).grid(
            row=r, column=3, columnspan=9, sticky="w", padx=(12, 0), pady=(10, 0)
        )

    def _build_main_panes(self, parent):
        outer = ttk.Panedwindow(parent, orient=tk.VERTICAL)
        outer.grid(row=1, column=0, sticky="nsew", padx=8, pady=(4, 8))

        # Upper: packet list + details.
        upper = ttk.Panedwindow(outer, orient=tk.HORIZONTAL)
        outer.add(upper, weight=4)

        packet_frame = ttk.LabelFrame(
            upper, text="Received packets (back-to-back duplicates collapsed)", padding=6
        )
        upper.add(packet_frame, weight=3)

        detail_frame = ttk.LabelFrame(
            upper, text="Selected packet", padding=6
        )
        upper.add(detail_frame, weight=2)

        packet_frame.rowconfigure(0, weight=1)
        packet_frame.columnconfigure(0, weight=1)

        columns = (
            "seq", "time", "delta", "label", "data"
        )

        self.packet_tree = ttk.Treeview(
            packet_frame,
            columns=columns,
            show="headings",
            selectmode="browse",
        )

        headings = {
            "seq": "#",
            "time": "First time (ms)",
            "delta": "Δ prev shown (ms)",
            "label": "Label",
            "data": "Raw data",
        }

        widths = {
            "seq": 55,
            "time": 125,
            "delta": 130,
            "label": 75,
            "data": 115,
        }

        for col in columns:
            self.packet_tree.heading(col, text=headings[col])
            self.packet_tree.column(
                col,
                width=widths[col],
                anchor="center",
                stretch=(col in ("time", "delta")),
            )

        yscroll = ttk.Scrollbar(
            packet_frame, orient="vertical", command=self.packet_tree.yview
        )
        self.packet_tree.configure(yscrollcommand=yscroll.set)

        self.packet_tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")

        self.packet_tree.bind(
            "<<TreeviewSelect>>",
            self.packet_selected,
        )

        self._apply_all_label_tags()

        detail_frame.rowconfigure(0, weight=1)
        detail_frame.columnconfigure(0, weight=1)

        self.detail_text = tk.Text(
            detail_frame,
            wrap="none",
            height=20,
            state="disabled",
            font=("Consolas", 10),
        )
        detail_scroll = ttk.Scrollbar(
            detail_frame, orient="vertical", command=self.detail_text.yview
        )
        self.detail_text.configure(yscrollcommand=detail_scroll.set)

        self.detail_text.grid(row=0, column=0, sticky="nsew")
        detail_scroll.grid(row=0, column=1, sticky="ns")

        # Bottom log.
        log_frame = ttk.LabelFrame(
            outer, text="Log", padding=6
        )
        outer.add(log_frame, weight=1)

        log_frame.rowconfigure(0, weight=1)
        log_frame.columnconfigure(0, weight=1)

        self.log_text = tk.Text(
            log_frame,
            wrap="word",
            height=8,
            state="disabled",
            font=("Consolas", 9),
        )
        log_scroll = ttk.Scrollbar(
            log_frame, orient="vertical", command=self.log_text.yview
        )
        self.log_text.configure(yscrollcommand=log_scroll.set)

        self.log_text.grid(row=0, column=0, sticky="nsew")
        log_scroll.grid(row=0, column=1, sticky="ns")

    # ------------------------------------------------------------------
    # Thread-safe UI queue
    # ------------------------------------------------------------------

    def post(self, kind, *args):
        self.ui_queue.put((kind, args))

    def _poll_ui_queue(self):
        try:
            while True:
                kind, args = self.ui_queue.get_nowait()

                if kind == "log":
                    self.log(*args)
                elif kind == "status":
                    self.status_var.set(*args)
                elif kind == "idn":
                    self.idn_var.set(*args)
                elif kind == "button":
                    text, state = args
                    self.capture_button_text.set(text)
                    self.capture_button.configure(state=state)
                elif kind == "disconnect_state":
                    self.disconnect_button.configure(state=args[0])
                elif kind == "capture_info":
                    self.capture_info_var.set(args[0])
                elif kind == "ready_bing":
                    play_ready_bing()
                elif kind == "packets":
                    self.show_packets(*args)
                elif kind == "error":
                    self.log("ERROR: " + args[0])
                    messagebox.showerror(APP_TITLE, args[0])
                elif kind == "clear_packets":
                    self.clear_packets()
        except queue.Empty:
            pass

        self.after(50, self._poll_ui_queue)

    # ------------------------------------------------------------------
    # Generic helpers
    # ------------------------------------------------------------------

    def log(self, message):
        stamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"[{stamp}] {message}\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def choose_raw_dir(self):
        chosen = filedialog.askdirectory(
            title="Choose raw capture folder",
            initialdir=self.raw_dir_var.get() or ".",
        )
        if chosen:
            self.raw_dir_var.set(chosen)

    def clear_packets(self):
        for item in self.packet_tree.get_children():
            self.packet_tree.delete(item)
        self.packet_rows = []
        self.tree_to_packet = {}
        self.current_capture_meta = None
        self._set_detail("No packet selected.")

    def _set_detail(self, text):
        self.detail_text.configure(state="normal")
        self.detail_text.delete("1.0", "end")
        self.detail_text.insert("1.0", text)
        self.detail_text.configure(state="disabled")

    def get_decode_args(self):
        try:
            clock_hz = float(self.clock_hz_var.get())
            sync_phase = float(self.sync_phase_var.get())
            data_phase = float(self.data_phase_var.get())
            warmup = float(self.warmup_var.get())
        except ValueError as e:
            raise ValueError("Clock Hz, phases and warmup must be numeric.") from e

        if clock_hz <= 0:
            raise ValueError("Clock Hz must be > 0.")
        if not (0 <= sync_phase <= 1):
            raise ValueError("SYNC phase must be between 0 and 1.")
        if not (0 <= data_phase <= 1):
            raise ValueError("DATA phase must be between 0 and 1.")
        if warmup < 0:
            raise ValueError("Warmup must be >= 0.")

        return SimpleNamespace(
            clock_hz=clock_hz,
            clock_edge=self.clock_edge_var.get(),
            sync_phase=sync_phase,
            data_phase=data_phase,
            invert_clock=self.invert_clock_var.get(),
            invert_data=self.invert_data_var.get(),
            invert_sync=self.invert_sync_var.get(),
            debug_phases=self.debug_phases_var.get(),
            warmup=warmup,
        )

    # ------------------------------------------------------------------
    # Global keyboard shortcuts
    # ------------------------------------------------------------------

    def _install_global_shortcuts(self):
        """
        Make Space an application-wide capture/arm/re-arm hotkey.

        A custom bindtag is inserted before each widget's normal Tk bindtags,
        so Space is consumed before Entry/Text/Treeview/Button class bindings
        can type a space or trigger some other focused control.
        """
        tag = "Arinc561GlobalHotkeys"

        self.bind_class(
            tag,
            "<KeyPress-space>",
            self._spacebar_capture_hotkey,
        )

        def add_hotkey_tag(widget):
            try:
                tags = list(widget.bindtags())
                if tag not in tags:
                    widget.bindtags((tag, *tags))
            except tk.TclError:
                pass

            try:
                children = widget.winfo_children()
            except tk.TclError:
                children = []

            for child in children:
                add_hotkey_tag(child)

        add_hotkey_tag(self)

    def _spacebar_capture_hotkey(self, event=None):
        """
        Space follows the same state machine as the main capture button:
          disconnected -> Connect & Arm
          armed/ready  -> Capture / Freeze
          captured     -> Re-arm
        """
        if self.worker_active:
            return "break"

        self.capture_button_clicked()
        return "break"

    # ------------------------------------------------------------------
    # Scope actions
    # ------------------------------------------------------------------

    def capture_button_clicked(self):
        if self.worker_active:
            return

        if self.scope is None:
            self._start_worker(self._worker_connect_and_arm)
        elif self.armed and self.ready_to_capture:
            self._start_worker(self._worker_freeze_download_decode)
        elif not self.armed:
            self._start_worker(self._worker_rearm)

    def disconnect_clicked(self):
        if self.worker_active:
            return
        self._start_worker(self._worker_disconnect)

    def _start_worker(self, func):
        self.worker_active = True
        self.capture_button.configure(state="disabled")
        self.disconnect_button.configure(state="disabled")

        def wrapper():
            try:
                func()
            except Exception as e:
                self.post("error", str(e))
                self.post("status", "ERROR")
                self.post("button", "Connect && Arm" if self.scope is None else "Re-arm", "normal")
            finally:
                self.worker_active = False
                if self.scope is not None:
                    self.post("disconnect_state", "normal")

        threading.Thread(
            target=wrapper,
            daemon=True,
        ).start()

    def _worker_connect_and_arm(self):
        args = self.get_decode_args()

        self.post("status", "CONNECTING")
        self.post("log", "Connecting to P1375 over USB...")

        scope = Scope()
        self.scope = scope

        idn = safe_query(scope, "*IDN?")
        parts = [part.strip() for part in idn.split(",")]
        model = parts[1] if len(parts) > 1 and parts[1] else "P1375"
        firmware = parts[3] if len(parts) > 3 and parts[3] else ""
        scope_display = f"{model} {firmware}".strip()

        self.post("idn", scope_display)
        self.post("log", f"Connected: {idn}")

        self._configure_scope(scope)

        self.armed = False
        self.ready_to_capture = False

        self.post("clear_packets")
        self._arm_scope(scope, args)

    def _configure_scope(self, scope):
        memory = self.memory_var.get().strip()
        timebase = self.timebase_var.get().strip()

        self.post("status", "CONFIGURING")
        self.post(
            "log",
            f"Configuring memory={memory}, timebase={timebase}/div, AUTO sweep."
        )

        safe_write(scope, ":RUNning STOP")
        time.sleep(0.1)
        safe_write(scope, f":ACQuire:DEPMEM {memory}")
        safe_write(scope, ":ACQuire:MODE SAMPle")
        safe_write(scope, f":HORIzontal:SCALe {timebase}")
        safe_write(scope, ":TRIGger:SINGle:SWEEp AUTO")
        time.sleep(0.3)

        actual_memory = safe_query(scope, ":ACQuire:DEPMEM?")
        actual_timebase = safe_query(scope, ":HORIzontal:SCALe?")

        self.post(
            "log",
            f"Scope reports memory={actual_memory}, timebase={actual_timebase}/div."
        )

    def _arm_scope(self, scope, args):
        self.post("status", "ARMING")
        self.post("button", "Warming buffer...", "disabled")

        safe_write(scope, ":RUNning RUN")

        self.armed = True
        self.ready_to_capture = False

        if args.warmup > 0:
            self.post(
                "log",
                f"Scope running. Waiting {args.warmup:.1f}s for the deep buffer to overwrite stale memory..."
            )
            deadline = time.monotonic() + args.warmup
            while time.monotonic() < deadline:
                if self.scope is None:
                    return
                time.sleep(min(0.2, deadline - time.monotonic()))

        if self.scope is None:
            return

        self.ready_to_capture = True
        self.post("status", "ARMED")
        self.post("button", "Capture / Freeze", "normal")
        self.post("ready_bing")
        self.post(
            "capture_info",
            "Scope is running continuously. Generate events, then click Capture / Freeze."
        )
        self.post(
            "log",
            "ARMED. No waveform USB reads are performed until Capture / Freeze is clicked."
        )

    def _worker_freeze_download_decode(self):
        if self.scope is None:
            return

        args = self.get_decode_args()
        scope = self.scope

        self.ready_to_capture = False
        self.post("status", "FREEZING")
        self.post("button", "Downloading...", "disabled")
        self.post("log", "Stopping scope and freezing deep memory...")

        safe_write(scope, ":RUNning STOP")
        time.sleep(0.10)

        self.armed = False
        self.capture_number += 1

        self.post("status", "DOWNLOADING")
        self.post("log", "Downloading deep-memory CH1/CH2/CH3 data...")

        header, channels, used, total = scope.deep_all()

        self.post(
            "log",
            f"Downloaded {total:,} payload bytes; parsing capture..."
        )

        result = decode_capture(
            channels,
            args,
        )

        n = result["n"]
        period = result["period_samples"]
        rate = result["estimated_rate"]
        words = result["words"]

        if period is None or rate is None:
            raise RuntimeError(
                "Could not recover a stable CH1 clock from the capture."
            )

        history_s = n / rate

        self.post(
            "log",
            f"Measured clock period {period:.2f} samples/bit; inferred sample rate {rate:,.0f} S/s."
        )
        self.post(
            "log",
            f"Effective frozen history {history_s:.3f}s; decoded {len(words)} complete words."
        )

        if self.save_raw_var.get():
            raw_dir = Path(self.raw_dir_var.get().strip() or "arinc561_raw")
            raw_dir.mkdir(parents=True, exist_ok=True)

            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            raw_path = raw_dir / (
                f"arinc561_gui_{self.capture_number:04d}_{stamp}.npz"
            )

            np.savez_compressed(
                raw_path,
                CH1=channels["CH1"],
                CH2=channels["CH2"],
                CH3=channels["CH3"],
                header=json.dumps(header),
            )

            self.post("log", f"Saved raw capture: {raw_path}")

        runs = self._packet_rows_from_words(words)

        capture_meta = {
            "capture_number": self.capture_number,
            "samples": n,
            "period_samples": period,
            "sample_rate": rate,
            "history_s": history_s,
            "decoded_words": len(words),
            "displayed_runs": len(runs),
            "payload_bytes": total,
        }

        self.post("packets", runs, capture_meta)

        self.post("status", "CAPTURED")
        self.post("button", "Re-arm", "normal")
        self.post(
            "capture_info",
            f"Capture {self.capture_number}: {len(words)} words, {len(runs)} displayed runs, "
            f"{history_s:.3f}s history."
        )
        self.post(
            "log",
            f"Capture complete: {len(runs)} packets displayed."
        )

    def _worker_rearm(self):
        if self.scope is None:
            return

        args = self.get_decode_args()

        # Apply setup edits made since the last capture.
        self._configure_scope(self.scope)

        self.post("clear_packets")
        self._arm_scope(self.scope, args)

    def _worker_disconnect(self):
        scope = self.scope

        if scope is not None:
            try:
                safe_write(scope, ":RUNning STOP")
            except Exception:
                pass

            try:
                scope.close()
            except Exception:
                pass

        self.scope = None
        self.armed = False
        self.ready_to_capture = False

        self.post("status", "DISCONNECTED")
        self.post("idn", "-")
        self.post("button", "Connect && Arm", "normal")
        self.post("disconnect_state", "disabled")
        self.post("capture_info", "No capture loaded.")
        self.post("log", "Disconnected.")

    # ------------------------------------------------------------------
    # Packet aggregation and display
    # ------------------------------------------------------------------

    def _packet_rows_from_words(self, words):
        """
        No deduplication: every decoded packet gets its own row.
        """
        rows = []
        previous_time = None

        for source_index, word in enumerate(words, 1):
            t = word["time_s"]

            rows.append({
                "count": 1,
                "first_time_s": t,
                "last_time_s": t,
                "first_capture_word": source_index,
                "last_capture_word": source_index,
                "word": word,
                "last_word": word,
                "delta_previous_display_s": (
                    None
                    if previous_time is None
                    else t - previous_time
                ),
            })

            previous_time = t

        return rows

    def show_packets(self, runs, capture_meta):
        self.clear_packets()

        self.packet_rows = runs
        self.current_capture_meta = dict(capture_meta)

        for display_index, run in enumerate(runs, 1):
            word = run["word"]

            delta = run["delta_previous_display_s"]

            label_text = f"{word['label']:03o}"
            self._color_for_label(word["label"])

            item = self.packet_tree.insert(
                "",
                "end",
                values=(
                    display_index,
                    f"{run['first_time_s']*1000:.3f}",
                    "-" if delta is None else f"{delta*1000:.3f}",
                    label_text,
                    f"0x{word['data24']:06X}",
                ),
                tags=(
                    self._label_tag(word["label"]),
                ),
            )

            self.tree_to_packet[item] = run

        capno = capture_meta.get("capture_number", "?")
        words_count = capture_meta.get("decoded_words", len(runs))
        shown_count = capture_meta.get("displayed_runs", len(runs))
        history = float(capture_meta.get("history_s", 0.0) or 0.0)
        sample_rate = float(capture_meta.get("sample_rate", 0.0) or 0.0)

        if sample_rate > 0:
            rate_text = f"{sample_rate:,.0f} S/s inferred"
        else:
            rate_text = "sample rate unavailable"

        self.capture_info_var.set(
            f"Capture {capno}: "
            f"{words_count} RX words / "
            f"{shown_count} displayed packets / "
            f"{history:.3f}s history / "
            f"{rate_text}"
        )

        if self.packet_tree.get_children():
            first = self.packet_tree.get_children()[0]
            self.packet_tree.selection_set(first)
            self.packet_tree.focus(first)
            self.packet_tree.see(first)
            self.packet_selected()

    def packet_selected(self, event=None):
        selected = self.packet_tree.selection()

        if not selected:
            self._set_detail("No packet selected.")
            return

        run = self.tree_to_packet.get(selected[0])

        if not run:
            return

        word = run["word"]
        d = word["decoded"]

        first_ms = run["first_time_s"] * 1000.0
        lines = [
            "PACKET",
            "======",
            f"Label                : {word['label']:03o}",
            f"Raw DATA24           : 0x{word['data24']:06X}",
            f"Mixed label+payload  : 0x{word['mixed_word']:08X}",
            f"Raw transmitted bits : {word['text']}",
            "",
            "RUN / TIMING",
            "============",
            f"Capture word         : {run['first_capture_word']}",
            f"Time                 : {first_ms:.3f} ms",
            f"Sampling phase       : {word['phase']:.2f}",
            f"DATA low/high        : {word['low']:.1f} / {word['high']:.1f}",
            f"DATA threshold       : {word['threshold']:.1f}",
            "",
            "DECODED FIELDS",
            "==============",
        ]

        if d["type"] == "control":
            lines.extend([
                detail_field("REMOTE", d["remote"]),
                detail_field("PAD 01-02", f"{d['pad_01_02']:02b}"),
                detail_field("HOLD", d["hold"]),
                detail_field("BIT 04", d["bit04"]),
                detail_field("AUTO/MAN", "AUTO" if d["auto_man"] else "MAN"),
                detail_field(
                    "DATA SEL",
                    f"{d['data_sel']} ({d['data_sel_raw']:03b})"
                ),
                detail_field("WPT SEL", f"0x{d['wpt_sel']:X}"),
                detail_field("WPT CHG", d["wpt_chg"]),
                detail_field(
                    "BUTTON",
                    f"{d['button']} ({d['button_raw']:06b})"
                ),
                detail_field("PAD 20-23", f"{d['pad_20_23']:04b}"),
                "",
                "Observed INSERT bits",
                detail_field("Bit 02", d["insert_bit02"], indent="  "),
                detail_field("Bit 04", d["insert_bit04"], indent="  "),
            ])

        elif d["type"] == "display_right":
            lines.extend([
                "Right display (Label 002)",
                f"DIGIT1               : {d['digit1']} ({d['digit1_raw']:02b})",
                f"DIGIT2               : {d['digit2']:X}",
                f"DIGIT3               : {d['digit3']:X}",
                f"DIGIT4               : {d['digit4']:X}",
                f"DIGIT5               : {d['digit5']:X}",
                f"DIGIT6               : {d['digit6']:X}",
                f"EAST                 : {d['east']}",
                f"WEST                 : {d['west']}",
                f"TEST 555555 pattern  : {'YES' if d['test_pattern'] else 'no'}",
            ])

        elif d["type"] == "display_left":
            lines.extend([
                "Left display (Label 004)",
                f"DIGIT1               : {d['digit1']:X}",
                f"DIGIT2               : {d['digit2']:X}",
                f"DIGIT3               : {d['digit3']:X}",
                f"DIGIT4               : {d['digit4']:X}",
                f"DIGIT5               : {d['digit5']:X}",
                f"PAD                  : {d['pad']:02b}",
                f"NORTH                : {d['north']}",
                f"SOUTH                : {d['south']}",
                f"TEST 555555 pattern  : {'YES' if d['test_pattern'] else 'no'}",
            ])

        else:
            lines.append(
                f"Unknown label payload : 0x{word['data24']:06X}"
            )

        if self.debug_phases_var.get() and word.get("candidates"):
            lines.extend([
                "",
                "PHASE DIAGNOSTICS",
                "=================",
            ])

            for c in word["candidates"]:
                lines.extend([
                    f"Phase {c['phase']:.2f}",
                    f"  levels              : {c['low']:.1f} .. {c['high']:.1f}",
                    f"  threshold           : {c['threshold']:.1f}",
                    f"  ones                : {int(np.sum(c['bits']))}",
                    f"  bits                : {bit_string(c['bits'])}",
                ])

        self._set_detail("\n".join(lines))

    # ------------------------------------------------------------------
    # Shutdown
    # ------------------------------------------------------------------

    def on_close(self):
        if self.worker_active:
            if not messagebox.askyesno(
                APP_TITLE,
                "A scope operation is still running. Close anyway?",
            ):
                return

        try:
            if self.scope is not None:
                safe_write(self.scope, ":RUNning STOP")
                self.scope.close()
        except Exception:
            pass

        self.scope = None

        try:
            self._save_settings()
        except Exception:
            pass

        self.destroy()


def gui_main():
    set_windows_dpi_awareness()
    app = Arinc561GUI()
    app.mainloop()


if __name__ == "__main__":
    gui_main()
