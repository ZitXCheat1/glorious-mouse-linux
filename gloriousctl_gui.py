#!/usr/bin/env python3
"""
GloriousCtl GUI — Linux configurator for Glorious Model O/D mice
Same protocol as https://github.com/enkore/gloriousctl  (C reference)

Install deps:
  pip install hid
  # or: sudo apt install python3-hid libhidapi-hidraw0

One-time udev rule (no sudo needed after):
  echo 'SUBSYSTEM=="hidraw", ATTRS{idVendor}=="258a", MODE="0666"' \
       | sudo tee /etc/udev/rules.d/99-glorious.rules
  sudo udevadm control --reload-rules && sudo udevadm trigger
"""

import sys, threading, tkinter as tk
from tkinter import colorchooser, messagebox

try:
    import hid
except ImportError:
    sys.exit(
        "Missing dependency: pip install hid\n"
        "or: sudo apt install python3-hid libhidapi-hidraw0"
    )

# ── Supported devices ─────────────────────────────────────────────────────────
SUPPORTED_DEVICES = [
    (0x258A, 0x0027, "Dream Machines DM5"),
    (0x258A, 0x0033, "Glorious Model D"),
    (0x258A, 0x0036, "Glorious Model O / O-"),
]

# ── Protocol constants (from gloriousctl.c) ───────────────────────────────────
REPORT_ID_CMD    = 0x05
REPORT_ID_CONFIG = 0x04
CMD_CONFIG       = 0x11
CMD_DEBOUNCE     = 0x1A
CMD_BATTERY      = 0x1D
CMD_FIRMWARE     = 0x01
CONFIG_SIZE      = 520
CONFIG_SIZE_USED = 131
NUM_DPIS         = 6
XY_INDEPENDENT   = 0x80

RGB_EFFECTS = {
    "off":        0x00,
    "glorious":   0x01,
    "single":     0x02,
    "breathing7": 0x03,
    "tail":       0x04,
    "breathing":  0x05,
    "rave":       0x07,
    "wave":       0x09,
    "breathing1": 0x0A,
}
EFFECT_BY_ID = {v: k for k, v in RGB_EFFECTS.items()}
EFFECT_LABELS = {
    "off":        "OFF",
    "glorious":   "GLORIOUS",
    "single":     "SINGLE COLOR",
    "breathing":  "BREATHING RGB",
    "breathing7": "7-COLOR BREATHING",
    "breathing1": "SINGLE BREATHING",
    "tail":       "TAIL",
    "rave":       "RAVE",
    "wave":       "WAVE",
}
LABEL_TO_KEY   = {v: k for k, v in EFFECT_LABELS.items()}
EFFECT_N_COLORS = {
    "off": 0, "glorious": 0, "breathing": 0, "tail": 0, "wave": 0,
    "single": 1, "breathing1": 1, "rave": 2, "breathing7": 7,
}

# ── Color palette ─────────────────────────────────────────────────────────────
C_BG       = "#0d0d0d"    # window background
C_PANEL    = "#141414"    # left mouse panel
C_CARD     = "#1a1a1a"    # section cards
C_BORDER   = "#2a2a2a"    # card borders
C_ACTIVE   = "#ff4e00"    # Glorious orange accent
C_ACTIVE2  = "#cc3e00"
C_TEXT     = "#f0f0f0"
C_SUBTEXT  = "#888888"
C_INPUT_BG = "#1f1f1f"
C_INPUT_BD = "#333333"
C_BTN      = "#1e1e1e"
C_BTN_HVR  = "#2a2a2a"

FONT       = ("Segoe UI", 10)
FONT_SM    = ("Segoe UI", 9)
FONT_BOLD  = ("Segoe UI", 10, "bold")
FONT_LBL   = ("Segoe UI", 8)
FONT_HEAD  = ("Segoe UI", 11, "bold")
FONT_TITLE = ("Segoe UI", 13, "bold")

# ── Helpers ───────────────────────────────────────────────────────────────────

def clamp(v, lo, hi):   return max(lo, min(hi, v))
def cfg2dpi(v):          return (v + 1) * 100
def dpi2cfg(d):          return d // 100 - 1
def rgb_hex(r, g, b):   return f"#{r:02X}{g:02X}{b:02X}"
def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))


# ── Config struct (offsets from gloriousctl.c packed struct) ──────────────────
class MouseConfig:
    @staticmethod
    def _rbg(b, o):   return (b[o], b[o+2], b[o+1])       # RBG8 → RGB
    @staticmethod
    def _set_rbg(b, o, c): b[o], b[o+1], b[o+2] = c[0], c[2], c[1]  # RGB → RBG8

    def __init__(self, raw: bytearray = None):
        self.raw = raw if raw is not None else bytearray(CONFIG_SIZE)
        self._parse()

    def _parse(self):
        r = self.raw
        self.config1          = r[10]
        b11                   = r[11]
        self.dpi_count        = b11 & 0x0F
        self.active_dpi       = (b11 >> 4) & 0x0F
        self.dpi_enabled      = r[12]                           # bit set = disabled
        self.dpi              = list(r[13:29])
        self.dpi_color        = [(r[29+i*3], r[29+i*3+1], r[29+i*3+2]) for i in range(8)]
        self.rgb_effect       = r[53]
        self.glorious_mode    = r[54]
        self.glorious_dir     = r[55]
        self.single_mode      = r[56]
        self.single_color     = self._rbg(r, 57)
        self.breathing7_mode  = r[60]
        self.breathing7_count = r[61]
        self.b7_colors        = [self._rbg(r, 62+i*3) for i in range(7)]
        self.tail_mode        = r[83]
        self.unk4             = bytearray(r[84:117])
        self.rave_mode        = r[117]
        self.rave_colors      = [self._rbg(r, 118+i*3) for i in range(2)]
        self.wave_mode        = r[124]
        self.b1_mode          = r[125]
        self.b1_color         = self._rbg(r, 126)
        self.unk5             = r[129]
        self.lod              = r[130]

    def pack(self) -> bytearray:
        r = bytearray(self.raw)
        r[0]  = REPORT_ID_CONFIG
        r[3]  = CONFIG_SIZE_USED - 8
        r[10] = self.config1
        r[11] = (self.dpi_count & 0x0F) | ((self.active_dpi & 0x0F) << 4)
        r[12] = self.dpi_enabled
        for i in range(16): r[13+i] = self.dpi[i]
        for i in range(8):
            c = self.dpi_color[i]; r[29+i*3:29+i*3+3] = c
        r[53] = self.rgb_effect
        r[54] = self.glorious_mode; r[55] = self.glorious_dir
        r[56] = self.single_mode;   self._set_rbg(r, 57, self.single_color)
        r[60] = self.breathing7_mode; r[61] = self.breathing7_count
        for i in range(7): self._set_rbg(r, 62+i*3, self.b7_colors[i])
        r[83] = self.tail_mode;   r[84:117] = self.unk4
        r[117] = self.rave_mode
        for i in range(2): self._set_rbg(r, 118+i*3, self.rave_colors[i])
        r[124] = self.wave_mode; r[125] = self.b1_mode
        self._set_rbg(r, 126, self.b1_color)
        r[129] = self.unk5; r[130] = self.lod
        return r


# ── HID device wrapper ────────────────────────────────────────────────────────
class GloriousMouse:
    def __init__(self):
        self.dev  = None
        self.name = ""

    def detect(self):
        for vid, pid, name in SUPPORTED_DEVICES:
            for info in hid.enumerate(vid, pid):
                if info["interface_number"] == 1:
                    self.name = name
                    return info["path"]
        return None

    def open(self) -> bool:
        p = self.detect()
        if not p: return False
        d = hid.device()
        d.open_path(p)
        self.dev = d
        return True

    def close(self):
        if self.dev: self.dev.close(); self.dev = None

    def _cmd(self, *b) -> bytes:
        pay = bytes(b) + b"\x00" * (6 - len(b))
        self.dev.send_feature_report(pay[:6])
        return self.dev.get_feature_report(pay[0], 6)

    def firmware(self) -> str:
        r = self._cmd(REPORT_ID_CMD, CMD_FIRMWARE)
        return r[2:6].decode("ascii", errors="replace").rstrip("\x00")

    def debounce_ms(self) -> int:
        r = self._cmd(REPORT_ID_CMD, CMD_DEBOUNCE)
        return r[2] * 2

    def set_debounce(self, ms: int):
        self.dev.send_feature_report(bytes([REPORT_ID_CMD, CMD_DEBOUNCE, ms // 2, 0, 0, 0]))

    def battery(self):
        try:
            r = self._cmd(REPORT_ID_CMD, CMD_BATTERY)
            if r[1] == CMD_BATTERY and r[2] <= 100:
                return r[2], bool(r[3] & 1), r[4] | (r[5] << 8)
        except Exception: pass
        return None

    def read_config(self) -> MouseConfig:
        self.dev.send_feature_report(bytes([REPORT_ID_CMD, CMD_CONFIG, 0, 0, 0, 0]))
        raw = bytearray(self.dev.get_feature_report(REPORT_ID_CONFIG, CONFIG_SIZE))
        return MouseConfig(raw)

    def write_config(self, cfg: MouseConfig):
        self.dev.send_feature_report(bytes(cfg.pack()[:CONFIG_SIZE]))

    def read_input(self, timeout_ms=500):
        return self.dev.read(8, timeout=timeout_ms)


# ── Shared tk widgets ─────────────────────────────────────────────────────────

def flat_button(parent, text, cmd, width=None, bg=C_BTN, fg=C_TEXT,
                font=FONT, activecolor=C_BTN_HVR):
    kw = dict(text=text, command=cmd, bg=bg, fg=fg, font=font,
               relief="flat", bd=0, cursor="hand2",
               activebackground=activecolor, activeforeground=fg,
               highlightthickness=0)
    if width: kw["width"] = width
    btn = tk.Button(parent, **kw)
    return btn

def label(parent, text, fg=C_TEXT, font=FONT, **kw):
    return tk.Label(parent, text=text, bg=C_CARD, fg=fg, font=font, **kw)

def card(parent, title=None, pady=8):
    outer = tk.Frame(parent, bg=C_BORDER, padx=1, pady=1)
    inner = tk.Frame(outer, bg=C_CARD)
    inner.pack(fill="both", expand=True)
    if title:
        tk.Label(inner, text=title, bg=C_CARD, fg=C_SUBTEXT,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=10, pady=(8, 0))
    return outer, inner


class ColorDot(tk.Canvas):
    """Small circle that shows a color and opens picker on click."""
    SIZE = 20

    def __init__(self, parent, rgb=(255, 255, 255), on_change=None, **kw):
        super().__init__(parent, width=self.SIZE, height=self.SIZE,
                         bg=C_CARD, highlightthickness=0, cursor="hand2", **kw)
        self._rgb = rgb
        self._cb  = on_change
        self._dot = self.create_oval(2, 2, self.SIZE-2, self.SIZE-2,
                                     fill=rgb_hex(*rgb), outline="#444")
        self.bind("<Button-1>", self._pick)

    def _pick(self, _=None):
        res = colorchooser.askcolor(color=rgb_hex(*self._rgb), title="Pick color")
        if res[0]:
            self.set_rgb(tuple(int(c) for c in res[0]))
            if self._cb: self._cb(self._rgb)

    def set_rgb(self, rgb):
        self._rgb = tuple(int(c) for c in rgb)
        self.itemconfigure(self._dot, fill=rgb_hex(*self._rgb))

    def get_rgb(self): return self._rgb


# ── Main application ──────────────────────────────────────────────────────────
class App(tk.Tk):
    # ── Tab IDs
    TAB_PERF  = "performance"
    TAB_LIGHT = "lighting"
    TAB_ADV   = "advanced"
    TAB_LOG   = "log"

    def __init__(self):
        super().__init__()
        self.title("Glorious Mouse — Linux Configuration")
        self.configure(bg=C_BG)
        self.geometry("860x600")
        self.minsize(820, 560)

        self.mouse = GloriousMouse()
        self.cfg: MouseConfig | None = None
        self._listen_active = False
        self._tab = tk.StringVar(value=self.TAB_PERF)

        self._build()
        self.after(150, self._auto_connect)

    # ═══════════════════════════════════════════════════════════════════════════
    #  UI construction
    # ═══════════════════════════════════════════════════════════════════════════

    def _build(self):
        # ── Root layout: left panel │ right content
        root = tk.Frame(self, bg=C_BG)
        root.pack(fill="both", expand=True)

        self._build_left(root)

        right = tk.Frame(root, bg=C_BG)
        right.pack(side="left", fill="both", expand=True)

        self._build_topbar(right)
        self._build_tabs(right)
        self._build_content(right)
        self._build_bottombar(right)

    # ── Left panel: mouse silhouette ──────────────────────────────────────────

    def _build_left(self, parent):
        panel = tk.Frame(parent, bg=C_PANEL, width=200)
        panel.pack(side="left", fill="y")
        panel.pack_propagate(False)

        # Logo
        tk.Label(panel, text="GLORIOUS", bg=C_PANEL, fg=C_TEXT,
                 font=("Segoe UI", 14, "bold")).pack(pady=(20, 4))
        tk.Label(panel, text="MODEL O / D", bg=C_PANEL, fg=C_SUBTEXT,
                 font=("Segoe UI", 8)).pack(pady=(0, 20))

        tk.Frame(panel, bg=C_BORDER, height=1).pack(fill="x", padx=16, pady=(0, 16))

        # Mouse silhouette canvas
        cvs = tk.Canvas(panel, width=160, height=220,
                        bg=C_PANEL, highlightthickness=0)
        cvs.pack(pady=8)
        self._mouse_canvas = cvs
        self._draw_mouse(cvs)

        tk.Frame(panel, bg=C_BORDER, height=1).pack(fill="x", padx=16, pady=16)

        # Status block
        self._dev_label = tk.Label(panel, text="No device", bg=C_PANEL,
                                   fg=C_SUBTEXT, font=FONT_SM, wraplength=160)
        self._dev_label.pack(pady=2)

        self._fw_label = tk.Label(panel, text="", bg=C_PANEL,
                                  fg=C_SUBTEXT, font=FONT_LBL)
        self._fw_label.pack(pady=1)

        self._bat_label = tk.Label(panel, text="", bg=C_PANEL,
                                   fg=C_SUBTEXT, font=FONT_LBL)
        self._bat_label.pack(pady=1)

        # Connect button
        tk.Frame(panel, bg=C_BORDER, height=1).pack(fill="x", padx=16, pady=16)
        self._btn_connect = flat_button(panel, "CONNECT", self._connect,
                                        bg=C_ACTIVE, fg="white",
                                        activecolor=C_ACTIVE2,
                                        font=("Segoe UI", 9, "bold"))
        self._btn_connect.pack(fill="x", padx=16, pady=(0, 8))

    def _draw_mouse(self, cvs):
        """Draw a top-down Model O silhouette using canvas primitives."""
        # Body (honeycomb shell)
        points = [
            80, 10,    # nose top
            108, 20,   # right shoulder
            125, 55,
            128, 110,
            120, 165,
            100, 205,
            80, 218,   # tail
            60, 205,
            40, 165,
            32, 110,
            35, 55,
            52, 20,
        ]
        cvs.create_polygon(points, fill="#1e1e1e", outline="#3a3a3a", width=2)

        # Left button
        lpts = [80,12, 52,22, 36,58, 36,100, 78,100, 78,12]
        cvs.create_polygon(lpts, fill="#252525", outline="#333", width=1)

        # Right button
        rpts = [80,12, 108,22, 124,58, 124,100, 82,100, 82,12]
        cvs.create_polygon(rpts, fill="#252525", outline="#333", width=1)

        # Scroll wheel
        cvs.create_rectangle(70, 42, 90, 78, fill="#181818", outline="#444", width=1)
        cvs.create_line(70, 55, 90, 55, fill="#444")
        cvs.create_line(70, 65, 90, 65, fill="#444")

        # Center divider seam
        cvs.create_line(80, 12, 80, 100, fill="#111", width=2)

        # Logo text at bottom of mouse
        cvs.create_text(80, 190, text="G", fill="#444", font=("Segoe UI", 18, "bold"))

        # RGB underglow strip (will be colored when config loads)
        self._rgb_strip = cvs.create_oval(
            30, 95, 130, 225, outline="#ff4e00", width=2, fill=""
        )
        cvs.create_text(80, 237, text="RGB PREVIEW", fill="#444", font=FONT_LBL)

    def _set_mouse_rgb(self, rgb):
        self._mouse_canvas.itemconfigure(
            self._rgb_strip, outline=rgb_hex(*rgb)
        )

    # ── Top bar ───────────────────────────────────────────────────────────────

    def _build_topbar(self, parent):
        bar = tk.Frame(parent, bg=C_BG, height=48)
        bar.pack(fill="x", padx=16, pady=(12, 0))
        bar.pack_propagate(False)

        self._read_btn = flat_button(bar, "READ", self._read,
                                     bg=C_INPUT_BG, fg=C_SUBTEXT,
                                     font=("Segoe UI", 8, "bold"))
        self._read_btn.pack(side="right", padx=4, pady=8)
        self._read_btn.configure(state="disabled", cursor="arrow")

        self._apply_btn = flat_button(bar, "APPLY", self._apply,
                                      bg=C_ACTIVE, fg="white",
                                      activecolor=C_ACTIVE2,
                                      font=("Segoe UI", 8, "bold"))
        self._apply_btn.pack(side="right", padx=4, pady=8)
        self._apply_btn.configure(state="disabled", cursor="arrow")

        self._listen_btn = flat_button(bar, "LISTEN", self._toggle_listen,
                                       bg=C_INPUT_BG, fg=C_SUBTEXT,
                                       font=("Segoe UI", 8, "bold"))
        self._listen_btn.pack(side="right", padx=4, pady=8)
        self._listen_btn.configure(state="disabled", cursor="arrow")

    def _enable_controls(self, on: bool):
        state = "normal" if on else "disabled"
        cursor = "hand2" if on else "arrow"
        fg_r   = C_TEXT if on else C_SUBTEXT
        for btn in (self._read_btn, self._listen_btn):
            btn.configure(state=state, cursor=cursor, fg=fg_r)
        self._apply_btn.configure(state=state, cursor=cursor)

    # ── Tab bar ───────────────────────────────────────────────────────────────

    def _build_tabs(self, parent):
        bar = tk.Frame(parent, bg=C_BG)
        bar.pack(fill="x", padx=16, pady=(4, 0))

        self._tab_btns = {}
        tabs = [
            (self.TAB_PERF,  "PERFORMANCE"),
            (self.TAB_LIGHT, "LIGHTING"),
            (self.TAB_ADV,   "ADVANCED"),
            (self.TAB_LOG,   "LOG"),
        ]
        for key, label_ in tabs:
            btn = tk.Button(
                bar, text=label_, bg=C_BG, fg=C_SUBTEXT,
                font=("Segoe UI", 9, "bold"), relief="flat", bd=0,
                cursor="hand2", highlightthickness=0, padx=12, pady=6,
                activebackground=C_BG, activeforeground=C_TEXT,
                command=lambda k=key: self._switch_tab(k)
            )
            btn.pack(side="left", padx=2)
            self._tab_btns[key] = btn

        tk.Frame(parent, bg=C_BORDER, height=1).pack(fill="x", padx=16, pady=(4, 8))
        self._switch_tab(self.TAB_PERF)

    def _switch_tab(self, key: str):
        self._tab.set(key)
        for k, b in self._tab_btns.items():
            if k == key:
                b.configure(fg=C_ACTIVE)
            else:
                b.configure(fg=C_SUBTEXT)
        for k, f in self._tab_frames.items() if hasattr(self, "_tab_frames") else []:
            f.pack_forget() if k != key else f.pack(fill="both", expand=True, padx=16)

    # ── Content area ──────────────────────────────────────────────────────────

    def _build_content(self, parent):
        self._content = tk.Frame(parent, bg=C_BG)
        self._content.pack(fill="both", expand=True, padx=16)

        self._tab_frames = {
            self.TAB_PERF:  self._build_perf_tab(self._content),
            self.TAB_LIGHT: self._build_light_tab(self._content),
            self.TAB_ADV:   self._build_adv_tab(self._content),
            self.TAB_LOG:   self._build_log_tab(self._content),
        }
        # Show first tab
        self._tab_frames[self.TAB_PERF].pack(fill="both", expand=True)

    def _switch_tab(self, key: str):
        self._tab.set(key)
        for k, b in self._tab_btns.items():
            b.configure(fg=C_ACTIVE if k == key else C_SUBTEXT)
        if hasattr(self, "_tab_frames"):
            for k, f in self._tab_frames.items():
                f.pack_forget()
            self._tab_frames[key].pack(fill="both", expand=True)

    # ── Performance tab ───────────────────────────────────────────────────────

    def _build_perf_tab(self, parent):
        frame = tk.Frame(parent, bg=C_BG)

        outer, inner = card(frame, "DPI / CPI PROFILES")
        outer.pack(fill="x", pady=(0, 10))

        # Header row
        hdr = tk.Frame(inner, bg=C_CARD)
        hdr.pack(fill="x", padx=10, pady=(4, 0))
        for col, (txt, w) in enumerate([
            ("#", 2), ("ENABLED", 7), ("DPI", 8), ("COLOR", 6), ("ACTIVE", 7)
        ]):
            tk.Label(hdr, text=txt, bg=C_CARD, fg=C_SUBTEXT,
                     font=("Segoe UI", 8, "bold"), width=w,
                     anchor="w").grid(row=0, column=col, padx=4, pady=4)

        self._dpi_en    = []
        self._dpi_val   = []
        self._dpi_dot   = []
        self._active_dpi_var = tk.IntVar(value=0)

        DEFAULT_DPIS   = [400, 800, 1200, 2400, 3200, 6400]
        DEFAULT_COLORS = [
            (255, 0, 0), (255, 165, 0), (255, 255, 0),
            (0, 255, 0), (0, 128, 255), (148, 0, 211)
        ]

        for i in range(NUM_DPIS):
            row = tk.Frame(inner, bg=C_CARD)
            row.pack(fill="x", padx=10, pady=2)

            tk.Label(row, text=str(i+1), bg=C_CARD, fg=C_SUBTEXT,
                     font=FONT_SM, width=2, anchor="w").grid(row=0, column=0, padx=4)

            en = tk.BooleanVar(value=True)
            self._dpi_en.append(en)
            chk = tk.Checkbutton(row, variable=en, bg=C_CARD,
                                  activebackground=C_CARD,
                                  selectcolor=C_INPUT_BG,
                                  fg=C_TEXT, highlightthickness=0)
            chk.grid(row=0, column=1, padx=12)

            val = tk.IntVar(value=DEFAULT_DPIS[i])
            self._dpi_val.append(val)
            spin = tk.Spinbox(
                row, from_=100, to=12000, increment=100, textvariable=val,
                width=6, bg=C_INPUT_BG, fg=C_TEXT, insertbackground=C_TEXT,
                buttonbackground=C_BORDER, relief="flat",
                font=FONT, disabledbackground=C_INPUT_BG,
                highlightthickness=1, highlightbackground=C_INPUT_BD,
                highlightcolor=C_ACTIVE,
            )
            spin.grid(row=0, column=2, padx=4)

            dot = ColorDot(row, rgb=DEFAULT_COLORS[i],
                           on_change=lambda c: self._set_mouse_rgb(c))
            dot.grid(row=0, column=3, padx=14)
            self._dpi_dot.append(dot)

            rb = tk.Radiobutton(row, variable=self._active_dpi_var, value=i,
                                bg=C_CARD, activebackground=C_CARD,
                                selectcolor=C_INPUT_BG,
                                highlightthickness=0)
            rb.grid(row=0, column=4, padx=14)

        # Polling rate
        outer2, inner2 = card(frame, "POLLING RATE")
        outer2.pack(fill="x", pady=(0, 10))

        self._poll_var = tk.IntVar(value=1000)
        poll_row = tk.Frame(inner2, bg=C_CARD)
        poll_row.pack(fill="x", padx=10, pady=8)
        for hz in (125, 250, 500, 1000):
            rb = tk.Radiobutton(
                poll_row, text=f"{hz} Hz", variable=self._poll_var, value=hz,
                bg=C_CARD, fg=C_TEXT, font=FONT_SM,
                activebackground=C_CARD, selectcolor=C_INPUT_BG,
                highlightthickness=0
            )
            rb.pack(side="left", padx=16)

        return frame

    # ── Lighting tab ──────────────────────────────────────────────────────────

    def _build_light_tab(self, parent):
        frame = tk.Frame(parent, bg=C_BG)

        outer, inner = card(frame, "EFFECT")
        outer.pack(fill="x", pady=(0, 10))

        effect_keys   = list(EFFECT_LABELS.keys())
        effect_labels = list(EFFECT_LABELS.values())
        self._effect_var = tk.StringVar(value=effect_labels[0])

        row_eff = tk.Frame(inner, bg=C_CARD)
        row_eff.pack(fill="x", padx=10, pady=8)

        self._eff_btns = {}
        for i, (key, lbl) in enumerate(EFFECT_LABELS.items()):
            btn = tk.Button(
                row_eff, text=lbl, bg=C_INPUT_BG, fg=C_SUBTEXT,
                font=("Segoe UI", 8), relief="flat", bd=0,
                cursor="hand2", highlightthickness=0, padx=8, pady=4,
                activebackground=C_ACTIVE, activeforeground="white",
                command=lambda k=key, l=lbl: self._select_effect(k, l)
            )
            btn.grid(row=i//5, column=i%5, padx=4, pady=3, sticky="w")
            self._eff_btns[key] = btn

        # Brightness & Speed
        outer2, inner2 = card(frame, "BRIGHTNESS  /  SPEED")
        outer2.pack(fill="x", pady=(0, 10))

        self._brightness_var = tk.IntVar(value=4)
        self._speed_var      = tk.IntVar(value=2)

        for r, (lbl, var, lo, hi) in enumerate([
            ("BRIGHTNESS", self._brightness_var, 0, 4),
            ("SPEED",      self._speed_var,      0, 3),
        ]):
            row_s = tk.Frame(inner2, bg=C_CARD)
            row_s.pack(fill="x", padx=10, pady=5)
            tk.Label(row_s, text=lbl, bg=C_CARD, fg=C_SUBTEXT,
                     font=("Segoe UI", 8, "bold"), width=12, anchor="w").pack(side="left")
            val_lbl = tk.Label(row_s, text=str(var.get()), bg=C_CARD,
                               fg=C_TEXT, font=FONT_SM, width=2)
            val_lbl.pack(side="right", padx=6)
            var.trace_add("write", lambda *_, v=var, l=val_lbl: l.configure(text=str(v.get())))
            tk.Scale(
                row_s, from_=lo, to=hi, orient="horizontal", variable=var,
                length=220, bg=C_CARD, fg=C_SUBTEXT, troughcolor=C_INPUT_BG,
                highlightthickness=0, bd=0, activebackground=C_ACTIVE,
                sliderrelief="flat", showvalue=False,
            ).pack(side="left", padx=6)

        # Color pickers
        self._colors_outer, self._colors_inner = card(frame, "COLORS")
        self._colors_outer.pack(fill="x", pady=(0, 10))
        self._lighting_dots: list[ColorDot] = []
        self._select_effect("off", "OFF")

        return frame

    def _select_effect(self, key: str, label: str):
        self._effect_var.set(label)
        for k, b in self._eff_btns.items():
            if k == key:
                b.configure(bg=C_ACTIVE, fg="white")
            else:
                b.configure(bg=C_INPUT_BG, fg=C_SUBTEXT)
        self._rebuild_color_dots(key)

    def _rebuild_color_dots(self, key: str, preset=None):
        for w in self._colors_inner.winfo_children():
            w.destroy()
        self._lighting_dots = []
        n = EFFECT_N_COLORS.get(key, 0)
        if n == 0:
            tk.Label(self._colors_inner, text="No color for this effect.",
                     bg=C_CARD, fg=C_SUBTEXT, font=FONT_SM).pack(padx=10, pady=8)
            return
        row_c = tk.Frame(self._colors_inner, bg=C_CARD)
        row_c.pack(padx=10, pady=8, anchor="w")
        for i in range(n):
            col_f = tk.Frame(row_c, bg=C_CARD)
            col_f.pack(side="left", padx=10)
            rgb = preset[i] if preset and i < len(preset) else (255, 255, 255)
            tk.Label(col_f, text=f"C{i+1}", bg=C_CARD, fg=C_SUBTEXT,
                     font=FONT_LBL).pack()
            dot = ColorDot(col_f, rgb=rgb)
            dot.pack(pady=2)
            self._lighting_dots.append(dot)

    # ── Advanced tab ──────────────────────────────────────────────────────────

    def _build_adv_tab(self, parent):
        frame = tk.Frame(parent, bg=C_BG)

        # Debounce
        outer, inner = card(frame, "CLICK DEBOUNCE TIME")
        outer.pack(fill="x", pady=(0, 10))

        tk.Label(inner, text="4–16 ms, even numbers.  Lower = faster click response.",
                 bg=C_CARD, fg=C_SUBTEXT, font=FONT_SM).pack(padx=10, pady=(6, 0), anchor="w")

        self._debounce_var = tk.IntVar(value=8)
        self._debounce_lbl = tk.Label(inner, text="8 ms", bg=C_CARD,
                                       fg=C_TEXT, font=FONT_BOLD)

        row_d = tk.Frame(inner, bg=C_CARD)
        row_d.pack(fill="x", padx=10, pady=8)
        tk.Scale(
            row_d, from_=4, to=16, orient="horizontal", variable=self._debounce_var,
            length=220, bg=C_CARD, fg=C_SUBTEXT, troughcolor=C_INPUT_BG,
            highlightthickness=0, bd=0, activebackground=C_ACTIVE,
            sliderrelief="flat", showvalue=False, command=self._snap_debounce,
        ).pack(side="left")
        self._debounce_lbl.pack(side="left", padx=10)

        # Lift-off distance
        outer2, inner2 = card(frame, "LIFT-OFF DISTANCE")
        outer2.pack(fill="x", pady=(0, 10))

        self._lod_var = tk.IntVar(value=1)
        row_l = tk.Frame(inner2, bg=C_CARD)
        row_l.pack(padx=10, pady=8, anchor="w")
        for val, txt in [(1, "2 mm"), (2, "3 mm")]:
            tk.Radiobutton(row_l, text=txt, variable=self._lod_var, value=val,
                           bg=C_CARD, fg=C_TEXT, font=FONT,
                           activebackground=C_CARD, selectcolor=C_INPUT_BG,
                           highlightthickness=0).pack(side="left", padx=16)

        return frame

    def _snap_debounce(self, *_):
        v = self._debounce_var.get()
        s = clamp(round(v / 2) * 2, 4, 16)
        self._debounce_var.set(s)
        self._debounce_lbl.configure(text=f"{s} ms")

    # ── Log tab ───────────────────────────────────────────────────────────────

    def _build_log_tab(self, parent):
        frame = tk.Frame(parent, bg=C_BG)
        outer, inner = card(frame)
        outer.pack(fill="both", expand=True)

        self._log_box = tk.Text(
            inner, bg="#080808", fg="#888888", font=("Consolas", 9),
            relief="flat", state="disabled", wrap="word",
            insertbackground=C_TEXT, padx=6, pady=6,
        )
        sb = tk.Scrollbar(inner, command=self._log_box.yview,
                          bg=C_CARD, troughcolor=C_CARD, relief="flat")
        self._log_box.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self._log_box.pack(fill="both", expand=True)
        return frame

    # ── Bottom bar ────────────────────────────────────────────────────────────

    def _build_bottombar(self, parent):
        bar = tk.Frame(parent, bg=C_BG, height=32)
        bar.pack(fill="x", side="bottom", padx=16, pady=(0, 8))
        bar.pack_propagate(False)

        self._status_lbl = tk.Label(
            bar, text="Not connected — click CONNECT to detect your mouse",
            bg=C_BG, fg=C_SUBTEXT, font=FONT_LBL, anchor="w"
        )
        self._status_lbl.pack(side="left", fill="y")

        tk.Label(bar, text="github.com/gloriousctl-linux",
                 bg=C_BG, fg="#333", font=FONT_LBL).pack(side="right")

    # ═══════════════════════════════════════════════════════════════════════════
    #  Device logic
    # ═══════════════════════════════════════════════════════════════════════════

    def _log(self, msg: str):
        self._log_box.configure(state="normal")
        self._log_box.insert("end", msg + "\n")
        self._log_box.see("end")
        self._log_box.configure(state="disabled")

    def _status(self, msg: str, color=C_SUBTEXT):
        self._status_lbl.configure(text=msg, fg=color)

    def _auto_connect(self):
        if self.mouse.detect():
            self._connect()

    def _connect(self):
        try:
            if not self.mouse.open():
                self._dev_label.configure(text="No device found", fg=C_SUBTEXT)
                self._status("No supported device detected — check USB connection", "#ff6b6b")
                messagebox.showerror(
                    "Device Not Found",
                    "No Glorious / DM5 mouse detected.\n\n"
                    "Udev rule to avoid needing root:\n"
                    "  echo 'SUBSYSTEM==\"hidraw\", ATTRS{idVendor}==\"258a\", MODE=\"0666\"' \\\n"
                    "    | sudo tee /etc/udev/rules.d/99-glorious.rules\n"
                    "  sudo udevadm control --reload-rules && sudo udevadm trigger"
                )
                return

            self._dev_label.configure(text=self.mouse.name, fg=C_TEXT)
            self._enable_controls(True)

            fw = self.mouse.firmware()
            self._fw_label.configure(text=f"FW {fw}", fg=C_SUBTEXT)

            bat = self.mouse.battery()
            if bat:
                lvl, charging, _ = bat
                bat_color = "#6fcf97" if lvl > 50 else "#f2c94c" if lvl > 20 else "#eb5757"
                self._bat_label.configure(
                    text=f"{'⚡' if charging else '🔋'} {lvl}%", fg=bat_color)

            self._status(f"Connected: {self.mouse.name}  ·  FW {fw}", "#6fcf97")
            self._log(f"Connected to {self.mouse.name}  (firmware {fw})")
            if bat:
                self._log(f"Battery: {bat[0]}%  {'charging' if bat[1] else 'discharging'}")
            self._read()

        except Exception as e:
            self._status(f"Error: {e}", "#eb5757")
            self._log(f"ERROR: {e}")
            messagebox.showerror("Connection Error", str(e))

    def _read(self):
        try:
            self.cfg = self.mouse.read_config()
            self._populate_ui(self.cfg)
            self._status(f"Config loaded from {self.mouse.name}", "#6fcf97")
            self._log("Config read successfully.")
        except Exception as e:
            self._log(f"Read error: {e}")
            messagebox.showerror("Read Error", str(e))

    def _populate_ui(self, cfg: MouseConfig):
        xy = bool(cfg.config1 & XY_INDEPENDENT)
        for i in range(NUM_DPIS):
            self._dpi_en[i].set(not bool(cfg.dpi_enabled & (1 << i)))
            raw = cfg.dpi[i*2] if xy else cfg.dpi[i]
            self._dpi_val[i].set(cfg2dpi(raw))
            self._dpi_dot[i].set_rgb(cfg.dpi_color[i])
        self._active_dpi_var.set(cfg.active_dpi)

        effect_key = EFFECT_BY_ID.get(cfg.rgb_effect, "off")
        self._select_effect(effect_key, EFFECT_LABELS.get(effect_key, "OFF"))

        mode_map = {
            "glorious": cfg.glorious_mode, "single": cfg.single_mode,
            "breathing7": cfg.breathing7_mode, "breathing1": cfg.b1_mode,
            "tail": cfg.tail_mode, "rave": cfg.rave_mode, "wave": cfg.wave_mode,
        }
        mode = mode_map.get(effect_key, 0)
        self._brightness_var.set(clamp((mode >> 4) & 0x0F, 0, 4))
        self._speed_var.set(clamp(mode & 0x0F, 0, 3))

        preset = {
            "single":     [cfg.single_color],
            "breathing1": [cfg.b1_color],
            "breathing7": list(cfg.b7_colors),
            "rave":       list(cfg.rave_colors),
        }.get(effect_key)
        self._rebuild_color_dots(effect_key, preset)

        # Update RGB preview on mouse silhouette with first DPI color
        if cfg.dpi_color:
            self._set_mouse_rgb(cfg.dpi_color[cfg.active_dpi])

        self._debounce_var.set(self.mouse.debounce_ms())
        self._snap_debounce()
        self._lod_var.set(cfg.lod or 1)

    def _apply(self):
        if not self.cfg:
            messagebox.showwarning("No Config", "Read the config from the mouse first.")
            return
        try:
            cfg = self.cfg
            cfg.dpi_enabled = 0xFF
            cfg.dpi_count   = 0
            for i in range(NUM_DPIS):
                if self._dpi_en[i].get():
                    cfg.dpi[i]       = clamp(dpi2cfg(self._dpi_val[i].get()), 0, 0x77)
                    cfg.dpi_enabled &= ~(1 << i)
                    cfg.dpi_count   += 1
                cfg.dpi_color[i] = self._dpi_dot[i].get_rgb()
            cfg.active_dpi = self._active_dpi_var.get()

            key           = LABEL_TO_KEY.get(self._effect_var.get(), "off")
            cfg.rgb_effect = RGB_EFFECTS.get(key, 0)
            brightness    = clamp(self._brightness_var.get(), 0, 4)
            speed         = clamp(self._speed_var.get(), 0, 3)
            mode          = speed | (brightness << 4)
            colors        = [d.get_rgb() for d in self._lighting_dots]

            if key == "glorious":    cfg.glorious_mode  = mode
            elif key == "single":    cfg.single_mode = mode; cfg.single_color = colors[0] if colors else (255,255,255)
            elif key in ("breathing","breathing7"):
                cfg.breathing7_mode = mode; cfg.breathing7_count = 7
                for i, c in enumerate(colors[:7]): cfg.b7_colors[i] = c
            elif key == "breathing1": cfg.b1_mode = mode; cfg.b1_color = colors[0] if colors else (255,255,255)
            elif key == "tail":      cfg.tail_mode  = mode
            elif key == "rave":
                cfg.rave_mode = mode
                for i, c in enumerate(colors[:2]): cfg.rave_colors[i] = c
            elif key == "wave":      cfg.wave_mode  = mode

            self.mouse.set_debounce(clamp(self._debounce_var.get(), 4, 16))
            cfg.lod = self._lod_var.get()

            self.mouse.write_config(cfg)
            self._status("Config applied to mouse.", "#6fcf97")
            self._log("Config written to mouse successfully.")
            messagebox.showinfo("Done", "Mouse configuration saved!")

        except Exception as e:
            self._log(f"Apply error: {e}")
            messagebox.showerror("Write Error", str(e))

    def _toggle_listen(self):
        if self._listen_active:
            self._listen_active = False
            self._listen_btn.configure(text="LISTEN", fg=C_SUBTEXT)
            self._log("Stopped listening.")
        else:
            self._listen_active = True
            self._listen_btn.configure(text="STOP", fg=C_ACTIVE)
            self._log("Listening for DPI changes — press the DPI button on the mouse...")
            threading.Thread(target=self._listen_loop, daemon=True).start()

    def _listen_loop(self):
        try:
            while self._listen_active:
                data = self.mouse.read_input(500)
                if data and len(data) >= 5 and data[0] == 7:
                    profile = (data[2] & 0x0F) + 1
                    dpi_x   = cfg2dpi(data[3])
                    dpi_y   = cfg2dpi(data[4])
                    self.after(0, self._log,
                               f"  DPI → Profile {profile}:  {dpi_x} / {dpi_y} DPI")
        except Exception as e:
            self.after(0, self._log, f"Listen error: {e}")
        finally:
            self._listen_active = False
            self.after(0, self._listen_btn.configure, {"text": "LISTEN", "fg": C_SUBTEXT})

    def destroy(self):
        self._listen_active = False
        self.mouse.close()
        super().destroy()


if __name__ == "__main__":
    if sys.platform != "linux":
        print(f"Warning: designed for Linux (running on {sys.platform})", file=sys.stderr)
    App().mainloop()
