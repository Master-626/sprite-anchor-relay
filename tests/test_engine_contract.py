"""Tiny synthetic counterexamples for the strict parser and inverse, separate from the demo."""
import copy
import hashlib
import io
import json
import zipfile

from PIL import Image
import pytest

from anchor_relay import core


def raw(obj):
    return json.dumps(obj, separators=(",", ":")).encode()


def xywh(x,y,w,h):
    return dict(x=x,y=y,w=w,h=h)


def data():
    # All three packed rectangles have two pixels. Hidden RGB must be preserved.
    image = Image.new("RGBA",(6,1))
    image.putdata([(255,0,80,0), (0,90,255,127), (10,0,30,0),
                   (0,200,50,128), (0,40,99,0), (50,23,10,55)])
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    source = [dict(filename=f"p{i}", frame=xywh(2*i,0,2,1), rotated=False,
                   trimmed=True, spriteSourceSize=xywh(0,i,2,1),
                   sourceSize={"w":3,"h":4+i}, duration=ms)
              for i,ms in enumerate([99,100,191])]
    # Key 0's origin lies right/below the visible trim. Key 2's wider canvas
    # and explicit pivot test that coordinates are relative to the slice.
    return {"frames":source,
            "meta":{"size":{"w":6,"h":1},"frameTags":[
                {"name":"back","from":0,"to":2,"direction":"pingpong_reverse"},
                {"name":"once each way","from":0,"to":2,"direction":"pingpong"}],
                "slices":[{"name":"foot","keys":[
                    {"frame":0,"bounds":xywh(0,0,3,2),"pivot":{"x":1,"y":1}},
                    {"frame":2,"bounds":xywh(1,1,2,4),"pivot":{"x":1,"y":1}}]}]}}, buf.getvalue()


def test_sweep_durations_hidden_rgb_and_restore():
    d,p = data(); j=raw(d)
    r=core.analyze(j,p)
    assert [f["anchor"] for f in r["frames"]] == [[1,1],[1,1],[2,2]]
    assert [f["from_key"] for f in r["frames"]] == [0,0,2]
    assert r["origin"] == [2,1] and r["canvas"] == [3,2]
    assert [f["paste"] for f in r["frames"]] == [[1,0],[1,1],[0,1]]
    assert [t["sequence"] for t in r["tags"]] == [[2,1,0,1],[0,1,2,1]]
    assert [t["durations_ms"] for t in r["tags"]] == [[191,100,99,100],[99,100,191,100]]
    archive = core.build(j,p,r)
    assert archive == core.build(j,p,r)
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        tex=Image.open(io.BytesIO(z.read("frames/f0000.png")))
        assert tex.getpixel((1,0)) == (255,0,80,0)
        assert tex.getpixel((2,0)) == (0,90,255,127)
        assert tex.getpixel((0,0)) == (0,0,0,0)
    with zipfile.ZipFile(io.BytesIO(core.restore(archive))) as recovered:
        assert recovered.read("sheet.json")==j
        assert recovered.read("sheet.png")==p


def test_partial_missing_keys_and_explicit_edges():
    d,p=data()
    del d["meta"]["slices"][0]["keys"][0]
    j=raw(d)
    report=core.analyze(j,p)
    assert not report["ready"] and report["canvas"] is None
    assert [f["anchor_kind"] for f in report["frames"]] == ["missing","missing","slice"]
    with pytest.raises(ValueError,match="blocked"):
        core.build(j,p,report)
    review=core.analyze(j,p,overrides={"0":[3,4],"1":[0,0]})
    assert review["ready"] and review["frames"][0]["anchor"]==[3,4]
    assert review["frames"][0]["anchor_kind"]=="override"
    assert core.restore(core.build(j,p,review))


def test_two_slices_require_selection_or_decide_all():
    d,p=data()
    d["meta"]["slices"].append(dict(name="flame",keys=[]))
    j=raw(d)
    assert not core.analyze(j,p)["ready"]
    assert core.analyze(j,p,"foot")["ready"]
    assert core.analyze(j,p,overrides={str(i):[1,1] for i in range(3)})["ready"]
    with pytest.raises(ValueError,match="Unknown selected slice"):
        core.analyze(j,p,"flam")


@pytest.mark.parametrize("change,err",[
    (lambda d:d["frames"][1].update(rotated=True),"rotated"),
    (lambda d:d["frames"][1].update(duration=True),"integer"),
    (lambda d:d["frames"][1]["frame"].update(x=1),"overlapping"),
    (lambda d:d["frames"][1]["frame"].update(x=5),"outside"),
    (lambda d:d["frames"][1].update(trimmed=False),"untrimmed"),
    (lambda d:d["frames"][1]["spriteSourceSize"].update(w=1),"dimensions differ"),
    (lambda d:d["meta"].update(scale="2"),"unscaled"),
    (lambda d:d["meta"]["frameTags"][0].update(repeat="2"),"finite"),
    (lambda d:d["meta"]["slices"][0]["keys"].append(d["meta"]["slices"][0]["keys"][0]),"Duplicate slice key"),
    (lambda d:d["meta"]["frameTags"][0].update(name="run/../"),"Tag names"),
    (lambda d:d["meta"]["slices"][0]["keys"][0]["pivot"].update(x=5),"outside source"),
    (lambda d:d["meta"]["slices"][0]["keys"][0]["bounds"].update(h=7),"bounds"),
])
def test_malformed_declared_geometry_and_timing(change,err):
    d,p=data(); change(d)
    with pytest.raises(ValueError,match=err):
        core.analyze(raw(d),p)


def test_reject_duplicate_json_fields_and_non_rgba():
    d,p=data()
    with pytest.raises(ValueError,match="Duplicate JSON key"):
        core.analyze(b'{"meta":{},'+raw(d)[1:],p)
    gray=io.BytesIO(); Image.new("L",(6,1)).save(gray,"PNG")
    with pytest.raises(ValueError,match="RGBA PNG"):
        core.analyze(raw(d),gray.getvalue())


def test_frozen_review_is_bound_to_source_and_decisions():
    d,p=data(); j=raw(d); r=core.analyze(j,p)
    with pytest.raises(ValueError,match="Stale"):
        core.build(j+b" ",p,r)
    tampered=copy.deepcopy(r)
    tampered["frames"][0]["index"]=False
    with pytest.raises(ValueError,match="modified"):
        core.build(j,p,tampered)


def test_regenerated_manifest_cannot_hide_semantic_texture_or_scene_edits():
    d,p=data(); j=raw(d); r=core.analyze(j,p)
    with zipfile.ZipFile(io.BytesIO(core.build(j,p,r))) as z:
        entries={name:z.read(name) for name in z.namelist()}
    def edited(name,value):
        changed=entries.copy()
        changed[name]=value
        m=json.loads(changed["handoff.json"])
        m["files"][name]=hashlib.sha256(value).hexdigest()
        changed["handoff.json"]=raw(m)
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w",compression=zipfile.ZIP_DEFLATED) as z:
            for n,v in changed.items():
                z.writestr(n,v)
        return b.getvalue()
    with pytest.raises(ValueError,match="Godot resources"):
        core.restore(edited("Main.tscn",b"not a scene"))
    frame=Image.open(io.BytesIO(entries["frames/f0000.png"]))
    frame.putpixel((0,0),(100,2,3,0))  # transparent, but nonzero RGB outside crop
    b=io.BytesIO();frame.save(b,"PNG")
    with pytest.raises(ValueError,match="outside reviewed crop"):
        core.restore(edited("frames/f0000.png",b.getvalue()))
    frame.putpixel((1,0),(0,0,0,0))
    b=io.BytesIO();frame.save(b,"PNG")
    with pytest.raises(ValueError,match="Inverse crop"):
        core.restore(edited("frames/f0000.png",b.getvalue()))
