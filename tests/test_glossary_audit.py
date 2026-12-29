"""Unit tests for glossary_audit.py: report (and with --fix remove) junk names.

Ported from the SaxxyToo fork's tests/test_glossary_audit.py (P22 B): same
detector classes and the Frieren fixture shape, fitted to our flat layout and to
--fix writing atomically with a .bak via common.write_json_atomic.

No test here depends on the host word list: the ordinary-word set is pinned
explicitly, as test_common_word_guard does. No network: wiki titles come from
the caller or the on-disk cache the tests build.
"""

import json
import os

import pytest

import glossary
import glossary_audit as ga

ORDINARY = {
    "continental",
    "association",
    "magic",
    "kills",
    "northern",
    "imperial",
    "aura",
    "fern",
    "hero",
    "mana",
    "mage",
}


@pytest.fixture(autouse=True)
def pinned_wordlist(monkeypatch):
    monkeypatch.setattr(glossary, "_ORDINARY", set(ORDINARY))
    monkeypatch.setattr(glossary, "_ORDINARY_STATUS", "ok")


def gloss(**kw):
    base = {"show": "Frieren", "names": [], "flagged": {}, "hard_fixes": {}}
    base.update(kw)
    return base


# --- audit_gloss: the two detector classes ------------------------------------------


def test_a_flagged_junk_entry_is_reported_with_its_rule():
    g = gloss(names=["Continental", "Association"], flagged={"association": {"reason": "english-word"}})
    rep = ga.audit_gloss(g, ["Frieren", "Fern", "Continental Magic Association"])
    by_name = {e["name"]: e for e in rep["junk"]}
    assert by_name["Association"]["classes"] == ["flagged", "ordinary-word"]
    assert by_name["Association"]["flag"] == "english-word"
    assert by_name["Continental"]["classes"] == ["ordinary-word"]
    assert by_name["Continental"]["flag"] is None
    assert rep["junk_count"] == 2


def test_a_real_review_flag_is_not_junk():
    """respelling-needs-review says the term exists but is spelled wrong, and
    unseen-needs-evidence says it needs proof: the audit keeps its hands off both."""
    g = gloss(
        names=["Raftel", "Freeran"],
        flagged={"raftel": {"reason": "respelling-needs-review"}, "freeran": {"reason": "unseen-needs-evidence"}},
    )
    rep = ga.audit_gloss(g, ["Raftel", "Freeran"])
    assert rep["junk"] == []


def test_a_bare_string_flag_is_tolerated():
    g = gloss(names=["Association"], flagged={"association": "english-word"})
    rep = ga.audit_gloss(g, ["Frieren"])
    assert rep["junk_count"] == 1


@pytest.mark.parametrize("reason", ["english-word", "sentence-initial-only", "common-word", "below-floor", "no-match"])
def test_each_junk_flag_reason_reports(reason):
    g = gloss(names=["Northern"], flagged={"northern": {"reason": reason}})
    rep = ga.audit_gloss(g, ["Frieren"])
    assert [(e["name"], e["flag"]) for e in rep["junk"]] == [("Northern", reason)]


def test_an_exact_wiki_page_protects_an_ordinary_word():
    g = gloss(names=["Fern", "Hero"], flagged={"hero": {"reason": "common-word"}})
    rep = ga.audit_gloss(g, ["Fern", "Hero", "Frieren"])
    assert rep["junk"] == []


def test_a_lowercase_curated_entry_is_never_ordinary_word_junk():
    g = gloss(names=["mana", "mage"])
    rep = ga.audit_gloss(g, ["Frieren", "Fern"])
    assert rep["junk"] == []


def test_a_title_fragment_carries_the_title_as_evidence():
    g = gloss(names=["Continental"])
    rep = ga.audit_gloss(g, ["Frieren", "Continental Magic Association"])
    assert rep["junk"][0]["near_titles"] == ["Continental Magic Association"]


def test_near_titles_match_whole_words_and_cap_at_three():
    hits = ga.near_titles("Association", ["Continental Magic Association", "B Association", "C Association", "D Association"])
    assert hits and len(hits) <= 3
    assert ga.near_titles("Assoc", ["Continental Magic Association"]) == []


def test_near_titles_treats_digits_and_underscore_as_word_characters():
    assert ga.near_titles("Zorvax", ["Zorvax2", "Project_Zorvax"]) == []
    assert ga.near_titles("Zorvax", ["Zorvax the Bold"]) == ["Zorvax the Bold"]


def test_a_no_match_name_is_not_protected_by_an_alphanumeric_fragment():
    g = gloss(names=["Zorvax"], flagged={"zorvax": {"reason": "no-match"}})
    rep = ga.audit_gloss(g, ["Zorvax2", "Project_Zorvax"])
    assert [e["name"] for e in rep["junk"]] == ["Zorvax"]


def test_without_wiki_titles_junk_class_entries_are_unevaluated():
    g = gloss(names=["Continental"], flagged={"continental": {"reason": "english-word"}})
    rep = ga.audit_gloss(g, [])
    assert rep["junk"] == []
    assert len(rep["unevaluated"]) == 1
    assert rep["unevaluated"][0]["why"] == "no cached wiki titles"


# --- audit: files, cache, report shape -----------------------------------------------


def test_audit_reads_the_cache_by_show_key(tmp_path, monkeypatch):
    import time

    cache = tmp_path / "wiki_cache"
    cache.mkdir()
    (cache / "Frieren.json").write_text(
        json.dumps({"api": "https://x/api.php", "fetched_at": time.time(), "titles": ["Fern", "Frieren"]})
    )
    monkeypatch.setattr(ga.glossary_verify, "CACHE_DIR", str(cache))
    p = tmp_path / "Frieren.json"
    p.write_text(json.dumps(gloss(names=["Fern", "Hero"], flagged={"hero": "common-word"})))
    rep = ga.audit(str(p))
    assert rep["glossary"] == os.path.abspath(str(p))
    assert rep["titles"] == 2
    assert [e["name"] for e in rep["junk"]] == ["Hero"]


def test_audit_without_a_cache_marks_entries_unevaluated(tmp_path, monkeypatch):
    monkeypatch.setattr(ga.glossary_verify, "CACHE_DIR", str(tmp_path / "empty-cache"))
    p = tmp_path / "Show.json"
    p.write_text(json.dumps(gloss(names=["Continental"], flagged={"continental": "english-word"})))
    rep = ga.audit(str(p))
    assert rep["junk"] == []
    assert rep["unevaluated"][0]["name"] == "Continental"
    assert "no cached wiki titles" in rep["note"]


def test_audit_of_an_unreadable_file_reports_load_failed(tmp_path):
    rep = ga.audit(str(tmp_path / "missing.json"))
    assert rep["junk"] == [] and rep["note"].startswith("load-failed")


# --- fix: atomic, backed up, report-only by default -----------------------------------


def test_fix_preserves_pretty_printing_unicode_and_trailing_newline(tmp_path, monkeypatch):
    monkeypatch.setattr(ga.glossary_verify, "CACHE_DIR", str(tmp_path / "empty-cache"))
    p = tmp_path / "Show.json"
    doc = gloss(names=["Continental", "Frieren", "Jörmungandr"], flagged={"continental": "english-word"})
    p.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    rep = ga.fix(str(p), ["Frieren", "Jörmungandr", "Fern"])

    assert rep["cleanup"]["removed"] == 1
    expected = dict(doc)
    expected["names"] = ["Frieren", "Jörmungandr"]
    assert p.read_bytes() == (json.dumps(expected, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _write_cache(cache, name, api, fetched_at, titles):
    cache.mkdir(exist_ok=True)
    (cache / f"{name}.json").write_text(json.dumps({"api": api, "fetched_at": fetched_at, "titles": titles}))


def test_audit_ignores_a_cache_written_for_another_wiki(tmp_path, monkeypatch):
    import time

    cache = tmp_path / "wiki_cache"
    _write_cache(cache, "Frieren", "https://other.example/api.php", time.time(), ["Fern", "Frieren"])
    monkeypatch.setattr(ga.glossary_verify, "CACHE_DIR", str(cache))
    p = tmp_path / "Frieren.json"
    p.write_text(json.dumps(gloss(names=["Hero"], flagged={"hero": "common-word"}, wiki="https://x.example/api.php")))

    rep = ga.audit(str(p))

    assert rep["junk"] == [] and rep["titles"] == 0
    assert rep["unevaluated"][0]["name"] == "Hero"


def test_audit_ignores_an_expired_cache(tmp_path, monkeypatch):
    import time

    cache = tmp_path / "wiki_cache"
    stale = time.time() - ga.glossary_verify.WIKI_TTL - 1
    _write_cache(cache, "Frieren", "https://x.example/api.php", stale, ["Fern", "Frieren"])
    monkeypatch.setattr(ga.glossary_verify, "CACHE_DIR", str(cache))
    p = tmp_path / "Frieren.json"
    p.write_text(json.dumps(gloss(names=["Hero"], flagged={"hero": "common-word"}, wiki="https://x.example/api.php")))

    rep = ga.audit(str(p))

    assert rep["junk"] == [] and rep["titles"] == 0
    assert rep["unevaluated"][0]["name"] == "Hero"


def test_audit_uses_a_fresh_cache_for_the_glossary_wiki(tmp_path, monkeypatch):
    import time

    cache = tmp_path / "wiki_cache"
    _write_cache(cache, "Frieren", "https://x.example/api.php", time.time(), ["Fern", "Frieren"])
    monkeypatch.setattr(ga.glossary_verify, "CACHE_DIR", str(cache))
    p = tmp_path / "Frieren.json"
    p.write_text(json.dumps(gloss(names=["Hero"], flagged={"hero": "common-word"}, wiki="https://x.example/api.php")))

    rep = ga.audit(str(p))

    assert rep["titles"] == 2 and [e["name"] for e in rep["junk"]] == ["Hero"]


def test_fix_removes_reported_names_and_keeps_a_backup(tmp_path, monkeypatch):
    monkeypatch.setattr(ga.glossary_verify, "CACHE_DIR", str(tmp_path / "empty-cache"))
    p = tmp_path / "Show.json"
    p.write_text(json.dumps(gloss(names=["Continental", "Frieren"], flagged={"continental": "english-word"})))
    rep = ga.fix(str(p), ["Frieren", "Fern"])
    after = json.loads(p.read_text(encoding="utf-8"))
    assert after["names"] == ["Frieren"]
    assert rep["cleanup"]["removed"] == 1
    assert rep["cleanup"]["backup"] == str(p) + ".bak"
    assert json.loads(open(rep["cleanup"]["backup"], encoding="utf-8").read())["names"] == ["Continental", "Frieren"]


def test_fix_with_no_wiki_removes_nothing(tmp_path, monkeypatch):
    """Without cached titles the exact-title exemption cannot be applied, so --fix
    must not delete a name on a guess."""
    monkeypatch.setattr(ga.glossary_verify, "CACHE_DIR", str(tmp_path / "empty-cache"))
    p = tmp_path / "Show.json"
    p.write_text(json.dumps(gloss(names=["Continental"], flagged={"continental": "english-word"})))
    rep = ga.fix(str(p))
    assert rep["cleanup"]["removed"] == 0
    assert json.loads(p.read_text(encoding="utf-8"))["names"] == ["Continental"]


def test_report_leaves_the_file_untouched(tmp_path, monkeypatch):
    monkeypatch.setattr(ga.glossary_verify, "CACHE_DIR", str(tmp_path / "empty-cache"))
    p = tmp_path / "Show.json"
    p.write_text(json.dumps(gloss(names=["Continental"], flagged={"continental": "english-word"})))
    digest_before = p.read_bytes()
    ga.audit(str(p), ["Frieren"])
    assert p.read_bytes() == digest_before
    assert not os.path.exists(str(p) + ".bak")


# --- CLI ------------------------------------------------------------------------------


def write_titles(tmp_path, titles):
    p = tmp_path / "titles.json"
    p.write_text(json.dumps({"titles": titles}), encoding="utf-8")
    return str(p)


def write_gloss(path, doc):
    path.write_text(json.dumps(doc), encoding="utf-8")
    return str(path)


def test_cli_report_only_lists_junk_and_exits_1(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ga.glossary_verify, "CACHE_DIR", str(tmp_path / "empty-cache"))
    p = write_gloss(tmp_path / "Show.json", gloss(names=["Continental"], flagged={"continental": "english-word"}))
    with pytest.raises(SystemExit) as e:
        ga.main([p, "--titles", write_titles(tmp_path, ["Frieren"])])
    assert e.value.code == 1
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["junk_count"] == 1
    assert json.loads(open(p, encoding="utf-8").read())["names"] == ["Continental"]


def test_cli_fix_cleans_and_exits_0(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ga.glossary_verify, "CACHE_DIR", str(tmp_path / "empty-cache"))
    p = write_gloss(tmp_path / "Show.json", gloss(names=["Continental", "Frieren"], flagged={"continental": "english-word"}))
    with pytest.raises(SystemExit) as e:
        ga.main([p, "--titles", write_titles(tmp_path, ["Frieren"]), "--fix"])
    assert e.value.code == 0
    assert json.loads(open(p, encoding="utf-8").read())["names"] == ["Frieren"]


def test_cli_clean_file_exits_0(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ga.glossary_verify, "CACHE_DIR", str(tmp_path / "empty-cache"))
    p = write_gloss(tmp_path / "Show.json", gloss(names=["Frieren"]))
    with pytest.raises(SystemExit) as e:
        ga.main([p, "--titles", write_titles(tmp_path, ["Frieren"])])
    assert e.value.code == 0


def test_cli_unreadable_file_exits_2(tmp_path, capsys):
    with pytest.raises(SystemExit) as e:
        ga.main([str(tmp_path / "missing.json")])
    assert e.value.code == 2


def test_fix_takes_the_glossary_lock_and_writes_nothing_while_busy(tmp_path, monkeypatch):
    """#397: --fix is one locked read-audit-write; a busy glossary is not written from a stale read."""
    import glossary_lock

    monkeypatch.setenv("GLOSSARY_LOCK_WAIT_INTERACTIVE", "0")
    p = tmp_path / "Show.json"
    original = json.dumps(gloss(names=["Xalden", "Xbram"], flagged={"xalden": "common-word"}))
    p.write_text(original)
    with glossary_lock.locked(str(p), "verify") as held:
        assert held
        rep = ga.fix(str(p), ["Xbram", "Other"])
    assert rep["cleanup"]["removed"] == 0
    assert p.read_text() == original
    assert not os.path.exists(str(p) + ".bak")


def test_cli_fix_on_busy_glossary_exits_nonzero(tmp_path, monkeypatch, capsys):
    import glossary_lock

    monkeypatch.setenv("GLOSSARY_LOCK_WAIT_INTERACTIVE", "0")
    p = write_gloss(tmp_path / "Show.json", gloss(names=["Xalden"], flagged={"xalden": "common-word"}))
    with glossary_lock.locked(p, "verify") as held:
        assert held
        with pytest.raises(SystemExit) as e:
            ga.main([p, "--titles", write_titles(tmp_path, ["Other"]), "--fix"])
    assert e.value.code == 1
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["note"] == "glossary busy: audit skipped"
    assert out.get("busy") is True


def test_fix_keeps_numbered_backups_so_a_second_run_keeps_the_original(tmp_path):
    """#397: two --fix runs must not overwrite the only backup of the original file."""
    p = tmp_path / "Show.json"
    original = json.dumps(gloss(names=["Xalden", "Xbram"], flagged={"xalden": "common-word", "xbram": "common-word"}))
    p.write_text(original)
    first = ga.fix(str(p), ["Xbram"])  # Xbram is an exact wiki title here, so only Xalden is removed
    assert first["cleanup"]["removed"] == 1 and first["cleanup"]["backup"] == str(p) + ".bak"
    second = ga.fix(str(p), ["Other"])  # now Xbram is no longer protected
    assert second["cleanup"]["removed"] == 1 and second["cleanup"]["backup"] == str(p) + ".bak.1"
    before_second = json.dumps(gloss(names=["Xbram"], flagged={"xalden": "common-word", "xbram": "common-word"}))
    assert json.loads(open(str(p) + ".bak.1", encoding="utf-8").read())["names"] == ["Xbram"]
    assert json.loads(open(str(p) + ".bak", encoding="utf-8").read())["names"] == ["Xalden", "Xbram"]
    assert before_second  # keep the fixture explicit


def test_a_no_match_name_that_is_a_whole_word_of_a_wiki_title_is_protected():
    """#397 decision: no-match stays suspicious, but a name the wiki titles in full (Zorvax in "Zorvax the Bold") stays."""
    g = gloss(names=["Zorvax"], flagged={"zorvax": {"reason": "no-match"}})
    rep = ga.audit_gloss(g, ["Zorvax the Bold", "Other"])
    assert rep["junk"] == []


def test_an_ordinary_word_with_a_no_match_flag_is_still_reported():
    """C2: the no-match whole-word protection must not shield the ordinary-word class."""
    g = gloss(names=["Northern"], flagged={"northern": {"reason": "no-match"}})
    rep = ga.audit_gloss(g, ["Northern Kingdom", "Other"])
    assert [e["name"] for e in rep["junk"]] == ["Northern"]


def test_mixed_junk_flags_are_not_protected_by_a_case_variant_no_match():
    """C2: a no-match flag merged from a case variant must not shield an english-word flag."""
    g = gloss(
        names=["Continental"],
        flagged={"Continental": {"reason": "english-word"}, "continental": {"reason": "no-match"}},
    )
    rep = ga.audit_gloss(g, ["Continental Magic Association", "Other"])
    assert [e["name"] for e in rep["junk"]] == ["Continental"]


def test_a_common_word_flag_is_not_shielded_by_a_case_variant_no_match():
    """C2: any other junk flag reason keeps the exact-title rule alone."""
    g = gloss(
        names=["Xalden"],
        flagged={"Xalden": {"reason": "common-word"}, "xalden": {"reason": "no-match"}},
    )
    rep = ga.audit_gloss(g, ["Xalden the Bold", "Other"])
    assert [e["name"] for e in rep["junk"]] == ["Xalden"]


def test_fix_help_mentions_numbered_backups(capsys):
    """C4: --fix creates .bak, .bak.1, ... rather than overwriting a single .bak."""
    with pytest.raises(SystemExit):
        ga.main(["--help"])
    out = " ".join(capsys.readouterr().out.split())
    assert "numbered backups" in out
