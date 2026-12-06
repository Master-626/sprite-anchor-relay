"""Generated metadata and damaged compressed archives respect public limits."""
import io
import json
import struct
import zipfile

from PIL import Image
import pytest

from anchor_relay import core


def large_unicode_source():
    """Return a bounded source whose derived metadata exceeds the source JSON cap."""
    def name(index, length):
        suffix = str(index)
        return "𠮷" * (length - len(suffix)) + suffix

    def rectangle():
        return {"x": 0, "y": 0, "w": 1, "h": 1}

    png = io.BytesIO()
    Image.new("RGBA", (1, 1), (1, 2, 3, 4)).save(png, "PNG")
    document = {
        "frames": [
            {
                "filename": name(i, 180),
                "frame": rectangle(),
                "rotated": False,
                "trimmed": False,
                "spriteSourceSize": rectangle(),
                "sourceSize": {"w": 1, "h": 1},
                "duration": 100,
            }
            for i in range(256)
        ],
        "meta": {
            "size": {"w": 1, "h": 1},
            "frameTags": [
                {
                    "name": name(i, 80),
                    "from": 0,
                    "to": 15,
                    "direction": "forward",
                }
                for i in range(256)
            ],
            "slices": [
                {
                    "name": name(i, 180),
                    "keys": [
                        {
                            "frame": 0,
                            "bounds": rectangle(),
                            "pivot": {"x": 0, "y": 0},
                        }
                    ],
                }
                for i in range(64)
            ],
        },
    }
    return json.dumps(document, ensure_ascii=False).encode(), png.getvalue(), name(0, 180)


def corrupt_deflate_project():
    """Return an allowed ZIP member with an invalid DEFLATE block type."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("handoff.json", b"{}")
    project = bytearray(buffer.getvalue())
    filename_size, extra_size = struct.unpack_from("<HH", project, 26)
    project[30 + filename_size + extra_size] = 0x07
    return bytes(project)


def test_large_generated_review_and_handoff_restore_exact_sources():
    source, png, selected_slice = large_unicode_source()
    assert len(source) < core.MAX_JSON
    review = core.analyze(source, png, selected_slice)
    assert review["ready"]

    # The CLI's readable review and the archive's canonical ledger both expand
    # beyond 1 MiB even though every input dimension stays within its limit.
    readable = (json.dumps(review, indent=2, ensure_ascii=True) + "\n").encode()
    assert core.MAX_JSON < len(readable) <= core.MAX_REVIEW
    assert core.parse_json(readable, limit=core.MAX_REVIEW) == review
    project = core.build(source, png, review)
    with zipfile.ZipFile(io.BytesIO(project)) as archive:
        assert core.MAX_JSON < len(archive.read("handoff.json")) <= core.MAX_REVIEW
    with zipfile.ZipFile(io.BytesIO(core.restore(project))) as recovered:
        assert set(recovered.namelist()) == {"sheet.json", "sheet.png"}
        assert recovered.read("sheet.json") == source
        assert recovered.read("sheet.png") == png


def test_source_json_budget_is_unchanged():
    source, png, selected_slice = large_unicode_source()
    assert core.MAX_JSON == 1024 * 1024
    oversized = source + b" " * (core.MAX_JSON + 1 - len(source))
    with pytest.raises(ValueError, match="JSON size out of bounds"):
        core.analyze(oversized, png, selected_slice)


@pytest.mark.parametrize(
    "member,limit",
    [("handoff.json", core.MAX_REVIEW), ("original/sheet.json", core.MAX_JSON)],
)
def test_archive_rejects_json_members_over_their_respective_budgets(member, limit):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(member, b" " * (limit + 1))
    with pytest.raises(ValueError, match="Project member size exceeds limit"):
        core.restore(buffer.getvalue())


def test_generated_json_parser_budget_is_bounded():
    at_limit = b"{}" + b" " * (core.MAX_REVIEW - 2)
    assert core.parse_json(at_limit, limit=core.MAX_REVIEW) == {}
    with pytest.raises(ValueError, match="JSON size out of bounds"):
        core.parse_json(at_limit + b" ", limit=core.MAX_REVIEW)


def test_corrupt_deflate_member_is_a_controlled_validation_error():
    with pytest.raises(ValueError, match="Unreadable project archive"):
        core.restore(corrupt_deflate_project())
