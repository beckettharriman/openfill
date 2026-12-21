# SPDX-License-Identifier: Apache-2.0
"""Launch a user-selected prompt tool without passing any document data."""

import os
import subprocess
from pathlib import Path


def generate(script_path: str) -> Path | None:
    """Return one local image, or None when the user cancels the dialog."""
    script = Path(script_path)
    if not script.is_absolute() or not script.is_file():
        raise ValueError("Set OPENFILL_IMAGE_GENERATOR to an absolute path to a trusted Python script.")
    python = os.environ.get("OPENFILL_GENERATOR_PYTHON")
    if python and not Path(python).is_absolute():
        raise ValueError("OPENFILL_GENERATOR_PYTHON must be an absolute path.")
    result = subprocess.run(
        [python or ("python" if os.name == "nt" else "python3"), "-I", "-X", "utf8", str(script)],
        cwd=script.parent,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if result.returncode:
        raise RuntimeError("The image generator failed.")
    output = result.stdout.decode("utf-8").rstrip("\r\n")
    if not output:
        return None
    image = Path(output)
    if (
        image.parent != script.parent
        or image.is_symlink()
        or not image.is_file()
        or image.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}
    ):
        raise ValueError("Expected an image file next to the generator script.")
    with image.open("rb") as stream:
        header = stream.read(12)
    if not (
        header.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff"))
        or (header.startswith(b"RIFF") and header[8:] == b"WEBP")
    ):
        raise ValueError("Expected PNG, JPEG or WebP data.")
    return image
