# OpenFill - generative fill for GIMP 3
# Copyright (C) 2026 Beckett Harriman
# SPDX-License-Identifier: Apache-2.0
"""OpenFill's own ComfyUI nodes. OpenFill copies this folder to
``ComfyUI/custom_nodes/openfill-nodes`` (Models > Install nodes) and checks its VERSION.

OpenFillLamaNative: LaMa (big-lama, loaded by comfyui-inpaint-nodes' Load Inpaint
Model) at the crop's own resolution. comfyui-inpaint-nodes' Inpaint (using Model)
resizes every input to a 256 px square for LaMa, so large areas came back soft. big-lama
is fully convolutional (Fourier convolutions) and works at high resolution, so this node
pads the crop to a multiple of 8 and runs it 1:1 in one pass when it fits the graphics
memory, else in a few large overlapping windows at 1:1 with feathered blending (see
plan.py), else once at the largest scale that fits.

OpenFillDetailMatch: a large hole is filled at a smaller scale (geometry.NATIVE_LAMA_MAX_HOLE)
so LaMa continues the pattern, and the fill is scaled back up, which leaves it soft next to
sharp surroundings (#21). This node gives the scaled-up fill back the photo's own fine
detail (grain, sand, foliage noise): it copies the high-frequency part of blocks of the
known image around the hole into the hole, blended with soft windows and matched to the
surroundings' strength. The fill's colours and shapes stay LaMa's.

torch and ComfyUI are imported only when the node runs, so OpenFill's own tests can
import plan.py without them.
"""

from __future__ import annotations

import os
import time

VERSION = "3"

# Graphics memory per working pixel of big-lama in fp32: about 650 bytes measured on an
# RTX 2070 Max-Q (peak allocated minus the weights, 1.8 to 4.8 MP passes), with a margin.
# Half precision is not offered: big-lama in fp16 returns a flat dark patch (spandrel
# also marks LaMa as not supporting it).
BYTES_PER_PX = 700
RESERVE = 512 * 1024**2
CPU_BUDGET = 64 * 1024**2  # processor: memory is rarely the limit


def _accelerator(torch, device):
    """PyTorch's module for the graphics card ``device`` is on: ``torch.cuda`` for NVIDIA and
    for AMD (PyTorch for ROCm calls its devices cuda), ``torch.xpu`` for Intel. None for
    the processor and anything else."""
    kind = getattr(device, "type", "")
    if kind in ("cuda", "xpu"):
        return getattr(torch, kind, None)
    return None


def _memory_budget(free_bytes):
    """Working pixels that fit ``free_bytes`` of graphics memory."""
    return max(0, int(free_bytes) - RESERVE) // BYTES_PER_PX


def _stat(acc, name, device):
    """``acc.<name>(device)``, or 0 when this PyTorch has no such call (older XPU builds)."""
    fn = getattr(acc, name, None) if acc is not None else None
    if fn is None:
        return 0
    try:
        return fn(device) or 0
    except (RuntimeError, AttributeError):
        return 0


def _plan_module():
    try:
        from . import plan
    except ImportError:  # loaded as a plain module by a test: plan.py next to this file
        import importlib.util
        import sys

        plan = sys.modules.get("openfill_nodes_plan")
        if plan is None:
            spec = importlib.util.spec_from_file_location(
                "openfill_nodes_plan", os.path.join(os.path.dirname(os.path.abspath(__file__)), "plan.py")
            )
            plan = importlib.util.module_from_spec(spec)
            sys.modules["openfill_nodes_plan"] = plan
            spec.loader.exec_module(plan)
    return plan


class OpenFillLamaNative:
    CATEGORY = "inpaint"
    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("inpainted image",)
    FUNCTION = "run"
    DESCRIPTION = "LaMa at the image's own resolution (one pass, or large overlapping windows when memory is short)."

    @classmethod
    def INPUT_TYPES(cls):  # noqa: N802 - ComfyUI's name
        return {
            "required": {
                "inpaint_model": ("INPAINT_MODEL",),
                "image": ("IMAGE",),
                "mask": ("MASK",),
                "seed": ("INT", {"default": 0, "min": 0, "max": 0xFFFFFFFFFFFFFFFF}),
                "max_megapixels": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 400.0, "step": 0.1}),
                "overlap": ("INT", {"default": 256, "min": 64, "max": 1024, "step": 8}),
            }
        }

    def run(self, inpaint_model, image, mask, seed, max_megapixels=0.0, overlap=256):
        import comfy.model_management as mm
        import torch
        import torch.nn.functional as F  # noqa: N812

        plan = _plan_module()
        model = getattr(inpaint_model, "model", None)
        arch = getattr(getattr(inpaint_model, "architecture", None), "id", "")
        if arch != "LaMa" or model is None:
            raise ValueError("OpenFill LaMa (native) runs LaMa only; use Inpaint (using Model) for MAT")
        device = mm.get_torch_device()
        dtype = torch.float32

        if image.dim() == 3:
            image = image.unsqueeze(0)
        if mask.dim() == 2:
            mask = mask.unsqueeze(0)
        img = image.permute(0, 3, 1, 2)[:, :3].float()  # BHWC -> BCHW
        msk = (mask.unsqueeze(1).float() >= 0.99).float()  # a hard hole, as the node it replaces
        if msk.shape[0] != img.shape[0]:
            msk = msk[:1].repeat(img.shape[0], 1, 1, 1)
        if msk.shape[2:] != img.shape[2:]:
            raise ValueError(f"image and mask sizes differ: {tuple(img.shape[2:])} != {tuple(msk.shape[2:])}")
        _b, _c, height, width = img.shape

        mm.free_memory(mm.module_size(model) + 2 * 1024**3, device)
        inpaint_model.to(device)
        acc = _accelerator(torch, device)
        if acc is not None:  # NVIDIA, AMD (ROCm) or Intel (XPU): tile to the free graphics memory
            _stat(acc, "reset_peak_memory_stats", device)
            budget = _memory_budget(mm.get_free_memory(device))
        else:
            budget = CPU_BUDGET
        if max_megapixels > 0:
            budget = min(budget, int(max_megapixels * 1e6))
        env = os.environ.get("OPENFILL_LAMA_MAX_MP")
        if env:
            budget = min(budget, int(float(env) * 1e6))

        started = time.monotonic()
        out = []
        try:
            for i in range(img.shape[0]):
                out.append(self._one(img[i : i + 1], msk[i : i + 1], model, device, dtype, budget, overlap, plan, mm))
        finally:
            inpaint_model.cpu()
        peak = _stat(acc, "max_memory_allocated", device)
        print(
            f"[OpenFill] LaMa native {width}x{height} budget {budget / 1e6:.1f} MP "
            f"peak {peak / 1024**2:.0f} MiB in {time.monotonic() - started:.1f} s",
            flush=True,
        )
        result = torch.cat(out, dim=0).clamp(0, 1)
        del F
        return (result.permute(0, 2, 3, 1).contiguous(),)

    # ------------------------------------------------------------------ passes ----

    @staticmethod
    def _bbox(mask2d):
        import torch

        ys = torch.nonzero(mask2d.any(dim=1)).flatten()
        xs = torch.nonzero(mask2d.any(dim=0)).flatten()
        if len(ys) == 0:
            return None
        return int(xs[0]), int(ys[0]), int(xs[-1]) + 1 - int(xs[0]), int(ys[-1]) + 1 - int(ys[0])

    def _one(self, img, msk, model, device, dtype, budget, overlap, plan, mm):
        bbox = self._bbox(msk[0, 0] > 0.5)
        if bbox is None:
            return img
        height, width = img.shape[2:]
        tries = 0
        while True:
            p = plan.plan_native(width, height, plan.Box(*bbox), budget, overlap)
            print(
                f"[OpenFill] LaMa native plan: {width}x{height}, scale {p.scale:.3f}, "
                f"{len(p.windows) or 1} pass(es) of {p.work_w}x{p.work_h}",
                flush=True,
            )
            try:
                if p.windows:
                    return self._windows(img, msk, p, model, device, dtype, plan)
                return self._pass(img, msk, model, device, dtype, p.scale)
            except mm.OOM_EXCEPTION:
                tries += 1
                if tries > 4:
                    raise
                budget = int(budget * 0.6)
                mm.soft_empty_cache(True)
                print(f"[OpenFill] LaMa native: out of memory, retrying with {budget / 1e6:.1f} MP", flush=True)

    @staticmethod
    def _pass(img, msk, model, device, dtype, scale=1.0):
        """One LaMa pass over ``img`` (1:1 unless ``scale`` < 1), padded to a multiple of 8."""
        import torch
        import torch.nn.functional as F  # noqa: N812

        height, width = img.shape[2:]
        x, m = img, msk
        if scale < 0.999:
            sw = max(8, int(width * scale) // 8 * 8)
            sh = max(8, int(height * scale) // 8 * 8)
            x = F.interpolate(img, size=(sh, sw), mode="area")
            m = (F.interpolate(msk, size=(sh, sw), mode="area") > 0.0).float()  # never shrink the hole
        h, w = x.shape[2:]
        ph, pw = (-h) % 8, (-w) % 8
        if ph or pw:
            mode = "reflect" if ph < h and pw < w else "replicate"
            x = F.pad(x, (0, pw, 0, ph), mode=mode)
            m = F.pad(m, (0, pw, 0, ph), mode="constant", value=0.0)
        with torch.no_grad():
            y = model(x.to(device, dtype), m.to(device, dtype)).float()
        y = y[:, :, :h, :w].cpu()
        if scale < 0.999:
            y = F.interpolate(y, size=(height, width), mode="bicubic", align_corners=False).clamp(0, 1)
        return img + (y - img) * msk  # known pixels stay exactly as they were

    def _windows(self, img, msk, p, model, device, dtype, plan):
        """Overlapping windows at 1:1. The parts earlier windows filled count as known
        for later ones, except a band along their unfinished edge that the later
        window repaints and blends over a ramp of ``feather`` px."""
        import torch
        import torch.nn.functional as F  # noqa: N812

        dev = device if device.type == "cuda" else torch.device("cpu")
        cur = img.clone()
        hole = msk.clone()  # still to fill
        windows = list(p.windows)
        feather = max(16, min(128, min(min(b.w, b.h) for b in windows) // 8))
        bar = _progress(len(windows))

        def known(i):
            b = windows[i]
            return 1.0 - float(hole[:, :, b.y : b.bottom, b.x : b.right].mean())

        left = list(range(len(windows)))
        while left:
            i = max(left, key=known)
            left.remove(i)
            b = windows[i]
            sl = (slice(None), slice(None), slice(b.y, b.bottom), slice(b.x, b.right))
            win_hole = hole[sl].to(dev)
            if float(win_hole.sum()) == 0:
                bar.update(1)
                continue
            filled = msk[sl].to(dev) * (1 - win_hole)  # done by earlier windows
            # repaint a band of the finished part next to what is still open, blend over it
            repaint = torch.clamp(win_hole + filled * _dilate(win_hole, feather), 0, 1)
            res = self._pass(cur[sl], repaint.cpu(), model, device, dtype).to(dev)
            ramp = _box(win_hole, feather)
            alpha = torch.where(win_hole > 0, torch.ones_like(ramp), torch.clamp(2 * ramp, 0, 1) * filled)
            part = cur[sl].to(dev)
            cur[sl] = (part + (res - part) * alpha).cpu()
            hole[sl] = 0
            bar.update(1)
        del plan, F
        return cur


class _NoProgress:
    """Stands in for ComfyUI's progress bar outside ComfyUI."""

    def __init__(self, _total: int) -> None:
        pass

    def update(self, _n: int) -> None:
        pass


def _progress(total: int):
    """ComfyUI's progress bar, or a stand-in outside ComfyUI (tests)."""
    try:
        from comfy.utils import ProgressBar
    except ImportError:
        return _NoProgress(total)
    return ProgressBar(total)


def _dilate(mask, radius: int):
    """Square dilation by ``radius`` px (separable max pooling)."""
    import torch.nn.functional as F  # noqa: N812

    k = 2 * radius + 1
    out = F.max_pool2d(mask, (k, 1), stride=1, padding=(radius, 0))
    return F.max_pool2d(out, (1, k), stride=1, padding=(0, radius))


def _box(mask, radius: int):
    """Mean over a (2 radius + 1) square, from an integral image (edges count only
    the pixels inside)."""
    import torch
    import torch.nn.functional as F  # noqa: N812

    def along(x, dim):
        n = x.shape[dim]
        c = torch.cumsum(F.pad(x, (1, 0) if dim == 3 else (0, 0, 1, 0)), dim=dim)
        idx = torch.arange(n, device=x.device)
        hi = torch.clamp(idx + radius + 1, max=n)
        lo = torch.clamp(idx - radius, min=0)
        return c.index_select(dim, hi) - c.index_select(dim, lo), (hi - lo).to(x.dtype)

    s1, n1 = along(mask.double(), 3)
    s2, n2 = along(s1, 2)
    return (s2 / (n2.view(1, 1, -1, 1) * n1.view(1, 1, 1, -1))).to(mask.dtype)


class OpenFillDetailMatch:
    CATEGORY = "inpaint"
    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("image",)
    FUNCTION = "run"
    DESCRIPTION = "Gives a fill that was made at a smaller scale the fine detail of the image around it."

    @classmethod
    def INPUT_TYPES(cls):  # noqa: N802 - ComfyUI's name
        return {
            "required": {
                "original": ("IMAGE",),
                "filled": ("IMAGE",),
                "mask": ("MASK",),
                "scale": ("FLOAT", {"default": 0.25, "min": 0.01, "max": 1.0, "step": 0.001}),
                "seed": ("INT", {"default": 0, "min": 0, "max": 0xFFFFFFFFFFFFFFFF}),
            }
        }

    def run(self, original, filled, mask, scale, seed=0):
        import torch

        plan = _plan_module()
        if original.dim() == 3:
            original = original.unsqueeze(0)
        if filled.dim() == 3:
            filled = filled.unsqueeze(0)
        if mask.dim() == 2:
            mask = mask.unsqueeze(0)
        if filled.shape[1:3] != original.shape[1:3] or mask.shape[1:3] != original.shape[1:3]:
            raise ValueError("original, filled and mask must be the same size")
        if scale >= plan.DETAIL_MIN_GAIN:  # filled at (nearly) full size: nothing was lost
            return (filled,)
        out = []
        for i in range(filled.shape[0]):
            m = mask[min(i, mask.shape[0] - 1)].float()
            o = original[min(i, original.shape[0] - 1), :, :, :3].float()
            f = filled[i, :, :, :3].float()
            res = detail_match(o, f, m, float(scale), int(seed) + i)
            if filled.shape[3] > 3:
                res = torch.cat([res, filled[i, :, :, 3:]], dim=2)
            out.append(res)
        return (torch.stack(out),)


def _gauss_blur(x, sigma):
    """Gaussian blur of an HWC tensor (separable, reflect padding)."""
    import math

    import torch
    import torch.nn.functional as F  # noqa: N812

    radius = max(1, math.ceil(3 * sigma))
    t = torch.arange(-radius, radius + 1, dtype=x.dtype, device=x.device)
    k = torch.exp(-(t * t) / (2 * sigma * sigma))
    k = k / k.sum()
    c = x.shape[2]
    y = x.permute(2, 0, 1).unsqueeze(0)  # 1CHW
    pad_h = min(radius, y.shape[3] - 1)
    pad_v = min(radius, y.shape[2] - 1)
    if pad_h > 0:
        y = F.pad(y, (pad_h, pad_h, 0, 0), mode="reflect")
        y = F.conv2d(y, k[radius - pad_h : radius + pad_h + 1].view(1, 1, 1, -1).repeat(c, 1, 1, 1), groups=c)
    if pad_v > 0:
        y = F.pad(y, (0, 0, pad_v, pad_v), mode="reflect")
        y = F.conv2d(y, k[radius - pad_v : radius + pad_v + 1].view(1, 1, -1, 1).repeat(c, 1, 1, 1), groups=c)
    return y.squeeze(0).permute(1, 2, 0)


def detail_match(original, filled, mask, scale, seed):
    """``filled`` (HWC, 0..1) with the fine detail of ``original`` around the hole copied
    into the hole (``mask`` HW, 1 = filled). See OpenFillDetailMatch."""
    import torch

    plan = _plan_module()
    height, width = mask.shape
    hole = mask >= 0.5
    if not bool(hole.any()):
        return filled
    sigma = plan.detail_sigma(scale)
    block = plan.detail_block(width, height)
    detail_src = original - _gauss_blur(original, sigma)
    # Blocks of the known image the detail may come from: none of their pixels in the hole.
    integral = torch.zeros((height + 1, width + 1), dtype=torch.float64, device=mask.device)
    integral[1:, 1:] = hole.double().cumsum(0).cumsum(1)
    sources = plan.detail_sources(
        width,
        height,
        block,
        lambda x, y: float(
            integral[y + block, x + block] - integral[y, x + block] - integral[y + block, x] + integral[y, x]
        )
        == 0.0,
    )
    ys, xs = torch.nonzero(hole, as_tuple=True)
    targets = plan.detail_targets(int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()), width, height, block)
    if not sources or not targets:
        return filled
    gen = torch.Generator().manual_seed(int(seed) & 0xFFFFFFFF)
    picks = torch.randint(len(sources), (len(targets),), generator=gen).tolist()
    win = torch.hann_window(block + 2, periodic=False, dtype=filled.dtype, device=filled.device)[1:-1]
    win = (win[:, None] * win[None, :]).unsqueeze(2)
    acc = torch.zeros_like(filled)
    weight = torch.zeros((height, width, 1), dtype=filled.dtype, device=filled.device)
    for (tx, ty), k in zip(targets, picks, strict=True):
        sx, sy = sources[k]
        acc[ty : ty + block, tx : tx + block] += detail_src[sy : sy + block, sx : sx + block] * win
        weight[ty : ty + block, tx : tx + block] += win
    detail = torch.where(weight > 0, acc / weight.clamp_min(1e-6), torch.zeros_like(acc))
    known = ~hole
    # Averaging overlapping blocks weakens the detail: scale it back to the strength around the hole.
    want = detail_src[known].std(0) if bool(known.any()) else torch.zeros(3)
    have = detail[hole].std(0).clamp_min(1e-6)
    gain = (want / have).clamp(max=plan.DETAIL_MAX_GAIN)
    sharp = _gauss_blur(filled, sigma) + detail * gain
    m = mask.clamp(0, 1).unsqueeze(2).to(filled.dtype)
    return (filled * (1 - m) + sharp * m).clamp(0, 1)


NODE_CLASS_MAPPINGS = {"OpenFillLamaNative": OpenFillLamaNative, "OpenFillDetailMatch": OpenFillDetailMatch}
NODE_DISPLAY_NAME_MAPPINGS = {
    "OpenFillLamaNative": "OpenFill LaMa (native resolution)",
    "OpenFillDetailMatch": "OpenFill Detail Match",
}
