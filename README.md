# Sprite Anchor Relay

**Keep a character's planted foot still when a Godot animation changes state.** Inspect the trim and pivot of each Aseprite frame, choose what should stay fixed, and deliver a script-free Godot project plus the untouched source pair.

[中文](README.zh-CN.md) · [Home & recorded walkthrough](https://master-626.github.io/sprite-anchor-relay/) · [Download the workstation](https://github.com/Master-626/sprite-anchor-relay/releases) · [Geometry and limitations](docs/GUIDE.md)

![The actual registration desk with original Lantern Courier art](docs/media/cover.png)

## First handoff

1. Extract the **workstation** ZIP into an empty directory. With Python 3.12, create and activate a virtual environment; run `python -m pip install -r requirements.txt` then `python serve.py`.
2. Open **http://127.0.0.1:8767/studio/**. In the original Lantern Courier demo, register to **foot**. Compare the source and baked views; switch **idle → depart** and step through the reverse departure. The artwork is the same; its frame of reference changes. Selecting the other slice deliberately changes what is held still.
3. In **Coordinate ledger and manual corrections**, inspect the inherited slice key or enter a source-canvas coordinate for an individual frame. Approve the final mapping and export the project ZIP.
4. Unzip the project into a fresh directory. Import `project.godot` in Godot 4.5.1 and run the main scene. To put the animation in another scene, preserve the exported non-centered sprite placement relative to its parent. Changing only its SpriteFrames resource on a centered sprite discards that relationship.
5. For recovery, keep the original project ZIP and use **Recover the original sources**. The recovery ZIP contains the exact JSON and PNG bytes. This does not reconstruct an artist's layered .aseprite document from a flattened export.

## Repeat it without a browser

Start in the extracted workstation directory. Use fresh output names; the CLI does not overwrite.

```sh
python relay.py review --json examples/lantern-courier/courier.json --png examples/lantern-courier/courier.png --slice foot --out review.json
python relay.py build --json examples/lantern-courier/courier.json --png examples/lantern-courier/courier.png --review review.json --out playback.zip
python relay.py restore --project playback.zip --out recovered.zip
```

For explicit corrections, pass `--overrides decisions.json` to **review**; for example `{"3":[31,51]}` selects frame index 3 in the untrimmed source canvas. Build checks the whole review against the original input bytes. Review again after **any** input or choice changes.

## What to expect

The supplied six poses have different trim origins and durations. The foot review produces **41 × 49** output frames with the same anchor at **(17,48)**; departure uses source frames **5,4,3**, held for **210,145,95 ms**. The independent known answers are in [oracle.json](examples/lantern-courier/oracle.json). The [recorded interface](https://master-626.github.io/sprite-anchor-relay/media/walkthrough.mp4) is a coordinate review; the Godot verification independently opens the exported resources in the real engine.

**Read the two traces, not just the sprite.** The source trail joins the selected attachment point in playback order. In the registered view those coordinates collapse to one point; the changing scarf and lantern remain animated. Use Still mode, frame buttons or the scrubber to inspect a cut without motion.

![Native Godot Movie Maker frames from the generated scene, not the browser preview](docs/media/native-playback.png)

## Scope and provenance

Single-sheet, unrotated, unscaled Aseprite JSON Array + 8-bit RGBA PNG; named looping tags, integer pivots. No .aseprite parser, layer compositor, atlas repacker or runtime plug-in. This addresses [state-change jitter reported by a Godot developer](https://github.com/godotengine/godot-proposals/issues/665). For editor import or packing rather than a reviewable handoff, see [Aseprite Wizard](https://github.com/viniciusgerevini/godot-aseprite-wizard) or [TexturePacker](https://www.codeandweb.com/texturepacker/documentation/user-interface-overview). No affiliation.

[MIT](LICENSE) covers this project's code and original pixel art. No outside game sprites or stand-in screenshots. Pages shows a demonstration; local files are processed by the loopback workstation, not uploaded to the public site.

Development note: AI-assisted code and original procedural pixel artwork; the screenshots, pixel checks and recording come from the running product.
