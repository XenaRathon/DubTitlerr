"""Tests for scripts/changelog_fold.py (invented entries only)."""

import re

import scripts.changelog_fold as cf

BASE = """# Changelog

Intro line.

## [Unreleased]

{unreleased}

## 0.4.3 - 2026-12-17

### Added

- **Old release entry.** Kept as it was.
"""


def _setup(tmp_path, unreleased="", fragments=None):
    (tmp_path / "CHANGELOG.md").write_text(BASE.format(unreleased=unreleased), encoding="utf-8")
    d = tmp_path / "changelog.d"
    d.mkdir()
    (d / "README.md").write_text("# fragments\n", encoding="utf-8")
    (d / ".gitkeep").write_text("", encoding="utf-8")
    for name, text in (fragments or {}).items():
        (d / name).write_text(text, encoding="utf-8")
    return d


def _run(monkeypatch, tmp_path, *args):
    monkeypatch.chdir(tmp_path)
    return cf.main(["--version", "0.5.0", "--date", "2026-12-18", *args])


def test_fold_unreleased_only_moves_entries_into_the_dated_section(tmp_path, monkeypatch):
    _setup(tmp_path, unreleased="### Added\n\n- **Old note.** Kept.\n")
    assert _run(monkeypatch, tmp_path) == 0
    text = (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8")
    assert (
        "## [Unreleased]\n\n## 0.5.0 - 2026-12-18\n\n### Contract changes\n\n- None.\n\n### Added\n\n- **Old note.** Kept."
        in text
    )
    assert "## 0.4.3 - 2026-12-17" in text and "- **Old release entry.**" in text
    assert text.count("## [Unreleased]") == 1


def test_fold_fragments_only_and_deletes_them(tmp_path, monkeypatch):
    d = _setup(
        tmp_path,
        fragments={
            "one.md": "### Added\n\n- **Added via fragment.**\n",
            "two.md": "### Fixed\n\n- **Fixed via fragment.**\n",
        },
    )
    assert _run(monkeypatch, tmp_path) == 0
    text = (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8")
    assert (
        "## 0.5.0 - 2026-12-18\n\n### Contract changes\n\n- None.\n\n"
        "### Added\n\n- **Added via fragment.**\n\n"
        "### Fixed\n\n- **Fixed via fragment.**"
    ) in text
    assert not (d / "one.md").exists() and not (d / "two.md").exists()
    assert (d / "README.md").exists() and (d / ".gitkeep").exists()


def test_fold_merges_unreleased_and_fragments_with_existing_entries_first(tmp_path, monkeypatch):
    _setup(
        tmp_path,
        unreleased="### Added\n\n- Existing added.\n\n### Changed\n\n- Existing changed.\n",
        fragments={
            "a.md": "### Added\n\n- Fragment added.\n",
            "b.md": "### Fixed\n\n- Fragment fixed.\n",
        },
    )
    assert _run(monkeypatch, tmp_path) == 0
    text = (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8")
    block = text.split("## 0.5.0 - 2026-12-18\n\n", 1)[1].split("\n\n## 0.4.3", 1)[0]
    assert block == (
        "### Contract changes\n\n- None.\n\n"
        "### Added\n\n- Existing added.\n- Fragment added.\n\n"
        "### Changed\n\n- Existing changed.\n\n"
        "### Fixed\n\n- Fragment fixed."
    )


def test_fold_groups_all_sections_in_the_order_changelog_uses(tmp_path, monkeypatch):
    _setup(
        tmp_path,
        fragments={
            "removed.md": "### Removed\n\n- Removed thing.\n",
            "security.md": "### Security\n\n- Security thing.\n",
            "fixed.md": "### Fixed\n\n- Fixed thing.\n",
            "changed.md": "### Changed\n\n- Changed thing.\n",
            "added.md": "### Added\n\n- Added thing.\n",
        },
    )
    assert _run(monkeypatch, tmp_path) == 0
    text = (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8")
    block = text.split("## 0.5.0 - 2026-12-18\n\n", 1)[1].split("\n\n## 0.4.3", 1)[0]
    headings = re.findall(r"^### .+$", block, flags=re.M)
    assert headings == [
        "### Contract changes",
        "### Added",
        "### Changed",
        "### Fixed",
        "### Security",
        "### Removed",
    ]
    assert "## 0.5.0 - 2026-12-18" in text


def test_fold_unknown_heading_is_an_error_naming_the_file_and_writes_nothing(tmp_path, monkeypatch, capsys):
    d = _setup(tmp_path, unreleased="### Added\n\n- Existing.\n", fragments={"bad.md": "### Bogus\n\n- Nope.\n"})
    before = (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8")
    assert _run(monkeypatch, tmp_path) == 1
    err = capsys.readouterr().err
    assert "bad.md" in err and "Bogus" in err
    assert (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8") == before
    assert (d / "bad.md").exists()


def test_fold_empty_fragment_body_is_an_error_naming_the_file_and_writes_nothing(tmp_path, monkeypatch, capsys):
    d = _setup(tmp_path, fragments={"empty.md": "### Added\n\n   \n"})
    before = (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8")
    assert _run(monkeypatch, tmp_path) == 1
    err = capsys.readouterr().err
    assert "empty.md" in err and "empty" in err.lower()
    assert (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8") == before
    assert (d / "empty.md").exists()


def test_dry_run_prints_the_new_section_and_changes_nothing(tmp_path, monkeypatch, capsys):
    d = _setup(
        tmp_path,
        unreleased="### Changed\n\n- Existing changed.\n",
        fragments={"frag.md": "### Added\n\n- Fragment added.\n"},
    )
    before = (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8")
    assert _run(monkeypatch, tmp_path, "--dry-run") == 0
    out = capsys.readouterr().out
    assert "## 0.5.0 - 2026-12-18" in out
    assert "### Contract changes\n\n- None." in out
    assert out.index("### Contract changes") < out.index("### Added") < out.index("### Changed")
    assert "### Added\n\n- Fragment added." in out and "### Changed\n\n- Existing changed." in out
    assert (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8") == before
    assert (d / "frag.md").exists()


def test_no_fragments_and_empty_unreleased_is_a_noop(tmp_path, monkeypatch, capsys):
    _setup(tmp_path)
    before = (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8")
    assert _run(monkeypatch, tmp_path) == 0
    assert "nothing to fold" in capsys.readouterr().out.lower()
    assert (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8") == before


def test_contract_changes_section_is_first_when_a_fragment_has_one(tmp_path, monkeypatch):
    _setup(
        tmp_path,
        fragments={
            "contract.md": "### Contract changes\n\n- Added env var `NEW_SETTING`.\n",
            "added.md": "### Added\n\n- New feature.\n",
        },
    )
    assert _run(monkeypatch, tmp_path) == 0
    text = (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8")
    block = text.split("## 0.5.0 - 2026-12-18\n\n", 1)[1].split("\n\n## 0.4.3", 1)[0]
    assert block == ("### Contract changes\n\n- Added env var `NEW_SETTING`.\n\n### Added\n\n- New feature.")


def test_a_mixed_fragment_can_carry_contract_and_added_sections(tmp_path, monkeypatch):
    _setup(
        tmp_path,
        fragments={
            "mixed.md": (
                "### Added\n\n- Added via mixed fragment.\n\n### Contract changes\n\n- Changed the default for `OUTPUT_SUFFIX`.\n"
            ),
            "fixed.md": "### Fixed\n\n- Fixed via another fragment.\n",
        },
    )
    assert _run(monkeypatch, tmp_path) == 0
    text = (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8")
    block = text.split("## 0.5.0 - 2026-12-18\n\n", 1)[1].split("\n\n## 0.4.3", 1)[0]
    headings = re.findall(r"^### .+$", block, flags=re.M)
    assert headings == ["### Contract changes", "### Added", "### Fixed"]
    assert "### Contract changes\n\n- Changed the default for `OUTPUT_SUFFIX`." in block
    assert "### Added\n\n- Added via mixed fragment." in block
    assert "### Fixed\n\n- Fixed via another fragment." in block
    assert not (tmp_path / "changelog.d" / "mixed.md").exists()


def test_contract_changes_default_is_not_used_when_a_fragment_provides_it(tmp_path, monkeypatch):
    _setup(
        tmp_path,
        fragments={"contract.md": "### Contract changes\n\n- Removed env var `OLD_SETTING`.\n"},
    )
    assert _run(monkeypatch, tmp_path) == 0
    text = (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "### Contract changes\n\n- Removed env var `OLD_SETTING`." in text
    assert "- None." not in text.split("## 0.5.0 - 2026-12-18", 1)[1].split("## 0.4.3", 1)[0]


def test_dry_run_with_contract_line_prints_it_first_and_changes_nothing(tmp_path, monkeypatch, capsys):
    d = _setup(
        tmp_path,
        fragments={
            "mixed.md": (
                "### Changed\n\n- Changed thing.\n\n### Contract changes\n\n- Added webhook route `/api/webhook/new`.\n"
            ),
        },
    )
    before = (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8")
    assert _run(monkeypatch, tmp_path, "--dry-run") == 0
    out = capsys.readouterr().out
    assert out.startswith("## 0.5.0 - 2026-12-18\n\n### Contract changes\n\n- Added webhook route `/api/webhook/new`.")
    assert out.index("### Contract changes") < out.index("### Changed")
    assert "- None." not in out
    assert (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8") == before
    assert (d / "mixed.md").exists()
