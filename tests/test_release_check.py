# OpenFill - generative fill for GIMP 3
# Copyright (C) 2026 Beckett Harriman
# SPDX-License-Identifier: Apache-2.0
"""tools/release_check.py: the versions, changelogs, README links and node pack agree."""

import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("release_check", ROOT / "tools" / "release_check.py")
rc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rc)


class ReleaseCheckTests(unittest.TestCase):
    def test_the_repository_is_consistent(self):
        self.assertEqual(rc.problems(ROOT), [])

    def _copy(self, tmp: Path) -> Path:
        for rel in (
            "CHANGELOG.md",
            "README.md",
            "photocraft/CHANGELOG.md",
            "photocraft/openfill_photocraft/__init__.py",
            "models/catalog.json",
        ):
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel, tmp / rel)
        shutil.copytree(ROOT / "gimp-openfill", tmp / "gimp-openfill", ignore=shutil.ignore_patterns("__pycache__"))
        return tmp

    def test_a_version_bump_without_its_changelog_entry_or_links_is_caught(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._copy(Path(tmp))
            init = root / "photocraft" / "openfill_photocraft" / "__init__.py"
            init.write_text(
                init.read_text(encoding="utf-8").replace(
                    f'__version__ = "{rc.versions(ROOT)["photocraft"]}"', '__version__ = "9.9.9"'
                ),
                encoding="utf-8",
            )
            found = rc.problems(root)
            self.assertTrue(any("no entry for 9.9.9" in p for p in found), found)
            self.assertTrue(any("photocraft-v9.9.9" in p for p in found), found)

    def test_final_needs_dates_and_new_tags(self):
        v = rc.versions(ROOT)
        found = rc.problems(ROOT, final=True, tags={f"v{v['gimp']}"})
        self.assertTrue(any("already exists" in p for p in found), found)
        dated = all(
            rc.DATE.search(rc._entry(ROOT / f, v[k]))
            for k, f in (("gimp", "CHANGELOG.md"), ("photocraft", "photocraft/CHANGELOG.md"))
        )
        self.assertEqual(any("release date" in p for p in found), not dated)


if __name__ == "__main__":
    unittest.main()
