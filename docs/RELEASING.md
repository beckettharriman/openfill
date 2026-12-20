# Releasing OpenFill

The same steps for every release, big or small. Two downloads come out of this repository,
each with its own version and changelog:

| Download | Version in | Changelog | Tag |
| --- | --- | --- | --- |
| GIMP plug-in, `openfill-<v>.zip` | `gimp-openfill/openfill/__init__.py` | `CHANGELOG.md` | `v<v>` |
| OpenFill for PhotoCraft, `openfill-photocraft-<v>.zip` | `photocraft/openfill_photocraft/__init__.py` | `photocraft/CHANGELOG.md` | `photocraft-v<v>` |

The core (`gimp-openfill/openfill`) is in both zips, so a fix there usually means both
release together. A maintenance release changes only the last number (0.2.7 to 0.2.8,
beta.8 to beta.9) and holds fixes, not new features.

## 1. Collect what is broken

- Open issues labelled `bug`, the newest Discussions, and replies on the Reddit posts.
- For each: which app and version, how many people, and whether you reproduced it. Fix the
  ones that hit the most people first.

## 2. Fix on a branch

- `git switch -c maint/<version> main`. One commit per fix, with the issue number.
- Every fix gets a test that fails without it.
- A change to `gimp-openfill/openfill/comfy_nodes` (OpenFill's own ComfyUI nodes) bumps
  `VERSION` there. Only add nodes or inputs with defaults to the pack: an older OpenFill and
  a ComfyUI that is still running the older pack must keep working. Check a new node through
  `Capabilities` before a workflow uses it.

## 3. Test

```
uv tool run ruff@0.14.0 check .
uv tool run ruff@0.14.0 format --check .
python -m unittest discover -t . -s tests
python -m unittest photocraft/tests/test_companion.py
python -m unittest patchy/tests/test_companion.py
```

The node tests need PyTorch; run them with ComfyUI's own Python:
`<ComfyUI python> -m unittest tests.test_native_removal`.

Then on a real graphics card, for every tool the release touches: Fill, Remove (LaMa, small
and large selection), Expand, Create, Remove Background, Upscale, in GIMP and in PhotoCraft.
Write down what was tested where (Windows / Linux / macOS, which card) in the changelog entry;
say plainly what was not tested.

## 4. Versions and changelogs

- Bump both versions. Move the `[Unreleased]` notes into the new entry; date it on release day.
- Update the version in `README.md`, `docs/install.md` and `photocraft/README.md`.
- A newly tested PhotoCraft version goes into `PHOTOCRAFT_TESTED`
  (`photocraft/openfill_photocraft/__init__.py`), the README badge and the changelog heading.
- `python tools/release_check.py` must say `consistent`. CI runs it as a test.

## 5. CI

Push the branch and open a pull request. Every job must pass, the Windows fresh install of
the PhotoCraft companion included. GitHub asks before it runs CI on a pull request from a
first-time contributor: approve the run on the pull request page.

## 6. Build, check, publish

```
python tools/release_check.py --build
```

It stops if a changelog entry has no date or a tag already exists, then builds both zips
into `dist/` and prints their SHA-256. Unzip each one and install it once on a clean
profile. Merge the pull request, then:

```
gh release create photocraft-v<v> dist/openfill-photocraft-<v>.zip --target main --latest \
  --title "$(python tools/make_photocraft_zip.py --title)" --notes-file <notes>
gh release create v<v> dist/openfill-<v>.zip --target main \
  --title "OpenFill <v>" --notes-file <notes>
```

GitHub shows only one release as Latest. The GIMP release used to be a pre-release, which
hid it from the release page; the README links each download directly, so keep those
links current.

## 7. After

- Answer each issue the release fixes with the version and a link, and close it.
- Add the release to `[Unreleased]` compare links at the bottom of `CHANGELOG.md`.
