#!/usr/bin/env python3
"""Command-line review, compilation, verification and recovery; never replaces a path."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

from anchor_relay.core import (
    MAX_ARCHIVE,
    MAX_JSON,
    MAX_PNG,
    MAX_REVIEW,
    analyze,
    build,
    parse_json,
    restore,
)


def read(path, cap):
    with path.open("rb") as f:
        data = f.read(cap + 1)
    if len(data) > cap:
        raise ValueError(f"Input too large: {path}")
    return data


def place(path, data):
    # A same-filesystem hard link is atomic and never replaces an existing destination.
    # No unsafe fallback on filesystems that do not support this operation.
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".relay-", delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_bytes(data)
        os.link(tmp, path)
    finally:
        tmp.unlink()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action",required=True)
    for action, helptext in (("review","inspect a source atlas; freeze decisions"),
                             ("build","compile a reviewed Godot project ZIP"),
                             ("verify","check a project without writing recovered files"),
                             ("restore","verify a project and return the exact input pair")):
        p = subs.add_parser(action,help=helptext)
        if action in ("review","build"):
            p.add_argument("--json",type=Path,required=True,help="original Aseprite array JSON")
            p.add_argument("--png",type=Path,required=True,help="original 8-bit RGBA PNG")
        if action == "review":
            p.add_argument("--slice",help="named pivot slice")
            p.add_argument("--overrides",type=Path,help='UTF-8 JSON: {"0":[x,y],...} in source pixels')
        elif action == "build":
            p.add_argument("--review",type=Path,required=True)
        else:
            p.add_argument("--project",type=Path,required=True,help="pristine handoff ZIP")
        if action != "verify":
            p.add_argument("--out",type=Path,required=True,help="new output file; parent directory must exist")
    a = parser.parse_args(argv)
    try:
        if a.action == "verify":
            project = read(a.project, MAX_ARCHIVE)
            # Reuse the full recovery validator, including resources and inverse pixels.
            # Its returned bytes stay in memory; no destination is created.
            restore(project)
            print(f"Verified {a.project}  sha256={hashlib.sha256(project).hexdigest()}")
            return 0
        if a.out.exists() or a.out.is_symlink():
            raise FileExistsError(f"Refusing to overwrite: {a.out}")
        if a.action == "restore":
            payload = restore(read(a.project, MAX_ARCHIVE))
        else:
            j,png = read(a.json, MAX_JSON),read(a.png, MAX_PNG)
            if a.action == "review":
                overrides = parse_json(read(a.overrides, MAX_JSON)) if a.overrides else {}
                result = analyze(j,png,a.slice,overrides)
                payload = (json.dumps(result,indent=2,ensure_ascii=True)+"\n").encode()
            else:
                payload = build(j,png,parse_json(read(a.review, MAX_REVIEW), limit=MAX_REVIEW))
        place(a.out,payload)
        print(f"Wrote {a.out}  sha256={hashlib.sha256(payload).hexdigest()}")
        if a.action == "review":
            if not result["ready"]:
                print("BLOCKED: " + "; ".join(result["blockers"]), file=sys.stderr)
                return 2
            print("Ready: " + result["review_id"])
        return 0
    except (ValueError,OSError) as exc:
        print(f"REFUSED: {exc}",file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
