"""Stand-in for the glossaries repository's index builder."""

import pathlib

(pathlib.Path(__file__).resolve().parents[1] / "index.json").write_text("indexed\n", encoding="utf-8")
