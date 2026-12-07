#!/usr/bin/env python3
"""Create or verify SHA-256 hashes for the normative application snapshot."""

import argparse
import hashlib
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
APP_ROOT = SKILL_ROOT / "assets" / "app"
MANIFEST = SKILL_ROOT / "references" / "MANIFEST.sha256"
IGNORED_PARTS = {"__pycache__", ".git"}


def files():
    return sorted(
        path for path in APP_ROOT.rglob("*")
        if path.is_file() and not IGNORED_PARTS.intersection(path.parts)
        and not path.name.endswith((".tmp", ".bak", ".pyc"))
    )


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def expected_lines():
    return [f"{digest(path)} *{path.relative_to(APP_ROOT).as_posix()}" for path in files()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify instead of updating")
    args = parser.parse_args()
    lines = expected_lines()
    if not args.check:
        MANIFEST.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Wrote {len(lines)} entries to {MANIFEST}")
        return
    if not MANIFEST.is_file():
        raise SystemExit("Manifest is missing")
    actual = MANIFEST.read_text(encoding="utf-8").splitlines()
    if actual != lines:
        before = set(actual)
        after = set(lines)
        for line in sorted(before - after):
            print(f"- {line}")
        for line in sorted(after - before):
            print(f"+ {line}")
        raise SystemExit("Normative snapshot does not match MANIFEST.sha256")
    print(f"OK: {len(lines)} reference files match MANIFEST.sha256")


if __name__ == "__main__":
    main()
