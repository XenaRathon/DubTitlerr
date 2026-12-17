"""Tests for scripts/check_docs_drift.py.

Each rule gets a clean pass on the fixture and a dirty case that must report it.
"""

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_docs_drift.py"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "docs_drift"


def _load():
    spec = importlib.util.spec_from_file_location("check_docs_drift", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MOD = _load()


def _tree(tmp_path):
    root = tmp_path / "tree"
    shutil.copytree(FIXTURE, root)
    return root


def _findings(root, version="0.4.3", subtitles=True, wiki=None):
    return MOD.collect_findings(
        str(root / "app"),
        str(root / "site"),
        version,
        subtitles=str(root / "subtitles") if subtitles else None,
        wiki=str(root / "wiki") if wiki else None,
    )


def _write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _replace(root, rel, old, new):
    path = root / rel
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{old!r} not in {rel}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _rules(findings, rule, severity=None):
    return [f for f in findings if f.rule == rule and (severity is None or f.severity == severity)]


def _run_cli(root, *extra, version="0.4.3", with_subtitles=True):
    cmd = [
        sys.executable,
        "-I",
        str(SCRIPT),
        "--app",
        str(root / "app"),
        "--site",
        str(root / "site"),
        "--version",
        version,
    ]
    if with_subtitles:
        cmd += ["--subtitles", str(root / "subtitles")]
    cmd += list(extra)
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def test_clean_fixture_has_no_findings(tmp_path):
    assert _findings(_tree(tmp_path)) == []


@pytest.mark.parametrize(
    "rel,old,new",
    [
        ("app/README.md", "DUBTITLERR_TAG=v0.4.3", "DUBTITLERR_TAG=v0.4.2"),
        ("site/src/content/docs/docs/getting-started.md", "DUBTITLERR_TAG=v0.4.3", "DUBTITLERR_TAG=v0.4.2"),
        ("site/src/pages/index.astro", "DUBTITLERR_TAG=v0.4.3", "DUBTITLERR_TAG=v0.4.2"),
        ("app/CHANGELOG.md", "## 0.4.3 - 2026-12-17", "## 0.4.2 - 2026-12-17"),
        ("app/docs/wiki/Home.md", "`v0.4.3`", "`v0.4.2`"),
        ("app/pyproject.toml", 'version = "0.4.3"', 'version = "0.4.2"'),
    ],
)
def test_version_pinned_flags_each_surface(tmp_path, rel, old, new):
    root = _tree(tmp_path)
    _replace(root, rel, old, new)
    found = _rules(_findings(root), "version-pinned", "hard")
    assert found, f"no version-pinned finding for {rel}"


def test_version_pinned_flags_missing_pyproject_file(tmp_path):
    root = _tree(tmp_path)
    (root / "app" / "pyproject.toml").unlink()
    found = _rules(_findings(root), "version-pinned", "hard")
    assert any(f.path == "pyproject.toml" for f in found)


def test_quickstart_parity_flags_a_different_site_block(tmp_path):
    root = _tree(tmp_path)
    _replace(
        root,
        "site/src/content/docs/docs/getting-started.md",
        "docker compose up -d",
        "docker compose up -d\necho extra",
    )
    assert _rules(_findings(root), "quickstart-parity", "hard")


@pytest.mark.parametrize(
    "rel,line",
    [
        ("app/AGENTS.md", "# notes\n\nIt muxes the result into a live media library.\n"),
        ("app/docs/wiki/Home.md", "# Home\n\nand writes the result back into the file as a track.\n"),
        ("app/.clinerules/procoder.md", "# notes\n\nThe result is muxed into the library.\n"),
        ("app/skills/procoder/SKILL.md", "# notes\n\nIt embeds the track into the video.\n"),
        ("site/src/content/docs/docs/whats-new.md", "# What's new\n\nIt embeds the result in the file.\n"),
    ],
)
def test_stale_mux_framing_flags_each_surface(tmp_path, rel, line):
    root = _tree(tmp_path)
    _write(root, rel, line)
    found = _rules(_findings(root), "stale-mux-framing", "hard")
    assert any(rel in f.path for f in found)


def test_stale_mux_framing_flags_per_editor_copy(tmp_path):
    root = _tree(tmp_path)
    _write(root, "app/.windsurf/rules/procoder.md", "# notes\n\nIt muxes the result into the library.\n")
    found = _rules(_findings(root), "stale-mux-framing", "hard")
    assert any(f.path.startswith("app/.windsurf/rules/procoder.md") for f in found)


def test_stale_mux_framing_allows_opt_in_qualifier(tmp_path):
    root = _tree(tmp_path)
    _write(
        root,
        "app/AGENTS.md",
        "# notes\n\nIt muxes the result into the library.\nSet OUTPUT_MODE=mux to keep the old behaviour.\n",
    )
    assert not _rules(_findings(root), "stale-mux-framing")


def test_stale_mux_framing_allows_opt_in_words_not_option(tmp_path):
    root = _tree(tmp_path)
    _write(
        root,
        "app/AGENTS.md",
        "# notes\n\nIt muxes the result into the library.\nThis is the opt-in path.\n",
    )
    assert not _rules(_findings(root), "stale-mux-framing")

    root2 = _tree(tmp_path / "two")
    _write(
        root2,
        "app/AGENTS.md",
        "# notes\n\nIt muxes the result into the library.\nThis is an optional note.\n",
    )
    assert _rules(_findings(root2), "stale-mux-framing")


def test_required_landing_content_flags_missing_facts(tmp_path):
    root = _tree(tmp_path)
    _replace(root, "app/README.md", "an NVIDIA GPU", "a GPU")
    assert _rules(_findings(root), "required-landing-content", "hard")


def test_required_landing_content_flags_missing_homepage_link(tmp_path):
    root = _tree(tmp_path)
    _replace(root, "site/src/pages/index.astro", "/docs/getting-started/", "/docs/")
    assert _rules(_findings(root), "required-landing-content", "hard")


def test_experimental_labeled_flags_old_asr_heading(tmp_path):
    root = _tree(tmp_path)
    _replace(root, "app/README.md", "### ASR backend", "### Speech backend")
    assert _rules(_findings(root), "experimental-labeled", "hard")


def test_experimental_labeled_flags_missing_experimental_word(tmp_path):
    root = _tree(tmp_path)
    _replace(
        root,
        "app/README.md",
        "use the experimental audio.cpp backend",
        "use the optional audio.cpp backend",
    )
    _replace(root, "app/README.md", "It is experimental and not the tested default.", "It is not the tested default.")
    found = _rules(_findings(root), "experimental-labeled", "hard")
    assert any("ASR backend subsection does not say 'experimental'" in f.message for f in found)


def test_experimental_labeled_flags_site_off_by_default(tmp_path):
    root = _tree(tmp_path)
    _replace(root, "site/src/pages/index.astro", "It is off by default.", "")
    assert _rules(_findings(root), "experimental-labeled", "hard")


def test_bug_template_versions_flags_older_concrete_version(tmp_path):
    root = _tree(tmp_path)
    _replace(root, "app/.github/ISSUE_TEMPLATE/bug.yml", "v0.4.x", "v0.3.0.")
    found = _rules(_findings(root), "bug-template-version", "hard")
    assert any("v0.3.0" in f.message for f in found)


def test_bug_template_versions_ignores_four_part_version(tmp_path):
    root = _tree(tmp_path)
    _replace(root, "app/.github/ISSUE_TEMPLATE/bug.yml", "v0.4.x", "v0.3.0.1")
    assert not _rules(_findings(root), "bug-template-version")


def test_bug_template_versions_allows_generic_and_current_examples(tmp_path):
    root = _tree(tmp_path)
    _replace(root, "app/.github/ISSUE_TEMPLATE/bug.yml", "placeholder: v0.4.x", "placeholder: v0.4.3")
    assert not _rules(_findings(root), "bug-template-version")


def test_site_whats_new_release_flags_missing_release(tmp_path):
    root = _tree(tmp_path)
    _replace(root, "site/src/content/docs/docs/whats-new.md", "0.4.3", "0.4.2")
    assert _rules(_findings(root), "site-whats-new-release", "hard")


def test_site_whats_new_release_accepts_sentence_ending_period(tmp_path):
    root = _tree(tmp_path)
    _write(
        root,
        "site/src/content/docs/docs/whats-new.md",
        "# What's new\n\nRelease 0.4.3.\n\nUpgrading from 0.3.0: set OUTPUT_MODE=mux.\n",
    )
    assert not _rules(_findings(root), "site-whats-new-release")


def test_site_whats_new_release_rejects_four_part_version(tmp_path):
    root = _tree(tmp_path)
    _write(
        root,
        "site/src/content/docs/docs/whats-new.md",
        "# What's new\n\nRelease 0.4.3.1.\n\nUpgrading from 0.3.0: set OUTPUT_MODE=mux.\n",
    )
    assert _rules(_findings(root), "site-whats-new-release", "hard")


def test_site_facts_rule_flags_lost_line(tmp_path):
    root = _tree(tmp_path)
    _replace(root, "site/AGENTS.md", "latest released tag", "released tag")
    assert _rules(_findings(root), "site-facts-rule", "hard")


def test_env_example_current_flags_stale_comment_and_pin(tmp_path):
    root = _tree(tmp_path)
    _replace(
        root,
        "app/.env.example",
        "# video and the video is left untouched.",
        "# video and the video is left untouched. The mux stage rewrites episodes in place.\n# (e.g. v0.1.0-beta)",
    )
    found = _rules(_findings(root), "env-example-current", "warn")
    assert len(found) == 2


def test_upgrade_tellings_is_a_sunset_warning_not_a_hard_failure(tmp_path):
    root = _tree(tmp_path)
    _replace(root, "app/README.md", "## Upgrading from 0.3.0", "## Upgrading notes")
    found = _rules(_findings(root), "upgrade-tellings")
    assert found and all(f.severity == "warn" for f in found)
    assert any("sunset-dated" in f.message for f in found)
    assert not [f for f in _findings(root) if f.severity == "hard"]


def test_upgrade_tellings_flags_site_caution(tmp_path):
    root = _tree(tmp_path)
    _replace(root, "site/src/content/docs/docs/whats-new.md", "Upgrading from 0.3.0", "Upgrade notes")
    assert _rules(_findings(root), "upgrade-tellings", "warn")


def test_subtitle_count_drift_flags_mismatched_counts(tmp_path):
    root = _tree(tmp_path)
    _replace(root, "subtitles/README.md", "covers 18 shows", "covers 14 shows")
    assert _rules(_findings(root), "subtitle-count-drift", "warn")


def test_wiki_subtitles_honesty_flags_reviewed_claim(tmp_path):
    root = _tree(tmp_path)
    _replace(
        root,
        "app/docs/wiki/Home.md",
        "unreviewed machine output (see that repository's README)",
        "files for episodes that have had a human review pass",
    )
    found = _rules(_findings(root), "wiki-subtitles-honesty", "warn")
    assert any("Related repositories" in f.message for f in found)


def test_wiki_subtitles_honesty_flags_lost_banner(tmp_path):
    root = _tree(tmp_path)
    _replace(
        root,
        "subtitles/README.md",
        "machine output that has not completed human review.",
        "machine output ready for viewing.",
    )
    found = _rules(_findings(root), "wiki-subtitles-honesty", "warn")
    assert any("unreviewed banner" in f.message for f in found)


def test_wiki_option_checked_without_subtitles(tmp_path):
    root = _tree(tmp_path)
    _write(root, "wiki/Home.md", "# Home\n\nPin a release tag such as `v0.4.2`.\n")
    found = _findings(root, subtitles=False, wiki=str(root / "wiki"))
    assert any(f.rule == "version-pinned" and f.path == "wiki/Home.md" for f in found)
    _write(root, "wiki/Home.md", "# Home\n\nPin a release tag such as `v0.4.3`.\n")
    assert not _rules(_findings(root, subtitles=False, wiki=str(root / "wiki")), "version-pinned")


def test_wiki_option_missing_home_does_not_fall_back(tmp_path):
    root = _tree(tmp_path)
    (root / "wiki").mkdir()
    found = _findings(root, subtitles=True, wiki=str(root / "wiki"))
    assert any(f.rule == "version-pinned" and f.severity == "hard" and f.path == "wiki/Home.md" for f in found)
    assert any(f.rule == "wiki-subtitles-honesty" and f.severity == "warn" and f.path == "wiki/Home.md" for f in found)


def test_cli_wiki_without_subtitles_flags_stale_home(tmp_path):
    root = _tree(tmp_path)
    _write(root, "wiki/Home.md", "# Home\n\nPin a release tag such as `v0.4.2`.\n")
    result = _run_cli(root, "--wiki", str(root / "wiki"), with_subtitles=False)
    assert result.returncode == 1
    assert "[HARD] version-pinned: wiki/Home.md" in result.stdout


def test_cli_clean_json(tmp_path):
    result = _run_cli(_tree(tmp_path), "--json")
    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert data == {"hard": [], "warn": []}


def test_cli_hard_finding_exits_1(tmp_path):
    root = _tree(tmp_path)
    _replace(root, "site/src/content/docs/docs/whats-new.md", "0.4.3", "0.4.2")
    result = _run_cli(root)
    assert result.returncode == 1
    assert "[HARD] site-whats-new-release" in result.stdout


def test_cli_strict_fails_on_warnings_only(tmp_path):
    root = _tree(tmp_path)
    _replace(root, "app/README.md", "## Upgrading from 0.3.0", "## Upgrading notes")
    without = _run_cli(root)
    assert without.returncode == 0
    assert "[WARN] upgrade-tellings" in without.stdout
    with_strict = _run_cli(root, "--strict")
    assert with_strict.returncode == 1


def test_cli_wrong_version_fails_version_pinned(tmp_path):
    result = _run_cli(_tree(tmp_path), version="0.4.2")
    assert result.returncode == 1
    assert "[HARD] version-pinned" in result.stdout
