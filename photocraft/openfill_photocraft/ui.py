# OpenFill for PhotoCraft
# SPDX-License-Identifier: Apache-2.0
"""OpenFill's look in Tk: the design's colours, type and sizes, its icons, and the controls
the bar is made of (segmented controls, buttons, inputs, the prompt box, selects, cards,
progress bars and message boxes).

Sizes are design pixels, turned into screen pixels by ``px`` (fonts too: a negative Tk
font size is pixels, so text is the same size whatever DPI Tk assumes). On a high-DPI
Windows screen one design pixel is several screen pixels (``SCALE``, see ``dpi``); elsewhere
``px`` changes nothing. Rounded shapes and icons are drawn with Pillow at four times
the size and scaled down, so their edges are smooth; Tk only places them.
"""

from __future__ import annotations

import contextlib
import io
import itertools
import math
import re
import sys
import tkinter as tk
from collections.abc import Callable, Sequence
from tkinter import font as tkfont
from typing import Any

from PIL import Image, ImageDraw

from . import dpi

# Before any Tk window: on Windows this makes the process DPI aware (sharp text) and says
# how many screen pixels one design pixel is (1.5 at 150 %). 1 elsewhere.
SCALE = dpi.scale()


def px(value: Any) -> Any:
    """Design pixels in screen pixels: a number, or a tuple of them (padx=px((8, 0))).
    Returns ``value`` itself at scale 1, so nothing changes there."""
    if SCALE == 1:
        return value
    if isinstance(value, tuple):
        return tuple(px(v) for v in value)
    return round(value * SCALE)


def apply_scaling(root: tk.Misc) -> None:
    """Tk's own scaling (points and inches, its default fonts) to match ``SCALE``. Tk works it
    out itself when the process is DPI aware; this keeps both the same when OPENFILL_UI_SCALE
    sets another. Nothing at scale 1."""
    if SCALE != 1:
        with contextlib.suppress(tk.TclError):
            root.tk.call("tk", "scaling", SCALE * 96 / 72)


BG, PANEL, LINE, TEXT, DIM, ACCENT, BAD, OK, WARN = (
    "#1e1f22",
    "#2b2d31",
    "#3a3c42",
    "#e8e8ea",
    "#9a9ba2",
    "#4a8ef0",
    "#e5534b",
    "#3fb950",
    "#e8a33d",
)
SEG_ON = "#45474e"  # the selected segment
WELL = "#191a1d"  # the Expand editor's background
PLACEHOLDER_FG = "#757575"  # a text box placeholder, as the browser draws one
ACCENT_HOVER = "#5d9cf5"
WHITE = "#ffffff"

W = px(400)  # window width
PAD = px(16)  # side padding
CW = W - 2 * PAD  # content width
LABEL_W = px(84)  # label column of a form row
FIELD_W = CW - LABEL_W - px(12)  # the control in a form row
SS = 4  # supersampling for drawn shapes


# ---- type ----------------------------------------------------------------------------------


class Fonts:
    """The design's type: 11 px labels, 12 px hints, 13 px body; 600 weight for titles."""

    def __init__(self, root: tk.Misc) -> None:
        families = set(tkfont.families(root))
        wanted = ("Segoe UI",) if sys.platform == "win32" else ("Noto Sans", "DejaVu Sans")
        family = next((f for f in wanted if f in families), tkfont.nametofont("TkDefaultFont").actual("family"))
        semibold = "Segoe UI Semibold" if sys.platform == "win32" and "Segoe UI Semibold" in families else ""
        self.family = family

        def make(size: int, strong: bool = False) -> tkfont.Font:
            if strong and semibold:
                return tkfont.Font(root, family=semibold, size=-px(size))
            return tkfont.Font(root, family=family, size=-px(size), weight="bold" if strong else "normal")

        self.body = make(13)
        self.bold = make(13, True)
        self.small = make(12)
        self.small_bold = make(12, True)
        self.label = make(11, True)
        self.tiny = make(11)
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
            try:
                tkfont.nametofont(name).configure(family=family, size=-px(13))
            except tk.TclError:
                pass


FONTS: Fonts | None = None


def fonts(root: tk.Misc) -> Fonts:
    global FONTS
    if FONTS is None or str(FONTS.body.cget("family")) == "":
        FONTS = Fonts(root)
    return FONTS


def ellipsize(text: str, font: tkfont.Font, width: int) -> str:
    """``text`` cut to ``width`` pixels with "..." (as CSS text-overflow: ellipsis)."""
    if font.measure(text) <= width:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if font.measure(text[:mid].rstrip() + "...") <= width:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo].rstrip() + "..."


# ---- images ----------------------------------------------------------------------------------

_cache: dict[tuple, tk.PhotoImage] = {}


def photo(image: Image.Image) -> tk.PhotoImage:
    """A Tk image from a Pillow one, through PNG (Tk reads PNG itself; no ImageTk needed)."""
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return tk.PhotoImage(data=buf.getvalue())


def _rgb(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def rrect_image(w: int, h: int, r: float, fill: str, bg: str, border: str | None = None, bw: int = 1) -> Image.Image:
    """A rounded rectangle on ``bg`` (antialiased), optionally with a ``bw`` px border."""
    big = Image.new("RGB", (max(1, w) * SS, max(1, h) * SS), _rgb(bg))
    d = ImageDraw.Draw(big)
    box = (0, 0, w * SS - 1, h * SS - 1)
    if border:
        d.rounded_rectangle(box, radius=r * SS, fill=_rgb(border))
        inset = bw * SS
        d.rounded_rectangle(
            (inset, inset, w * SS - 1 - inset, h * SS - 1 - inset), radius=max(0, (r - bw) * SS), fill=_rgb(fill)
        )
    else:
        d.rounded_rectangle(box, radius=r * SS, fill=_rgb(fill))
    return big.resize((max(1, w), max(1, h)), Image.BOX)


def rrect(w: int, h: int, r: float, fill: str, bg: str, border: str | None = None, bw: int = 1) -> tk.PhotoImage:
    key = ("rrect", w, h, r, fill, bg, border, bw)
    if key not in _cache:
        if len(_cache) > 600:
            _cache.clear()
        _cache[key] = photo(rrect_image(w, h, r, fill, bg, border, bw))
    return _cache[key]


def dot(color: str, bg: str, size: int | None = None) -> tk.PhotoImage:
    size = size or px(6)
    return rrect(size, size, size / 2, color, bg)


# ---- icons (24 px grid, 1.5 px stroke at any size, as in the design) ---------------------------

ICONS: dict[str, list[tuple]] = {
    "gear": [
        ("circle", 12, 12, 3),
        (
            "path",
            "M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 "
            "1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 "
            "0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 "
            "1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 "
            "1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z",
        ),
    ],
    "collapse": [("path", "M6 9l6 6 6-6")],
    "chevron": [("path", "M6 9l6 6 6-6")],
    "back": [("path", "M19 12H5"), ("path", "M12 19l-7-7 7-7")],
    "check": [("path", "M20 6L9 17l-5-5")],
    "warn": [
        ("path", "M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"),
        ("path", "M12 9v4"),
        ("path", "M12 17h.01"),
    ],
    "error": [("circle", 12, 12, 10), ("path", "M12 8v4"), ("path", "M12 16h.01")],
    "info": [("circle", 12, 12, 10), ("path", "M12 16v-4"), ("path", "M12 8h.01")],
    "close": [("path", "M18 6L6 18"), ("path", "M6 6l12 12")],
    "folder": [("path", "M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z")],
    "selection": [("rect", 3, 3, 18, 18, 2, (4, 3))],
    "image": [("rect", 3, 3, 18, 18, 2, None), ("circle", 8.5, 8.5, 1.5), ("path", "M21 15l-5-5L5 21")],
    "trash": [("path", "M3 6h18"), ("path", "M8 6V4h8v2"), ("path", "M19 6l-1 14H6L5 6")],
    "download": [("path", "M12 3v12"), ("path", "M7 10l5 5 5-5"), ("path", "M5 21h14")],
    "arrow": [("path", "M5 12h14"), ("path", "M12 5l7 7-7 7")],
}

_TOKEN = re.compile(r"[MmLlHhVvAaZzCc]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")
_ARGS = {"M": 2, "L": 2, "H": 1, "V": 1, "A": 7, "C": 6, "Z": 0}


def _arc(x1, y1, rx, ry, phi, large, sweep, x2, y2) -> list[tuple[float, float]]:
    """Points along an SVG elliptical arc (endpoint form, SVG 1.1 appendix F.6.5)."""
    if not rx or not ry:
        return [(x2, y2)]
    cp, sp = math.cos(math.radians(phi)), math.sin(math.radians(phi))
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    x1p, y1p = cp * dx + sp * dy, -sp * dx + cp * dy
    rx, ry = abs(rx), abs(ry)
    lam = x1p**2 / rx**2 + y1p**2 / ry**2
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    coef = math.sqrt(max(0.0, num / den)) if den else 0.0
    if large == sweep:
        coef = -coef
    cxp, cyp = coef * rx * y1p / ry, -coef * ry * x1p / rx
    cx, cy = cp * cxp - sp * cyp + (x1 + x2) / 2, sp * cxp + cp * cyp + (y1 + y2) / 2

    def angle(ux, uy, vx, vy):
        return math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)

    t1 = angle(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dt = angle((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if not sweep and dt > 0:
        dt -= 2 * math.pi
    elif sweep and dt < 0:
        dt += 2 * math.pi
    steps = max(4, int(abs(dt) / (math.pi / 24)))
    out = []
    for i in range(1, steps + 1):
        t = t1 + dt * i / steps
        out.append(
            (cp * rx * math.cos(t) - sp * ry * math.sin(t) + cx, sp * rx * math.cos(t) + cp * ry * math.sin(t) + cy)
        )
    return out


def path_polylines(d: str) -> list[tuple[list[tuple[float, float]], bool]]:
    """An SVG path (M L H V A C Z, absolute and relative) as polylines: [(points, closed)]."""
    tokens = _TOKEN.findall(d)
    out: list[tuple[list[tuple[float, float]], bool]] = []
    pts: list[tuple[float, float]] = []
    x = y = sx = sy = 0.0
    cmd = ""
    i = 0
    while i < len(tokens):
        if tokens[i].isalpha():
            cmd = tokens[i]
            i += 1
        up, rel = cmd.upper(), cmd.islower()
        n = _ARGS[up]
        if up == "Z":
            if pts:
                out.append((pts, True))
            pts, x, y = [], sx, sy
            continue
        args = [float(t) for t in tokens[i : i + n]]
        i += n
        if up == "M":
            if pts:
                out.append((pts, False))
            x, y = (x + args[0], y + args[1]) if rel else (args[0], args[1])
            sx, sy = x, y
            pts = [(x, y)]
            cmd = "l" if rel else "L"
        elif up == "L":
            x, y = (x + args[0], y + args[1]) if rel else (args[0], args[1])
            pts.append((x, y))
        elif up == "H":
            x = x + args[0] if rel else args[0]
            pts.append((x, y))
        elif up == "V":
            y = y + args[0] if rel else args[0]
            pts.append((x, y))
        elif up == "A":
            ex, ey = (x + args[5], y + args[6]) if rel else (args[5], args[6])
            pts += _arc(x, y, args[0], args[1], args[2], int(args[3]), int(args[4]), ex, ey)
            x, y = ex, ey
        elif up == "C":
            c = [(x + args[k], y + args[k + 1]) if rel else (args[k], args[k + 1]) for k in (0, 2, 4)]
            for s in range(1, 13):
                t = s / 12
                a, b = (1 - t), t
                px = a**3 * x + 3 * a * a * b * c[0][0] + 3 * a * b * b * c[1][0] + b**3 * c[2][0]
                py = a**3 * y + 3 * a * a * b * c[0][1] + 3 * a * b * b * c[1][1] + b**3 * c[2][1]
                pts.append((px, py))
            x, y = c[2]
    if pts:
        out.append((pts, False))
    return out


def _round_rect_points(x, y, w, h, r) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for cx, cy, start in (
        (x + w - r, y + r, -90),
        (x + w - r, y + h - r, 0),
        (x + r, y + h - r, 90),
        (x + r, y + r, 180),
    ):
        for k in range(7):
            a = math.radians(start + k * 15)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return [*pts, pts[0]]


def _dashes(points, on: float, off: float) -> list[list[tuple[float, float]]]:
    out, cur, pos, drawing = [], [points[0]], 0.0, True
    left = on
    for (ax, ay), (bx, by) in itertools.pairwise(points):
        seg = math.hypot(bx - ax, by - ay)
        t = 0.0
        while seg - t > 1e-9:
            step = min(left, seg - t)
            t += step
            left -= step
            p = (ax + (bx - ax) * t / seg, ay + (by - ay) * t / seg)
            if drawing:
                cur.append(p)
            if left <= 1e-9:
                if drawing:
                    out.append(cur)
                drawing = not drawing
                left = on if drawing else off
                cur = [p]
        pos += seg
    if drawing and len(cur) > 1:
        out.append(cur)
    return out


def icon_image(name: str, color: str, size: int = 16, bg: str | None = None) -> Image.Image:
    """Icon ``name`` at ``size`` screen px in ``color`` (1.5 design px round strokes), on
    ``bg`` or transparent."""
    k = size * SS / 24
    width = 1.5 * SCALE * SS
    mask = Image.new("L", (size * SS, size * SS), 0)
    d = ImageDraw.Draw(mask)

    def stroke(points: list[tuple[float, float]]) -> None:
        pts = [(px * k, py * k) for px, py in points]
        if len(pts) > 1:
            d.line(pts, fill=255, width=round(width), joint="curve")
        rad = width / 2
        for px, py in pts:
            d.ellipse((px - rad, py - rad, px + rad, py + rad), fill=255)

    for item in ICONS[name]:
        if item[0] == "path":
            for points, closed in path_polylines(item[1]):
                stroke([*points, points[0]] if closed else points)
        elif item[0] == "circle":
            _, cx, cy, r = item
            stroke(
                [(cx + r * math.cos(a / 48 * 2 * math.pi), cy + r * math.sin(a / 48 * 2 * math.pi)) for a in range(49)]
            )
        elif item[0] == "rect":
            _, x, y, w, h, r, dash = item
            points = _round_rect_points(x, y, w, h, r)
            for part in _dashes(points, *dash) if dash else [points]:
                stroke(part)
    mask = mask.resize((size, size), Image.BOX)
    out = Image.new("RGBA", (size, size), (*_rgb(color), 0))
    out.putalpha(mask)
    if bg:
        base = Image.new("RGBA", (size, size), (*_rgb(bg), 255))
        base.alpha_composite(out)
        return base.convert("RGB")
    return out


def icon(name: str, color: str, size: int = 16, bg: str = BG) -> tk.PhotoImage:
    key = ("icon", name, color, size, bg)
    if key not in _cache:
        _cache[key] = photo(icon_image(name, color, size, bg))
    return _cache[key]


def app_icon_image(size: int = 64) -> Image.Image:
    """OpenFill's icon: a white four-point sparkle (and a small one) on a blue rounded square."""
    big = size * SS
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, big - 1, big - 1), radius=big * 0.2, fill=(*_rgb(ACCENT), 255))
    for c, r, w in ((big / 2, big * 0.36, big * 0.08), (None, big * 0.12, big * 0.035)):
        cx, cy = (c, c) if c is not None else (big * 0.76, big * 0.76 - big * 0.48)
        d.polygon(
            [
                (cx, cy - r),
                (cx + w, cy - w),
                (cx + r, cy),
                (cx + w, cy + w),
                (cx, cy + r),
                (cx - w, cy + w),
                (cx - r, cy),
                (cx - w, cy - w),
            ],
            fill="white",
        )
    return im.resize((size, size), Image.LANCZOS)


def app_icon(size: int, bg: str) -> tk.PhotoImage:
    key = ("app", size, bg)
    if key not in _cache:
        base = Image.new("RGBA", (size, size), (*_rgb(bg), 255))
        base.alpha_composite(app_icon_image(size))
        _cache[key] = photo(base.convert("RGB"))
    return _cache[key]


# ---- simple parts ------------------------------------------------------------------------------


def frame(parent: tk.Misc, bg: str = BG, **kw) -> tk.Frame:
    return tk.Frame(parent, bg=bg, bd=0, highlightthickness=0, **kw)


# line height for each font size (screen px, keyed by the font's size), as in the design
LINE_HEIGHT = {px(11): px(14), px(12): px(16), px(13): px(18)}


class Para(tk.Canvas):
    """Text with the design's line height (Tk's labels use the font's, a pixel or two more):
    wrapped at ``wrap`` px (0: one line, as wide as the text). ``configure(text=, fg=, font=)``
    and ``cget("text")`` work as on a label."""

    def __init__(
        self,
        parent: tk.Misc,
        value: str = "",
        font: tkfont.Font | None = None,
        fg: str = TEXT,
        bg: str = BG,
        wrap: int = 0,
        anchor: str = "w",
        justify: str = "left",
        **kw: Any,
    ) -> None:
        super().__init__(parent, width=1, height=1, bg=bg, bd=0, highlightthickness=0, **kw)
        self._text, self._fg, self._font = value, fg, font or fonts(parent).body
        self._wrap, self._center = wrap, anchor == "center" or justify == "center"
        self._render()

    def _lines(self) -> list[str]:
        f, out = self._font, []
        for para in self._text.split("\n"):
            if not self._wrap:
                out.append(para)
                continue
            line = ""
            for word in para.split(" "):
                trial = f"{line} {word}" if line else word
                if f.measure(trial) <= self._wrap or not line:
                    line = trial
                else:
                    out.append(line)
                    line = word
                while f.measure(line) > self._wrap and len(line) > 1:  # a word longer than the line
                    cut = len(line)
                    while cut > 1 and f.measure(line[:cut]) > self._wrap:
                        cut -= 1
                    out.append(line[:cut])
                    line = line[cut:]
            out.append(line)
        return out

    def _render(self) -> None:
        self.delete("all")
        size = abs(int(self._font.cget("size")))
        lh = LINE_HEIGHT.get(size, self._font.metrics("linespace"))
        lines = self._lines() if self._text else []
        width = self._wrap or max([self._font.measure(t) for t in lines] or [0])
        super().configure(width=max(1, width), height=max(1, lh * len(lines)) if lines else 1)
        for i, line in enumerate(lines):
            x, anchor = (width / 2, "center") if self._center else (0, "w")
            self.create_text(x, i * lh + lh / 2, text=line, font=self._font, fill=self._fg, anchor=anchor)

    def configure(self, cnf=None, **kw):  # type: ignore[override]
        changed = False
        for key, attr in (("text", "_text"), ("fg", "_fg"), ("foreground", "_fg"), ("font", "_font")):
            if key in kw:
                value = kw.pop(key)
                if getattr(self, attr) != value:
                    setattr(self, attr, value)
                    changed = True
        if "wraplength" in kw:
            self._wrap, changed = int(kw.pop("wraplength")), True
        if cnf or kw:
            super().configure(cnf, **kw)
        if changed:
            self._render()

    config = configure

    def cget(self, key: str) -> Any:
        if key == "text":
            return self._text
        if key in ("fg", "foreground"):
            return self._fg
        return super().cget(key)


def text(parent: tk.Misc, value: str = "", font=None, fg: str = TEXT, bg: str = BG, wrap: int = 0, **kw) -> Para:
    """Text, left aligned, wrapping at ``wrap`` px when given."""
    return Para(parent, value, font or fonts(parent).body, fg, bg, wrap, **kw)


def small(parent: tk.Misc, value: str = "", fg: str = DIM, bg: str = BG, wrap: int = CW, **kw) -> Para:
    """12 px text (hints and status lines), grey by default."""
    return Para(parent, value, fonts(parent).small, fg, bg, wrap, **kw)


def caption(parent: tk.Misc, value: str, bg: str = BG) -> Para:
    """An 11 px uppercase section label."""
    return Para(parent, value.upper(), fonts(parent).label, DIM, bg)


def divider(parent: tk.Misc, color: str = LINE) -> tk.Frame:
    return tk.Frame(parent, bg=color, height=1, bd=0, highlightthickness=0)


def gap(parent: tk.Misc, height: int, bg: str = BG) -> tk.Frame:
    return tk.Frame(parent, bg=bg, height=height, width=1, bd=0, highlightthickness=0)


def round_corners(widget: tk.Misc, r: int, inside: str, outside: str, border: str | None = None) -> list[tk.Label]:
    """Round a rectangular frame's corners: four small images placed over them."""
    size = 2 * r + 2
    whole = rrect_image(size, size, r, inside, outside, border)
    labels = []
    for ix, iy in ((0, 0), (1, 0), (0, 1), (1, 1)):
        part = whole.crop((ix * (size - r), iy * (size - r), ix * (size - r) + r, iy * (size - r) + r))
        key = ("corner", r, inside, outside, border, ix, iy)
        if key not in _cache:
            _cache[key] = photo(part)
        lab = tk.Label(widget, image=_cache[key], bd=0, highlightthickness=0, padx=0, pady=0, bg=outside)
        lab.place(relx=ix, rely=iy, x=-r * ix, y=-r * iy, width=r, height=r)
        labels.append(lab)
    return labels


class Card(tk.Frame):
    """The job and setup card: PANEL, 12 px padding, rounded corners."""

    def __init__(self, parent: tk.Misc, width: int = CW, bg: str = BG) -> None:
        super().__init__(parent, bg=PANEL, bd=0, highlightthickness=0, width=width)
        self.inner = frame(self, PANEL)
        self.inner.pack(fill="x", padx=px(12), pady=px(12))
        self._corners = round_corners(self, px(4), PANEL, bg)

    def lift_corners(self) -> None:
        for c in self._corners:
            c.lift()


class Box(tk.Frame):
    """A list box: 1 px LINE border with rounded corners; rows go in ``inner``."""

    def __init__(self, parent: tk.Misc, bg: str = BG) -> None:
        super().__init__(parent, bg=LINE, bd=0, highlightthickness=0)
        self.inner = frame(self, bg)
        self.inner.pack(fill="x", padx=1, pady=1)
        self._corners = round_corners(self, px(4), bg, BG, LINE)

    def lift_corners(self) -> None:
        for c in self._corners:
            c.lift()


# ---- controls -------------------------------------------------------------------------------------


class Seg(tk.Canvas):
    """A segmented control: one of ``items`` (key, label) is selected. 32 px tall, or that
    much for each of ``rows``, for labels that are too long for one row."""

    H = px(32)

    def __init__(
        self,
        parent: tk.Misc,
        items: Sequence[tuple[Any, str]],
        command: Callable[[Any], None] | None = None,
        width: int = CW,
        size: int = 13,
        fit: bool = False,
        bg: str = BG,
        rows: int = 1,
    ) -> None:
        super().__init__(parent, width=width, height=self.H * rows, bg=bg, bd=0, highlightthickness=0)
        self.rows = rows
        self.items, self.command, self.w, self.size, self.fit, self.bgc = list(items), command, width, size, fit, bg
        self.value: Any = self.items[0][0] if self.items else None
        f = fonts(self)
        self.f_on, self.f_off = (f.bold, f.body) if size == 13 else (f.small_bold, f.small)
        self.bind("<Button-1>", self._click)
        self._cells: list[tuple[int, int, int]] = []  # (row, x, width) of each item
        self._draw()

    def _layout(self) -> list[tuple[int, int, int]]:
        per_row = math.ceil(len(self.items) / self.rows) or 1
        starts = range(0, len(self.items), per_row)
        return [(i // per_row, x, w) for i in starts for x, w in self._layout_row(self.items[i : i + per_row])]

    def _layout_row(self, items: Sequence[tuple[Any, str]]) -> list[tuple[int, int]]:
        n, m = len(items), px(2)  # m: the inset round the segments and between them
        inner = self.w - 2 * m - m * (n - 1)
        if not self.fit:
            edges = [round(inner * i / n) for i in range(n + 1)]
            return [(m + edges[i] + m * i, edges[i + 1] - edges[i]) for i in range(n)]
        pad = px(8) if self.size == 13 else px(4)
        base = [self.f_on.measure(label) + 2 * pad for _k, label in items]
        extra = (inner - sum(base)) / n
        widths, x, out = [b + extra for b in base], float(m), []
        for w in widths:
            out.append((round(x), round(x + w) - round(x)))
            x += w + m
        return out

    def _draw(self) -> None:
        self.delete("all")
        h, m = self.H, px(2)
        self.create_image(0, 0, image=rrect(self.w, h * self.rows, px(4), PANEL, self.bgc), anchor="nw")
        self._cells = self._layout()
        for (key, label), (row, x, w) in zip(self.items, self._cells, strict=False):
            on = key == self.value
            if on:
                self.create_image(x, h * row + m, image=rrect(w, h - 2 * m, px(3), SEG_ON, PANEL), anchor="nw")
            font = self.f_on if on else self.f_off
            self.create_text(
                x + w / 2,
                h * row + h / 2,
                text=ellipsize(label, font, w - px(4)),
                font=font,
                fill=TEXT if on else DIM,
            )

    def set(self, key: Any) -> None:
        if key != self.value:
            self.value = key
            self._draw()

    def get(self) -> Any:
        return self.value

    def invoke(self, key: Any) -> None:
        self.set(key)
        if self.command:
            self.command(key)

    def _click(self, event) -> None:
        for (key, _label), (row, x, w) in zip(self.items, self._cells, strict=False):
            if x - 1 <= event.x < x + w + 1 and event.y // self.H == row:
                self.invoke(key)
                return


class Button(tk.Canvas):
    """A button. kind: primary (36 px, the bottom actions), secondary, accent (a small primary)."""

    def __init__(
        self,
        parent: tk.Misc,
        label: str,
        command: Callable[[], Any] | None = None,
        kind: str = "secondary",
        width: int | None = None,
        height: int | None = None,
        bg: str = BG,
    ) -> None:
        self.kind, self.label, self.command, self.bgc = kind, label, command, bg
        self.h = height or (px(36) if kind == "primary" else px(32))
        f = fonts(parent)
        self.font = f.bold if kind in ("primary", "accent") else f.body
        self.w = width or (self.font.measure(label) + px(24))
        super().__init__(parent, width=self.w, height=self.h, bg=bg, bd=0, highlightthickness=0, cursor="hand2")
        self.disabled = False
        self.hover = False
        self.bind("<Enter>", lambda _e: self._hover(True))
        self.bind("<Leave>", lambda _e: self._hover(False))
        self.bind("<ButtonRelease-1>", self._release)
        self._draw()

    def _colors(self) -> tuple[str, str, str | None]:
        if self.kind in ("primary", "accent"):
            if self.disabled:
                return LINE, DIM, None
            return (ACCENT_HOVER if self.hover else ACCENT), WHITE, None
        if self.disabled:
            return self.bgc, DIM, LINE
        return (SEG_ON if self.hover else PANEL), TEXT, LINE

    def _draw(self) -> None:
        self.delete("all")
        fill, fg, border = self._colors()
        self.create_image(0, 0, image=rrect(self.w, self.h, px(4), fill, self.bgc, border), anchor="nw")
        self.create_text(
            self.w / 2, self.h / 2, text=ellipsize(self.label, self.font, self.w - px(16)), font=self.font, fill=fg
        )
        self.configure(cursor="" if self.disabled else "hand2")

    def _hover(self, on: bool) -> None:
        self.hover = on
        self._draw()

    def _release(self, event) -> None:
        if 0 <= event.x < self.w and 0 <= event.y < self.h:
            self.invoke()

    def invoke(self) -> Any:
        if not self.disabled and self.command:
            return self.command()
        return None

    def set(self, label: str | None = None, width: int | None = None, disabled: bool | None = None) -> None:
        changed = False
        if label is not None and label != self.label:
            self.label, changed = label, True
        if width is not None and width != self.w:
            self.w, changed = width, True
            self.configure(width=width)
        if disabled is not None and disabled != self.disabled:
            self.disabled, changed = disabled, True
        if changed:
            self._draw()

    def cget_text(self) -> str:
        return self.label


class IconButton(tk.Canvas):
    """A 28 px square button with a 16 px icon; ``active`` gives it the panel colour."""

    SIZE = px(28)

    def __init__(
        self, parent: tk.Misc, name: str, command: Callable[[], Any] | None = None, bg: str = BG, active: bool = False
    ) -> None:
        s = self.SIZE
        super().__init__(parent, width=s, height=s, bg=bg, bd=0, highlightthickness=0, cursor="hand2")
        self.name, self.command, self.bgc, self.active, self.hover = name, command, bg, active, False
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<ButtonRelease-1>", lambda e: self.invoke() if 0 <= e.x < s and 0 <= e.y < s else None)
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        filled = self.active or self.hover
        back = PANEL if filled else self.bgc
        if filled:
            self.create_image(0, 0, image=rrect(self.SIZE, self.SIZE, px(4), PANEL, self.bgc), anchor="nw")
        inset = (self.SIZE - px(16)) // 2
        self.create_image(
            inset, inset, image=icon(self.name, TEXT if self.active or self.hover else DIM, px(16), back), anchor="nw"
        )

    def _set_hover(self, on: bool) -> None:
        self.hover = on
        self._draw()

    def set_active(self, on: bool) -> None:
        if on != self.active:
            self.active = on
            self._draw()

    def invoke(self) -> Any:
        return self.command() if self.command else None


class Field(tk.Canvas):
    """A one-line input, 32 px tall, with a grey placeholder while it is empty."""

    def __init__(
        self,
        parent: tk.Misc,
        width: int = CW,
        placeholder: str = "",
        secret: bool = False,
        value: str = "",
        bg: str = BG,
        on_enter: Callable[[], Any] | None = None,
    ) -> None:
        super().__init__(parent, width=width, height=px(32), bg=bg, bd=0, highlightthickness=0)
        self.w, self.bgc, self.placeholder, self.secret = width, bg, placeholder, secret
        f = fonts(self)
        self.entry = tk.Entry(
            self,
            bg=PANEL,
            fg=TEXT,
            insertbackground=TEXT,
            selectbackground=ACCENT,
            selectforeground=WHITE,
            disabledbackground=PANEL,
            relief="flat",
            bd=0,
            highlightthickness=0,
            font=f.body,
        )
        self._bgimg = self.create_image(0, 0, anchor="nw")
        self.create_window(px(10), px(16), window=self.entry, anchor="w", width=width - px(20), height=px(20))
        self.showing_placeholder = False
        self.entry.bind("<FocusIn>", lambda _e: self._focus(True), add="+")
        self.entry.bind("<FocusOut>", lambda _e: self._focus(False), add="+")
        self.entry.bind("<KeyPress>", self._key, add="+")
        self.entry.bind("<<Paste>>", lambda _e: self._clear_placeholder(), add="+")
        self.entry.bind("<Button-1>", self._click, add="+")
        self.bind("<Button-1>", lambda _e: self.entry.focus_force())
        if on_enter:
            self.entry.bind("<Return>", lambda _e: on_enter())
            self.entry.bind("<KP_Enter>", lambda _e: on_enter())
        self._focused = False
        self._draw()
        self.set(value)

    def _draw(self) -> None:
        self.itemconfigure(
            self._bgimg, image=rrect(self.w, px(32), px(4), PANEL, self.bgc, ACCENT if self._focused else LINE)
        )

    def _focus(self, on: bool) -> None:
        self._focused = on
        self._draw()
        if on and self.showing_placeholder:
            self.entry.icursor(0)

    def _click(self, _event) -> str | None:
        self.entry.focus_force()
        if self.showing_placeholder:
            self.entry.icursor(0)
            return "break"
        return None

    def _show_placeholder(self) -> None:
        self.showing_placeholder = bool(self.placeholder)
        if self.placeholder:
            self.entry.configure(show="", fg=DIM)
            self.entry.insert(0, self.placeholder)
            self.entry.icursor(0)

    def _clear_placeholder(self) -> None:
        if self.showing_placeholder:
            self.showing_placeholder = False
            self.entry.delete(0, "end")
            self.entry.configure(fg=TEXT, show="*" if self.secret else "")

    def _key(self, event) -> str | None:
        if event.keysym in ("Return", "KP_Enter", "Tab", "Escape", "Up", "Down", "Shift_L", "Shift_R"):
            return None
        if self.showing_placeholder:
            if event.keysym in ("BackSpace", "Delete", "Left", "Right", "Home", "End"):
                return "break"
            if event.char and event.char.isprintable():
                self._clear_placeholder()
            return None
        if event.keysym in ("BackSpace", "Delete"):
            self.after_idle(self._maybe_empty)
        return None

    def _maybe_empty(self) -> None:
        if not self.entry.get() and not self.showing_placeholder:
            self._show_placeholder()

    def get(self) -> str:
        return "" if self.showing_placeholder else self.entry.get()

    def set(self, value: str) -> None:
        self.showing_placeholder = False
        self.entry.delete(0, "end")
        self.entry.configure(fg=TEXT, show="*" if self.secret else "")
        if value:
            self.entry.insert(0, value)
        else:
            self._show_placeholder()


class PromptBox(tk.Canvas):
    """The prompt: three lines, PANEL fill, 1 px LINE border, a grey placeholder inside.

    Enter submits (``on_submit``), Shift+Enter adds a line; Up on the first line and Down
    on the last go through the earlier prompts (``on_recall(step)``)."""

    def __init__(
        self,
        parent: tk.Misc,
        on_submit: Callable[[], Any],
        on_recall: Callable[[int], Any],
        width: int = CW,
        height: int | None = None,
        bg: str = BG,
    ) -> None:
        height = height or px(76)
        super().__init__(parent, width=width, height=height, bg=bg, bd=0, highlightthickness=0)
        self.w, self.h, self.bgc = width, height, bg
        f = fonts(self)
        self.text = tk.Text(
            self,
            bg=PANEL,
            fg=TEXT,
            insertbackground=TEXT,
            selectbackground=ACCENT,
            selectforeground=WHITE,
            inactiveselectbackground=SEG_ON,
            relief="flat",
            bd=0,
            highlightthickness=0,
            padx=0,
            pady=0,
            wrap="word",
            font=f.body,
            spacing1=0,
            spacing3=0,
            undo=True,
        )
        self.text.tag_configure("placeholder", foreground=PLACEHOLDER_FG)
        self._bgimg = self.create_image(0, 0, anchor="nw")
        self.create_window(px(10), px(8), window=self.text, anchor="nw", width=width - px(20), height=height - px(16))
        self.placeholder = ""
        self.showing_placeholder = False
        self._focused = False
        self.on_submit, self.on_recall = on_submit, on_recall
        t = self.text
        t.bind("<FocusIn>", lambda _e: self._focus(True), add="+")
        t.bind("<FocusOut>", lambda _e: self._focus(False), add="+")
        t.bind("<Return>", lambda _e: (self.on_submit(), "break")[1])
        t.bind("<KP_Enter>", lambda _e: (self.on_submit(), "break")[1])
        t.bind("<Shift-Return>", self._newline)
        t.bind("<Up>", lambda _e: self._arrow(1))
        t.bind("<Down>", lambda _e: self._arrow(-1))
        t.bind("<KeyPress>", self._key, add="+")
        t.bind("<<Paste>>", lambda _e: self._clear_placeholder(), add="+")
        t.bind("<Button-1>", self._click, add="+")
        t.bind("<Tab>", lambda _e: (t.tk_focusNext().focus_set(), "break")[1])
        self.bind("<Button-1>", lambda _e: t.focus_force())
        self._draw()
        self._show_placeholder()

    def _draw(self) -> None:
        self.itemconfigure(self._bgimg, image=rrect(self.w, self.h, px(4), PANEL, self.bgc, LINE))

    def _focus(self, on: bool) -> None:
        self._focused = on
        if on and self.showing_placeholder:
            self.text.mark_set("insert", "1.0")

    def _click(self, _event) -> str | None:
        self.text.focus_force()
        if self.showing_placeholder:
            self.text.mark_set("insert", "1.0")
            return "break"
        return None

    def _newline(self, _event) -> str:
        self._clear_placeholder()
        self.text.insert("insert", "\n")
        return "break"

    def _arrow(self, step: int) -> str | None:
        if self.showing_placeholder:
            return self.on_recall(step)
        line = int(self.text.index("insert").split(".")[0])
        last = int(self.text.index("end-1c").split(".")[0])
        if (step > 0 and line == 1) or (step < 0 and line == last):
            return self.on_recall(step)
        return None

    def set_placeholder(self, value: str) -> None:
        self.placeholder = value
        if self.showing_placeholder or not self.get():
            self._show_placeholder()

    def _show_placeholder(self) -> None:
        self.text.delete("1.0", "end")
        self.showing_placeholder = bool(self.placeholder)
        if self.placeholder:
            self.text.insert("1.0", self.placeholder, "placeholder")
            self.text.mark_set("insert", "1.0")
        self.text.edit_reset()

    def _clear_placeholder(self) -> None:
        if self.showing_placeholder:
            self.showing_placeholder = False
            self.text.delete("1.0", "end")

    def _key(self, event) -> str | None:
        if event.keysym in ("Return", "KP_Enter", "Tab", "Escape", "Up", "Down", "Shift_L", "Shift_R"):
            return None
        if self.showing_placeholder:
            if event.keysym in ("BackSpace", "Delete", "Left", "Right", "Home", "End", "Prior", "Next"):
                return "break"
            if event.char and event.char.isprintable():
                self._clear_placeholder()
            return None
        if event.keysym in ("BackSpace", "Delete") or (event.state & 4 and event.keysym.lower() in ("x", "z")):
            self.after_idle(self._maybe_empty)
        return None

    def _maybe_empty(self) -> None:
        if not self.showing_placeholder and not self.text.get("1.0", "end-1c"):
            self._show_placeholder()

    def get(self) -> str:
        return "" if self.showing_placeholder else self.text.get("1.0", "end-1c")

    def set(self, value: str) -> None:
        self.showing_placeholder = False
        self.text.delete("1.0", "end")
        if value:
            self.text.insert("1.0", value)
            self.text.mark_set("insert", "end-1c")
        else:
            self._show_placeholder()

    def select_all(self) -> None:
        if not self.showing_placeholder:
            self.text.tag_add("sel", "1.0", "end-1c")
            self.text.mark_set("insert", "end-1c")

    def focus(self) -> None:
        self.text.focus_set()


class Checkbox(tk.Canvas):
    """A 16 px check box and its text, 32 px tall."""

    def __init__(self, parent: tk.Misc, label: str, width: int = CW, bg: str = BG) -> None:
        super().__init__(parent, width=width, height=px(32), bg=bg, bd=0, highlightthickness=0, cursor="hand2")
        self.var = tk.BooleanVar(self, False)
        self.label, self.bgc = label, bg
        self.bind("<Button-1>", lambda _e: self.var.set(not self.var.get()))
        self.var.trace_add("write", lambda *_a: self._draw())
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        on = self.var.get()
        if on:
            self.create_image(0, px(8), image=rrect(px(16), px(16), px(3), ACCENT, self.bgc), anchor="nw")
            self.create_image(px(2), px(10), image=icon("check", WHITE, px(12), ACCENT), anchor="nw")
        else:
            self.create_image(0, px(8), image=rrect(px(16), px(16), px(3), PANEL, self.bgc, LINE), anchor="nw")
        self.create_text(px(26), px(16), text=self.label, font=fonts(self).body, fill=TEXT, anchor="w")

    def get(self) -> bool:
        return bool(self.var.get())

    def set(self, value: bool) -> None:
        self.var.set(bool(value))


class Progress(tk.Canvas):
    """A 4 px progress bar (LINE track, rounded ends)."""

    def __init__(self, parent: tk.Misc, width: int, bg: str = PANEL) -> None:
        self.h = px(4)
        super().__init__(parent, width=width, height=self.h, bg=bg, bd=0, highlightthickness=0)
        self.w, self.bgc = width, bg
        self.value, self.color = -1.0, ACCENT
        self.set(0.0)

    def set(self, fraction: float, color: str = ACCENT) -> None:
        fraction = max(0.0, min(1.0, fraction))
        if abs(fraction - self.value) < 0.002 and color == self.color:
            return
        self.value, self.color = fraction, color
        self.delete("all")
        h, r = self.h, self.h / 2
        self.create_image(0, 0, image=rrect(self.w, h, r, LINE, self.bgc), anchor="nw")
        fill = round(self.w * fraction)
        if fill >= 1:
            # the filled part is cut by the track's rounded ends, as overflow: hidden does
            key = ("bar", self.w, fill, color, self.bgc)
            if key not in _cache:
                track = rrect_image(self.w, h, r, LINE, self.bgc)
                full = rrect_image(self.w, h, r, color, self.bgc)
                track.paste(full.crop((0, 0, fill, h)), (0, 0))
                if len(_cache) > 600:
                    _cache.clear()
                _cache[key] = photo(track)
            self.create_image(0, 0, image=_cache[key], anchor="nw")


class Select(tk.Canvas):
    """A select, 32 px tall: the current choice and a chevron; a click opens the list of
    choices below it (``manage`` adds a divider and "Manage models...").

    A long list (issue #14: a hundred models from a shared folder) fits the screen and
    scrolls, and from ``model_menu.SEARCH_AT`` choices on it has a search field at the top.
    ``ids`` maps a choice to its model id; ``hidden`` model ids are left out of the list,
    and with ``on_hide`` (called with the choice and True to hide, False to show it again)
    each model can be hidden from the list and listed again with "Show hidden models"."""

    def __init__(
        self,
        parent: tk.Misc,
        width: int = FIELD_W,
        command: Callable[[str], Any] | None = None,
        manage: Callable[[], Any] | None = None,
        bg: str = BG,
        on_hide: Callable[[str, bool], Any] | None = None,
    ) -> None:
        self.h = px(32)
        super().__init__(parent, width=width, height=self.h, bg=bg, bd=0, highlightthickness=0, cursor="hand2")
        self.w, self.bgc, self.command, self.manage = width, bg, command, manage
        self.on_hide = on_hide
        self.values: list[str] = []
        self.ids: dict[str, str] = {}
        self.hidden: set[str] = set()
        self.show_hidden = False
        self.value = ""
        self.popdown: Popdown | None = None
        self._native_menu: tk.Menu | None = None
        self._tracking = False  # the native Mac menu is open (tk_popup has not returned)
        self.bind("<Button-1>", lambda _e: self.toggle())
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        self.create_image(
            0,
            0,
            image=rrect(self.w, self.h, px(4), PANEL, self.bgc, ACCENT if self.popdown or self._native_menu else LINE),
            anchor="nw",
        )
        f = fonts(self).body
        self.create_text(
            px(10), self.h / 2, text=ellipsize(self.value, f, self.w - px(38)), font=f, fill=TEXT, anchor="w"
        )
        self.create_image(self.w - px(24), px(8), image=icon("chevron", DIM, px(16), PANEL), anchor="nw")

    def set_values(
        self, values: Sequence[str], ids: dict[str, str] | None = None, hidden: Sequence[str] | set[str] = ()
    ) -> None:
        values, ids, hidden = list(values), dict(ids or {}), set(hidden)
        if (values, ids, hidden) == (self.values, self.ids, self.hidden):
            return
        self.values, self.ids, self.hidden = values, ids, hidden
        if self.popdown is not None:
            self.popdown.refresh()

    def model_id(self, value: str) -> str:
        return self.ids.get(value, value)

    def rows(self, query: str = "") -> list:
        """The list as it shows now (``model_menu.Row``s): hidden ones left out, filtered by ``query``."""
        from openfill import model_menu

        options = [(self.model_id(v), v) for v in self.values]
        return model_menu.arrange(options, self.hidden, self.model_id(self.value), self.show_hidden, query)

    def hidden_count(self) -> int:
        from openfill import model_menu

        options = [(self.model_id(v), v) for v in self.values]
        return model_menu.hidden_count(options, self.hidden, self.model_id(self.value))

    def hide(self, value: str, hidden: bool = True) -> None:
        """Hide the choice ``value`` from the list, or list it again."""
        if value == self.value and hidden:
            return  # the model in use stays listed
        model_id = self.model_id(value)
        if hidden:
            self.hidden.add(model_id)
        else:
            self.hidden.discard(model_id)
        if self.on_hide:
            self.on_hide(value, hidden)
        if self.popdown is not None:
            self.popdown.refresh()

    def toggle_show_hidden(self) -> None:
        self.show_hidden = not self.show_hidden
        if self.popdown is not None:
            self.popdown.refresh()

    def set(self, value: str) -> None:
        if value != self.value:
            self.value = value
            self._draw()

    def get(self) -> str:
        return self.value

    def toggle(self) -> None:
        if self.popdown is not None:
            self.close()
            return
        if not self.values and not self.manage:
            return
        if sys.platform == "darwin":
            self._mac_menu()
            return
        self.popdown = Popdown(self)
        self._draw()

    def _mac_menu(self) -> None:
        """Let Aqua manage selection and dismissal instead of grabbing a borderless window.
        Aqua scrolls a menu taller than the screen itself; models are hidden from a submenu."""
        menu = self._native_menu = tk.Menu(self, tearoff=False)
        selected = tk.StringVar(self, value=self.value)
        picked: list[tuple[str, str]] = []
        for row in self.rows():
            if row.kind == "head":
                menu.add_separator()
                menu.add_command(label=row.label, state="disabled")
                continue
            menu.add_radiobutton(
                label=row.label,
                value=row.label,
                variable=selected,
                command=lambda v=row.label: picked.append(("pick", v)),
            )
        if self.on_hide and len(self.values) > 1:
            from openfill import model_menu

            menu.add_separator()
            sub = tk.Menu(menu, tearoff=False)
            self._hide_vars = []
            for value in self.values:
                if value == self.value:
                    continue
                var = tk.BooleanVar(self, value=self.model_id(value) in self.hidden)
                self._hide_vars.append(var)
                sub.add_checkbutton(
                    label=value, variable=var, command=lambda v=value, b=var: picked.append(("hide", v, b.get()))
                )
            menu.add_cascade(label=model_menu.HIDE_MENU, menu=sub)
        if self.manage:
            if self.values:
                menu.add_separator()
            menu.add_command(label=MANAGE, command=lambda: picked.append(("pick", MANAGE)))
        previous = self.focus_get()
        self._draw()
        self._tracking = True
        try:
            # Aqua returns after the native menu has been dismissed. Defer actions
            # until then, so they cannot destroy a menu during native tracking.
            menu.tk_popup(self.winfo_rootx(), self.winfo_rooty() + px(32))
        finally:
            self._tracking = False
            self.close()
            try:
                self.winfo_toplevel().focus_force()
                if previous is not None and previous.winfo_exists():
                    previous.focus_set()
            except tk.TclError:
                pass
        if picked:
            action = picked[-1]
            if action[0] == "hide":
                self.hide(action[1], bool(action[2]))
            else:
                self.pick(action[1])

    def close(self) -> None:
        # Tk keeps running timers while Aqua tracks the menu: a close from one of them
        # (the panel folding, another view) waits for tk_popup to return, which closes it.
        if self._native_menu is not None and not self._tracking:
            menu, self._native_menu = self._native_menu, None
            try:
                menu.unpost()
                menu.destroy()
            except tk.TclError:
                pass
            self._draw()
        if self.popdown is not None:
            pop, self.popdown = self.popdown, None
            pop.destroy_quietly()
            self._draw()

    def pick(self, value: str) -> None:
        self.close()
        if value == MANAGE:
            if self.manage:
                self.manage()
            return
        self.set(value)
        if self.command:
            self.command(value)


MANAGE = "Manage models..."
SCROLL_THUMB = "#5a5c63"


class Popdown(tk.Toplevel):
    """A select's open list: 28 px rows, the current one in the accent colour.

    At most MAX_ROWS rows show, fewer when the screen has no room for them: the rest
    scroll (wheel, the scroll bar, the arrow keys). A long list has a search field on top;
    "Show hidden models" and "Manage models..." stay at the bottom, outside the scrolling."""

    ROW = px(28)
    INSET = 1 + px(4)  # the 1 px border and the space inside it
    HEAD = px(24)  # a heading ("Your model files")
    MAX_ROWS = 14
    HIDE_W = px(46)  # the Hide / Show button at the right end of a hovered row
    BAR_W = px(10)  # the scroll bar's strip

    def __init__(self, select: Select) -> None:
        super().__init__(select, bg=BG)
        from openfill import model_menu

        self.texts = model_menu
        self.select = select
        self.withdraw()
        self.tk.call("wm", "overrideredirect", self._w, True)
        try:
            self.attributes("-topmost", True)
        except tk.TclError:
            pass
        self.w = select.w + 2
        self.lw = self.w - 2  # the list's width (inside the border)
        self.query = ""
        self.hover = -1  # index into self.rows
        self.hover_hide = False  # the pointer is on the hovered row's Hide button
        self.foot_hover = -1
        self.scroll = 0
        self._drag: tuple[int, int] | None = None  # (pointer y, scroll) when the thumb was grabbed
        self.below = True
        self.searching = len(select.values) >= model_menu.SEARCH_AT
        self.canvas = tk.Canvas(self, width=self.w, height=10, bg=BG, bd=0, highlightthickness=0)
        self.canvas.pack()
        self.field: Field | None = None
        self.list_y = self.INSET
        if self.searching:
            self.field = Field(self.canvas, self.w - 2 * self.INSET, model_menu.SEARCH_PLACEHOLDER, bg=PANEL)
            self.canvas.create_window(self.INSET, self.INSET, window=self.field, anchor="nw")
            self.field.entry.bind("<KeyRelease>", lambda _e: self._typed(), add="+")
            self.field.entry.bind("<<Paste>>", lambda _e: self.after_idle(self._typed), add="+")
            self.list_y = self.INSET + px(32) + px(5)  # the search field is 32 px tall
        self.list = tk.Canvas(self.canvas, width=self.lw, height=10, bg=PANEL, bd=0, highlightthickness=0)
        self.canvas.create_window(1, self.list_y, window=self.list, anchor="nw")
        self._layout(first=True)
        self.deiconify()
        self.lift()
        self.list.bind("<Motion>", self._motion)
        self.list.bind("<Leave>", lambda _e: self._set_hover(-1))
        self.list.bind("<ButtonPress-1>", self._press)
        self.list.bind("<B1-Motion>", self._dragged)
        self.list.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<Motion>", self._foot_motion)
        self.canvas.bind("<Leave>", lambda _e: self._set_foot_hover(-1))
        self.canvas.bind("<ButtonRelease-1>", self._foot_release)
        self.bind("<ButtonPress-1>", self._press_outside)
        self.bind("<Escape>", lambda _e: select.close())
        self.bind("<Return>", lambda _e: self._enter())
        self.bind("<KP_Enter>", lambda _e: self._enter())
        self.bind("<Up>", lambda _e: self._step(-1))
        self.bind("<Down>", lambda _e: self._step(1))
        self.bind("<Prior>", lambda _e: self._wheel(-(self.list_h // (self.ROW + 1))))
        self.bind("<Next>", lambda _e: self._wheel(self.list_h // (self.ROW + 1)))
        # the wheel: <MouseWheel> on Windows, macOS and Tk 9 on X11; buttons 4 and 5 on Tk 8.6 X11
        self.bind("<MouseWheel>", self._mousewheel)
        self.bind("<Button-4>", lambda _e: self._wheel(-3))
        self.bind("<Button-5>", lambda _e: self._wheel(3))
        self.after(10, self._grab)

    # layout ---------------------------------------------------------------------------

    def _layout(self, first: bool = False) -> None:
        """Rows, sizes and place on the screen. The height comes from the unfiltered list,
        so the window keeps its size while the user types."""
        sel = self.select
        self.rows = sel.rows(self.query)
        self.tops: list[int] = []
        y = 0
        for row in self.rows:
            self.tops.append(y)
            y += (self.HEAD if row.kind == "head" else self.ROW) + 1
        self.content_h = max(0, y - 1) if self.rows else self.ROW
        full = sel.rows("") if self.query else self.rows
        full_h = sum((self.HEAD if r.kind == "head" else self.ROW) + 1 for r in full) - 1 if full else self.ROW
        self.foot: list[str] = []
        n_hidden = sel.hidden_count()
        if sel.on_hide and (n_hidden or sel.show_hidden):
            self.foot.append("hidden")
        if sel.manage:
            self.foot.append("manage")
        foot_h = (px(7) + len(self.foot) * (self.ROW + 1)) if self.foot else 0
        if self.foot and not sel.values:
            foot_h -= px(7)  # no divider above "Manage models..." when there is nothing else
        fixed = self.list_y + foot_h + self.INSET
        screen = self.winfo_screenheight()
        top_below = sel.winfo_rooty() + sel.h + px(2)
        room_below = screen - top_below - px(8)
        room_above = sel.winfo_rooty() - px(2) - px(8)
        wanted = min(full_h, self.MAX_ROWS * (self.ROW + 1) - 1)
        if first:
            self.below = fixed + wanted <= room_below or room_below >= room_above
        room = room_below if self.below else room_above
        self.list_h = max(min(wanted, room - fixed), min(full_h, 2 * self.ROW + 1))
        self.h = fixed + self.list_h
        if not sel.values:
            self.list_h = 0
            self.h = fixed
        self.list.configure(height=max(1, self.list_h))
        self.canvas.configure(height=self.h)
        self.foot_tops = []
        y = self.list_y + self.list_h + (px(7) if sel.values else 0)
        for _item in self.foot:
            self.foot_tops.append(y)
            y += self.ROW + 1
        if first:
            current = next((i for i, r in enumerate(self.rows) if r.kind == "model" and r.label == sel.value), -1)
            if current >= 0 and self.tops[current] + self.ROW > self.list_h:
                self.scroll = self.tops[current] - (self.list_h - self.ROW) // 2  # the current one in view
        self._clamp()
        x = sel.winfo_rootx() - 1
        top = top_below if self.below else sel.winfo_rooty() - px(2) - self.h
        self.geometry(f"{self.w}x{self.h}+{x}+{max(0, top)}")
        self._draw()

    def refresh(self) -> None:
        """The select's choices or hidden models changed: list them again."""
        try:
            self._layout()
        except tk.TclError:
            pass

    def _clamp(self) -> None:
        self.scroll = max(0, min(self.scroll, self.content_h - self.list_h))

    # drawing --------------------------------------------------------------------------

    def _draw(self) -> None:
        c = self.canvas
        c.delete("deco")  # not "all": the search field and the list are windows on this canvas
        c.create_image(0, 0, image=rrect(self.w, self.h, px(4), PANEL, BG, LINE), anchor="nw", tags="deco")
        f = fonts(self).body
        if self.foot and self.select.values:
            y = self.foot_tops[0] - px(4)
            c.create_line(self.INSET, y, self.w - self.INSET, y, fill=LINE, tags="deco")
        for i, (item, top) in enumerate(zip(self.foot, self.foot_tops, strict=False)):
            if i == self.foot_hover:
                c.create_image(
                    self.INSET,
                    top,
                    image=rrect(self.w - 2 * self.INSET, self.ROW, px(3), SEG_ON, PANEL),
                    anchor="nw",
                    tags="deco",
                )
            color = TEXT if i == self.foot_hover else DIM
            if item == "hidden":
                label = f"{self.texts.SHOW_HIDDEN} ({self.select.hidden_count()})"
                box = rrect(
                    px(14),
                    px(14),
                    px(3),
                    ACCENT if self.select.show_hidden else PANEL,
                    SEG_ON if i == self.foot_hover else PANEL,
                    None if self.select.show_hidden else DIM,
                )
                c.create_image(self.INSET + px(10), top + px(7), image=box, anchor="nw", tags="deco")
                if self.select.show_hidden:
                    check = icon("check", WHITE, px(12), ACCENT)
                    c.create_image(self.INSET + px(11), top + px(8), image=check, anchor="nw", tags="deco")
                c.create_text(
                    self.INSET + px(32), top + self.ROW / 2, text=label, font=f, fill=color, anchor="w", tags="deco"
                )
            else:
                c.create_text(
                    self.INSET + px(10), top + self.ROW / 2, text=MANAGE, font=f, fill=color, anchor="w", tags="deco"
                )
        self._draw_list()

    def _scrolls(self) -> bool:
        return self.content_h > self.list_h

    def _row_w(self) -> int:
        return self.lw - px(8) - (self.BAR_W if self._scrolls() else 0)

    def _draw_list(self) -> None:
        c = self.list
        c.delete("all")
        if not self.select.values:
            return
        fs = fonts(self)
        rw = self._row_w()
        current = self.select.value
        if not self.rows:
            c.create_text(px(14), self.ROW / 2, text=self.texts.NO_MATCH, font=fs.body, fill=DIM, anchor="w")
        for i, (row, top) in enumerate(zip(self.rows, self.tops, strict=False)):
            y = top - self.scroll
            h = self.HEAD if row.kind == "head" else self.ROW
            if y + h < 0 or y > self.list_h:
                continue
            if row.kind == "head":
                c.create_text(px(14), y + h / 2 + px(2), text=row.label, font=fs.label, fill=DIM, anchor="w")
                continue
            on = row.label == current
            hovered = i == self.hover
            if on or hovered:
                c.create_image(px(4), y, image=rrect(rw, self.ROW, px(3), ACCENT if on else SEG_ON, PANEL), anchor="nw")
            button = hovered and self._can_hide(row)
            room = rw - px(20) - (self.HIDE_W if button else 0)
            color = WHITE if on else (DIM if row.hidden else TEXT)
            c.create_text(
                px(14), y + self.ROW / 2, text=ellipsize(row.label, fs.body, room), font=fs.body, fill=color, anchor="w"
            )
            if button:
                word = self.texts.SHOW if row.hidden else self.texts.HIDE
                c.create_text(
                    px(4) + rw - px(10),
                    y + self.ROW / 2,
                    text=word,
                    font=fs.small,
                    fill=TEXT if self.hover_hide else DIM,
                    anchor="e",
                )
        if self._scrolls():
            thumb_y, thumb_h = self._thumb()
            color = DIM if self._drag else SCROLL_THUMB
            bar = rrect(px(5), thumb_h, px(2.5), color, PANEL)
            c.create_image(self.lw - self.BAR_W + px(2), thumb_y, image=bar, anchor="nw")

    def _thumb(self) -> tuple[int, int]:
        thumb_h = max(px(24), round(self.list_h * self.list_h / self.content_h))
        span = self.content_h - self.list_h
        return (round(self.scroll / span * (self.list_h - thumb_h)) if span else 0), thumb_h

    def _can_hide(self, row) -> bool:
        return bool(self.select.on_hide) and row.kind == "model" and row.label != self.select.value

    # pointer --------------------------------------------------------------------------

    def _row_at(self, y: int) -> int:
        y += self.scroll
        for i, top in enumerate(self.tops):
            if self.rows[i].kind == "model" and top <= y < top + self.ROW:
                return i
        return -1

    def _set_hover(self, index: int, on_hide: bool = False) -> None:
        if (index, on_hide) != (self.hover, self.hover_hide):
            self.hover, self.hover_hide = index, on_hide
            self._draw_list()

    def _set_foot_hover(self, index: int) -> None:
        if index != self.foot_hover:
            self.foot_hover = index
            self._draw()

    def _on_bar(self, x: int) -> bool:
        return self._scrolls() and x >= self.lw - self.BAR_W

    def _motion(self, event) -> None:
        if self._drag or self._on_bar(event.x):
            self._set_hover(-1)
            return
        index = self._row_at(event.y)
        on_hide = index >= 0 and self._can_hide(self.rows[index]) and event.x >= px(4) + self._row_w() - self.HIDE_W
        self._set_hover(index, on_hide)

    def _press(self, event) -> None:
        if not self._on_bar(event.x):
            return
        thumb_y, thumb_h = self._thumb()
        if not thumb_y <= event.y < thumb_y + thumb_h:  # on the track: a page up or down
            self._wheel((1 if event.y > thumb_y else -1) * max(1, self.list_h // (self.ROW + 1) - 1))
        self._drag = (event.y, self.scroll)
        self._draw_list()

    def _dragged(self, event) -> None:
        if not self._drag:
            return
        y0, scroll0 = self._drag
        _thumb_y, thumb_h = self._thumb()
        track = self.list_h - thumb_h
        if track > 0:
            self.scroll = scroll0 + round((event.y - y0) * (self.content_h - self.list_h) / track)
            self._clamp()
            self._draw_list()

    def _release(self, event) -> None:
        if self._drag:
            self._drag = None
            self._draw_list()
            return
        index = self._row_at(event.y)
        if index < 0 or not 0 <= event.x < self.lw:
            return
        row = self.rows[index]
        if self._can_hide(row) and event.x >= px(4) + self._row_w() - self.HIDE_W:
            self.select.hide(row.label, not row.hidden)
            return
        self.select.pick(row.label)

    def _foot_at(self, y: int) -> int:
        for i, top in enumerate(self.foot_tops):
            if top <= y < top + self.ROW:
                return i
        return -1

    def _foot_motion(self, event) -> None:
        self._set_foot_hover(self._foot_at(event.y))

    def _foot_release(self, event) -> None:
        index = self._foot_at(event.y)
        if index < 0:
            return
        if self.foot[index] == "hidden":
            self.select.toggle_show_hidden()
        else:
            self.select.pick(MANAGE)

    def _mousewheel(self, event) -> None:
        delta = int(getattr(event, "delta", 0) or 0)
        if not delta:
            return
        notches = round(delta / 120) if abs(delta) >= 120 else (1 if delta > 0 else -1)
        self._wheel(-3 * notches)

    def _wheel(self, rows: int) -> None:
        """Scroll by ``rows`` rows (down when positive)."""
        before = self.scroll
        self.scroll += rows * (self.ROW + 1)
        self._clamp()
        if self.scroll != before:
            try:
                x = self.winfo_pointerx() - self.list.winfo_rootx()
                y = self.winfo_pointery() - self.list.winfo_rooty()
            except tk.TclError:
                x = y = -1
            if 0 <= x < self.lw and 0 <= y < self.list_h and self.hover >= 0:
                self.hover = self._row_at(y)
            self._draw_list()

    # keyboard -------------------------------------------------------------------------

    def _typed(self) -> None:
        query = self.field.get() if self.field else ""
        if query == self.query:
            return
        self.query = query
        self.scroll = 0
        self._layout()
        first = next((i for i, r in enumerate(self.rows) if r.kind == "model"), -1)
        self._set_hover(first if query else -1)

    def _step(self, direction: int) -> None:
        models = [i for i, r in enumerate(self.rows) if r.kind == "model"]
        if not models:
            return
        if self.hover in models:
            at = models.index(self.hover) + direction
        else:
            current = next((i for i in models if self.rows[i].label == self.select.value), -1)
            at = models.index(current) + direction if current >= 0 else (0 if direction > 0 else len(models) - 1)
        index = models[max(0, min(len(models) - 1, at))]
        self._see(index)
        self._set_hover(index)
        self._draw_list()

    def _see(self, index: int) -> None:
        top = self.tops[index]
        if index > 0 and self.rows[index - 1].kind == "head" and top - self.tops[index - 1] <= self.HEAD + 1:
            top = self.tops[index - 1]  # show the heading with the first row under it
        if top < self.scroll:
            self.scroll = top
        elif self.tops[index] + self.ROW > self.scroll + self.list_h:
            self.scroll = self.tops[index] + self.ROW - self.list_h
        self._clamp()

    def _enter(self) -> None:
        if 0 <= self.hover < len(self.rows):
            self.select.pick(self.rows[self.hover].label)
            return
        if self.query:
            first = next((r for r in self.rows if r.kind == "model"), None)
            if first is not None:
                self.select.pick(first.label)

    # window ---------------------------------------------------------------------------

    def _grab(self) -> None:
        try:
            self.grab_set()
            self.focus_force()
            if self.field is not None:
                self.field.entry.focus_force()
        except tk.TclError:
            pass

    def _press_outside(self, event) -> None:
        x, y = event.x_root - self.winfo_rootx(), event.y_root - self.winfo_rooty()
        if not (0 <= x < self.w and 0 <= y < self.h):
            sx, sy = event.x_root - self.select.winfo_rootx(), event.y_root - self.select.winfo_rooty()
            self.select.close()
            if 0 <= sx < self.select.w and 0 <= sy < self.select.h:
                return  # a click on the select itself only closes it

    def destroy_quietly(self) -> None:
        try:
            self.grab_release()
        except tk.TclError:
            pass
        try:
            self.destroy()
        except tk.TclError:
            pass


# ---- borderless windows --------------------------------------------------------------------------


def make_borderless(window: tk.Wm, *, keyboard: bool = True) -> str:
    """No title bar or frame: OpenFill's own header is the drag handle.

    On X11 (and XWayland) the window manager is asked through _MOTIF_WM_HINTS to leave out
    its decorations, so the window stays a normal managed window (it gets keyboard focus,
    a taskbar entry and Alt+Tab). macOS keeps a normal titled window so it can receive
    keyboard input. Where X11 hints cannot be set, and on Windows, Tk's
    override-redirect is used; on Windows the bar is then tied to PhotoCraft's window (an
    owned window), which keeps it above PhotoCraft and minimizes and restores it with it.
    Returns "motif", "managed" or "override". Call it before the window is first shown."""
    if sys.platform == "darwin" and keyboard:
        # Aqua override-redirect windows cannot become key windows. Tk focus_force
        # alone can report a focused Text widget while native typing never arrives.
        return "managed"
    if sys.platform.startswith("linux") or "bsd" in sys.platform:
        try:
            if str(window.tk.call("tk", "windowingsystem")) == "x11" and _motif_hints(window):
                return "motif"
        except Exception:  # noqa: BLE001 - fall back to override-redirect
            pass
    # Aqua Tk can return "None" for this setter; tkinter tries to parse it as a boolean.
    window.tk.call("wm", "overrideredirect", window._w, True)
    return "override"


def _motif_hints(window: tk.Wm) -> bool:
    """Set _MOTIF_WM_HINTS (no decorations) on ``window``'s frame now and whenever it maps."""
    import ctypes
    import ctypes.util

    name = ctypes.util.find_library("X11") or "libX11.so.6"
    x11 = ctypes.cdll.LoadLibrary(name)
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x11.XInternAtom.restype = ctypes.c_ulong
    x11.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    x11.XChangeProperty.argtypes = [
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.c_ulong,
        ctypes.c_ulong,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_int,
    ]
    x11.XFlush.argtypes = [ctypes.c_void_p]
    x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
    display = x11.XOpenDisplay(str(window.winfo_screen()).encode())
    if not display:
        return False
    x11.XCloseDisplay(display)

    x11.XQueryTree.argtypes = [
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.POINTER(ctypes.c_ulong)),
        ctypes.POINTER(ctypes.c_uint),
    ]
    x11.XFree.argtypes = [ctypes.c_void_p]

    def wrapper(dpy) -> int:
        """Tk's wrapper window (the parent of the toplevel's own window): the one the window
        manager manages. ``wm frame`` names the window manager's frame once it has reparented."""
        root, parent = ctypes.c_ulong(), ctypes.c_ulong()
        children, count = ctypes.POINTER(ctypes.c_ulong)(), ctypes.c_uint()
        if not x11.XQueryTree(
            dpy,
            window.winfo_id(),
            ctypes.byref(root),
            ctypes.byref(parent),
            ctypes.byref(children),
            ctypes.byref(count),
        ):
            return 0
        if children:
            x11.XFree(children)
        return parent.value if parent.value and parent.value != root.value else window.winfo_id()

    def apply(_event=None) -> None:
        dpy = x11.XOpenDisplay(str(window.winfo_screen()).encode())
        if not dpy:
            return
        try:
            frame_id = wrapper(dpy)
            if not frame_id:
                return
            atom = x11.XInternAtom(dpy, b"_MOTIF_WM_HINTS", 0)
            hints = (ctypes.c_long * 5)(2, 0, 0, 0, 0)  # flags: decorations; decorations: none
            x11.XChangeProperty(dpy, frame_id, atom, atom, 32, 0, ctypes.cast(hints, ctypes.c_void_p), 5)
            x11.XFlush(dpy)
        finally:
            x11.XCloseDisplay(dpy)

    own_tag(window).bind_class(own_tag_name(window), "<Map>", lambda _e: apply(), add="+")
    window.update_idletasks()
    apply()
    return True


_frozen_depth = 0


class _Curtain:
    """A still picture of the screen around a window, shown just above it while it changes
    (Windows): what is seen stays as it was until the window is completely repainted, then
    the curtain goes in one step. Click-through, never activated, and placed directly above
    the window in z-order, so it never covers anything that covers the window."""

    def __init__(self, window: tk.Misc) -> None:
        import ctypes
        from ctypes import wintypes

        self.ok = False
        self.ct, self.wt = ctypes, wintypes
        u, g = ctypes.windll.user32, ctypes.windll.gdi32
        self.u, self.g = u, g
        vp = ctypes.c_void_p
        u.GetDC.restype, u.GetDC.argtypes = vp, [vp]
        u.ReleaseDC.argtypes = [vp, vp]
        g.CreateCompatibleDC.restype, g.CreateCompatibleDC.argtypes = vp, [vp]
        g.CreateCompatibleBitmap.restype, g.CreateCompatibleBitmap.argtypes = vp, [vp, ctypes.c_int, ctypes.c_int]
        g.SelectObject.restype, g.SelectObject.argtypes = vp, [vp, vp]
        g.BitBlt.argtypes = [
            vp,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            vp,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.DWORD,
        ]
        g.DeleteObject.argtypes = [vp]
        g.DeleteDC.argtypes = [vp]
        u.CreateWindowExW.restype = vp
        u.CreateWindowExW.argtypes = (
            [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD] + [ctypes.c_int] * 4 + [vp, vp, vp, vp]
        )
        u.DestroyWindow.argtypes = [vp]
        u.GetWindowRect.argtypes = [vp, ctypes.POINTER(wintypes.RECT)]
        u.GetWindow.restype, u.GetWindow.argtypes = vp, [vp, wintypes.UINT]
        u.GetAncestor.restype, u.GetAncestor.argtypes = vp, [vp, wintypes.UINT]
        u.SetWindowPos.argtypes = [vp, vp, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
        u.UpdateLayeredWindow.argtypes = [vp, vp, vp, vp, vp, vp, wintypes.DWORD, vp, wintypes.DWORD]
        self.hwnd = self.mem = None
        try:
            self.old_ctx = u.SetThreadDpiAwarenessContext(vp(-4))  # per-monitor aware: real pixels
        except (AttributeError, OSError):
            self.old_ctx = None
        try:
            self._show(window)
        except Exception:
            self.release()  # never leave a picture standing over the panel
            raise
        finally:
            if self.old_ctx:
                u.SetThreadDpiAwarenessContext(self.old_ctx)
        if self.ok:
            # a safety net: the curtain goes after 400 ms even if the change never finishes
            # (a nested event loop, an error that skips the normal path)
            window.after(400, self.release)

    def _show(self, window: tk.Misc) -> None:
        ctypes, wintypes, u, g, vp = self.ct, self.wt, self.u, self.g, self.ct.c_void_p
        frame = u.GetAncestor(vp(window.winfo_id()), 2)  # GA_ROOT: the window Windows manages
        r = wintypes.RECT()
        u.GetWindowRect(frame, ctypes.byref(r))
        sh = u.GetSystemMetrics(1)
        # the window's column, top to bottom of the screen: its new size is not known yet
        # (it keeps its bottom edge and grows upward, or starts at the top of the screen)
        x, y, w, h = r.left, 0, r.right - r.left, sh
        if w <= 0 or h <= 0:
            return
        self.frame = frame
        screen = u.GetDC(None)
        self.mem = g.CreateCompatibleDC(screen)
        self.bmp = g.CreateCompatibleBitmap(screen, w, h)
        self.old = g.SelectObject(self.mem, self.bmp)
        g.BitBlt(self.mem, 0, 0, w, h, screen, x, y, 0x00CC0020 | 0x40000000)  # SRCCOPY | CAPTUREBLT
        u.ReleaseDC(None, screen)
        # WS_POPUP; WS_EX_LAYERED | TRANSPARENT | TOOLWINDOW | NOACTIVATE
        self.hwnd = u.CreateWindowExW(
            0x00080000 | 0x00000020 | 0x00000080 | 0x08000000,
            "Static",
            "OpenFill curtain",
            0x80000000,
            x,
            y,
            w,
            h,
            None,
            None,
            None,
            None,
        )
        if not self.hwnd:
            self.release()
            return
        pos, size, src = wintypes.POINT(x, y), wintypes.SIZE(w, h), wintypes.POINT(0, 0)
        shown = u.UpdateLayeredWindow(
            self.hwnd, None, ctypes.byref(pos), ctypes.byref(size), self.mem, ctypes.byref(src), 0, None, 0x00000004
        )  # ULW_OPAQUE
        above = u.GetWindow(frame, 3)  # GW_HWNDPREV: the window right above the panel
        # just above the panel: SWP_NOMOVE | NOSIZE | NOACTIVATE | SHOWWINDOW
        u.SetWindowPos(self.hwnd, above or vp(0), 0, 0, 0, 0, 0x0002 | 0x0001 | 0x0010 | 0x0040)
        if above:
            u.SetWindowPos(self.hwnd, above, 0, 0, 0, 0, 0x0002 | 0x0001 | 0x0010)
        self.ok = bool(shown)
        if not self.ok:
            self.release()

    def release(self) -> None:
        """Take the curtain away (again is harmless)."""
        u, g = self.u, self.g
        if getattr(self, "hwnd", None):
            hwnd, self.hwnd = self.hwnd, None
            try:
                self.ct.windll.dwmapi.DwmFlush()  # the repainted window has been composed once
            except OSError:
                pass
            u.DestroyWindow(hwnd)
        if getattr(self, "mem", None):
            g.SelectObject(self.mem, self.old)
            g.DeleteObject(self.bmp)
            g.DeleteDC(self.mem)
            self.mem = None


@contextlib.contextmanager
def frozen(window: tk.Misc):
    """Change a window's contents and size as one visible step (Windows).

    Every Tk widget is a child window on Windows and repaints on its own, and a resize
    first shows the window's old pixels moved, or black where it grew. So a switch showed
    several partial states. A curtain (a still picture of what is on screen there) is put
    just above the window; drawing is suspended on Tk's own window (WM_SETREDRAW, always
    turned back on) while the contents and size change, so the layout pass is quick; then
    the whole window is repainted in one pass under the curtain, and the curtain goes once
    the new picture has been composed: one visible change. Without a curtain (it could
    not be made) the suspended drawing alone still keeps most partial states out of
    sight. The toplevel's frame is never touched: Tk reads its visibility as the window's
    state. Elsewhere this only runs the body."""
    global _frozen_depth
    if sys.platform != "win32" or _frozen_depth or not window.winfo_viewable():
        _frozen_depth += 1
        try:
            yield
        finally:
            _frozen_depth -= 1
        return
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.RedrawWindow.argtypes = [wintypes.HWND, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    _frozen_depth += 1
    curtain = None
    try:
        curtain = _Curtain(window)
    except Exception:  # noqa: BLE001 - without it, suspended drawing alone
        curtain = None
    inner = window.winfo_id()  # Tk's toplevel window, inside the frame Windows manages
    suspended = bool(inner) and bool(user32.IsWindowVisible(inner))
    if suspended:
        user32.SendMessageW(inner, 0x000B, 0, 0)  # WM_SETREDRAW off
    try:
        yield
        window.update_idletasks()  # layout and the new geometry
    finally:
        _frozen_depth -= 1
        if suspended:
            user32.SendMessageW(inner, 0x000B, 1, 0)  # WM_SETREDRAW on (always)
            # RDW_INVALIDATE | RDW_ERASE | RDW_ALLCHILDREN | RDW_UPDATENOW
            user32.RedrawWindow(inner, None, None, 0x0001 | 0x0004 | 0x0080 | 0x0100)
        try:
            window.update()  # Tk repaints every widget now, before the curtain goes
        except tk.TclError:
            pass
        if curtain is not None:
            curtain.release()


def own_tag_name(window: tk.Misc) -> str:
    return f"OpenFillTop{id(window)}"


def own_tag(window: tk.Misc) -> tk.Misc:
    """Give a toplevel a bind tag of its own (first in its bindtags), so a <Map> or <Configure>
    binding fires for the window itself only: a binding on the toplevel's name would run for
    every widget inside it (each is tagged with its toplevel), dozens of times per view switch."""
    tag = own_tag_name(window)
    tags = window.bindtags()
    if tag not in tags:
        window.bindtags((tag, *tags))
    return window


def drag_handle(widgets: Sequence[tk.Misc], window: tk.Wm, on_moved: Callable[[], Any] | None = None) -> None:
    """Dragging any of ``widgets`` moves ``window`` (the header of a window without a title bar)."""
    grab: dict[str, int] = {}

    def press(event) -> None:
        grab.update(x=event.x_root, y=event.y_root, wx=window.winfo_x(), wy=window.winfo_y())

    def motion(event) -> None:
        if grab:
            window.geometry(f"+{grab['wx'] + event.x_root - grab['x']}+{grab['wy'] + event.y_root - grab['y']}")

    def release(_event) -> None:
        if grab and on_moved:
            on_moved()
        grab.clear()

    for w in widgets:
        w.bind("<ButtonPress-1>", press, add="+")
        w.bind("<B1-Motion>", motion, add="+")
        w.bind("<ButtonRelease-1>", release, add="+")


# ---- message boxes -------------------------------------------------------------------------------


class Dialog(tk.Toplevel):
    """OpenFill's own message box: its header (icon, name, close), an icon and the text, and
    buttons on the right (the last is the default, in the accent colour)."""

    WIDTH = px(380)

    def __init__(
        self,
        master: tk.Misc,
        message: str,
        buttons: Sequence[str] = ("OK",),
        kind: str = "info",
        title: str = "OpenFill",
    ) -> None:
        super().__init__(master, bg=LINE)
        self.withdraw()
        self.title(title)
        self.result: str | None = None
        f = fonts(self)
        make_borderless(self)
        try:
            self.attributes("-topmost", True)
        except tk.TclError:
            pass
        try:
            self.iconphoto(False, photo(app_icon_image(32)))
        except tk.TclError:
            pass
        box = frame(self)  # inside a 1 px LINE border
        box.pack(padx=1, pady=1)
        head = frame(box)
        head.pack(fill="x")
        head.configure(height=px(40), width=self.WIDTH - 2)
        head.pack_propagate(False)
        logo = tk.Label(head, image=app_icon(px(16), BG), bg=BG, bd=0, highlightthickness=0)
        logo.pack(side="left", padx=px((16, 0)))
        name = text(head, title, f.bold)
        name.pack(side="left", padx=px((10, 0)))
        IconButton(head, "close", lambda: self._done(None)).pack(side="right", padx=px((0, 6)))
        drag_handle((head, logo, name), self)
        divider(box).pack(fill="x")
        body = frame(box)
        body.pack(fill="x", padx=px(16), pady=px(16))
        color = {"warn": WARN, "error": BAD}.get(kind, ACCENT)
        mark = tk.Label(body, image=icon({"ask": "warn"}.get(kind, kind), color, px(20), BG), bg=BG, bd=0)
        mark.pack(side="left", anchor="n", pady=px((1, 0)))
        paras = frame(body)
        paras.pack(side="left", fill="x", padx=px((12, 0)))
        for i, para in enumerate(p for p in message.split("\n\n") if p.strip()):
            text(paras, para.strip(), f.body, wrap=self.WIDTH - 2 - px(32) - px(32)).pack(
                anchor="w", pady=px((10 if i else 0, 0))
            )
        row = frame(box)
        row.pack(fill="x", padx=px(16), pady=px((0, 16)))
        self.buttons: dict[str, Button] = {}
        for label in reversed(buttons):
            kind_ = "accent" if label == buttons[-1] else "secondary"
            b = Button(row, label, lambda v=label: self._done(v), kind_, width=px(96))
            b.pack(side="right", padx=px((8, 0)) if label != buttons[-1] else 0)
            self.buttons[label] = b
        self.protocol("WM_DELETE_WINDOW", lambda: self._done(None))
        self.bind("<Return>", lambda _e: self._done(buttons[-1]))
        self.bind("<KP_Enter>", lambda _e: self._done(buttons[-1]))
        self.bind("<Escape>", lambda _e: self._done(None))
        self._place(master)

    def _place(self, master: tk.Misc) -> None:
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        try:
            viewable = master.winfo_viewable()
        except tk.TclError:
            viewable = False
        if viewable:
            x = master.winfo_rootx() + (master.winfo_width() - w) // 2
            y = master.winfo_rooty() + (master.winfo_height() - h) // 3
        else:
            x = (self.winfo_screenwidth() - w) // 2
            y = (self.winfo_screenheight() - h) // 3
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _done(self, value: str | None) -> None:
        self.result = value
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()

    def show(self) -> str | None:
        self.deiconify()
        self.lift()
        try:
            self.focus_force()
            self.grab_set()
        except tk.TclError:
            pass
        self.wait_window()
        return self.result


def message(master: tk.Misc, text_: str, kind: str = "info") -> None:
    """An OpenFill message with OK."""
    Dialog(master, text_, ("OK",), kind).show()


def ask(master: tk.Misc, text_: str, ok: str = "OK", kind: str = "warn") -> bool:
    """An OpenFill question with Cancel and ``ok``; True for ``ok``."""
    return Dialog(master, text_, ("Cancel", ok), kind).show() == ok
