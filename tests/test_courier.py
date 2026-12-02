"""Artist-side acceptance for the shipped six-pose fixture, without using core math."""
from io import BytesIO
import hashlib
import json
import subprocess
import sys
from zipfile import ZipFile

from PIL import Image
import pytest

from anchor_relay import core
from art_oracle import FOLDER, ROOT, fixture, handlayout


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def check_baked(archive, authored):
    with ZipFile(BytesIO(archive)) as z:
        for frame in authored["frames"]:
            im = Image.open(BytesIO(z.read("frames/f%04d.png" % frame["index"])))
            assert im.mode == "RGBA"
            assert list(im.size) == authored["canvas"]
            assert digest(im.tobytes()) == frame["rgba_sha256"]
            marker = tuple(authored["marker_rgba"])
            assert im.getpixel(tuple(frame["marker"])) == marker
            # A single unique point identifies the grounded foot, not a box center.
            assert sum(p == marker for p in im.getdata()) == 1


def test_unequal_trims_and_sparse_slice_keys_stay_aligned_through_reverse():
    j, p, design = fixture()
    expected = handlayout()
    review = core.analyze(j, p, "foot")
    assert review["ready"] and not review["blockers"]
    assert review["canvas"] == expected["canvas"] == [41, 49]
    assert review["origin"] == expected["origin"] == [17, 48]
    assert [f["from_key"] for f in review["frames"]] == [0, 0, 2, 3, 3, 5]
    for f, drawn, normalized in zip(review["frames"], design["frames"], expected["frames"]):
        assert f["source_size"] == [64, 58]
        assert (f["anchor_kind"], f["anchor"]) == ("slice", drawn["foot"])
        assert f["trim"] == drawn["trim"]
        assert f["rgba_sha256"] == drawn["trim_rgba_sha256"]
        assert f["paste"] == normalized["paste"]
    assert {t["name"]: t["sequence"] for t in review["tags"]} == expected["tags"]
    assert {t["name"]: t["durations_ms"] for t in review["tags"]} == expected["durations"]
    export = core.build(j, p, review)
    check_baked(export, expected)
    assert core.build(j, p, review) == export
    with ZipFile(BytesIO(core.restore(export))) as z:
        assert set(z.namelist()) == {"sheet.json", "sheet.png"}
        assert z.read("sheet.json") == j and z.read("sheet.png") == p


def test_artist_can_choose_lantern_or_offset_one_pose_without_moving_others():
    j, p, design = fixture()
    undecided = core.analyze(j, p)
    assert not undecided["ready"] and set(undecided["available_slices"]) == {"foot", "lamp"}
    with pytest.raises(ValueError):
        core.build(j, p, undecided)
    lamp = core.analyze(j, p, "lamp")
    assert lamp["ready"]
    assert [f["anchor"] for f in lamp["frames"]] == [r["lantern"] for r in design["frames"]]
    expected = handlayout({1: (3, 0)})
    reviewed = core.analyze(j, p, "foot", {"1": [34, 51]})
    assert reviewed["frames"][1]["anchor_kind"] == "override"
    assert reviewed["frames"][1]["from_key"] is None
    assert reviewed["origin"] == expected["origin"]
    for i, pose in enumerate(expected["frames"]):
        mx, my = pose["marker"]
        ox, oy = expected["origin"]
        assert (mx-ox, my-oy) == ((-3, 0) if i == 1 else (0, 0))
    check_baked(core.build(j, p, reviewed), expected)


def test_absent_pivot_blocks_frames_until_new_key_or_explicit_repair():
    j, p, _ = fixture()
    old_review = core.analyze(j, p, "foot")
    obj = json.loads(j)
    # The missing key at frame 3 must not silently retain frame 2's valid pivot.
    keys = obj["meta"]["slices"][0]["keys"]
    del next(k for k in keys if k["frame"] == 3)["pivot"]
    changed = json.dumps(obj).encode()
    with pytest.raises(ValueError, match="Stale"):
        core.build(changed, p, old_review)
    blocked = core.analyze(changed, p, "foot")
    assert not blocked["ready"]
    assert [f["index"] for f in blocked["frames"] if f["anchor"] is None] == [3, 4]
    with pytest.raises(ValueError, match="blocked"):
        core.build(changed, p, blocked)
    fixed = core.analyze(changed, p, "foot", {"3": [24, 49], "4": [24, 49]})
    assert fixed["ready"]
    export = core.build(changed, p, fixed)
    check_baked(export, handlayout())
    with ZipFile(BytesIO(core.restore(export))) as z:
        assert z.read("sheet.json") == changed


def test_original_art_can_be_regenerated_without_overwriting_a_directory(tmp_path):
    fresh = tmp_path / "lantern"
    cmd = [sys.executable, str(ROOT/"scripts"/"make_courier.py"), "--out", str(fresh)]
    subprocess.run(cmd, check=True)
    assert {p.name for p in fresh.iterdir()} == {"courier.png", "courier.json", "oracle.json"}
    for name in ("courier.json", "oracle.json"):
        assert (fresh/name).read_bytes() == (FOLDER/name).read_bytes()
    # PNG encoders may choose different compressed streams on different hosts.
    with Image.open(fresh/"courier.png") as actual, Image.open(FOLDER/"courier.png") as known:
        assert actual.mode == known.mode == "RGBA"
        assert actual.size == known.size == (144, 104)
        assert actual.tobytes() == known.tobytes()
    prior = {p.name: digest(p.read_bytes()) for p in fresh.iterdir()}
    second = subprocess.run(cmd, capture_output=True, text=True)
    assert second.returncode != 0 and "new or empty" in second.stderr
    assert {p.name: digest(p.read_bytes()) for p in fresh.iterdir()} == prior
