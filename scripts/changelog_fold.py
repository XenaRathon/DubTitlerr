#!/usr/bin/env python3
"""Fold CHANGELOG.md [Unreleased] entries and changelog.d fragments into a dated release section.

A PR writes one fragment `changelog.d/<slug>.md`: one or more `###` section headings
(`### Contract changes`, `### Added`, `### Changed`, `### Fixed`, `### Security`, `### Removed`),
each followed by the bullet line(s) exactly as they should appear in CHANGELOG.md. This script
moves the current [Unreleased] entries plus every fragment into a new `## X.Y.Z - YYYY-MM-DD`
section, leaves [Unreleased] empty, and deletes the folded fragment files. `### Contract changes`
is always placed first; when nothing supplies it, it is rendered with the single line `- None.`
so the section is never omitted. `--dry-run` prints the new section and changes nothing. Bad
fragments (unknown heading or empty body) are errors and nothing is written.
"""

from __future__ import annotations

import argparse
import datetime
import os
import re
import sys
import tempfile

CONTRACT_HEADING = "### Contract changes"
SECTION_ORDER = (CONTRACT_HEADING, "### Added", "### Changed", "### Fixed", "### Security", "### Removed")
UNRELEASED = "## [Unreleased]"
_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class FoldError(ValueError):
    """A changelog or fragment that cannot be folded safely."""


def _trim_blank(lines):
    out = list(lines)
    while out and not out[0].strip():
        out.pop(0)
    while out and not out[-1].strip():
        out.pop()
    return out


def _fragment_files(fragments_dir):
    if not os.path.isdir(fragments_dir):
        return []
    names = sorted(
        name for name in os.listdir(fragments_dir) if name.endswith(".md") and name != "README.md" and not name.startswith(".")
    )
    return [os.path.join(fragments_dir, name) for name in names if os.path.isfile(os.path.join(fragments_dir, name))]


def _parse_fragment_lines(path, lines):
    sections = []
    heading = None
    body = []
    for raw in lines:
        line = raw.rstrip()
        if line.startswith("### "):
            if heading is not None:
                trimmed = _trim_blank(body)
                if not trimmed:
                    raise FoldError(f"{path}: empty body for {heading}")
                sections.append((heading, trimmed))
            heading = line.strip()
            if heading not in SECTION_ORDER:
                raise FoldError(f"{path}: unknown heading {heading!r} (expected one of {', '.join(SECTION_ORDER)})")
            body = []
        elif heading is None:
            if line.strip():
                raise FoldError(f"{path}: missing section heading")
        else:
            body.append(raw)
    if heading is None:
        raise FoldError(f"{path}: missing section heading")
    trimmed = _trim_blank(body)
    if not trimmed:
        raise FoldError(f"{path}: empty body for {heading}")
    sections.append((heading, trimmed))
    return sections


def _read_fragment(path):
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        raise FoldError(f"{path}: cannot read ({type(e).__name__})") from None
    lines = text.splitlines()
    if not lines or not lines[0].strip():
        raise FoldError(f"{path}: missing section heading")
    return _parse_fragment_lines(path, lines)


def _parse_unreleased(body_lines):
    preamble = []
    sections = {heading: [] for heading in SECTION_ORDER}
    current = None
    for raw in body_lines:
        line = raw.rstrip()
        if line.startswith("### "):
            heading = line.strip()
            if heading not in sections:
                raise FoldError(f"CHANGELOG.md [Unreleased]: unknown section heading {heading!r}")
            current = heading
            continue
        if current is None:
            if line.strip():
                preamble.append(line)
        else:
            sections[current].append(line)
    for heading in sections:
        sections[heading] = _trim_blank(sections[heading])
    return preamble, sections


def _render_section(version, date, preamble, sections):
    parts = [f"## {version} - {date}", ""]
    if preamble:
        parts.extend(preamble)
        parts.append("")
    for heading in SECTION_ORDER:
        entries = sections.get(heading) or []
        if not entries:
            continue
        parts.append(heading)
        parts.append("")
        parts.extend(entries)
        parts.append("")
    return "\n".join(parts).rstrip("\n")


def _split_changelog(text):
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == UNRELEASED)
    except StopIteration:
        raise FoldError("CHANGELOG.md has no ## [Unreleased] section") from None
    end = start + 1
    while end < len(lines) and not lines[end].startswith("## "):
        end += 1
    return lines, start, end


def _atomic_write(path, text):
    directory = os.path.dirname(os.path.abspath(path)) or "."
    st = os.stat(path)
    fd, tmp = tempfile.mkstemp(prefix=".changelog_fold.", dir=directory, text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.chmod(tmp, st.st_mode & 0o777)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def fold(changelog_path="CHANGELOG.md", fragments_dir="changelog.d", version="", date="", dry_run=False):
    """Fold fragments into a dated section; returns the new section text (or None when nothing to fold)."""
    fragment_paths = _fragment_files(fragments_dir)
    fragments = []
    for path in fragment_paths:
        for heading, body in _read_fragment(path):
            fragments.append((path, heading, body))

    try:
        with open(changelog_path, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        raise FoldError(f"{changelog_path}: cannot read ({type(e).__name__})") from None
    lines, start, end = _split_changelog(text)
    preamble, sections = _parse_unreleased(lines[start + 1 : end])
    for _path, heading, body in fragments:
        sections[heading] = sections[heading] + body

    if not fragments and not preamble and not any(sections.values()):
        return None
    if not sections[CONTRACT_HEADING]:
        sections[CONTRACT_HEADING] = ["- None."]

    section = _render_section(version, date, preamble, sections)
    if dry_run:
        return section

    new_lines = [*lines[: start + 1], "", *section.splitlines(), "", *lines[end:]]
    new_text = "\n".join(new_lines).rstrip("\n") + "\n"
    _atomic_write(changelog_path, new_text)
    for path in fragment_paths:
        os.unlink(path)
    return section


def _version_arg(raw):
    if not _VERSION_RE.fullmatch(raw):
        raise argparse.ArgumentTypeError("must look like X.Y.Z")
    return raw


def _date_arg(raw):
    if not _DATE_RE.fullmatch(raw):
        raise argparse.ArgumentTypeError("must look like YYYY-MM-DD")
    try:
        datetime.date.fromisoformat(raw)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a real calendar date") from None
    return raw


def main(argv=None):
    ap = argparse.ArgumentParser(description="Fold changelog.d fragments into a dated CHANGELOG section.")
    ap.add_argument("--version", required=True, type=_version_arg, help="release version X.Y.Z")
    ap.add_argument("--date", required=True, type=_date_arg, help="release date YYYY-MM-DD")
    ap.add_argument("--dry-run", action="store_true", help="print the new section and change nothing")
    ap.add_argument("--changelog", default="CHANGELOG.md", help="path to CHANGELOG.md (default: CHANGELOG.md)")
    ap.add_argument("--fragments-dir", default="changelog.d", help="fragment directory (default: changelog.d)")
    args = ap.parse_args(argv)
    try:
        section = fold(args.changelog, args.fragments_dir, args.version, args.date, args.dry_run)
    except FoldError as e:
        print(f"changelog_fold: {e}", file=sys.stderr)
        return 1
    if section is None:
        print("changelog_fold: nothing to fold (no fragments and an empty [Unreleased])")
        return 0
    if args.dry_run:
        print(section)
    else:
        print(f"changelog_fold: folded entries into {args.version} - {args.date}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
