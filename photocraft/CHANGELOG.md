# Changelog

All notable changes to OpenFill for PhotoCraft are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

The version numbers below (0.2.x) are OpenFill for PhotoCraft's own, not PhotoCraft's.
Each entry from now on says which PhotoCraft versions it works with.

## [0.2.8] - unreleased (maintenance) · works with PhotoCraft 0.12 to 0.23

A maintenance release of 0.2.7: fixes for what people reported, nothing redesigned.

Fixed:
- On Linux with KDE Wayland (and anywhere OpenFill can't tie its panel to the PhotoCraft window) the panel and the collapsed strip stayed on top of every window with no way to close them (#33). Both now have a close button (x); Filter > Plug-ins > OpenFill brings the panel back. By Kaya Furkan İpekci (kayafurkanipekci) ([#38](https://github.com/beckettharriman/openfill/pull/38)).
- Models that need an extra ComfyUI node pack, such as the FLUX.1 Fill GGUF models, looked ready in the browser panel's Models list but were missing from the Model menu (#37). The list now says "Needs extra parts" with an Install button, as the desktop panel does. A model that never started downloading also said Resume instead of Download. By Kaya Furkan İpekci (kayafurkanipekci) ([#39](https://github.com/beckettharriman/openfill/pull/39)).
- Remove with LaMa: a large selection no longer comes back low-res (#21); see the GIMP plug-in's 2.0.0-beta.9 in CHANGELOG.md.

## [0.2.7] - 2026-11-20 · works with PhotoCraft 0.12 to 0.23

Works with PhotoCraft 0.21, 0.22, 0.23 and 0.23.1:
- Tested end to end with real models on PhotoCraft 0.21.0 and 0.23.1 (and 0.20.2): install, Fill with three variations, Keep and Discard, Remove, Expand, Remove Background, and Create as a layer and as a new image. 0.22.0 and 0.23.0 passed install and every tool with a stand-in for the models. OpenFill for PhotoCraft 0.2.6 already works with them; the panel and the docs said "0.12 to 0.20" only because they had not been tested yet.

Fixed:
- If another ComfyUI or another program already used port 8188, OpenFill said the engine was ready while it was talking to that other ComfyUI, and its own ComfyUI then failed to start (#12). OpenFill now starts its own on the next free port. The status line says "Ready on port 8189 (8188 is taken)", and Check says why.
- On Linux, the AMD setting for Radeon cards is no longer used when ComfyUI runs on an NVIDIA card in the same computer (#12).
- If a PhotoCraft dialog was open when OpenFill started, Filter > Plug-ins > OpenFill was never added, and the log said "this PhotoCraft has no plug-ins". OpenFill now adds it as soon as the dialog closes, and the log says why it is waiting ([#12](https://github.com/beckettharriman/openfill/issues/12)).
- If a PhotoCraft dialog opened at the exact moment OpenFill made one of its short-lived actions, that action could stay recording. OpenFill now stops and deletes it, and one such moment no longer makes OpenFill stop using actions for the rest of the session.
- The Qwen-Image-Edit 2511 download failed its check because the file was replaced on Hugging Face ([#13](https://github.com/beckettharriman/openfill/issues/13)). Every model download now comes from a fixed version of the file, so a change upstream can't break it again. If a file still doesn't match, OpenFill says its own list is out of date, not your download.
- A large Fill with SDXL (RealVisXL, Juggernaut) or SD 1.5 and more than one variation failed with "INPAINT_MaskedFill: Image and mask batch size does not match" ([#16](https://github.com/beckettharriman/openfill/issues/16)). One variation and smaller selections worked. The same went for RORem and the FLUX eraser.
- The Tk panel failed to open with some Python 3.14 and Tk 8.6 setups ("bad screen distance "1.5""), so OpenFill fell back to the browser page.
- The Flatpak PhotoCraft (0.21) could not open any image ("needs about 0.0 GB and 0.0 GB is free"), because it could not read the memory limits in /sys/fs/cgroup. OpenFill now starts it with read access to that folder.
- On Windows with display scaling above 100 % (a 4K screen at 150 % or 175 %, say), the OpenFill panel was blurry because Windows stretched it. It is now drawn at the screen's real pixels, at the same size as before ([#17](https://github.com/beckettharriman/openfill/issues/17)). It follows your main screen's scale; on a second screen with another scale Windows still stretches it. If you changed "Override high DPI scaling" for pythonw.exe to work around this, set it back.
- With many models (a shared folder of 90 checkpoints, say) the Model menu was taller than the screen and could not scroll, so LaMa (default) at the top of Remove object was out of reach ([#14](https://github.com/beckettharriman/openfill/issues/14)). The menu now fits the screen and scrolls (mouse wheel, scroll bar, arrow keys), and with 10 or more models it has a search field: type part of a name, Enter picks the first match. LaMa (default) and OpenFill's own models come first, your model files after them.
- You can hide models from the menu: point at one and click Hide. "Show hidden models" at the bottom lists them again. In the browser view, Hide from menu is in Models.
- Remove Background (Cutout tab) keeps the image's own transparency, by Pedro (PedroArthurr) ([#15](https://github.com/beckettharriman/openfill/pull/15)). See-through parts such as glass or a soft shadow stay see-through and keep their own colour, and the cutout is never more opaque than the original. A fully transparent image now says there is nothing to cut out instead of adding an empty layer.
- Remove object with LaMa: big removals on a pattern, such as bricks, tiles or planks, now continue the pattern. A selection longer than 256 px came back as a flat grey patch with a fine grid, because LaMa only learned to fill holes about that big. It's now cleared at the size where its longer side is 256 px, scaled back up and pasted into the selection only, so everything around it stays sharp. Smaller selections still run at full size.

New:
- When the engine takes longer than 90 seconds to start, the status line says "Still starting (slow, see Logs)", and a job's progress says why that can happen. A model folder on an unplugged or sleeping drive is named when it doesn't answer.
- Google Gemini as a third optional cloud service, by Kaya Furkan İpekci (kayafurkanipekci) ([#19](https://github.com/beckettharriman/openfill/pull/19)). Pick it under Engine > Cloud service and paste your Gemini API key, or set GEMINI_API_KEY (a key from the environment only goes to Google's own address). Gemini has a Mask method choice, and Variations starts at 1 for it. See [docs/cloud.md](../docs/cloud.md).
- Cloud service has a Time limit in seconds. 0 lets OpenFill work it out for each job, and it also applies to jobs on this computer.
- Upscale tab: a bigger copy of the whole image, 2x or 4x, opens as a new document. The original isn't changed. Needs Real-ESRGAN (64 MB) from the model manager. SeedVR2 3B is there too for slower upscales that restore detail.
- FLUX.2 [klein] 4B for Fill and Expand, used only when you pick it. The 9B model is listed as untested and non-commercial.
- Generation > Advanced: use your own ComfyUI workflow (saved with Export (API)) as one more model for Fill.

## [0.2.6] - 2026-11-08 · works with PhotoCraft 0.12 to 0.20

Fixed (update recommended on Windows):
- On Windows the installer said PhotoCraft is not installed when PhotoCraft 0.17 or newer was installed the default way (just for you, in AppData\Local\Programs\ArtCraft\PhotoCraft). OpenFill now finds it there and in Program Files\ArtCraft\PhotoCraft. 0.2.5 and earlier have this bug.

## [0.2.5] - 2026-11-08 · works with PhotoCraft 0.12 to 0.20

Fixed (update recommended):
- If you clicked your image's tab while OpenFill was exporting, OpenFill could save your image into its own folder or close it without saving. It now only ever saves or closes its own temporary documents, found by their own names. 0.2.4 and earlier have this bug.

New:
- Remove Background (Cutout tab): cuts the subject out into a new layer with BiRefNet, by Pedro (PedroArthurr) ([#11](https://github.com/beckettharriman/openfill/pull/11)). Needs ComfyUI 0.39 or newer and BiRefNet (424 MB) from Models. Not in the GIMP plug-in yet.

Working in PhotoCraft:
- Fill, Remove, Expand and Create no longer flash OpenFill's temporary documents in PhotoCraft. The results come in as one PSD with their masks and group already in it, so there is one temporary document per job instead of one per layer and mask, and it is never worked on in view. PhotoCraft is back on your image right after it opens.
- The copy OpenFill reads your image from is shown at your zoom and position, and from PhotoCraft 0.18 on the selection is read from that same copy, so the black and white mask document is gone. Its tab still shows for about a second, because PhotoCraft can only save the document in front.
- Expand no longer shows the bigger canvas empty (white) while the result is finished: the canvas grows when the new layers go in.
- A failed or cancelled Expand leaves the canvas and layers as they were, also when it fails in a later round. OpenFill only takes a round back when the image is exactly as it left it, and it does so with the history (Edit > Redo still reaches it), never by deleting steps. When it can't, the panel says what is still in the image instead of "left unchanged".
- If you click another image's tab at the very moment OpenFill changes yours, OpenFill notices, puts that other image back where it was in its history, and tries again.
- When a dialog you opened keeps OpenFill from closing its temporary copy, it says so and closes it with the next job.
- Picking OpenFill in Filter > Plug-ins: the step it leaves is taken back only on that image, while it is still in front and unchanged, and with the history (it stays as a redo step that does nothing). Before, switching tabs at that moment could delete another image's last step for good.
- A result now always lands on top of the layer stack. Before, a job after a Fill with several variations put its layer inside that Fill's group.
- The result goes into the right image when two open images share a name and another tab closes during the job.
- Bigger selections on big images: the grown mask is made once per job, in about half a second on a 24 MP image instead of several seconds per variation.

PhotoCraft versions:
- Tested on PhotoCraft 0.17.0, 0.18.0, 0.19.0, 0.20.1 and 0.20.2 (install, Fill, Remove, Expand and Create). No changes were needed, so the supported range is now PhotoCraft 0.12 to 0.20.
- The Engine section of the panel shows an About line: "OpenFill for PhotoCraft 0.2.x · works with PhotoCraft 0.12 to 0.20".
- READMEs, badges and install docs name OpenFill's version and the PhotoCraft range separately, so 0.2.x can't be read as a PhotoCraft version.
- Linux: when the installer downloads PhotoCraft for you, it checks the download against PhotoCraft's checksum list, never the signature file that releases carry from 0.20.2 on.

Where images are made:
- Add an optional cloud service under Engine: OpenRouter or any OpenAI-compatible image API, with your own key. Off unless you pick it; the panel then says your image is sent to it, and it is never used as a fallback. Untested against the real services so far. See docs/cloud.md.
- Add Remote GPU in the gear's Engine section: use ComfyUI on another computer of yours, over Tailscale or SSH, with the OpenFill GPU server's pairing code. See docs/remote-gpu.md.
- Models from another ComfyUI: the gear's Engine section takes the folder of another ComfyUI, such as Krita AI Diffusion's, and OpenFill uses its models read only. Nothing is downloaded, deleted or installed there (#6).
- Your own FLUX.1 Fill file reuses the FLUX text encoders and VAE already in ComfyUI, under other names, formats or the `text_encoders` folder, instead of downloading them again (#8).

Engine:
- When ComfyUI crashes or closes during a job, say so right away instead of after 90 seconds.
- The status line says "Stopped: Generate restarts it" after ComfyUI stops, instead of "Ready".
- Error messages point to OpenFill's settings in PhotoCraft, not to GIMP's menus and profile folder.
- Intel Arc graphics, untested: on Windows the Download ComfyUI card gets ComfyUI's version for Intel for an Arc card or a Core Ultra chip with Arc graphics, and says it is untested. On Linux the card points to the PyTorch for Intel steps.
- The setup card's help link goes to the Intel steps on Intel graphics.
- Mac model menu: a menu closed while it is open is removed only after macOS has dismissed it.

Installing:
- Windows: the installer finds python.org's 3.14 per-user, all-users and install manager Pythons and adds Pillow to them. It works from a folder with an apostrophe or ! in its name.
- With no usable Python, the installers say what to install: python.org on Windows and Mac, the dnf, apt or pacman line on Linux.
- Mac: the launchers never run macOS's own Python, which can pop up a developer tools dialog, and say so when OPENFILL_PYTHON points to it.
- Uninstall docs point to the Uninstall OpenFill for PhotoCraft menu entries.

## [0.2.4] - 2026-10-26

- Fix Mac prompt typing by keeping the expanded panel keyboard-focusable.
- Use the native Mac model menu and restore focus after selection or cancellation.
- Open the no-Tk panel in the default browser on Windows, macOS and Linux.
- Let an explicitly selected ComfyUI Python run OpenFill without installing another Python.
- Fix Linux/macOS interpreter fallback and paths containing spaces; document setup and PhotoCraft update discovery.

## [0.2.3] - 2026-10-26

- Detect long Windows paths before ComfyUI startup or download and explain the shorter-folder fix.
- Add PhotoCraft installation on Apple Silicon, tested with all four tools on an M3 MacBook Air.
- Fix Finder Python architecture, Aqua panel startup and PhotoCraft discovery on macOS.
- Add uninstall launchers on Windows, Linux and macOS, preserving settings and models.
- Document downloads, model sizes, existing-engine limits and tested Mac setup.

## [0.2.2] - 2026-10-25

### Added

- AMD graphics cards. I don't have an AMD card, so this is untested on real
  AMD hardware so far; please tell me how it goes.
  - On Windows, **Download ComfyUI** gets ComfyUI's own version for AMD cards
    (ROCm 7.2.1, 1.6 GB) for a Radeon RX 7000 or RX 9000, Radeon PRO W7000,
    or Ryzen AI 300 or Max chip, from the same ComfyUI release and checked the
    same way as the NVIDIA one. The setup card says which one it gets. For an
    older Radeon it says to follow the AMD steps in the install guide and
    choose the folder.
  - On Linux, a ComfyUI with PyTorch for ROCm works through **Choose folder**,
    and **How to install** opens the AMD steps when the card is AMD.
  - Models shows an AMD card's name and graphics memory
    ("RX 7900 XT · 20 GB VRAM · ..."), and on an AMD card the GGUF models say
    that they have been reported to give only noise on some Radeon cards.
- The README says where the model manager is: the gear icon, Models.

## [0.2.1] - 2026-10-25

### Fixed

- Keep could lose the variations. Clicking in PhotoCraft (to deselect, say)
  while Keep was still working made it fail with "select.modify.feather is not
  available right now: no selection", and the variations were gone. Keep now
  makes the kept layer from the job's own selection first and only then takes
  the variations away, a click on the way is tried again, and if Keep still
  fails the variations stay as they were and Keep can be pressed again. The
  same goes for the result a Fill, Remove or Expand adds at the end.
- Remove with LaMa failed the first time on a ComfyUI you already had, with
  "needs the custom node pack(s) openfill-nodes; press Install nodes in the
  Models tab", until another job had started ComfyUI. OpenFill now puts its
  own node pack in place before ComfyUI starts, as it does for the ComfyUI it
  downloads for you.

## [0.2.0] - 2026-10-25

First public release.

### Added

- Generative Fill, Remove object, Generative Expand and Text to Image for
  PhotoCraft 0.12 to 0.16, running on a local ComfyUI with OpenFill's engine (the
  same models, model manager, seam correction and variations as OpenFill for
  GIMP).
- The OpenFill panel next to PhotoCraft: Fill, Remove, Expand and Create, a
  live preview, variations with thumbnails, and Models and settings behind the
  gear. It folds into a small strip, and on Windows it stays with PhotoCraft's
  window (it hides when PhotoCraft is minimized and comes back with it).
- Filter > Plug-ins > OpenFill in PhotoCraft brings the panel up.
- Remove object at the image's own resolution with LaMa, through OpenFill's
  own ComfyUI node. MAT, RORem, the FLUX.1 Fill object removal LoRA and every
  fill model can be picked for Remove too.
- Windows installer (`Install OpenFill for PhotoCraft.cmd`): "PhotoCraft with
  OpenFill" in the Start menu and on the desktop. It adds Pillow to a
  python.org Python that has Tk but not Pillow.
- Windows first run: **Download ComfyUI** in the panel downloads the same
  checked portable ComfyUI and inpaint nodes OpenFill for GIMP installs, in the
  background, and uses it right away.
- Linux installer (`install.sh`): hands PhotoCraft's menu entry to OpenFill, or
  adds a separate one, and can download PhotoCraft itself.

### Changed

- Every result is one step in PhotoCraft's history, an expand included (it
  crops the canvas and adds its layers, then the steps are made into one named
  Generative Expand). Keep after picking a variation leaves it one step, with
  the kept variation alone; Discard takes the result back completely.
- Create as a layer with a selection makes a layer the size of the selection,
  placed on it, as in OpenFill for GIMP.
- A removal's layer is called Object Removal, whichever model made it.

### Fixed

- The FLUX.1 Fill removal LoRA asked for the FLUX.1 Fill Q4 GGUF (another
  6.8 GB) even when the Q6 GGUF or the full FLUX.1 Fill was installed. It now
  runs on whichever FLUX.1 Fill is there.
- Picking the active fill model in the Remove menu ran LaMa instead.
- A busy ComfyUI that did not answer one status request for a moment failed
  the job with "The AI backend is not available".
- Starting a fill without a selection from the page named GIMP's tools.
- PhotoCraft is started without its own control and automation variables
  (`PHOTOCRAFT_CONTROL_TOKEN` and the others) in the environment. A token
  exported next to OpenFill's token file stopped PhotoCraft from starting.
- Image names that start with `-` reach PhotoCraft as files, not as options
  (PhotoCraft refuses an option it does not know).

### Known limits

- Fill with FLUX or Qwen, Expand with every model, and Create work at about
  1024 px on the long side and are scaled up on large images (see the README).
  A second Expand pass at full resolution for SD 1.5 and SDXL is in the code
  but off: it has not been tested on real photos yet.
