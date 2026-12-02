# The registration contract

**Coordinate convention.** Top-left origin; x increases right and y down. Let T be the trim's top-left on the original canvas. From the last slice key at or before a frame, compute A = bounds.topLeft + pivot (local to that slice), unless a reviewed per-frame override supplies A directly. The rectangle starts at T − A relative to the artist's anchor. Take the bounding union of those rectangles and the anchor pixel; the negated minimum is the common origin O. Paste the crop at O + T − A. A crop pixel at A − T therefore lands at O, independent of atlas position, trim and tag order. The scene places the non-centered sprite at −O so the anchor is at the parent origin.

**Worked check:** a trim starts at (12,8), a pivot at (15,11), and the union places O at (6,5). Paste at (3,2); the crop-local pivot (3,3) is now (6,5). A pivot on the canvas boundary is a valid geometric attachment point, not necessarily a colored pixel. A foot that *should* move should not be pinned blindly: choose another attachment point or deliberately correct the individual frame.

## Boundaries

- One JSON Array export, one matching 8-bit RGBA PNG. Unscaled, unrotated, 1–256 uniquely named frames. JSON ≤1 MiB, PNG ≤8 MiB; side ≤4096, decoded area ≤4 Mi pixels and total normalized area ≤16 Mi pixels. Indexed/animated PNGs, multipacks, partial atlas overlaps, conflicting trim dimensions and invalid frame durations are refused. Atlas rectangles may repeat exactly.
- Explicit named looping tags only. Forward, reverse and ping-pong orders are expanded; no duplicate endpoint at a turn. Frame duration is in milliseconds; Godot encodes the durations as relative weights at 1000 fps. Finite tag repeats are not silently converted.
- Multiple slices require a choice or an explicit override for every frame. No key is borrowed from a future frame. A key without a pivot does not keep a previous pivot. No rotation, interpolation or subpixel resampling of the pixels.
- Loopback HTTP is for local named files, not hosting a service. Browser recovery accepts a project ZIP up to 16 MiB; use the CLI for larger projects (up to 96 MiB). Keep the project ZIP before unpacking: Godot writes working import data to the project directory. Rollback is a new ZIP, not in-place deletion.
- Handoff file hashes detect drift; they do not establish who authored a project. Keep the received ZIP hash out-of-band if provenance matters. Do not run an untrusted game to recover an atlas.

## Architecture and reproduction

`anchor_relay/core.py` validates the source pair, freezes the decision and builds data-only scene resources. `relay.py` is the no-overwrite file adapter. `serve.py` calls the same engine for the two-canvas review desk; the browser does not invent a second set of placement rules. The exported ledger records source and crop hashes, trim geometry, anchor source, placement, sequence and per-frame holds. Recovery checks members, hashes, generated resources and inverse crop pixels before returning the original PNG and JSON.

From the **source kit**, install the pinned runtime dependency, then run:

```sh
python -m pip install pytest==8.4.1 playwright==1.55.0
python -m pytest -q
python scripts/check_godot.py --godot /path/to/godot
python -m playwright install chromium
python scripts/ui_acceptance.py
python scripts/package.py --out dist/first
python scripts/package.py --out dist/second
python scripts/accept_kit.py --dist dist/first
```

Use the official Godot 4.5.1 executable for the acceptance test. The oracle is authored separately from the placement implementation. The release workflow repeats the package build, verifies checksums, imports generated resources in Godot and exercises the real local UI. The source package includes testing and artwork-generation tools; the smaller workstation package is for actual review and recovery. The fixture-only kit can be shared separately with its MIT license.

## Verify the example without trusting a screenshot

The independent fixture verification reads the produced PNGs, then imports the generated scene in genuine Godot. It changes from idle index 2 to departure index 0 (source frame 5), measures the boot marker in scene coordinates, and checks both native loops. The marker should stay at world (0,0) through that switch and the sampled playback. Godot may rewrite invisible RGB values during texture import: the file check covers all RGBA bytes, while the imported texture check compares alpha and visible RGB. The UI test separately switches from source pose 1 to 5, measures a source-space (−5,−3) pixel delta and a registered (0,0) delta, and exercises the keyboard at reduced motion. Those are different transitions, not contradictory measurements.

To recreate the native stills from the source kit on a graphical OpenGL machine, run `python scripts/capture_native.py --godot /path/to/godot --out new-capture`. It records the generated scene viewport with Movie Maker (never the desktop). Frames 16 and 17 of the fixed-30-fps capture are the adjacent idle/depart cut. The temporary recording control script is not part of the exported scene.
