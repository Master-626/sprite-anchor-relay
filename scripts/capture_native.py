"""Capture only the bundled courier in Godot Movie Maker; no desktop capture.

Requires Godot 4.5.1 with a graphical OpenGL display, not its dummy headless
renderer. Uses an off-screen window request. Outputs to a NEW directory.
"""
from __future__ import annotations

import argparse
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from anchor_relay.core import analyze, build  # noqa: E402 -- source-kit path bootstrap


# Runs alongside the fresh project via --script. Not a component of the
# handed-off game: Main.tscn and Animations.tres are generated unchanged.
CONTROL = """extends SceneTree
func _initialize():
    call_deferred("demo")
func demo():
    var main = load("res://Main.tscn").instantiate()
    root.add_child(main)
    var actor = main.get_node("AnimatedSprite2D")
    actor.play("idle")
    actor.set_frame_and_progress(0, 0)
    for i in range(54):
        if i == 18:
            actor.play("depart")
        print("QA_TICK ", i, " ", actor.animation, " ", actor.frame)
        await process_frame
    quit(0)
"""
ORDER = (0, 1, 2, 5, 4, 3)
HOLD = (180, 260, 120, 210, 145, 95)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def capture(godot, output):
    version = subprocess.check_output([str(godot), "--version"], timeout=15, text=True).strip()
    if not version.startswith("4.5.1.stable"):
        raise ValueError("Capture expects Godot 4.5.1 stable.")
    output.mkdir(exist_ok=False, parents=True)
    game, shots = output/"project", output/"frames"
    game.mkdir()
    shots.mkdir()
    script = output/"switch.gd"
    script.write_text(CONTROL, encoding="utf8", newline="\n")
    fixture = ROOT/"examples"/"lantern-courier"
    j, p = (fixture/"courier.json").read_bytes(), (fixture/"courier.png").read_bytes()
    b = build(j, p, analyze(j, p, "foot"))
    allowed = {"project.godot", "Main.tscn", "Animations.tres", "handoff.json",
               "original/.gdignore", "original/sheet.json", "original/sheet.png"}
    allowed |= {f"frames/f{i:04d}.png" for i in range(6)}
    with ZipFile(BytesIO(b)) as z:
        if set(z.namelist()) != allowed or len(z.namelist()) != len(allowed):
            raise ValueError("Unexpected file list in bundled demo project.")
        for name in sorted(allowed):
            f = game/name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(z.read(name))
    env = dict(os.environ, APPDATA=str(output/"appdata"), LOCALAPPDATA=str(output/"localdata"),
               XDG_DATA_HOME=str(output/"xdg-data"), XDG_CACHE_HOME=str(output/"xdg-cache"),
               XDG_CONFIG_HOME=str(output/"xdg-config"), GODOT_SILENCE_ROOT_WARNING="1")
    report = {"godot":version, "source_json_sha256":sha(j), "source_png_sha256":sha(p),
              "fixed_fps":30, "switch_at_control_tick":18, "commands":[]}

    def save():
        (output/"capture.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf8")

    for args in (
            ["--headless", "--editor", "--import"],
            ["--rendering-method", "gl_compatibility", "--audio-driver", "Dummy",
             "--position", "-8500,-8500", "--write-movie", str(shots/"viewport.png"),
             "--fixed-fps", "30", "--disable-vsync", "--script", str(script)]):
        cmd = [str(godot), "--path", str(game), *args]
        r = subprocess.run(cmd, cwd=game, env=env, encoding="utf8", errors="replace",
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90)
        report["commands"].append({"argv":cmd, "exit":r.returncode, "stdout":r.stdout})
        save()
        if r.returncode or "SCRIPT ERROR:" in r.stdout:
            raise RuntimeError("Movie Maker command failed: see capture.json")
    fixtures = []
    paths = sorted(shots.glob("viewport*.png"))
    if len(paths) != 54:
        raise ValueError(f"Expected 54 real Movie Maker PNGs, got {len(paths)}.")
    with Image.open(paths[0]) as im:
        bg = im.convert("RGB").getpixel((0, 0))
    for i in range(6):
        with Image.open(game/f"frames/f{i:04d}.png") as im:
            # Camera zoom=6, texture top-left=(133,45) in this 512x384 view.
            rgba = im.convert("RGBA").resize((246,294), Image.Resampling.NEAREST)
        want = Image.new("RGB", (512,384), bg)
        want.paste(rgba, (133,45), rgba.getchannel("A"))
        fixtures.append(want)
    # A control tick and the same-numbered saved frame need not be in sync.
    # Resolve from the *entire rendered RGB image*, not from file number.
    ids = []
    for path in paths:
        with Image.open(path) as src:
            native = src.convert("RGB")
        if native.size != (512,384):
            raise ValueError(f"Unexpected viewport size {native.size}")
        match = [i for i, want in enumerate(fixtures) if all(
            hi <= 2 for _lo, hi in ImageChops.difference(native,want).getextrema())]
        if len(match) != 1:
            raise ValueError(f"Cannot uniquely identify native image {path.name}: {match}")
        ids.append(match[0])
    seq = [(i,s) for i,s in enumerate(ids) if i == 0 or ids[i-1] != s]
    if tuple(s for _,s in seq[:6]) != ORDER:
        raise ValueError(f"Unexpected native pose order: {seq}")
    samples = []
    for k, (i,s) in enumerate(seq[:6]):
        last = seq[k+1][0]-1 if k+1 < len(seq) else len(ids)-1
        # Show the two adjacent frames on either side of the actual state cut.
        pick = last if k == 2 else i if k == 3 else (i+last)//2
        path = paths[pick]
        samples.append({"movie_frame":pick, "source_index":s, "state":"idle" if k<3 else "depart",
                        "path":str(path.relative_to(output)), "sha256":sha(path.read_bytes())})
    report.update(native_poses=ids, samples=samples, marker_rect=[235,333,6,6])
    proof = output/"native-playback.png"
    contact(output, samples, proof)
    report.update(contact_sha256=sha(proof.read_bytes()))
    save()
    return proof


def contact(folder, samples, path):
    """Only a fixed crop and nearest-neighbor scale of each native movie frame."""
    paper, ink, quiet = "#f6efdc", "#202236", "#56606b"
    copper, teal = "#a45236", "#226653"
    sheet = Image.new("RGB", (1376,454), paper)
    d = ImageDraw.Draw(sheet)
    def txt(x, y, string, size, color):
        d.text((x,y), string, fill=color, font=ImageFont.load_default(size=size))
    txt(32,16,"SPRITE ANCHOR RELAY     /     NATIVE PLAYBACK STUDY",15,teal)
    txt(32,40,"One foot, across the cut",38,ink)
    txt(33,89,"Six poses from the Godot viewport. The mint stud stays put as the idle loop gives way to a reversed departure.",18,quiet)
    for k, row in enumerate(samples):
        x = 32 + 220*k
        accent = teal if k < 3 else copper
        d.rectangle((x,129,x+208,133), fill=accent)
        txt(x,140,("IDLE" if k<3 else "DEPART") + f"   /   {k%3+1} OF 3",15,accent)
        with Image.open(folder/row["path"]) as im:
            # Source spot is rendered at 6x; crop 312x312, then scale to 4x.
            cut = im.convert("RGB").crop((104,42,416,354)).resize((208,208), Image.Resampling.NEAREST)
        sheet.paste(cut,(x,167))
        txt(x,382,f"Pose {row['source_index']:02d}    /    {HOLD[k]} ms",18,ink)
        txt(x,410,f"MOVIE FRAME {row['movie_frame']:02d}",13,quiet)
    sheet.save(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--godot", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="New folder for frames, command log and contact sheet")
    args = parser.parse_args()
    print(capture(args.godot.resolve(), args.out.resolve()))
