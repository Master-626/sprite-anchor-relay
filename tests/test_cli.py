"""Exercise the real CLI, including read-only validation and failure side effects."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

from anchor_relay import core
from test_archive_validation import corrupt_deflate_project, large_unicode_source
from test_engine_contract import data

CLI = Path(__file__).resolve().parents[1] / "relay.py"


def run_cli(directory, *arguments):
    return subprocess.run(
        [sys.executable, str(CLI), *map(str, arguments)],
        cwd=directory,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )


def assert_refused(result):
    assert result.returncode == 2, result.stdout + result.stderr
    assert result.stdout == ""
    assert result.stderr.startswith("REFUSED: ")
    assert "Traceback" not in result.stderr


@pytest.fixture
def handoff(tmp_path):
    document, png = data()
    source = b" \n" + json.dumps(document).encode() + b"\n\n"
    review = core.analyze(source, png)
    (tmp_path / "sheet.json").write_bytes(source)
    (tmp_path / "sheet.png").write_bytes(png)
    (tmp_path / "review.json").write_text(json.dumps(review), encoding="utf-8")
    project = tmp_path / "project.zip"
    project.write_bytes(core.build(source, png, review))
    return project


def test_verify_reports_archive_hash_without_changing_or_creating_files(handoff):
    directory = handoff.parent
    before = {path.name: path.read_bytes() for path in directory.iterdir()}

    result = run_cli(directory, "verify", "--project", handoff.name)

    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    digest = hashlib.sha256(before[handoff.name]).hexdigest()
    assert result.stdout == f"Verified {handoff.name}  sha256={digest}\n"
    assert {path.name: path.read_bytes() for path in directory.iterdir()} == before


@pytest.mark.parametrize("update_manifest", [False, True])
def test_verify_checks_resources_even_when_the_manifest_hash_is_updated(handoff, update_manifest):
    with zipfile.ZipFile(handoff) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    members["Main.tscn"] = b"edited scene"
    if update_manifest:
        ledger = json.loads(members["handoff.json"])
        ledger["files"]["Main.tscn"] = hashlib.sha256(members["Main.tscn"]).hexdigest()
        members["handoff.json"] = json.dumps(ledger).encode()
    with zipfile.ZipFile(handoff, "w") as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    before = handoff.read_bytes()

    result = run_cli(handoff.parent, "verify", "--project", handoff.name)

    assert_refused(result)
    assert ("Godot resources" if update_manifest else "hash mismatch") in result.stderr
    assert handoff.read_bytes() == before


@pytest.mark.parametrize("action", ["restore", "verify"])
def test_corrupt_deflate_is_refused_without_traceback_or_output(tmp_path, action):
    project = tmp_path / "corrupt.zip"
    original = corrupt_deflate_project()
    project.write_bytes(original)
    arguments = [action, "--project", project.name]
    if action == "restore":
        arguments += ["--out", "recovered.zip"]

    result = run_cli(tmp_path, *arguments)

    assert_refused(result)
    assert "Unreadable project archive" in result.stderr
    assert list(tmp_path.iterdir()) == [project]
    assert project.read_bytes() == original


def test_verify_missing_project_is_a_controlled_refusal(tmp_path):
    result = run_cli(tmp_path, "verify", "--project", "missing.zip")
    assert_refused(result)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("action", ["review", "build", "restore"])
def test_existing_output_is_never_replaced(handoff, action):
    directory = handoff.parent
    output = directory / "existing-output"
    output.write_bytes(b"keep this file")
    arguments = [action, "--out", output.name]
    if action == "restore":
        arguments += ["--project", handoff.name]
    else:
        arguments += ["--json", "sheet.json", "--png", "sheet.png"]
        if action == "build":
            arguments += ["--review", "review.json"]
    before = {path.name: path.read_bytes() for path in directory.iterdir()}

    result = run_cli(directory, *arguments)

    assert_refused(result)
    assert "Refusing to overwrite" in result.stderr
    assert {path.name: path.read_bytes() for path in directory.iterdir()} == before


def test_oversized_review_is_refused_before_any_output_is_created(handoff):
    directory = handoff.parent
    (directory / "review.json").write_bytes(b" " * (core.MAX_REVIEW + 1))

    result = run_cli(
        directory, "build", "--json", "sheet.json", "--png", "sheet.png",
        "--review", "review.json", "--out", "new-project.zip",
    )

    assert_refused(result)
    assert "Input too large" in result.stderr
    assert not (directory / "new-project.zip").exists()
    assert not list(directory.glob(".relay-*"))


def test_cli_round_trip_accepts_its_own_expanded_unicode_review(tmp_path):
    source, png, selected_slice = large_unicode_source()
    (tmp_path / "sheet.json").write_bytes(source)
    (tmp_path / "sheet.png").write_bytes(png)
    pair_arguments = ["--json", "sheet.json", "--png", "sheet.png"]

    review = run_cli(
        tmp_path, "review", *pair_arguments,
        "--slice", selected_slice, "--out", "review.json",
    )
    assert review.returncode == 0, review.stderr
    assert core.MAX_JSON < (tmp_path / "review.json").stat().st_size <= core.MAX_REVIEW
    build = run_cli(
        tmp_path, "build", *pair_arguments,
        "--review", "review.json", "--out", "project.zip",
    )
    assert build.returncode == 0, build.stderr
    verified = run_cli(tmp_path, "verify", "--project", "project.zip")
    assert verified.returncode == 0, verified.stderr
    restored = run_cli(
        tmp_path, "restore", "--project", "project.zip", "--out", "recovered.zip",
    )
    assert restored.returncode == 0, restored.stderr
    with zipfile.ZipFile(io.BytesIO((tmp_path / "recovered.zip").read_bytes())) as recovered:
        assert set(recovered.namelist()) == {"sheet.json", "sheet.png"}
        assert recovered.read("sheet.json") == source
        assert recovered.read("sheet.png") == png
