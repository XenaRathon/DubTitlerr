"""Stand-in for the glossaries repository's check: fails on any file holding the word REPOREJECT."""

import pathlib
import sys

root = pathlib.Path(__file__).resolve().parents[1]
bad = [p.name for p in root.glob("*.json") if "REPOREJECT" in p.read_text(encoding="utf-8")]
for name in bad:
    print(f"{name}: rejected", file=sys.stderr)
raise SystemExit(1 if bad else 0)
