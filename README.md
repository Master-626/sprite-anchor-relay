# Sprite Anchor Relay

**Keep a character's planted foot still when a Godot animation changes state.** Inspect the trim and pivot of each Aseprite frame, choose what should stay fixed, and deliver a script-free Godot project plus the untouched source pair.

[中文](README.zh-CN.md) · [Home & recorded walkthrough](https://master-626.github.io/sprite-anchor-relay/) · [Download the workstation](https://github.com/Master-626/sprite-anchor-relay/releases) · [Geometry and limitations](docs/GUIDE.md)

![The actual registration desk with original Lantern Courier art](docs/media/cover.png)

## What it does

Sprite Anchor Relay is a local review desk and command-line tool for **Aseprite JSON Array + RGBA PNG → Godot 4**. Choose a named pivot slice or explicit per-frame coordinates, inspect the normalized placement, and export a project that preserves animation order and frame durations. The project includes the exact original JSON and PNG for checked recovery.

Use **Python 3.10 or newer**; Python 3.12 is recommended. Pillow is the only runtime dependency. Godot is needed to open the exported project, not to review, build, verify or recover it; native acceptance uses **Godot 4.5.1**. The public Pages site is a demonstration, while the workstation processes your files locally.

## First handoff

1. Extract the **workstation** ZIP into an empty directory and open a terminal there. Create a virtual environment with `python -m venv .venv`; activate it with `source .venv/bin/activate` on macOS/Linux or `.venv\Scripts\Activate.ps1` in Windows PowerShell. Run `python -m pip install -r requirements.txt`, then `python serve.py`.
2. Open **http://127.0.0.1:8767/studio/**. In the original Lantern Courier demo, register to **foot**. Compare the source and baked views; switch **idle → depart** and step through the reverse departure. The artwork is the same; its frame of reference changes. Selecting the other slice deliberately changes what is held still.
3. In **Coordinate ledger and manual corrections**, inspect the inherited slice key or enter a source-canvas coordinate for an individual frame. Approve the final mapping and export the project ZIP.
4. Unzip the project into a fresh directory. Import `project.godot` in Godot 4.5.1 and run the main scene. To put the animation in another scene, preserve the exported non-centered sprite placement relative to its parent. Changing only its SpriteFrames resource on a centered sprite discards that relationship.
5. For recovery, keep the original project ZIP and use **Recover the original sources**. The recovery ZIP contains the exact JSON and PNG bytes. This does not reconstruct an artist's layered .aseprite document from a flattened export.

## Repeat it without a browser

Start in the extracted workstation directory. Use fresh output names and an existing parent directory; `review`, `build` and `restore` never overwrite an existing path.

```sh
python relay.py review --json examples/lantern-courier/courier.json --png examples/lantern-courier/courier.png --slice foot --out review.json
python relay.py build --json examples/lantern-courier/courier.json --png examples/lantern-courier/courier.png --review review.json --out playback.zip
python relay.py verify --project playback.zip
python relay.py restore --project playback.zip --out recovered.zip
```

| Command | Result |
| --- | --- |
| `review` | Writes a frozen JSON review with geometry, decisions and any blockers. |
| `build` | Requires the exact ready review and original input bytes; writes the Godot project ZIP. |
| `verify` | Checks an existing project without writing files; prints `Verified <path> sha256=<hash>` on success. No `--out` argument. |
| `restore` | Performs the same integrity checks, then writes a ZIP containing the exact original `sheet.json` and `sheet.png`. |

Verification checks archive members, file hashes, the frozen review, generated Godot resources and inverse crop pixels. It does not run the project. The printed SHA-256 identifies the supplied archive; integrity checks establish consistency, not the identity of its author.

For explicit corrections, pass `--overrides decisions.json` to **review**; for example `{"3":[31,51]}` selects zero-based frame index 3 in the untrimmed source canvas. Build checks the whole review against the original input bytes. Review again after **any** input or choice changes, including changes to JSON whitespace.

**Exit codes:** `0` means success; `2` means invalid arguments, refused input/output, a stale review or unresolved anchors. A blocked `review` still writes its diagnostic JSON before returning `2`; inspect `blockers`, choose a slice or supply the missing overrides, then create a new review. Invalid builds, verifications and recoveries report the refusal without a successful output.

## Supported inputs and limits

Use one unrotated, unscaled Aseprite JSON Array export and its matching **8-bit RGBA PNG**, with named looping tags and integer pivots. There must be 1–256 uniquely named frames. Forward, reverse, ping-pong and reverse ping-pong tags preserve their per-frame durations. Multiple slices require a selection or an override for every frame; missing pivots block export.

| Input or artifact | Limit |
| --- | --- |
| Original Aseprite JSON | 1 MiB |
| Original RGBA PNG | 8 MiB; side at most 4096 pixels and decoded area at most 4 Mi pixels |
| Generated review / handoff metadata | 4 MiB each; separate from the original JSON limit |
| Total normalized frame area | 16 Mi pixels |
| Project ZIP for CLI verification / recovery | 96 MiB |
| Project ZIP for browser recovery | 16 MiB; use the CLI for larger projects |

Keep the original exported project ZIP. Godot adds working import data after extraction, so zipping that working directory is not a substitute for the original handoff. Recovery restores the supplied JSON/PNG bytes, not a layered `.aseprite` document.

## What to expect

The supplied six poses have different trim origins and durations. The foot review produces **41 × 49** output frames with the same anchor at **(17,48)**; departure uses source frames **5,4,3**, held for **210,145,95 ms**. The independent known answers are in [oracle.json](examples/lantern-courier/oracle.json). The [recorded interface](https://master-626.github.io/sprite-anchor-relay/media/walkthrough.mp4) is a coordinate review; the Godot verification independently opens the exported resources in the real engine.

**Read the two traces, not just the sprite.** The source trail joins the selected attachment point in playback order. In the registered view those coordinates collapse to one point; the changing scarf and lantern remain animated. Use Still mode, frame buttons or the scrubber to inspect a cut without motion.

![Native Godot Movie Maker frames from the generated scene, not the browser preview](docs/media/native-playback.png)

## Development and checks

Use a checkout or the **source** kit for development; the workstation kit contains the review and recovery tools. In an activated virtual environment, run:

```sh
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m pytest -q
```

Development requirements pin pytest 8.4.1 and Ruff 0.12.12; they add no runtime dependency. The acceptance workflow runs Ruff over the whole repository and pytest on Python 3.10 and 3.12, including pull requests. Existing checks also read the exported resources with Godot 4.5.1, exercise the real browser interface, and verify reproducible release kits and source recovery. The geometry guide linked above includes the commands for those additional acceptance checks; Chromium/Playwright and Godot are only needed for the corresponding checks.

## Scope and provenance

Single-sheet, unrotated, unscaled Aseprite JSON Array + 8-bit RGBA PNG; named looping tags, integer pivots. No .aseprite parser, layer compositor, atlas repacker or runtime plug-in. This addresses [state-change jitter reported by a Godot developer](https://github.com/godotengine/godot-proposals/issues/665). For editor import or packing rather than a reviewable handoff, see [Aseprite Wizard](https://github.com/viniciusgerevini/godot-aseprite-wizard) or [TexturePacker](https://www.codeandweb.com/texturepacker/documentation/user-interface-overview). No affiliation.

[MIT](LICENSE) covers this project's code and original pixel art. No outside game sprites or stand-in screenshots. Pages shows a demonstration; local files are processed by the loopback workstation, not uploaded to the public site.

Development note: AI-assisted code and original procedural pixel artwork; the screenshots, pixel checks and recording come from the running product.
