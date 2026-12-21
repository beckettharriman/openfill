<div align="center">

# OpenFill

[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE) ![OpenFill for PhotoCraft 0.2.8](https://img.shields.io/badge/OpenFill%20for%20PhotoCraft-0.2.8-30a2ff.svg) ![Works with PhotoCraft 0.12 to 0.23](https://img.shields.io/badge/works%20with%20PhotoCraft-0.12%20to%200.23-444.svg) ![GIMP 3.2](https://img.shields.io/badge/GIMP-3.2-444.svg) ![Python + ComfyUI](https://img.shields.io/badge/made%20with-Python%20%2B%20ComfyUI-orange.svg) ![Local](https://img.shields.io/badge/100%25-local-30d158.svg) ![Beta](https://img.shields.io/badge/status-beta-e8a33d.svg)

*Generative fill, expand and object removal for PhotoCraft and GIMP 3, running on your graphics card. Local generation stays on your computer.*

<img src="docs/screenshots/photocraft-demo.gif" width="720" alt="OpenFill in PhotoCraft: an object removed and a selection filled from a prompt"><br>
**Remove objects, fill a selection from a prompt, and expand the canvas, right inside your editor.**<br>

</div>

> [!IMPORTANT]
> **Beta.** OpenFill for PhotoCraft is at 0.2.8 (that is OpenFill's version; it works with PhotoCraft 0.12 to 0.23) and the GIMP plug-in is at 2.0.0-beta.9, both now with support for AMD graphics cards. Both work end to end on Windows with an 8 GB NVIDIA laptop GPU, which is what I build and test on, and on Linux. A user has also tested all four operations on an RX 7800 XT; see [the report](https://github.com/beckettharriman/openfill/issues/3). The GIMP plug-in also runs on macOS. PhotoCraft supports Apple Silicon and passed all four tools on an M3. OpenFill for PhotoCraft 0.2.4 fixes Mac typing and model-menu focus, and can reuse ComfyUI's Python; [Mac setup and test results](docs/install.md#photocraft-on-macos). Most of the rough edges are in what the models draw, not in the plug-in; [Status](#status) lists them.

## Why I made this

I moved to GIMP 3 as my Photoshop replacement after paying Adobe an outrageously expensive cancellation fee. GIMP turned out to be a great alternative, but Adobe's AI image editing tools had become part of my workflow and I wasn't ready to give them up, so I made OpenFill. It now runs in PhotoCraft too. It's meant to feel familiar and easy to use, especially if you're coming from Photoshop. The selection is the mask, the result is a layer you can paint on or delete, and the AI backend (ComfyUI) starts hidden, stays warm while you work, and shuts down when the editor closes. No terminal, no browser tab, no second app to babysit.

Here's what you get:

<table>
<tr><td><b>Fill with a prompt</b></td><td>Select, type "a red door with brass handles", Enter. The fill lands on a new layer with a soft mask.</td></tr>
<tr><td><b>Remove background</b></td><td>In PhotoCraft press Cutout; in GIMP use Filters > OpenFill > Remove Background... and choose a new layer (a cutout on top) or a layer mask on the selected layer. BiRefNet makes the background of the whole image transparent. Needs the BiRefNet model (0.4 GB) from the Models tab.</td></tr>
<tr><td><b>Remove object</b></td><td>Select, press Remove. No prompt. It erases the selection at your image's own resolution.</td></tr>
<tr><td><b>Generative Expand</b></td><td>Drag the canvas edges outward or pick a ratio, and it paints the new border. The prompt is optional.</td></tr>
<tr><td><b>Create</b></td><td>A new image or a new layer from a prompt, sized to the selection if there is one.</td></tr>
<tr><td><b>Upscale</b></td><td>A copy of the whole image 2x or 4x bigger, as a new image. Real-ESRGAN (64 MB) by default, SeedVR2 for restored detail.</td></tr>
</table>

Results always go on new layers, in one undo step, so your existing layers are never painted over. In PhotoCraft it's a panel next to your image (and `Filter > Plug-ins > OpenFill`); in GIMP it's under `Filters > OpenFill`.

## Nothing leaves your computer

Generation runs in ComfyUI on your machine, listening on `127.0.0.1` only. The network comes into it only when you search for models or press Download (a model, or ComfyUI itself). Every file is checked against its size and SHA-256. No accounts, no telemetry, nothing that phones home. Details in [docs/security.md](docs/security.md).

If you'd rather not run it locally (no suitable graphics card, say), there's an optional cloud setting: OpenRouter, any OpenAI-compatible image service, or Google Gemini (PhotoCraft), with your own API key. It's off unless you pick it, and while it's on, every screen says your image is sent to that service. See [docs/cloud.md](docs/cloud.md).

Got a gaming PC and edit on a laptop? **Remote GPU** runs ComfyUI on the PC and OpenFill on the laptop, over Tailscale or SSH, with a pairing code. Your picture goes only to that PC. See [docs/remote-gpu.md](docs/remote-gpu.md).

## Install

You need an NVIDIA graphics card or an AMD Radeon RX 7000 or newer (8 GB for the best models; Remove and SD 1.5 run on less) and Windows 10/11 or Linux. Apple Silicon Macs are also supported; see [Mac setup](docs/install.md#photocraft-on-macos). On Windows, OpenFill can download ComfyUI for you, including ComfyUI's version for AMD cards. AMD support is new, with one RX 7800 XT user report; see [AMD graphics cards](docs/install.md#amd-graphics-cards). Older Radeons and Intel Arc are set up the way ComfyUI documents but untested; see [Graphics cards](docs/gpus.md).

The model manager in the steps below is where you get models: in PhotoCraft it's the gear icon in the OpenFill panel, Models section (the **Open model manager** button on the first run goes there too); in GIMP it's `Filters > OpenFill > Generative Fill...`, Models tab.

PhotoCraft and GIMP each have their own download. Both are on the [Releases page](https://github.com/beckettharriman/openfill/releases), where GitHub marks the PhotoCraft one **Latest** and the GIMP one **Pre-release**. Use the link for your app below.

**PhotoCraft: OpenFill for PhotoCraft 0.2.8 · works with PhotoCraft 0.12 to 0.23**

1. Install PhotoCraft. You can [reuse ComfyUI's Python](docs/install.md#use-comfyuis-python), or install Python from [python.org](https://www.python.org/downloads/) if you need it.
2. Download **[openfill-photocraft-0.2.8.zip](https://github.com/beckettharriman/openfill/releases/download/photocraft-v0.2.8/openfill-photocraft-0.2.8.zip)** from the release [OpenFill for PhotoCraft 0.2.8](https://github.com/beckettharriman/openfill/releases/tag/photocraft-v0.2.8). Unzip it and run **Install OpenFill for PhotoCraft.cmd** (Linux and macOS: `sh install.sh`).
3. Open **PhotoCraft with OpenFill**. The first time, the panel offers **Download ComfyUI** on Windows (or **Choose folder** if you have it) and then **Open model manager** to get LaMa (0.2 GB) and DreamShaper 8 Inpainting (2 GB).

More in [photocraft/README.md](photocraft/README.md).

**Patchy (prototype)**

OpenFill also runs as a companion app of [Patchy](https://github.com/SethRobinson/Patchy), from its Plugins > Companions menu, with the same panel. It needs Patchy 1.25 or newer. See [patchy/README.md](patchy/README.md).

**GIMP 3.2**

1. Download **[openfill-2.0.0-beta.9.zip](https://github.com/beckettharriman/openfill/releases/download/v2.0.0-beta.9/openfill-2.0.0-beta.9.zip)** from the release [OpenFill 2.0.0-beta.9](https://github.com/beckettharriman/openfill/releases/tag/v2.0.0-beta.9). That release is the GIMP plug-in only; the PhotoCraft download is the one above. Unzip it and run `Install OpenFill.cmd` (or drag the `gimp-openfill` folder into GIMP's plug-ins folder; macOS and Linux: `sh install.sh`).
2. Restart GIMP and run `Filters > OpenFill > Generative Fill...`. If ComfyUI isn't found, **Download ComfyUI** sets it up (Windows), or **I already have ComfyUI** lets you pick one.
3. Get LaMa and DreamShaper 8 Inpainting when the model manager opens. The first request starts the backend in about a minute; after that it's seconds.

<details>
<summary><b>macOS, Linux, manual install and script options</b></summary>

See [docs/install.md](docs/install.md).

</details>

### Optional external generator for GIMP

Set `OPENFILL_IMAGE_GENERATOR` to the absolute path of a trusted Python script before GIMP first scans the plug-in. Restart GIMP after touching `gimp-openfill.py` if changing this setting later. Choose **Filters → OpenFill → Generate with External Tool**.

The script runs with your permissions using Python 3 on PATH. If GIMP ships its own interpreter, set `OPENFILL_GENERATOR_PYTHON` to the absolute path of your desktop Python executable. It receives no canvas data. Check the tool’s own privacy and billing terms before entering a prompt. Print only the absolute path of a PNG, JPEG or WebP file beside the script to open it as a new image. Exit successfully with no output to cancel. A nonzero exit indicates failure.

## Models

OpenFill doesn't ship a model. The model manager only recommends models that fit your graphics memory and disk, and also finds your own SD 1.5 inpainting, SDXL and FLUX.1 Fill files (`.safetensors` and `.gguf`) in ComfyUI's folders.

| Job | Default model | Graphics memory | Time (RTX 4070 Laptop) |
|---|---|---|---|
| Remove object | LaMa (RORem and a FLUX eraser to compare) | 2 GB | about 5 s |
| Fast fill | DreamShaper 8 Inpainting | 4 GB | about 9 s |
| Quality fill | RealVisXL V5 with the Fooocus inpaint patch | 8 GB | 20 to 45 s |

Each model has its own license. MAT, the FLUX.1 Fill models and FLUX.2 [klein] 9B are **non-commercial**. Details in [docs/models.md](docs/models.md), which also covers using your own ComfyUI workflow (Advanced).

## Status

Where it still falls short:

- **FLUX and Qwen fills, Expand and Create work at about 1024 px** and are scaled up, so on big images they come back softer. Remove is not affected.
- **SD 1.5 often ignores the prompt** on flat areas and small selections. Pick an SDXL model.
- **FLUX on 8 GB is slow.**

Changes are in [CHANGELOG.md](CHANGELOG.md), [photocraft/CHANGELOG.md](photocraft/CHANGELOG.md) and [patchy/CHANGELOG.md](patchy/CHANGELOG.md). Bug reports are welcome on [Issues](https://github.com/beckettharriman/openfill/issues).

## Where it came from

OpenFill started as a GIMP 3 port of [Torben Giesselmann's GIMP plug-in](https://github.com/thndrbrrr/gimp-stable-boy). The backend is [ComfyUI](https://github.com/comfyanonymous/ComfyUI). Acly's [comfyui-inpaint-nodes](https://github.com/Acly/comfyui-inpaint-nodes) do the inpainting, and his [krita-ai-diffusion](https://github.com/Acly/krita-ai-diffusion) was the reference for how to build the graphs and manage the server. OpenFill is not affiliated with PhotoCraft.

Open, as in open source and on your own machine. Fill, as in the thing everyone else rents you by the month.

## License

[Apache-2.0](LICENSE) © 2026 Beckett Harriman.
