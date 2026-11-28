#!/usr/bin/env python3
"""Copy the canonical model into the Python and Go packages.

The root ``model/`` directory is the source of truth. Package-local copies
are generated artifacts used by wheels and ``go:embed`` binaries.
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "model"
TARGETS = [
    ROOT / "python" / "listract" / "model",
    ROOT / "go" / "model",
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="only verify, do not copy")
    args = parser.parse_args()

    files = sorted(p for p in SOURCE.glob("*.json") if p.is_file())
    if not files:
        print(f"no model JSON under {SOURCE}", file=sys.stderr)
        return 1

    stale = 0
    for target in TARGETS:
        target.mkdir(parents=True, exist_ok=True)
        for src in files:
            dst = target / src.name
            same = dst.exists() and sha256(dst) == sha256(src)
            if not same:
                stale += 1
                if args.check:
                    print(f"stale: {dst}")
                else:
                    shutil.copy2(src, dst)
                    print(f"copied: {dst}")

    if args.check and stale:
        print(f"{stale} package model file(s) out of date", file=sys.stderr)
        return 1
    if not args.check:
        print(f"synced {len(files)} files to {len(TARGETS)} targets")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
