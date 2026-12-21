# OpenFill - generative fill for GIMP 3
# Copyright (C) 2026 Beckett Harriman
# SPDX-License-Identifier: Apache-2.0
"""Check that a release is consistent, then build its zips (docs/RELEASING.md).

    python tools/release_check.py            # check only (CI runs this as a test)
    python tools/release_check.py --final    # also: both changelog entries carry a date
    python tools/release_check.py --build    # --final, then both zips in dist/ with SHA-256

It checks that each version has its changelog entry, that the README links point at
those versions, that OpenFill's own node pack satisfies the model catalog, and that the
git tags for these versions do not exist yet (a released version is never reused).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RELEASES = "https://github.com/beckettharriman/openfill/releases"
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _version(path: Path) -> str:
    match = re.search(r'^__version__ = "([^"]+)"', path.read_text(encoding="utf-8"), re.M)
    if not match:
        raise SystemExit(f"no __version__ in {path}")
    return match.group(1)


def versions(root: Path = ROOT) -> dict[str, str]:
    return {
        "gimp": _version(root / "gimp-openfill" / "openfill" / "__init__.py"),
        "photocraft": _version(root / "photocraft" / "openfill_photocraft" / "__init__.py"),
    }


def _entry(changelog: Path, version: str) -> str | None:
    """The heading line of ``version`` in ``changelog``, or None."""
    for line in changelog.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"## [{version}]"):
            return line
    return None


def problems(root: Path = ROOT, final: bool = False, tags: set[str] | None = None) -> list[str]:
    """Everything that is not ready for a release of the current versions (empty: ready)."""
    out = []
    v = versions(root)
    for key, changelog in (("gimp", root / "CHANGELOG.md"), ("photocraft", root / "photocraft" / "CHANGELOG.md")):
        heading = _entry(changelog, v[key])
        if heading is None:
            out.append(f"{changelog.relative_to(root)} has no entry for {v[key]}")
        elif final and not DATE.search(heading):
            out.append(f"{changelog.relative_to(root)}: give {v[key]} its release date: {heading!r}")
    readme = (root / "README.md").read_text(encoding="utf-8")
    for url in (
        f"{RELEASES}/download/v{v['gimp']}/openfill-{v['gimp']}.zip",
        f"{RELEASES}/download/photocraft-v{v['photocraft']}/openfill-photocraft-{v['photocraft']}.zip",
    ):
        if url not in readme:
            out.append(f"README.md does not link {url}")
    # OpenFill's own node pack must satisfy what the catalog asks of it.
    sys.path.insert(0, str(root / "gimp-openfill"))
    from openfill.catalog import bundled_version_ok

    pack = re.search(
        r'^VERSION = "([^"]+)"',
        (root / "gimp-openfill" / "openfill" / "comfy_nodes" / "__init__.py").read_text(encoding="utf-8"),
        re.M,
    ).group(1)
    catalog = json.loads((root / "models" / "catalog.json").read_text(encoding="utf-8"))
    for model in catalog.get("models", []):
        for node in model.get("requires_nodes", []):
            if node.get("repo") == "bundled" and not bundled_version_ok(pack, node.get("commit", "")):
                out.append(f"catalog model {model.get('id')} needs node pack {node.get('commit')}, the pack is {pack}")
    if tags is not None:
        for tag in (f"v{v['gimp']}", f"photocraft-v{v['photocraft']}"):
            if tag in tags:
                out.append(f"tag {tag} already exists: bump the version")
    return out


def _tags(root: Path) -> set[str] | None:
    try:
        result = subprocess.run(["git", "tag"], cwd=root, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return set(result.stdout.split())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--final", action="store_true", help="the changelog entries must carry a date")
    parser.add_argument("--build", action="store_true", help="--final, then build both zips into dist/")
    args = parser.parse_args()
    final = args.final or args.build
    found = problems(ROOT, final=final, tags=_tags(ROOT) if final else None)
    v = versions()
    print(f"GIMP plug-in {v['gimp']}, OpenFill for PhotoCraft {v['photocraft']}")
    for p in found:
        print(f"  not ready: {p}")
    if found:
        return 1
    print("  consistent")
    if not args.build:
        return 0
    dist = ROOT / "dist"
    subprocess.run([sys.executable, str(ROOT / "tools" / "make_release_zip.py"), "--out", str(dist)], check=True)
    subprocess.run([sys.executable, str(ROOT / "tools" / "make_photocraft_zip.py"), "--out", str(dist)], check=True)
    for name in (f"openfill-{v['gimp']}.zip", f"openfill-photocraft-{v['photocraft']}.zip"):
        digest = hashlib.sha256((dist / name).read_bytes()).hexdigest()
        print(f"  {name}  SHA-256 {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
