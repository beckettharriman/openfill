# SPDX-License-Identifier: Apache-2.0
"""Remove object at the image's own resolution: OpenFill's LaMa node, its plan, its
install, and the erase-trained models."""

import importlib.util
import itertools
import tempfile
import unittest
from pathlib import Path

from openfill import catalog as cat
from openfill import downloads
from openfill import geometry as g
from openfill import workflow as w
from openfill.backend import ModelSpec, Sampling
from openfill.comfy_nodes import plan as native
from tests.sparse import grow_open

ROOT = Path(__file__).resolve().parent.parent
LAMA = ModelSpec(arch="inpaint_model", inpaint_model="big-lama.pt")
MAT = ModelSpec(arch="inpaint_model", inpaint_model="MAT_Places512_G_fp16.safetensors")
GB = 1024**3
# What an 8 GB card has left for LaMa's working pixels (measured: about 6.2 MP on an
# RTX 2070 Max-Q with the desktop running; 650 bytes per pixel).
BUDGET_8GB = 6_200_000


class NativePlanTests(unittest.TestCase):
    def test_one_pass_at_full_size_when_it_fits(self):
        # the front wheel of the 4344 x 3258 px car: a 1300 x 1360 px context
        p = native.plan_native(1300, 1360, native.Box(292, 292, 716, 776), BUDGET_8GB)
        self.assertTrue(p.one_pass)
        self.assertEqual(p.scale, 1.0)
        self.assertEqual((p.work_w, p.work_h), (1304, 1360))  # padded to a multiple of 8, not resized

    def test_never_below_one_to_one_while_windows_can_see_across_the_hole(self):
        for budget in (1_200_000, 2_000_000, 4_000_000, BUDGET_8GB):
            p = native.plan_native(1300, 1360, native.Box(292, 292, 716, 776), budget)
            self.assertEqual(p.scale, 1.0, budget)
            for b in p.windows:
                self.assertLessEqual(native.padded(b.w) * native.padded(b.h), budget, budget)

    def test_windows_cover_the_hole_overlap_and_stay_inside(self):
        hole = native.Box(400, 300, 1500, 600)
        p = native.plan_native(3000, 1400, hole, 1_000_000, overlap=200)
        self.assertGreater(len(p.windows), 1)
        self.assertEqual(p.scale, 1.0)
        for b in p.windows:
            self.assertTrue(b.x >= 0 and b.y >= 0 and b.right <= 3000 and b.bottom <= 1400)
        for y in range(hole.y, hole.bottom, 7):
            for x in range(hole.x, hole.right, 7):
                self.assertTrue(any(b.x <= x < b.right and b.y <= y < b.bottom for b in p.windows), (x, y))
        xs = sorted({b.x for b in p.windows})
        width = p.windows[0].w
        for a, b in itertools.pairwise(xs):
            self.assertGreaterEqual(a + width - b, 200)  # neighbours overlap by at least the overlap

    def test_too_wide_a_hole_runs_once_at_the_largest_scale_that_fits(self):
        # the whole car on the 4344 x 3258 px image: the hole is wider than any window
        p = native.plan_native(4344, 3258, native.Box(522, 1032, 3246, 1896), BUDGET_8GB)
        self.assertTrue(p.one_pass)
        self.assertLessEqual(p.work_w * p.work_h, BUDGET_8GB)
        self.assertGreater(p.scale, 0.6)  # about 2870 px wide; the old node worked at 256
        self.assertGreater(min(p.work_w, p.work_h), 512)
        self.assertEqual((p.work_w % 8, p.work_h % 8), (0, 0))

    def test_no_hole_is_one_pass(self):
        self.assertTrue(native.plan_native(5000, 5000, None, 1000).one_pass)

    def test_greedy_order_starts_with_the_most_known_pixels(self):
        windows = [native.Box(0, 0, 10, 10), native.Box(10, 0, 10, 10), native.Box(20, 0, 10, 10)]
        known = {0: 0.2, 1: 0.9, 2: 0.5}
        self.assertEqual(native.window_order(windows, lambda i, _done: known[i]), [1, 2, 0])


class BlendTests(unittest.TestCase):
    """The node's window blend (needs torch; skipped without it)."""

    @classmethod
    def setUpClass(cls):
        if importlib.util.find_spec("torch") is None:
            raise unittest.SkipTest("no torch")
        import torch

        cls.torch = torch
        spec = importlib.util.spec_from_file_location(
            "ofnodes", ROOT / "gimp-openfill/openfill/comfy_nodes/__init__.py"
        )
        cls.nodes = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.nodes)

    def test_box_mean_and_dilation(self):
        torch = self.torch
        m = torch.zeros(1, 1, 40, 50)
        m[:, :, 10:20, 15:25] = 1
        self.assertEqual(float(self.nodes._dilate(m, 3).sum()), 16 * 16)
        ref = torch.nn.functional.avg_pool2d(m, 7, 1, 3, count_include_pad=False)
        self.assertLess(float((self.nodes._box(m, 3) - ref).abs().max()), 1e-6)

    def test_windows_blend_without_touching_known_pixels(self):
        torch = self.torch

        class Fake:  # paints every hole pixel with the window's own colour
            calls = 0

            def __call__(self, img, mask):
                Fake.calls += 1
                return img * (1 - mask) + mask * (0.2 * Fake.calls)

        img = torch.rand(1, 3, 200, 300)
        msk = torch.zeros(1, 1, 200, 300)
        msk[:, :, 80:120, 30:270] = 1
        p = native.plan_native(300, 200, native.Box(30, 80, 240, 40), 160 * 168, overlap=64)
        self.assertGreater(len(p.windows), 1)
        out = self.nodes.OpenFillLamaNative()._windows(img, msk, p, Fake(), torch.device("cpu"), torch.float32, native)
        self.assertTrue(torch.equal(out * (1 - msk), img * (1 - msk)))  # outside the hole: untouched
        self.assertTrue(bool(((out - img).abs().sum(dim=1) > 0)[0][msk[0, 0] > 0].all()))  # all filled
        # the second window's colour reaches into the first's part over a ramp, not a hard edge
        row = out[0, 0, 100, 30:270]
        steps = (row[1:] - row[:-1]).abs()
        self.assertLess(float(steps.max()), 0.1)


class NativeGraphTests(unittest.TestCase):
    def _req(self, model, plan):
        return w.PlannedInpaintRequest(
            image_png=b"",
            mask_png=b"",
            width=plan.context.width,
            height=plan.context.height,
            work_width=plan.work.width,
            work_height=plan.work.height,
            prompt="",
            negative="",
            model=model,
            sampling=Sampling(steps=20, batch=1, seed=5),
            grow=48,
            tiles=plan.tiles,
        )

    def test_lama_runs_at_full_size_through_openfills_node(self):
        # a selection LaMa can fill at 1:1 (its longer side at most NATIVE_LAMA_MAX_HOLE)
        side = g.NATIVE_LAMA_MAX_HOLE
        plan = g.plan_native_removal(g.Rect(1700, 1960, side - 40, side), g.Rect(0, 0, 4344, 3258))
        self.assertEqual(plan.work.scale, 1.0)
        self.assertEqual((plan.work.width, plan.work.height), (plan.context.width, plan.context.height))
        graph = w.build_fill(self._req(LAMA, plan), "i", "m", 3, w.Capabilities(True, native_lama=True))
        classes = [n["class_type"] for n in graph.values()]
        self.assertIn(w.NATIVE_LAMA_NODE, classes)
        self.assertNotIn("INPAINT_InpaintWithModel", classes)
        self.assertNotIn("ImageScale", classes)  # never resized
        self.assertEqual(graph["mask_grow"]["inputs"]["blur"], 0)  # hard, grown mask as before
        self.assertEqual(graph[w.OUTPUT_NODE]["inputs"]["images"], ["remove", 0])

    def test_a_large_hole_is_worked_at_the_size_lama_fills_patterns_at(self):
        # On a brick wall a 300 x 400 px hole at 1:1 came back as a flat grey patch with a
        # fine grid; the hole is now worked at NATIVE_LAMA_MAX_HOLE px on its longer side.
        sel, image = g.Rect(426, 358, 211, 307), g.Rect(0, 0, 1024, 1024)
        plan = g.plan_native_removal(sel, image)
        ctx = plan.context
        self.assertEqual(ctx, g.context_rect(sel, image, g.INPAINT_MODEL, padding_ratio=g.REMOVAL_MODEL_PADDING))
        self.assertLess(plan.work.scale, 1.0)
        self.assertAlmostEqual(307 * plan.work.scale, g.NATIVE_LAMA_MAX_HOLE, delta=4)
        self.assertEqual((plan.work.width % 8, plan.work.height % 8), (0, 0))
        self.assertEqual(plan.tiles, ())
        # the whole car: about the same scale it was given, not an eighth of it
        car = g.plan_native_removal(g.Rect(570, 1080, 3150, 1800), g.Rect(0, 0, 4344, 3258))
        self.assertAlmostEqual(3150 * car.work.scale, g.NATIVE_LAMA_MAX_HOLE, delta=12)
        # turned off: 1:1 as before
        self.assertEqual(g.plan_native_removal(sel, image, max_hole=0).work.scale, 1.0)

    def test_a_scaled_hole_is_pasted_back_into_the_full_size_crop(self):
        plan = g.plan_native_removal(g.Rect(426, 358, 211, 307), g.Rect(0, 0, 1024, 1024))
        mp = g.mask_params(g.Rect(426, 358, 211, 307), plan.work.scale)
        req = w.PlannedInpaintRequest(
            image_png=b"",
            mask_png=b"",
            width=plan.context.width,
            height=plan.context.height,
            work_width=plan.work.width,
            work_height=plan.work.height,
            prompt="",
            negative="",
            model=LAMA,
            sampling=Sampling(steps=1, batch=1, seed=5),
            grow=mp.grow_work,
            full_grow=mp.grow_image,
        )
        graph = w.build_fill(req, "i", "m", 3, w.Capabilities(True, native_lama=True))
        self.assertEqual(graph["image_scale"]["inputs"]["width"], plan.work.width)
        self.assertEqual(graph["remove"]["inputs"]["image"], ["image_scale", 0])
        self.assertEqual(graph["mask_grow"]["inputs"]["grow"], mp.grow_work)
        back = graph["out_scale"]["inputs"]
        self.assertEqual((back["width"], back["height"]), (plan.context.width, plan.context.height))
        paste = graph["paste"]["inputs"]
        self.assertEqual(graph["paste"]["class_type"], "ImageCompositeMasked")
        self.assertEqual(paste["destination"], ["load_image", 0])  # the original, full size
        self.assertEqual(paste["source"], ["out_scale", 0])
        self.assertEqual(paste["mask"], ["fmask", 0])
        self.assertEqual(graph["fmask_grow"]["inputs"]["grow"], mp.grow_image)  # the hole at full size
        self.assertEqual(graph["fmask_grow"]["inputs"]["blur"], 0)
        self.assertEqual(graph[w.OUTPUT_NODE]["inputs"]["images"], ["paste", 0])
        # a plain request (no full_grow): the model grow scaled back up
        plain = w.InpaintRequest(**{f: getattr(req, f) for f in w.InpaintRequest.__dataclass_fields__})
        graph = w.build_fill(plain, "i", "m", 3, w.Capabilities(True, native_lama=True))
        self.assertEqual(
            graph["fmask_grow"]["inputs"]["grow"], round(mp.grow_work * plan.context.width / plan.work.width)
        )

    def test_without_the_node_lama_uses_comfyui_inpaint_nodes(self):
        plan = g.plan_native_removal(g.Rect(1700, 1960, 620, 680), g.Rect(0, 0, 4344, 3258))
        graph = w.build_fill(self._req(LAMA, plan), "i", "m", 3, w.Capabilities(True))
        self.assertEqual(graph["remove"]["class_type"], "INPAINT_InpaintWithModel")

    def test_mat_keeps_its_512_px_node(self):
        plan = g.plan_fill(
            g.Rect(1700, 1960, 620, 680), g.Rect(0, 0, 4344, 3258), g.INPAINT_MODEL, "inpaint_model", True, 0.5
        )
        graph = w.build_fill(self._req(MAT, plan), "i", "m", 3, w.Capabilities(True, native_lama=True))
        self.assertEqual(graph["remove"]["class_type"], "INPAINT_InpaintWithModel")
        self.assertFalse(MAT.native_lama)
        self.assertTrue(LAMA.native_lama)


class EraserTests(unittest.TestCase):
    def setUp(self):
        self.entries = cat.load_catalog(ROOT / "models" / "catalog.json")
        self.rorem = cat.by_id(self.entries, "rorem-sdxl")
        self.flux = cat.by_id(self.entries, "flux1-fill-object-removal-lora")

    def test_erasers_are_in_the_catalog_with_files_sizes_and_licenses(self):
        for e in (self.rorem, self.flux):
            self.assertIn("remove", e.capabilities)
            self.assertIn(e.template, cat.ERASER_TEMPLATES)
            self.assertEqual(e.family, "removal")
            self.assertTrue(all(f.size and f.sha256 for f in e.files))
            self.assertLessEqual(e.min_vram_gb, 8)
        self.assertIn("Apache-2.0", self.rorem.license_name)
        self.assertIn("Non-Commercial", self.flux.license_name)  # FLUX.1 [dev] terms carry over
        self.assertEqual(self.flux.requires_models, ("flux1-fill-dev-gguf-q4",))
        self.assertGreater(self.rorem.total_size, 6 * GB)

    def test_lama_needs_openfills_node_pack(self):
        lama = cat.by_id(self.entries, "lama-big")
        bundled = [n for n in lama.requires_nodes if n.bundled]
        self.assertEqual([n.folder for n in bundled], ["openfill-nodes"])
        self.assertTrue(cat.bundled_version_ok(downloads.bundled_node_version(), bundled[0].commit))

    def test_flux_eraser_runs_on_the_fill_model_files(self):
        spec = cat.model_spec_for(self.flux, self.entries)
        base = cat.model_spec_for(cat.by_id(self.entries, "flux1-fill-dev-gguf-q4"), self.entries)
        self.assertEqual((spec.unet, spec.clip1, spec.clip2, spec.vae), (base.unet, base.clip1, base.clip2, base.vae))
        self.assertEqual(spec.lora, "objectRemovalv1_r32.safetensors")
        self.assertTrue(spec.eraser)
        self.assertFalse(spec.prompt_free)

    def test_flux_eraser_runs_on_any_installed_flux_fill(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def put(entry_id):
                for f in cat.by_id(self.entries, entry_id).files:
                    if f.role != cat.PREVIEW_ROLE:
                        (root / f.dest).parent.mkdir(parents=True, exist_ok=True)
                        with open(root / f.dest, "wb") as out:
                            grow_open(out, f.size or 1)  # sparse: the catalog size, no real bytes

            put("flux1-fill-object-removal-lora")
            status = cat.install_status(self.flux, root, None, self.entries)
            self.assertEqual(status.missing_models, ["flux1-fill-dev-gguf-q4"])  # no FLUX.1 Fill at all
            put("flux1-fill-dev-gguf-q6")  # the Q6_K one, not the Q4_0 the LoRA names
            self.assertEqual(cat.install_status(self.flux, root, None, self.entries).missing_models, [])
            spec = cat.model_spec_for(self.flux, self.entries, root)
            q6 = cat.model_spec_for(cat.by_id(self.entries, "flux1-fill-dev-gguf-q6"), self.entries)
            self.assertEqual(spec.unet, q6.unet)
            self.assertEqual(spec.lora, "objectRemovalv1_r32.safetensors")

    def _graph(self, entry, plan):
        spec = cat.model_spec_for(entry, self.entries)
        prompt, negative = w.ERASER_PROMPTS[spec.effective_template]
        req = w.PlannedInpaintRequest(
            image_png=b"",
            mask_png=b"",
            width=plan.context.width,
            height=plan.context.height,
            work_width=plan.work.width,
            work_height=plan.work.height,
            prompt=prompt,
            negative=negative,
            model=spec,
            sampling=Sampling(steps=25, cfg=30.0 if spec.arch == "flux" else 1.0, batch=1, seed=5),
            tiles=plan.tiles,
            full_grow=24,
            full_blur=12,
        )
        return w.build_fill(req, "i", "m", 3, w.Capabilities(True))

    def test_rorem_graph(self):
        plan = g.plan_fill(g.Rect(400, 300, 300, 200), g.Rect(0, 0, 1448, 1086), g.SDXL, "sdxl", True, 0.5)
        graph = self._graph(self.rorem, plan)
        self.assertEqual(graph["unet"]["class_type"], "UNETLoader")
        self.assertEqual(graph["clip"]["inputs"]["type"], "sdxl")
        self.assertEqual(graph["encode"]["class_type"], "InpaintModelConditioning")
        self.assertEqual(graph["sampler"]["inputs"]["cfg"], 1.0)
        self.assertIn("photorealistic", graph["pos"]["inputs"]["text"])

    def test_flux_eraser_graph(self):
        plan = g.plan_fill(g.Rect(400, 300, 300, 200), g.Rect(0, 0, 1448, 1086), g.FLUX, "flux", True, 0.5)
        graph = self._graph(self.flux, plan)
        self.assertEqual(graph["lora"]["class_type"], "LoraLoaderModelOnly")
        self.assertEqual(graph["lora"]["inputs"]["model"], ["unet", 0])
        self.assertEqual(graph["guidance"]["class_type"], "FluxGuidance")
        self.assertEqual(graph["sampler"]["inputs"]["cfg"], 1.0)  # FLUX guidance goes through FluxGuidance

    def test_erasers_tile_large_selections_at_full_resolution(self):
        plan = g.plan_fill(
            g.Rect(570, 1080, 3150, 1800), g.Rect(0, 0, 4344, 3258), g.SDXL, "sdxl", True, 0.5, min_scale=1.0
        )
        self.assertGreater(len(plan.tiles), 1)
        self.assertEqual(plan.tile_scale, 1.0)
        graph = self._graph(self.rorem, plan)
        n = len(plan.tiles)
        self.assertEqual(sum(1 for v in graph.values() if v["class_type"] == "KSampler"), n)
        self.assertEqual(graph["t0_enc"]["class_type"], "InpaintModelConditioning")
        self.assertEqual(graph[w.OUTPUT_NODE]["inputs"]["images"], [f"t{n - 1}_paste", 0])


class BundledNodeInstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.nodes = Path(self.tmp.name)
        self.spec = cat.NodeSpec(cat.BUNDLED_REPO, "openfill-nodes", downloads.bundled_node_version())

    def tearDown(self):
        self.tmp.cleanup()

    def test_copy_version_and_status(self):
        self.assertTrue(cat.node_missing(self.nodes, self.spec))
        target = downloads.install_custom_node(
            self.spec.repo, self.spec.folder, self.spec.commit, self.nodes, Path("python")
        )
        self.assertTrue((target / "__init__.py").is_file())
        self.assertTrue((target / "plan.py").is_file())
        self.assertFalse((target / "__pycache__").exists())
        self.assertFalse(cat.node_missing(self.nodes, self.spec))
        # an older copy counts as missing and is replaced
        (target / "VERSION").write_text("0\n", encoding="utf-8")
        self.assertTrue(cat.node_missing(self.nodes, self.spec))
        self.assertTrue(downloads.ensure_bundled_nodes(self.nodes))
        self.assertFalse(cat.node_missing(self.nodes, self.spec))

    def test_a_folder_openfill_did_not_make_is_left_alone(self):
        (self.nodes / "openfill-nodes").mkdir()
        (self.nodes / "openfill-nodes" / "mine.py").write_text("x = 1\n", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            downloads.install_bundled_node("openfill-nodes", self.spec.commit, self.nodes)
        self.assertFalse(downloads.ensure_bundled_nodes(self.nodes))
        self.assertTrue((self.nodes / "openfill-nodes" / "mine.py").is_file())

    def test_wrong_version_is_refused(self):
        with self.assertRaises(RuntimeError):
            downloads.install_bundled_node("openfill-nodes", "999", self.nodes)


class NodePackOnFirstUseTests(unittest.TestCase):
    """A ComfyUI the user already had lacks OpenFill's node pack: the first Remove with LaMa
    must put it in place (as the supervisor does before ComfyUI starts), not fail with
    "needs the custom node pack(s) openfill-nodes"."""

    def setUp(self):
        import json
        from types import SimpleNamespace

        from openfill import app as app_mod

        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        comfy = root / "ComfyUI_windows_portable"
        (comfy / "python_embeded").mkdir(parents=True)
        (comfy / "python_embeded" / "python.exe").write_text("", encoding="utf-8")
        (comfy / "ComfyUI" / "custom_nodes").mkdir(parents=True)
        (comfy / "ComfyUI" / "main.py").write_text("", encoding="utf-8")
        lama = next(e for e in cat.load_catalog() if e.id == "lama-big")
        for f in lama.files:
            dest = comfy / "ComfyUI" / "models" / f.dest
            dest.parent.mkdir(parents=True, exist_ok=True)
            with open(dest, "wb") as fh:
                grow_open(fh, f.size)
        self.nodes = comfy / "ComfyUI" / "custom_nodes"
        for node in lama.requires_nodes:  # the other packs LaMa needs are there, as in a ComfyUI that ran it
            if not node.bundled:
                (self.nodes / node.folder).mkdir()
        profile = root / "profile"
        (profile / "openfill").mkdir(parents=True)
        (profile / "openfill" / "config.json").write_text(
            json.dumps({"comfy_dir": str(comfy), "url": "http://127.0.0.1:9"}), encoding="utf-8"
        )
        io = SimpleNamespace(profile_dir=lambda: str(profile), message=lambda _t: None)
        self.app = app_mod.App(interactive=False, io=io, runner_cls=object)
        self.log_file = str(profile / "openfill" / "openfill.log")

    def tearDown(self):
        # The App's log file stays open (Windows cannot delete an open file): close our handler.
        for handler in list(self.app.log.handlers):
            if getattr(handler, "baseFilename", None) == self.log_file:
                handler.close()
                self.app.log.removeHandler(handler)
        self.tmp.cleanup()

    def test_the_pack_is_put_in_place_while_comfyui_is_not_running(self):
        self.assertFalse((self.nodes / "openfill-nodes").exists())
        entry, _spec = self.app.resolve_model("lama-big")
        self.assertEqual(entry.id, "lama-big")
        self.assertEqual(
            (self.nodes / "openfill-nodes" / "VERSION").read_text(encoding="utf-8").strip(),
            downloads.bundled_node_version(),
        )

    def test_a_running_comfyui_keeps_the_install_nodes_message(self):
        from openfill.backend import ModelMissing

        self.app.server.is_healthy = lambda url=None: True
        with self.assertRaises(ModelMissing) as caught:
            self.app.resolve_model("lama-big")
        self.assertIn("Install nodes", str(caught.exception))
        self.assertFalse((self.nodes / "openfill-nodes").exists())


class InpaintRequestTests(unittest.TestCase):
    def test_eraser_flags(self):
        self.assertTrue(ModelSpec(template="sdxl_eraser", arch="sdxl").eraser)
        self.assertFalse(ModelSpec(template="sdxl_fooocus", arch="sdxl").eraser)


if __name__ == "__main__":
    unittest.main()


class DetailMatchTests(unittest.TestCase):
    """#21: a large hole LaMa filled at a smaller scale came back low-res next to a sharp photo.
    OpenFillDetailMatch gives the scaled-up fill the fine detail of its surroundings."""

    def _scaled_req(self):
        sel = g.Rect(922, 1485, 1238, 1237)  # the two people on the 2700 x 3600 beach photo in #21
        plan = g.plan_native_removal(sel, g.Rect(0, 0, 2700, 3600))
        mp = g.mask_params(sel, plan.work.scale)
        return plan, w.PlannedInpaintRequest(
            image_png=b"",
            mask_png=b"",
            width=plan.context.width,
            height=plan.context.height,
            work_width=plan.work.width,
            work_height=plan.work.height,
            prompt="",
            negative="",
            model=LAMA,
            sampling=Sampling(steps=1, batch=1, seed=5),
            grow=mp.grow_work,
            full_grow=mp.grow_image,
        )

    def test_a_scaled_lama_fill_gets_detail_matched_when_the_node_is_there(self):
        plan, req = self._scaled_req()
        self.assertLess(plan.work.scale, 0.25)
        graph = w.build_fill(req, "i", "m", 3, w.Capabilities(True, native_lama=True, detail_match=True))
        node = graph["detail"]
        self.assertEqual(node["class_type"], w.DETAIL_MATCH_NODE)
        self.assertEqual(node["inputs"]["original"], ["load_image", 0])  # the untouched full-size crop
        self.assertEqual(node["inputs"]["filled"], ["paste", 0])
        self.assertEqual(node["inputs"]["mask"], ["fmask", 0])
        self.assertAlmostEqual(node["inputs"]["scale"], plan.work.width / plan.context.width, places=3)
        self.assertEqual(graph[w.OUTPUT_NODE]["inputs"]["images"], ["detail", 0])
        self.assertIn(w.DETAIL_MATCH_NODE, w.NODE_CLASSES)  # allowed on a Remote GPU too

    def test_an_older_node_pack_or_a_full_size_fill_skips_it(self):
        _plan, req = self._scaled_req()
        graph = w.build_fill(req, "i", "m", 3, w.Capabilities(True, native_lama=True))
        self.assertNotIn("detail", graph)
        self.assertEqual(graph[w.OUTPUT_NODE]["inputs"]["images"], ["paste", 0])
        side = g.NATIVE_LAMA_MAX_HOLE
        plan = g.plan_native_removal(g.Rect(1700, 1960, side - 40, side), g.Rect(0, 0, 4344, 3258))
        full = NativeGraphTests()._req(LAMA, plan)
        graph = w.build_fill(full, "i", "m", 3, w.Capabilities(True, native_lama=True, detail_match=True))
        self.assertNotIn("detail", graph)

    def test_blocks_cover_the_hole_and_come_only_from_known_pixels(self):
        width, height, block = 400, 300, native.detail_block(400, 300)
        hole = (150, 100, 279, 219)  # x0, y0, x1, y1 inclusive
        inside = lambda x, y: hole[0] <= x <= hole[2] and hole[1] <= y <= hole[3]  # noqa: E731
        clear = lambda x, y: not any(  # noqa: E731
            inside(px, py) for py in range(y, y + block, 4) for px in range(x, x + block, 4)
        )
        sources = native.detail_sources(width, height, block, clear)
        self.assertTrue(sources)
        for x, y in sources:
            self.assertTrue(0 <= x <= width - block and 0 <= y <= height - block)
            self.assertTrue(clear(x, y))
        targets = native.detail_targets(*hole, width, height, block)
        for y in range(hole[1], hole[3] + 1, 5):
            for x in range(hole[0], hole[2] + 1, 5):
                # every hole pixel lies in the middle half of some block, not only on a faded edge
                q = block // 4
                self.assertTrue(
                    any(tx + q <= x < tx + block - q and ty + q <= y < ty + block - q for tx, ty in targets), (x, y)
                )
        self.assertEqual(native.detail_targets(0, 0, 5, 5, 20, 20, 48), [])  # image smaller than a block

    def test_sigma_follows_the_scale_the_fill_was_made_at(self):
        self.assertEqual(native.detail_sigma(0.05), 4.0)
        self.assertAlmostEqual(native.detail_sigma(0.2), 1.5)
        self.assertEqual(native.detail_sigma(0.7), 1.0)


class DetailMatchNodeTests(unittest.TestCase):
    """The node itself (needs torch; skipped without it)."""

    @classmethod
    def setUpClass(cls):
        if importlib.util.find_spec("torch") is None:
            raise unittest.SkipTest("no torch")
        import torch

        cls.torch = torch
        spec = importlib.util.spec_from_file_location(
            "ofnodes_detail", ROOT / "gimp-openfill/openfill/comfy_nodes/__init__.py"
        )
        cls.nodes = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.nodes)

    def _scene(self):
        torch = self.torch
        gen = torch.Generator().manual_seed(0)
        base = torch.linspace(0.3, 0.7, 320).view(1, 320, 1).expand(240, 320, 3).clone()
        grain = torch.randn(240, 320, 3, generator=gen) * 0.05  # fine detail, like sand or film grain
        original = (base + grain).clamp(0, 1)
        mask = torch.zeros(240, 320)
        mask[60:180, 100:240] = 1
        filled = original.clone()
        filled[60:180, 100:240] = base[60:180, 100:240]  # a smooth, scaled-up fill: no grain at all
        return original, filled, mask

    def _grain(self, img, box):
        x0, y0, x1, y1 = box
        a = img[y0:y1, x0:x1].mean(2)
        lap = 4 * a[1:-1, 1:-1] - a[:-2, 1:-1] - a[2:, 1:-1] - a[1:-1, :-2] - a[1:-1, 2:]
        return float(lap.std())

    def test_the_fill_gets_the_grain_of_its_surroundings(self):
        original, filled, mask = self._scene()
        (out,) = self.nodes.OpenFillDetailMatch().run(original[None], filled[None], mask[None], 0.2, 7)
        out = out[0]
        around = self._grain(original, (10, 10, 90, 230))
        before = self._grain(filled, (120, 80, 220, 160))
        after = self._grain(out, (120, 80, 220, 160))
        self.assertLess(before, 0.1 * around)
        self.assertGreater(after, 0.6 * around)
        self.assertLess(after, 1.5 * around)
        keep = mask == 0
        self.assertTrue(self.torch.equal(out[keep], filled[keep]))  # outside the hole: untouched
        # the fill keeps LaMa's colours: on average the hole is as bright as before
        self.assertLess(abs(float(out[60:180, 100:240].mean() - filled[60:180, 100:240].mean())), 0.01)
        self.assertGreaterEqual(float(out.min()), 0.0)
        self.assertLessEqual(float(out.max()), 1.0)

    def test_same_seed_same_result_and_full_size_fills_pass_through(self):
        original, filled, mask = self._scene()
        node = self.nodes.OpenFillDetailMatch()
        a = node.run(original[None], filled[None], mask[None], 0.2, 7)[0]
        b = node.run(original[None], filled[None], mask[None], 0.2, 7)[0]
        self.assertTrue(self.torch.equal(a, b))
        (same,) = node.run(original[None], filled[None], mask[None], 1.0, 7)
        self.assertTrue(self.torch.equal(same, filled[None]))

    def test_variations_and_alpha_are_kept(self):
        original, filled, mask = self._scene()
        torch = self.torch
        rgba = torch.cat([filled, torch.full((240, 320, 1), 0.5)], dim=2)
        (out,) = self.nodes.OpenFillDetailMatch().run(original[None], torch.stack([rgba, rgba]), mask[None], 0.2, 7)
        self.assertEqual(tuple(out.shape), (2, 240, 320, 4))
        self.assertTrue(torch.equal(out[..., 3], rgba[..., 3].expand(2, -1, -1)))
        self.assertFalse(torch.equal(out[0], out[1]))  # each variation its own blocks


class BundledVersionTests(unittest.TestCase):
    def test_a_newer_pack_satisfies_an_older_requirement(self):
        self.assertTrue(cat.bundled_version_ok("3", "2"))
        self.assertTrue(cat.bundled_version_ok("2", "2"))
        self.assertFalse(cat.bundled_version_ok("1", "2"))
        self.assertFalse(cat.bundled_version_ok("x", "2"))

    def test_lama_still_runs_on_a_comfyui_with_last_releases_pack(self):
        # A ComfyUI the user keeps running still has version 2: LaMa must not turn into
        # "Needs node" after the update (it runs without the detail step until a restart).
        lama = cat.by_id(cat.load_catalog(ROOT / "models" / "catalog.json"), "lama-big")
        node = next(n for n in lama.requires_nodes if n.bundled)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "openfill-nodes"
            folder.mkdir()
            (folder / cat.BUNDLED_VERSION_FILE).write_text("2\n", encoding="utf-8")
            self.assertFalse(cat.node_missing(tmp, node))
            (folder / cat.BUNDLED_VERSION_FILE).write_text("1\n", encoding="utf-8")
            self.assertTrue(cat.node_missing(tmp, node))

    def test_the_shipped_pack_replaces_an_older_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "openfill-nodes"
            folder.mkdir()
            (folder / "VERSION").write_text("2\n", encoding="utf-8")
            downloads.install_bundled_node("openfill-nodes", "2", Path(tmp))
            have = downloads.bundled_node_version()
            self.assertEqual((folder / "VERSION").read_text(encoding="utf-8").strip(), have)
            self.assertIn("OpenFillDetailMatch", (folder / "__init__.py").read_text(encoding="utf-8"))
