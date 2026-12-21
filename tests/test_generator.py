# SPDX-License-Identifier: Apache-2.0
"""Check the prompt tool protocol without a display or provider account."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openfill.generator import generate


class GeneratorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enter_patch = patch.dict(os.environ, OPENFILL_GENERATOR_PYTHON=sys.executable)
        self.enter_patch.start()
        self.addCleanup(self.enter_patch.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve() / "prompt tool"
        self.folder.mkdir()
        self.script = self.folder / "dialog.py"

    def run_script(self, source: str) -> Path | None:
        self.script.write_text(source, encoding="utf-8")
        return generate(str(self.script))

    def test_return_image(self) -> None:
        image = self.folder / "café.png"
        image.write_bytes(b"\x89PNG\r\n\x1a\n")
        self.assertEqual(self.run_script(f"print({str(image)!r})"), image)

    def test_cancel(self) -> None:
        self.assertIsNone(self.run_script(""))

    def test_failure(self) -> None:
        with self.assertRaises(RuntimeError):
            self.run_script("raise SystemExit(2)")

    def test_invalid_result(self) -> None:
        for path in (self.folder.parent / "outside.png", self.folder / "bad.png"):
            path.write_bytes(b"not an image")
            with self.assertRaises(ValueError):
                self.run_script(f"print({str(path)!r})")

    def test_relative_python(self) -> None:
        os.environ["OPENFILL_GENERATOR_PYTHON"] = "python3"
        with self.assertRaises(ValueError):
            self.run_script("")

    def test_relative_script(self) -> None:
        with self.assertRaises(ValueError):
            generate("script.py")
