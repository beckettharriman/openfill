# OpenFill - generative fill for GIMP 3
# Copyright (C) 2026 Beckett Harriman
# SPDX-License-Identifier: Apache-2.0
"""How the native LaMa node splits a crop to fit the graphics memory (no torch here).

LaMa (big-lama) is fully convolutional, so it runs on the crop at its own pixels.
``plan_native`` returns one pass at 1:1 when the padded crop fits ``budget_px``;
otherwise a few large overlapping windows at 1:1 that are blended in the node;
only when the hole is too wide for windows that each still see known pixels across
it, one pass at the largest scale that fits (never a fixed small size).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

MULTIPLE = 8  # LaMa downsamples three times
# A window must see known pixels across the hole: its shorter side is at least the
# hole's shorter side divided by this (the band rule of the old 512 px tiles).
BAND = 0.75
MIN_OVERLAP = 64


@dataclass(frozen=True)
class Box:
    x: int
    y: int
    w: int
    h: int

    @property
    def right(self) -> int:
        return self.x + self.w

    @property
    def bottom(self) -> int:
        return self.y + self.h

    def intersects(self, other: Box) -> bool:
        return self.x < other.right and other.x < self.right and self.y < other.bottom and other.y < self.bottom


@dataclass(frozen=True)
class NativePlan:
    scale: float  # 1.0 except for the last-resort single pass
    windows: tuple[Box, ...]  # in crop pixels (empty: one pass over the whole crop)
    work_w: int  # size of the pass (scaled crop or largest window), padded
    work_h: int

    @property
    def one_pass(self) -> bool:
        return not self.windows


def padded(value: int, multiple: int = MULTIPLE) -> int:
    return -(-int(value) // multiple) * multiple


def _starts(lo: int, hi: int, size: int, limit: int, overlap: int) -> list[int]:
    """Window starts covering [lo, hi) with windows of ``size`` inside [0, limit),
    neighbours overlapping by at least ``overlap``."""
    span = hi - lo
    if span <= size:
        start = min(max(0, lo - (size - span) // 2), max(0, limit - size))
        return [start]
    count = max(2, math.ceil((span - overlap) / (size - overlap)))
    step = (span - size) / (count - 1)
    out = []
    for i in range(count):
        start = round(lo + i * step)
        out.append(min(max(0, start), max(0, limit - size)))
    return sorted(set(out))


def plan_native(
    width: int,
    height: int,
    hole: Box | None,
    budget_px: int,
    overlap: int = 256,
    max_windows: int = 12,
) -> NativePlan:
    """Plan a LaMa pass over a ``width`` x ``height`` crop whose hole has bounding
    box ``hole`` (None: no hole), with at most ``budget_px`` pixels per pass."""
    if width <= 0 or height <= 0:
        raise ValueError("size must be positive")
    budget_px = max(MULTIPLE * MULTIPLE, int(budget_px))
    pw, ph = padded(width), padded(height)
    if hole is None or pw * ph <= budget_px:
        return NativePlan(1.0, (), pw, ph)
    overlap = max(MIN_OVERLAP, int(overlap))
    # Window: as large as the budget allows, the image's own size where it is smaller.
    side = max(MULTIPLE, int(math.sqrt(budget_px)) // MULTIPLE * MULTIPLE)
    ww = min(width, side)
    wh = min(height, max(MULTIPLE, budget_px // padded(ww) // MULTIPLE * MULTIPLE))
    if wh == height and ww < width:
        ww = min(width, max(MULTIPLE, budget_px // padded(wh) // MULTIPLE * MULTIPLE))
    fits_band = min(hole.w, hole.h) <= BAND * min(ww, wh) and ww > 2 * overlap and wh > 2 * overlap
    if fits_band:
        lo_x, hi_x = max(0, hole.x - overlap), min(width, hole.right + overlap)
        lo_y, hi_y = max(0, hole.y - overlap), min(height, hole.bottom + overlap)
        xs = _starts(lo_x, hi_x, ww, width, overlap)
        ys = _starts(lo_y, hi_y, wh, height, overlap)
        windows = tuple(Box(x, y, ww, wh) for y in ys for x in xs if Box(x, y, ww, wh).intersects(hole))
        if windows and len(windows) <= max_windows:
            return NativePlan(1.0, windows, padded(ww), padded(wh))
    # Last resort: the whole crop once, at the largest scale that fits.
    scale = math.sqrt(budget_px / float(pw * ph))
    sw = max(MULTIPLE, int(width * scale) // MULTIPLE * MULTIPLE)
    sh = max(MULTIPLE, int(height * scale) // MULTIPLE * MULTIPLE)
    while sw * sh > budget_px and sw > MULTIPLE and sh > MULTIPLE:
        sw, sh = sw - MULTIPLE, sh - MULTIPLE
    return NativePlan(min(sw / width, sh / height), (), sw, sh)


def window_order(windows: list[Box], known_fraction) -> list[int]:
    """Greedy order: next the window with the largest share of known pixels, where
    the parts earlier windows filled count as known. ``known_fraction(i, done)``
    gives that share for window ``i`` after the windows in ``done``."""
    left, done = list(range(len(windows))), []
    while left:
        best = max(left, key=lambda i: known_fraction(i, done))
        left.remove(best)
        done.append(best)
    return done


# ------------------------------------------------------------ detail match ----
# OpenFillDetailMatch (see __init__.py). Below this work scale a fill is given detail back;
# at or above it the fill was made at (nearly) the image's own size.
DETAIL_MIN_GAIN = 0.75
DETAIL_MAX_GAIN = 4.0  # never amplify the copied detail more than this
DETAIL_STRIDE = 8  # px between candidate source blocks


def detail_sigma(scale: float) -> float:
    """Blur radius that splits the fine detail a fill at ``scale`` lacks from the rest:
    about the size of one working pixel at full size, 1 to 4 px."""
    return min(4.0, max(1.0, 0.3 / max(scale, 1e-3)))


def detail_block(width: int, height: int) -> int:
    """Side of the copied blocks: 48 px, smaller on a small image."""
    return max(8, min(48, min(width, height) // 4))


def detail_sources(width: int, height: int, block: int, clear) -> list[tuple[int, int]]:
    """Top-left corners of ``block`` px blocks inside the image that ``clear(x, y)`` says hold
    no pixel of the hole, on a DETAIL_STRIDE grid."""
    return [
        (x, y)
        for y in range(0, height - block + 1, DETAIL_STRIDE)
        for x in range(0, width - block + 1, DETAIL_STRIDE)
        if clear(x, y)
    ]


def detail_targets(x0: int, y0: int, x1: int, y1: int, width: int, height: int, block: int) -> list[tuple[int, int]]:
    """Top-left corners of ``block`` px blocks, half a block apart, that cover the hole's
    bounding box (inclusive ``x0..x1``, ``y0..y1``) and stay inside the image."""
    if block > width or block > height:
        return []
    step = max(1, block // 2)

    def starts(lo, hi, limit):
        first = max(0, lo - step)
        last = min(limit - block, hi)
        out = list(range(first, last + 1, step))
        if not out or out[-1] < last:
            out.append(last)
        return out

    return [(x, y) for y in starts(y0, y1, height) for x in starts(x0, x1, width)]
