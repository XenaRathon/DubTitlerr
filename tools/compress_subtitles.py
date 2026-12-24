#!/usr/bin/env python3
"""One-off conversion of a XenaRathon/DubTitlerr-subtitles checkout to the compressed layout.

Given the checkout directory (never a default, never the live public repo), this script:

  * replaces every `subtitles/**/*.ass` with a deterministic `.ass.xz`, verifying the
    compressed file decompresses to the original bytes BEFORE removing the original;
  * keeps `.srt` files readable and uncompressed;
  * updates each `manifest/*.json` entry with the `files` record for both published files
    (compressed and uncompressed hashes for `.ass`, hash for `.srt`);
  * updates `README.md` (creating it if missing) with how to get a readable `.ass`;
  * checks every output file against GitHub's 100 MB limit and reports the largest file.

It is safe to run twice: a second run converts nothing and changes no file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.export_subtitles import GITHUB_MAX_FILE_BYTES, compress_ass, decompress_ass, sweep_stale_temp_files

OLD_LAYOUT_LINE = "subtitles/<Show>/<Season>/<Episode>.ass   — the same dialogue, Advanced SubStation Alpha"
NEW_LAYOUT_LINE = "subtitles/<Show>/<Season>/<Episode>.ass.xz — the same dialogue, Advanced SubStation Alpha, compressed with xz"
READING_HEADING = "## Reading a compressed .ass file"
READING_SECTION = """## Reading a compressed .ass file

The `.ass` subtitle files are stored compressed as `.ass.xz` to keep the repository
small. The `.srt` files stay readable as plain text. To get a readable `.ass`, decompress
one before opening it in a player or muxing tool:

```sh
xz -dk "Episode.ass.xz"                    # writes Episode.ass, keeping the .xz
xz -dc "Episode.ass.xz" > "Episode.ass"    # or write the decompressed file anywhere
```

The manifest records both files for each episode (`files.ass` and `files.srt`), with
`files.ass.sha256` over the compressed `.ass.xz` and `files.ass.uncompressed_sha256`
over the decompressed `.ass`.

"""
DEFAULT_README = (
    "# DubTitlerr subtitles\n\n"
    "## Layout\n\n"
    "```\n"
    "subtitles/<Show>/<Season>/<Episode>.srt    — dialogue, SubRip format\n"
    f"{NEW_LAYOUT_LINE}\n"
    "manifest/<Show>.json                       — one entry per episode: season, title, duration\n"
    "```\n\n"
)


class ConversionError(Exception):
    """A file could not be converted or verified; the original is left untouched."""


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _remove_quietly(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def _safe_path_under(root: str, *parts: str) -> str:
    """Join parts under `root`, refusing traversal, absolute paths and symlinks.

    Path components are validated before anything is opened, and every existing component
    from `root` down is checked for a symlink; the realpath must also stay inside root."""
    root_abs = os.path.abspath(root)
    if os.path.islink(root_abs):
        raise ConversionError(f"{root_abs}: subtitles root must not be a symlink")
    root_real = os.path.realpath(root_abs)
    if not parts:
        raise ConversionError(f"{root_abs}: no path parts given")
    for part in parts:
        if (
            not isinstance(part, str)
            or not part
            or part in (".", "..")
            or "\x00" in part
            or os.path.isabs(part)
            or "/" in part
            or "\\" in part
        ):
            raise ConversionError(f"{root_abs}: unsafe path component {part!r}")
    candidate = os.path.join(root_abs, *parts)
    current = root_abs
    for part in parts:
        current = os.path.join(current, part)
        if os.path.islink(current):
            raise ConversionError(f"{candidate}: symlink path component is not allowed")
    real = os.path.realpath(candidate)
    try:
        common = os.path.commonpath([root_real, real])
    except ValueError as exc:
        raise ConversionError(f"{candidate}: path escapes {root}") from exc
    if common != root_real:
        raise ConversionError(f"{candidate}: path escapes {root}")
    return candidate


def _relative_parts(root: str, path: str) -> list:
    root_abs = os.path.abspath(root)
    path_abs = os.path.abspath(path)
    rel = os.path.relpath(path_abs, root_abs)
    if rel == os.pardir or rel.startswith(os.pardir + os.sep) or os.path.isabs(rel):
        raise ConversionError(f"{path}: path is outside subtitles root {root}")
    return [part for part in rel.split(os.sep) if part not in ("", ".")]


def _infer_subtitles_root(path: str) -> str | None:
    current = os.path.abspath(path)
    while True:
        if os.path.basename(current) == "subtitles":
            return current
        parent = os.path.dirname(current)
        if parent == current:
            return None
        current = parent


def _write_if_changed(path: str, data: bytes) -> bool:
    try:
        with open(path, "rb") as f:
            if f.read() == data:
                return False
    except OSError:
        pass
    directory = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=f".{os.path.basename(path)}.", suffix=".tmp")
    os.close(fd)
    try:
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp is not None:
            _remove_quietly(tmp)
    return True


def convert_file(ass_path: str, subtitles_root: str | None = None) -> str:
    """Convert one `.ass` to `.ass.xz`, verifying the round-trip before removing it.

    Returns `"converted"` or `"verified"` (an already-compressed file matched its original
    and the original was removed). Raises `ConversionError` leaving the original in place.
    """
    root = subtitles_root or _infer_subtitles_root(ass_path)
    if root is None:
        raise ConversionError(f"{ass_path}: path is not inside a subtitles directory")
    _safe_path_under(root, *_relative_parts(root, ass_path))
    xz_path = ass_path + ".xz"
    _safe_path_under(root, *_relative_parts(root, xz_path))
    try:
        with open(ass_path, "rb") as f:
            original = f.read()
    except OSError as e:
        raise ConversionError(f"{ass_path}: cannot read original: {e}") from e

    if os.path.exists(xz_path):
        try:
            with open(xz_path, "rb") as f:
                existing = f.read()
            check = decompress_ass(existing)
        except Exception as e:  # corrupt/truncated xz, never remove the original
            raise ConversionError(f"{xz_path}: existing compressed file is not valid xz: {e}") from e
        if check != original:
            raise ConversionError(
                f"{xz_path}: existing compressed file does not decompress to {ass_path}; leaving both untouched"
            )
        os.remove(ass_path)
        return "verified"

    compressed = compress_ass(original)
    tmp_path = xz_path + ".tmp"
    try:
        with open(tmp_path, "wb") as f:
            f.write(compressed)
        with open(tmp_path, "rb") as f:
            check = decompress_ass(f.read())
        if check != original:
            raise ConversionError(f"{ass_path}: compressed bytes did not round-trip to the original")
        os.replace(tmp_path, xz_path)
    except Exception as e:
        _remove_quietly(tmp_path)
        if isinstance(e, ConversionError):
            raise
        raise ConversionError(f"{ass_path}: compression or verification failed: {e}") from e
    try:
        os.remove(ass_path)
    except OSError as e:
        raise ConversionError(f"{ass_path}: verified compressed file written, but original could not be removed: {e}") from e
    return "converted"


def _update_manifests(repo: str, errors: list) -> int:
    manifest_dir = os.path.join(repo, "manifest")
    subtitles_root = os.path.join(repo, "subtitles")
    if os.path.islink(manifest_dir):
        errors.append(f"{manifest_dir}: manifest directory must not be a symlink")
        return 0
    if not os.path.isdir(manifest_dir):
        return 0
    updated = 0
    for name in sorted(os.listdir(manifest_dir)):
        if not name.endswith(".json"):
            continue
        path = os.path.join(manifest_dir, name)
        if os.path.islink(path):
            errors.append(f"{path}: manifest file must not be a symlink")
            continue
        try:
            with open(path, encoding="utf-8") as f:
                entries = json.load(f)
        except (OSError, ValueError) as e:
            errors.append(f"{name}: cannot read manifest: {e}")
            continue
        if not isinstance(entries, list):
            errors.append(f"{name}: manifest is not a JSON list")
            continue
        changed = False
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            show = entry.get("show")
            season = entry.get("season")
            title = entry.get("episode_title")
            if not all(isinstance(v, str) and v for v in (show, season, title)):
                continue
            try:
                _safe_path_under(subtitles_root, show, season, title)
                xz_path = _safe_path_under(subtitles_root, show, season, title + ".ass.xz")
                srt_path = _safe_path_under(subtitles_root, show, season, title + ".srt")
            except ConversionError as e:
                errors.append(f"{name}: {e}")
                continue
            if not os.path.exists(xz_path):
                continue
            try:
                with open(xz_path, "rb") as f:
                    xz_bytes = f.read()
                ass_bytes = decompress_ass(xz_bytes)
            except Exception as e:
                errors.append(f"{xz_path}: cannot verify compressed file for manifest: {e}")
                continue
            rel_base = f"subtitles/{show}/{season}/{title}"
            files = {
                "ass": {
                    "path": rel_base + ".ass.xz",
                    "sha256": _sha256_bytes(xz_bytes),
                    "uncompressed_sha256": _sha256_bytes(ass_bytes),
                },
                "srt": None,
            }
            if os.path.exists(srt_path):
                try:
                    with open(srt_path, "rb") as f:
                        srt_bytes = f.read()
                    files["srt"] = {"path": rel_base + ".srt", "sha256": _sha256_bytes(srt_bytes)}
                except OSError as e:
                    errors.append(f"{srt_path}: cannot read .srt for manifest: {e}")
                    continue
            if entry.get("files") != files:
                entry["files"] = files
                changed = True
        if changed:
            data = (json.dumps(entries, indent=2) + "\n").encode("utf-8")
            try:
                _write_if_changed(path, data)
            except OSError as e:
                errors.append(f"{name}: cannot write manifest: {e}")
                continue
            updated += 1
    return updated


def update_readme(text: str) -> str:
    """Return README text with the compressed layout and reading instructions."""
    new = text.replace(OLD_LAYOUT_LINE, NEW_LAYOUT_LINE)
    if READING_HEADING not in new:
        marker = "## What this is not"
        if marker in new:
            index = new.index(marker)
            new = new[:index] + READING_SECTION + new[index:]
        else:
            if not new.endswith("\n"):
                new += "\n"
            new += "\n" + READING_SECTION
    return new


def _update_readme(repo: str) -> bool:
    readme_path = os.path.join(repo, "README.md")
    try:
        with open(readme_path, encoding="utf-8") as f:
            existing = f.read()
    except OSError:
        existing = DEFAULT_README
    new = update_readme(existing)
    return _write_if_changed(readme_path, new.encode("utf-8"))


def check_size_limit(repo: str, limit: int | None = None) -> dict:
    """Report the largest output file and any file over GitHub's limit."""
    if limit is None:
        limit = GITHUB_MAX_FILE_BYTES
    largest_path = None
    largest_bytes = -1
    violations = []
    for root, dirs, files in os.walk(repo):
        dirs[:] = sorted(d for d in dirs if d != ".git" and not os.path.islink(os.path.join(root, d)))
        for name in sorted(files):
            path = os.path.join(root, name)
            if os.path.islink(path):
                continue
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            rel = os.path.relpath(path, repo)
            if size > largest_bytes:
                largest_bytes = size
                largest_path = rel
            if size > limit:
                violations.append((rel, size))
    return {
        "limit": limit,
        "largest_path": largest_path,
        "largest_bytes": largest_bytes,
        "violations": violations,
    }


def convert_repo(repo: str) -> dict:
    """Convert the checkout at `repo` in place; safe to run twice."""
    errors = []
    converted = 0
    sweep_stale_temp_files(repo)
    subtitles_root = os.path.join(repo, "subtitles")
    if os.path.islink(subtitles_root):
        errors.append(f"{subtitles_root}: subtitles root must not be a symlink")
    elif not os.path.isdir(subtitles_root):
        errors.append(f"{subtitles_root}: subtitles directory not found")
    else:
        ass_files = []
        for root, dirs, files in os.walk(subtitles_root):
            symlink_dirs = [d for d in sorted(dirs) if os.path.islink(os.path.join(root, d))]
            for d in symlink_dirs:
                errors.append(f"{os.path.join(root, d)}: symlink directory is not allowed; leaving it untouched")
            dirs[:] = sorted(d for d in dirs if d not in symlink_dirs)
            for name in sorted(files):
                path = os.path.join(root, name)
                if os.path.islink(path):
                    errors.append(f"{path}: symlink is not allowed; leaving it untouched")
                    continue
                if name.endswith(".ass"):
                    ass_files.append(path)
        for ass_path in ass_files:
            try:
                convert_file(ass_path, subtitles_root=subtitles_root)
                converted += 1
            except Exception as e:
                errors.append(str(e))
    manifests_updated = _update_manifests(repo, errors)
    readme_updated = _update_readme(repo)
    return {
        "converted": converted,
        "manifests_updated": manifests_updated,
        "readme_updated": readme_updated,
        "errors": errors,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--repo", required=True, help="checkout directory to convert in place")
    args = parser.parse_args(argv)
    stats = convert_repo(args.repo)
    print(
        f"converted {stats['converted']} .ass file(s), updated {stats['manifests_updated']} manifest(s)"
        f"{', updated README' if stats['readme_updated'] else ''}, {len(stats['errors'])} error(s)"
    )
    for error in stats["errors"]:
        print(f"error: {error}", file=sys.stderr)
    report = check_size_limit(args.repo)
    print(f"largest file: {report['largest_path']} ({report['largest_bytes']} bytes); GitHub limit: {report['limit']} bytes")
    for rel, size in report["violations"]:
        print(f"over GitHub size limit: {rel} ({size} bytes > {report['limit']} bytes)", file=sys.stderr)
    return 1 if stats["errors"] or report["violations"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
