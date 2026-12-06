"""Build *only the included original fixture*, import and play in a real headless Godot.

The verifier GDScript below is fixed test code and is neither accepted from
the user nor written into the deliverable. No externally supplied projects
or scripts are opened. The verifier observes AnimatedSprite2D before and
after a native state switch as well as on every pose through both loops.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/"tests"))
from anchor_relay.core import analyze,build,restore  # noqa: E402 -- source-kit path bootstrap
from art_oracle import handlayout,fixture  # noqa: E402 -- source-kit path bootstrap

GD=r'''extends SceneTree
var spec
var actor: AnimatedSprite2D
var checks: int = 0
func _initialize() -> void:
    call_deferred("verify")
func fail(message: String) -> void:
    printerr("GODOT_ORACLE_FAILURE: "+message)
    quit(11)
func verify_pose(tag: String, tick_frame: int) -> String:
    if actor.animation != tag: return "Active tag mismatch: "+str(actor.animation)
    if actor.frame != tick_frame: return "Active frame mismatch"
    var idx: int=int(spec.tags[tag][tick_frame])
    var pose=spec.frames[idx]
    var tex: Texture2D=actor.sprite_frames.get_frame_texture(tag,tick_frame)
    if tex==null: return "Missing imported texture"
    var img: Image=tex.get_image()
    if img==null: return "Cannot read texture from Godot"
    img.convert(Image.FORMAT_RGBA8)
    var h=HashingContext.new()
    h.start(HashingContext.HASH_SHA256)
    # Godot's default PNG importer may dilate RGB under fully transparent
    # pixels to prevent filtering fringes. Preserve alpha and every visible
    # channel here; the Python side checks the authored export's raw RGBA.
    var channels=img.get_data()
    for p in range(0,channels.size(),4):
        if channels[p+3]==0:
            channels[p]=0
            channels[p+1]=0
            channels[p+2]=0
    h.update(channels)
    if h.finish().hex_encode()!=pose.rgba_sha256: return "Decoded image doesn't match authored pose: "+tag+" frame "+str(tick_frame)
    if [img.get_width(), img.get_height()] != [int(spec.canvas[0]),int(spec.canvas[1])]: return "Canvas mismatch"
    var mark: Vector2i=Vector2i(int(pose.marker[0]),int(pose.marker[1]))
    var c: Color=img.get_pixelv(mark)
    if [c.r8,c.g8,c.b8,c.a8] != [73,255,212,255]: return "Unexpected boot-marker color"
    var world=actor.to_global(Vector2(mark)+actor.offset)
    if not world.is_equal_approx(Vector2.ZERO): return "Boot marker moved in world coordinates: "+str(world)
    checks+=1
    return ""
func verify() -> void:
    spec=JSON.parse_string(FileAccess.get_file_as_string("res://oracle-runtime.json"))
    var scene=load("res://Main.tscn")
    if scene==null:
        fail("Cannot load script-free Main.tscn")
        return
    var main=scene.instantiate()
    root.add_child(main)
    var children=main.find_children("*","AnimatedSprite2D",true,false)
    if children.size()!=1:
        fail("Expected one real AnimatedSprite2D")
        return
    actor=children[0]
    if actor.centered:
        fail("Sprite may not have a hidden center offset")
        return
    if actor.position!=Vector2(-int(spec.origin[0]),-int(spec.origin[1])):
        fail("Wrong translation at the scene node")
        return
    if actor.sprite_frames==null:
        fail("No SpriteFrames assigned")
        return
    for name in ["idle","depart"]:
        if not actor.sprite_frames.has_animation(name) or not actor.sprite_frames.get_animation_loop(name):
            fail("Missing loop "+name)
            return
        if actor.sprite_frames.get_frame_count(name)!=spec.tags[name].size():
            fail("Frame count "+name)
            return
        var fps=actor.sprite_frames.get_animation_speed(name)
        if fps <= 0:
            fail("No animation speed")
            return
        for j in range(spec.tags[name].size()):
            var hold=actor.sprite_frames.get_frame_duration(name,j)/fps*1000.0
            if abs(hold-float(spec.durations[name][j]))>0.002:
                fail("Duration mismatch "+name+":"+str(j))
                return
    # Start from a non-first frame, then check the destination synchronously:
    # no frame_changed callback is given an opportunity to adjust the origin.
    actor.speed_scale=0.0
    actor.play("idle")
    actor.set_frame_and_progress(2,0.5)
    var issue=verify_pose("idle",2)
    if issue!="":
        fail(issue)
        return
    actor.play("depart")
    issue=verify_pose("depart",0)
    if issue!="":
        fail("First frame immediately after switch: "+issue)
        return
    await process_frame
    issue=verify_pose("depart",0)
    if issue!="":
        fail("First engine tick after switch: "+issue)
        return
    # Drive the real native animation clock at a deterministic 100 fps.
    actor.speed_scale=1.0
    var visits={}
    for tag in ["idle","depart"]:
        actor.play(tag)
        actor.set_frame_and_progress(0,0.0)
        var visited: Array=[]
        for tick in range(160):
            var f=actor.frame
            if visited.is_empty() or visited[-1]!=f:
                visited.append(f)
                issue=verify_pose(tag,f)
                if issue!="":
                    fail(issue)
                    return
                if visited.size()==4: break
            await process_frame
        if visited!=[0,1,2,0]:
            fail("Native loop sequence differs for "+tag+": "+str(visited))
            return
        visits[tag]=visited
    print("GODOT_ORACLE_PASS ",JSON.stringify({"checks":checks,"switch":["idle:2","depart:0"],"native_frame_indices":visits,"marker_world":[0,0]}))
    quit(0)
'''
def run(godot,folder,args):
    env=dict(os.environ,GODOT_SILENCE_ROOT_WARNING="1",APPDATA=str(folder.parent/"appdata"),XDG_DATA_HOME=str(folder.parent/"xdg-data"),XDG_CONFIG_HOME=str(folder.parent/"xdg-config"),XDG_CACHE_HOME=str(folder.parent/"xdg-cache"))
    r=subprocess.run([str(godot),"--headless","--path",str(folder),*args],cwd=folder,env=env,
                     encoding="utf8",errors="replace",stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=100)
    if r.returncode:raise RuntimeError(r.stdout[-4500:])
    if "SCRIPT ERROR:" in r.stdout or "Parse Error:" in r.stdout:raise RuntimeError(r.stdout[-4500:])
    return r.stdout
def check(godot):
    version=subprocess.check_output([str(godot),"--version"],text=True,timeout=15).strip()
    if not version.startswith("4.5.1.stable"):raise ValueError("Expected Godot 4.5.1 stable, got "+version)
    original,png,_=fixture();plan=analyze(original,png,"foot")
    if not plan["ready"]:raise ValueError(plan["blockers"])
    kit=build(original,png,plan)
    undo=restore(kit)
    with ZipFile(BytesIO(undo)) as z:
        assert z.read("sheet.json")==original and z.read("sheet.png")==png
    expected=handlayout()
    with tempfile.TemporaryDirectory(prefix="anchor-consumer-") as td:
        scratch=Path(td);project=scratch/"game";project.mkdir()
        with ZipFile(BytesIO(kit)) as z:
            permitted={"project.godot","Main.tscn","Animations.tres","handoff.json","original/.gdignore","original/sheet.json","original/sheet.png"}|{f"frames/f{i:04}.png" for i in range(6)}
            names=set(z.namelist());assert names==permitted,f"Unexpected project members: {sorted(names.symmetric_difference(permitted))}"
            for n in names:
                target=project/n;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(z.read(n))
        from PIL import Image
        for row in expected["frames"]:
            with Image.open(project/f"frames/f{row['index']:04}.png") as im:
                assert hashlib.sha256(im.convert("RGBA").tobytes()).hexdigest()==row["rgba_sha256"]
        assert "[autoload]" not in (project/"project.godot").read_text(encoding="utf8")
        (project/"oracle-runtime.json").write_text(json.dumps(expected),encoding="utf8")
        tick=scratch/"fixed_consumer.gd";tick.write_text(GD,encoding="utf8",newline="\n")
        run(godot,project,["--editor","--import"])
        output=run(godot,project,["--fixed-fps","100","--script",str(tick)])
    mark="GODOT_ORACLE_PASS "
    line=next((x for x in output.splitlines() if mark in x),None)
    assert line,output[-4500:]
    report=json.loads(line.split(mark,1)[1]);report.update(godot=version,source_json_sha256=hashlib.sha256(original).hexdigest(),source_png_sha256=hashlib.sha256(png).hexdigest(),exact_original_recovery=True)
    print(json.dumps(report,indent=2))
    return report
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--godot",type=Path,required=True);p.add_argument("--report",type=Path);a=p.parse_args()
    d=check(a.godot.resolve())
    if a.report:
        with a.report.open("x",encoding="utf8") as out:json.dump(d,out,indent=2);out.write("\n")
