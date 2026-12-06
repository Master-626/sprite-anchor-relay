"""Auditable pixel-coordinate handoff for bounded Aseprite JSON array + RGBA PNG."""
from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
import zlib
from typing import Any

from PIL import Image

MIB = 1024 * 1024
MAX_JSON = MIB
# Generated reviews and handoffs include expanded tags, geometry and escaped names.
MAX_REVIEW = 4 * MIB
MAX_PNG = 8 * MIB
MAX_ARCHIVE = 96 * MIB
MAX_FRAMES = 256
MAX_SIDE = 4096
MAX_PIXELS = 4 * MIB
MAX_TOTAL_PIXELS = 16 * MIB


def _need(test, reason):
    if not test:
        raise ValueError(reason)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _canonical(obj):
    return json.dumps(obj, ensure_ascii=True, sort_keys=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii")


def _pairs(entries):
    result = {}
    for k, v in entries:
        _need(k not in result, f"Duplicate JSON key: {k!r}")
        result[k] = v
    return result


def parse_json(data, limit=MAX_JSON):
    _need(isinstance(data, bytes) and 0 < len(data) <= limit, "JSON size out of bounds")
    def invalid_constant(value):
        raise ValueError("Non-finite JSON number: " + value)
    try:
        result = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_pairs,
                            parse_constant=invalid_constant)
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"Invalid UTF-8 JSON: {exc}") from exc
    _need(isinstance(result, dict), "JSON object required")
    return result


def _obj(o, label):
    _need(isinstance(o, dict), f"{label}: expected object")
    return o


def _array(o, label, low, high):
    _need(isinstance(o, list) and low <= len(o) <= high,
          f"{label}: expected array of {low}..{high} entries")
    return o


def _int(i, label, lo=0, hi=MAX_SIDE):
    _need(type(i) is int and lo <= i <= hi, f"{label}: expected integer {lo}..{hi}")
    return i


def _name(s, label):
    _need(isinstance(s, str) and 1 <= len(s) <= 180 and s.isprintable(),
          f"{label}: expected short printable name")
    return s


def _rect(v, label):
    d = _obj(v, label)
    return [_int(d.get(k), f"{label}.{k}", int(k in ("w", "h"))) for k in ("x","y","w","h")]


def _size(v, label):
    d = _obj(v, label)
    return [_int(d.get(k), f"{label}.{k}", 1) for k in ("w","h")]


def _fits(rect, size, label):
    x,y,w,h = rect
    _need(x+w <= size[0] and y+h <= size[1], f"{label} outside image bounds")


def _png(data, limit=MAX_PNG):
    _need(isinstance(data, bytes) and 33 <= len(data) <= limit, "PNG size out of bounds")
    _need(data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR"
          and data[24:26] == bytes((8,6)), "Expected 8-bit RGBA PNG")
    try:
        with Image.open(io.BytesIO(data)) as im:
            _need(im.format == "PNG" and im.mode == "RGBA" and im.n_frames == 1,
                  "Expected single-frame, non-animated RGBA PNG")
            _need(im.width <= MAX_SIDE and im.height <= MAX_SIDE
                  and im.width * im.height <= MAX_PIXELS, "PNG pixel budget exceeded")
            return im.copy()
    except (OSError, Image.DecompressionBombError, SyntaxError) as exc:
        raise ValueError(f"Unreadable PNG: {exc}") from exc


def _crop(im, rect):
    x,y,w,h = rect
    return im.crop((x,y,x+w,y+h))


def _tags(meta, frames):
    tags = []
    names = set()
    for obj in _array(meta.get("frameTags"), "meta.frameTags", 1, MAX_FRAMES):
        t = _obj(obj, "tag")
        name = _name(t.get("name"), "tag.name")
        _need(re.fullmatch(r"[\w -]{1,80}", name) and name.strip() and name not in names,
              "Tag names must be unique, 1..80 letters, numbers, underscores, spaces or hyphens")
        names.add(name)
        lo = _int(t.get("from"), f"{name}.from", 0, len(frames)-1)
        hi = _int(t.get("to"), f"{name}.to", lo, len(frames)-1)
        direction = t.get("direction")
        _need(direction in ("forward","reverse","pingpong","pingpong_reverse"),
              f"{name}: unsupported tag direction")
        _need("repeat" not in t or type(t["repeat"]) in (str,int) and t["repeat"] in (0,"0"),
              f"{name}: finite tag repeat is not supported; use a looping tag")
        ids = list(range(lo,hi+1))
        if direction in ("reverse","pingpong_reverse"):
            ids.reverse()
        if direction in ("pingpong","pingpong_reverse"):
            ids += ids[-2:0:-1]
        tags.append(dict(name=name, direction=direction, sequence=ids,
                         durations_ms=[frames[i]["duration_ms"] for i in ids]))
    _need(sum(len(t["sequence"]) for t in tags) <= 4096, "Total tag sequence exceeds 4096 steps")
    return tags


def _slices(meta, count):
    slices = {}
    for entry in _array(meta.get("slices", []), "meta.slices", 0, 64):
        s = _obj(entry, "slice")
        name = _name(s.get("name"), "slice.name")
        _need(name not in slices, f"Duplicate slice name: {name}")
        keys = {}
        for item in _array(s.get("keys"), f"{name}.keys", 0, count):
            k = _obj(item, "slice key")
            i = _int(k.get("frame"), f"{name}.frame", 0, count-1)
            _need(i not in keys, f"Duplicate slice key: {name}, frame {i}")
            bounds = _rect(k.get("bounds"), f"{name}[{i}].bounds")
            pivot = None
            if "pivot" in k:
                p = _obj(k["pivot"], "slice pivot")
                pivot = [_int(p.get(a), "slice-local pivot", -MAX_SIDE, MAX_SIDE)
                         for a in ("x","y")]
            keys[i] = (bounds, pivot)
        slices[name] = keys
    return slices


def analyze(json_bytes: bytes, png_bytes: bytes, slice_name: str | None = None,
            overrides: dict | None = None) -> dict[str, Any]:
    """Review geometry; ambiguous/missing anchors block export, malformed geometry raises."""
    doc = parse_json(json_bytes)
    sheet = _png(png_bytes)
    sheet_size = list(sheet.size)
    meta = _obj(doc.get("meta"), "meta")
    _need(_size(meta.get("size"), "meta.size") == sheet_size, "meta.size does not match PNG")
    _need(meta.get("format", "RGBA8888") == "RGBA8888", "Only RGBA8888 metadata is supported")
    _need(type(meta.get("scale","1")) in (int,float,str) and meta.get("scale","1") in (1,"1","1.0"),
          "Only unscaled (1x) exports are supported")
    _need("related_multi_packs" not in meta or meta["related_multi_packs"] == [],
          "Multi-sheet exports are not supported")
    entries = _array(doc.get("frames"), "frames (Aseprite JSON Array)", 1, MAX_FRAMES)
    slices = _slices(meta, len(entries))
    if slice_name is not None:
        _name(slice_name, "slice selection")
        _need(slice_name in slices, "Unknown selected slice: " + slice_name)
    elif len(slices) == 1:
        slice_name = next(iter(slices))
    if overrides is None:
        overrides = {}
    _obj(overrides, "overrides")
    _need(len(overrides) <= len(entries), "Too many overrides")
    decisions = {}
    for i, pt in overrides.items():
        _need(isinstance(i,str) and re.fullmatch(r"0|[1-9][0-9]{0,2}",i)
              and int(i) < len(entries), "Override key must be a zero-based decimal frame index")
        _array(pt, "override coordinates [x,y]", 2, 2)
        decisions[i] = [_int(v, "override coordinate") for v in pt]
    blockers, frames = [], []
    if slice_name is None and len(decisions) < len(entries):
        blockers.append("Select one named pivot slice or explicitly override every frame."
                        if slices else "No pivot slice; explicitly override every frame.")
    keys = slices.get(slice_name, {})
    active = None
    pixel_count = 0
    seen_areas = set()
    names = set()
    for i, entry in enumerate(entries):
        f = _obj(entry, f"frame {i}")
        name = _name(f.get("filename"), f"frame {i}.filename")
        _need(name not in names, f"Duplicate frame name: {name}")
        names.add(name)
        _need(f.get("rotated") is False, f"frame {i}: rotated or missing rotation flag")
        _need(type(f.get("trimmed")) is bool, f"frame {i}: missing trim flag")
        atlas = _rect(f.get("frame"), f"frame {i}.frame")
        trim = _rect(f.get("spriteSourceSize"), f"frame {i}.spriteSourceSize")
        source = _size(f.get("sourceSize"), f"frame {i}.sourceSize")
        _fits(atlas, sheet_size, f"atlas rectangle {i}")
        _fits(trim, source, f"trim rectangle {i}")
        _need(atlas[2:] == trim[2:], f"frame {i}: atlas and trim dimensions differ")
        _need(f["trimmed"] or trim == [0,0,*source], f"frame {i}: untrimmed bounds conflict")
        ax,ay,aw,ah = atlas
        for bx,by,bw,bh in seen_areas:
            if (ax,ay,aw,ah) != (bx,by,bw,bh):
                _need(ax+aw <= bx or bx+bw <= ax or ay+ah <= by or by+bh <= ay,
                      f"frame {i}: partially overlapping packed rectangles")
        seen_areas.add(tuple(atlas))
        pixel_count += aw*ah
        _need(pixel_count <= MAX_TOTAL_PIXELS, "Source crop pixel budget exceeded")
        duration = _int(f.get("duration"), f"frame {i}.duration", 1, 60000)
        if i in keys:
            active = i
        point = None
        if active is not None:
            bounds, pivot = keys[active]
            _fits(bounds, source, f"inherited slice bounds at frame {i}")
            if pivot is not None:
                point = [bounds[0]+pivot[0], bounds[1]+pivot[1]]
                _need(0 <= point[0] <= source[0] and 0 <= point[1] <= source[1],
                      f"inherited pivot outside source canvas at frame {i}")
        kind = "slice" if point is not None else "missing"
        used_key = active if kind == "slice" else None
        if str(i) in decisions:
            point = decisions[str(i)]
            _need(point[0] <= source[0] and point[1] <= source[1],
                  f"frame {i}: override outside source canvas")
            kind, used_key = "override", None
        if point is None and slice_name is not None:
            blockers.append(f"Frame {i}: selected slice has no active pivot; provide an override.")
        frames.append(dict(index=i, name=name, duration_ms=duration, atlas=atlas,
                           trim=trim, source_size=source, anchor=point, from_key=used_key,
                           anchor_kind=kind, paste=None, rgba_sha256=_sha(_crop(sheet, atlas).tobytes())))
    tags = _tags(meta, frames)
    origin = canvas = None
    if not blockers:
        offsets = [(f["trim"][0]-f["anchor"][0], f["trim"][1]-f["anchor"][1])
                   for f in frames]
        xmin = min(0, *(x for x,y in offsets))
        ymin = min(0, *(y for x,y in offsets))
        xmax = max(1, *(x+f["trim"][2] for (x,y),f in zip(offsets,frames)))
        ymax = max(1, *(y+f["trim"][3] for (x,y),f in zip(offsets,frames)))
        origin,canvas = [-xmin,-ymin],[xmax-xmin,ymax-ymin]
        _need(max(canvas) <= MAX_SIDE and canvas[0]*canvas[1] <= MAX_PIXELS
              and canvas[0]*canvas[1]*len(frames) <= MAX_TOTAL_PIXELS, "Normalized pixel budget exceeded")
        for (x,y),f in zip(offsets,frames):
            f["paste"] = [x-xmin, y-ymin]
    report = dict(schema="sprite-anchor-review/1", ready=not blockers, blockers=blockers,
                  source=dict(json_sha256=_sha(json_bytes), png_sha256=_sha(png_bytes), sheet_size=sheet_size),
                  available_slices=list(slices), slice_name=slice_name, overrides=decisions,
                  origin=origin, canvas=canvas, frames=frames, tags=tags)
    report["review_id"] = _sha(_canonical(report))
    return report

def _frame_path(index):
    return f"frames/f{index:04d}.png"


def _godot(report):
    """Data resources only. No dynamic paths, imports, scripts or editor plugins."""
    tags, frames = report["tags"], report["frames"]
    resource = [f'[gd_resource type="SpriteFrames" load_steps={len(frames)+1} format=3]', ""]
    for f in frames:
        i = f["index"]
        resource.append(f'[ext_resource type="Texture2D" path="res://{_frame_path(i)}" id="t{i}"]')
    animations = []
    def quote(s):
        return json.dumps(s, ensure_ascii=False)
    for tag in tags:
        sequence = [f'{{"duration": {ms}.0, "texture": ExtResource("t{i}")}}'
                    for i,ms in zip(tag["sequence"], tag["durations_ms"])]
        animations.append('{"frames": [' + ", ".join(sequence) + '], "loop": true, "name": &'
                          + quote(tag["name"]) + ', "speed": 1000.0}')
    resource += ["", "[resource]", "animations = [" + ",\n".join(animations) + "]", ""]
    ox,oy = report["origin"]
    w,h = report["canvas"]
    # Keep root-space (0,0) fixed. The camera frames the union rather than moving the sprite.
    zoom = min(12, 448/w, 320/h)
    zoom = int(zoom) if zoom >= 1 else round(zoom, 7)
    initial = quote(tags[0]["name"])
    scene = f'''[gd_scene load_steps=2 format=3]

[ext_resource type="SpriteFrames" path="res://Animations.tres" id="animations"]

[node name="AnchorRelay" type="Node2D"]

[node name="AnimatedSprite2D" type="AnimatedSprite2D" parent="."]
texture_filter = 1
position = Vector2({-ox}, {-oy})
sprite_frames = ExtResource("animations")
animation = &{initial}
autoplay = {initial}
centered = false

[node name="Camera2D" type="Camera2D" parent="."]
position = Vector2({w/2-ox}, {h/2-oy})
zoom = Vector2({zoom}, {zoom})
'''
    project = '''; Generated by Sprite Anchor Relay. Script-free Godot 4.5 project.
config_version=5

[application]
config/name="Sprite Anchor Relay Playback"
run/main_scene="res://Main.tscn"
config/features=PackedStringArray("4.5", "GL Compatibility")

[display]
window/size/viewport_width=512
window/size/viewport_height=384
window/stretch/mode="canvas_items"

[rendering]
renderer/rendering_method="gl_compatibility"
textures/default_filters/use_nearest_mipmap_filter=false
environment/defaults/default_clear_color=Color(0.075, 0.10, 0.16, 1)
'''
    return {"project.godot":project.encode(), "Main.tscn":scene.encode(),
            "Animations.tres":"\n".join(resource).encode(), "original/.gdignore":b""}


def _pack(members):
    out = io.BytesIO()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_STORED) as z:
        for name in sorted(members):
            entry = zipfile.ZipInfo(name, date_time=(2000,1,1,0,0,0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, members[name])
    return out.getvalue()


def _review(json_bytes, png_bytes, supplied):
    _obj(supplied, "review")
    fresh = analyze(json_bytes,png_bytes,supplied.get("slice_name"),supplied.get("overrides"))
    _need(_canonical(fresh) == _canonical(supplied),
          "Stale or modified review; re-review the exact source bytes and decisions")
    _need(fresh["ready"], "Review blocked: " + "; ".join(fresh["blockers"]))
    return fresh


def build(json_bytes: bytes, png_bytes: bytes, review_dict: dict) -> bytes:
    """Compile only an exact ready review, keeping the source pair untouched."""
    review = _review(json_bytes, png_bytes, review_dict)
    sheet = _png(png_bytes)
    members = _godot(review)
    members.update({"original/sheet.json":json_bytes, "original/sheet.png":png_bytes})
    for f in review["frames"]:
        frame = Image.new("RGBA", tuple(review["canvas"]), (0,0,0,0))
        # Unmasked paste preserves the RGB bytes even where the source alpha is zero.
        frame.paste(_crop(sheet, f["atlas"]), tuple(f["paste"]))
        out = io.BytesIO()
        frame.save(out,format="PNG",compress_level=9,optimize=False)
        members[_frame_path(f["index"])] = out.getvalue()
    ledger = dict(schema="sprite-anchor-handoff/1", review=review,
                  files={k:_sha(v) for k,v in members.items()})
    members["handoff.json"] = _canonical(ledger) + b"\n"
    archive = _pack(members)
    _need(len(archive) <= MAX_ARCHIVE, "Compiled project exceeds archive budget")
    return archive


def _unpack(data):
    _need(isinstance(data, bytes) and 0 < len(data) <= MAX_ARCHIVE, "Project archive size out of bounds")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            _need(0 < len(infos) <= MAX_FRAMES+7, "Unexpected project archive member count")
            _need(sum(e.file_size for e in infos) <= MAX_ARCHIVE, "Project archive content budget exceeded")
            allowed = {"Main.tscn","Animations.tres","project.godot","handoff.json",
                       "original/sheet.json","original/sheet.png","original/.gdignore"}
            files = {}
            for e in infos:
                name = e.filename
                _need(name not in files and (name in allowed or re.fullmatch(r"frames/f[0-9]{4}\.png", name)),
                      f"Duplicate or unexpected project member: {name!r}")
                _need(e.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                      and not e.flag_bits & 1, "Unsupported project ZIP encoding")
                _need((e.external_attr >> 16) & 0o170000 in (0,0o100000),
                      f"Expected regular file in project: {name}")
                limit = (MAX_REVIEW if name == "handoff.json" else
                         MAX_JSON if name == "original/sheet.json" else
                         MAX_PNG if name == "original/sheet.png" else 17*MIB if name.endswith(".png")
                         else 2*MIB)
                _need(e.file_size <= limit, f"Project member size exceeds limit: {name}")
                files[name] = z.read(e)
    except (zipfile.BadZipFile, OSError, EOFError, RuntimeError, zlib.error) as exc:
        raise ValueError(f"Unreadable project archive: {exc}") from exc
    return files


def restore(project_zip_bytes: bytes) -> bytes:
    """Verify ledger, Godot resources and inverse pixels before returning exact originals.

    Integrity is self-consistency, not a digital signature. Keep an external archive hash
    to authenticate origin. A repacked, edited Godot working directory is not an export.
    """
    files = _unpack(project_zip_bytes)
    _need({"original/sheet.json","original/sheet.png","handoff.json"} <= files.keys(),
          "Project lacks handoff or exact sources")
    ledger = parse_json(files.pop("handoff.json"), limit=MAX_REVIEW)
    _need(set(ledger) == {"schema","files","review"} and ledger["schema"] == "sprite-anchor-handoff/1",
          "Unknown handoff schema")
    _need(ledger["files"] == {n:_sha(b) for n,b in files.items()}, "Project file hash mismatch")
    src_json, src_png = files["original/sheet.json"], files["original/sheet.png"]
    r = _review(src_json, src_png, ledger["review"])
    methods = _godot(r)
    expected = set(methods) | {"original/sheet.json","original/sheet.png"}
    expected.update(_frame_path(f["index"]) for f in r["frames"])
    _need(expected == set(files), "Missing or extra project assets")
    _need(all(files[name] == b for name,b in methods.items()), "Godot resources differ from the reviewed mapping")
    for f in r["frames"]:
        im = _png(files[_frame_path(f["index"])], limit=17*MIB)
        _need(list(im.size) == r["canvas"], "Normalized frame dimensions changed")
        rect = [*f["paste"], *f["trim"][2:]]
        _need(_sha(_crop(im,rect).tobytes()) == f["rgba_sha256"],
              f"Inverse crop hash mismatch at frame {f['index']}")
        # Outside the inverse crop the generated canvas must be transparent black.
        x,y,w,h = rect
        im.paste((0,0,0,0), (x,y,x+w,y+h))
        _need(im.getbbox(alpha_only=False) is None, "Unexpected pixels outside reviewed crop")
    return _pack({"sheet.json":src_json, "sheet.png":src_png})
