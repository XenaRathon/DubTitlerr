#!/usr/bin/env python3
"""Take ordinary words out of glossaries before they are published (#230). The rule is community_glossary's share-copy rule.

    python -m tools.clean_glossaries PATH...                  list what would be removed; writes nothing
    python -m tools.clean_glossaries --write PATH...          remove it from the files, keeping every other key
    python -m tools.clean_glossaries --share-to DIR PATH...   write each file's share copy (a contribution) into DIR

PATH is a glossary file or a directory of them. Run it on the full local file: a share copy has lost ``verified`` and
``_curated``, so cleaning one again removes names those protected. Exit 1: a file failed. Exit 2: no word list.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import common
import community_glossary
import glossary


def _glossaries(path: Path) -> list[Path]:
    if not path.is_dir():
        return [path]
    return sorted(p for p in path.glob("*.json") if p.name != "index.json")


def _clean_file(path: Path, args) -> int:
    doc = json.loads(path.read_text(encoding="utf-8"))
    cleaned, removed = community_glossary.clean_glossary(doc)
    if removed:
        print(f"{path.name}: {len(removed)} removed: {', '.join(removed)}")
    target, out = None, cleaned
    if args.share_to:
        target = Path(args.share_to) / path.name
        if target.resolve() == path.resolve():
            raise ValueError("--share-to would overwrite this file with its share copy")
        out, _dropped = community_glossary.share_copy(doc)
        target.parent.mkdir(parents=True, exist_ok=True)
    elif args.write and removed:
        target = path
    if target:
        common.write_json_atomic(str(target), out, trailing_newline=True, indent=2, ensure_ascii=False)
    return len(removed)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="+", type=Path, help="glossary files or directories")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="remove the listed names from the files")
    mode.add_argument("--share-to", metavar="DIR", help="write share copies into DIR")
    args = parser.parse_args(argv)
    if glossary.wordlist_status() == "missing":
        # The bundled list alone finds almost nothing, which would read as "already clean".
        print(f"word list {glossary.WORDLIST_PATH} unreadable: install wamerican or set WORDLIST_PATH", file=sys.stderr)
        return 2
    files = [f for path in args.paths for f in _glossaries(path)]
    failed, total = 0, 0
    if not files:
        print("no glossary files found", file=sys.stderr)
        return 1
    for path in files:
        try:
            total += _clean_file(path, args)
        except (OSError, ValueError) as exc:
            print(f"{path.name}: {exc}", file=sys.stderr)
            failed += 1
    print(f"{len(files)} file(s), {total} name(s) to remove, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
