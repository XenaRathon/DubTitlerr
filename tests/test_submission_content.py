"""What the submission job does to a repository tree (tools/submission_content.py, #223, #224): strangers' bytes
become files in the shared subtitle and glossary repositories, or a refusal. Invented shows and dialogue."""

import json
import lzma
import shutil
import time
from pathlib import Path

import pytest

import community_glossary
import contribution_checks as cc
import glossary
import review_record as rr
from tools import export_subtitles
from tools import submission_content as sc

SHOW, SEASON, TITLE = "Maple Harbor Chronicles", "Season 01", "Maple Harbor Chronicles - S01E01"
KEY = f"{SHOW}/{SEASON}/{TITLE}"
CARDS = [(1000 + 8000 * n, 3000 + 8000 * n, f"The ferry leaves from pier {n}.") for n in range(7)]
CARDS.append((56000, 58000, "Bring the lantern."))


def lines(cards=CARDS):
    return [{"start_ms": a, "end_ms": b, "text": t} for a, b, t in cards]


def changed(cards, **texts):
    """`cards` with the text of line `l<index>` replaced."""
    out = list(cards)
    for name, text in texts.items():
        index = int(name[1:])
        out[index] = (out[index][0], out[index][1], text)
    return out


def payload(cards=CARDS, **over):
    base = {"episode_key": KEY, "rights_confirmed": True, "duration_seconds": 60.0, "base_sha256": None, "lines": lines(cards)}
    base.update(over)
    return base


def body(kind, content, **over):
    envelope = {"schema": 1, "kind": kind, "app_version": "0.6.0", "rights_text_version": 1, "payload": content}
    envelope.update(over)
    return json.dumps(envelope).encode("utf-8")


def tree(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def entries(root: Path, show=SHOW) -> list:
    return json.loads((root / "manifest" / f"{show}.json").read_text(encoding="utf-8"))


def refused(call, *args) -> set:
    with pytest.raises(sc.Refused) as exc:
        call(*args)
    assert exc.value.reasons
    return {reason.split(":")[0] for reason in exc.value.reasons}


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "subs"
    root.mkdir()
    return root


def publish(repo, cards=CARDS, **over):
    base = entries(repo)[0]["sha256"] if (repo / "manifest" / f"{SHOW}.json").exists() else None
    return sc.apply_lines(repo, payload(cards, base_sha256=base, **over))


def published_state(repo):
    """What the next run reads back, as contribution_checks wants it."""
    entry = entries(repo)[0]
    base = repo / "subtitles" / SHOW / SEASON
    files = {"ass": None, "srt": None}
    if entry["files"]["srt"]:
        files["srt"] = (base / f"{TITLE}.srt").read_bytes()
    if entry["files"]["ass"]:
        files["ass"] = lzma.decompress((base / f"{TITLE}.ass.xz").read_bytes())
    return {"entry": entry, "record": (base / f"{TITLE}.review.json").read_bytes(), "files": files}


# --- the envelope -------------------------------------------------------------------------


def test_parse_returns_kind_and_payload():
    assert sc.parse(body("lines", payload())) == ("lines", payload())


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"\xff\xfe",
        b"[1]",
        b'{"schema":1,"schema":1}',
        b'{"schema": NaN}',
        b'{"a":' * 100000 + b"1" + b"}" * 100000,
        b'{"schema": ' + b"9" * 10000 + b"}",
        body("lines", payload(), schema=2),
        body("lines", payload(), schema=True),
        body("lines", payload(), extra=1),
        body("lines", "not an object"),
        body(["lines"], payload()),
    ],
)
def test_malformed_envelope_is_refused(data):
    refused(sc.parse, data)


def test_review_kind_is_refused_until_it_has_checks():
    assert refused(sc.parse, body("review", {})) == {"unsupported_kind"}


def test_oversize_body_is_refused():
    assert refused(sc.parse, b"{" + b" " * sc.MAX_BODY_BYTES + b"}") == {"too_large"}


# --- lines ---------------------------------------------------------------------------------


def test_accepted_new_episode_is_written_with_record_and_manifest(repo):
    change = publish(repo)
    assert change.new_show
    entry = entries(repo)[0]
    assert (entry["show"], entry["season"], entry["episode_title"]) == (SHOW, SEASON, TITLE)
    assert entry["origin"] == "contributed" and entry["status"] == "unreviewed" and entry["source"] is None
    assert entry["files"]["srt"]["path"] == f"subtitles/{KEY}.srt"
    assert "Bring the lantern." in (repo / entry["files"]["srt"]["path"]).read_text()
    assert entry["review"]["path"] == f"subtitles/{KEY}.review.json"


def test_what_was_written_verifies_as_published(repo):
    """The publisher's manifest format and the checks agree: the same lines again are `unchanged`."""
    publish(repo)
    state = published_state(repo)
    verdict = cc.check_contribution(payload(base_sha256=state["entry"]["sha256"]), state)
    assert [r.code for r in verdict.reasons] == ["unchanged"]


def test_refused_by_a_check_writes_nothing(repo):
    assert "markup" in refused(sc.apply_lines, repo, payload(changed(CARDS, l0="<b>loud</b>")))
    assert tree(repo) == {}


@pytest.mark.parametrize(
    "key",
    [
        "../evil/Season 01/x",
        "show/../x",
        "/etc/passwd/x",
        "show/Season 01/..",
        "show\\Season 01\\x",
        ".git/hooks/post-checkout",
        "git~1/Season 01/x",
        "show/GIT~1/x",
        "show/.git/x",
        "show/Season 01/.hidden",
        f"show/Season 01/{'é' * 150}",
        f"{'a' * 250}/Season 01/x",
        "show/Season 01",
        "show/Season 01/x\x00",
        "show/Season 01/x\ud800",
        None,
        7,
    ],
)
def test_hostile_episode_key_is_refused_and_writes_nothing(repo, key):
    assert "bad_episode_key" in refused(sc.apply_lines, repo, payload(episode_key=key))
    assert tree(repo) == {}
    assert sorted(p.name for p in repo.parent.iterdir()) == ["subs"]


def test_a_symlinked_show_directory_is_not_written_through(repo, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (repo / "subtitles").mkdir()
    (repo / "subtitles" / SHOW).symlink_to(outside)
    with pytest.raises((sc.Refused, sc.RepoError)):
        sc.apply_lines(repo, payload())
    assert list(outside.iterdir()) == []


@pytest.mark.parametrize(
    "key",
    [f"{SHOW.upper()}/{SEASON}/{TITLE}", f"{SHOW}/season 01/{TITLE}", f"{SHOW}/{SEASON}/{TITLE.lower()}"],
)
def test_a_name_that_differs_only_in_case_is_refused(repo, key):
    publish(repo)
    before = tree(repo)
    assert refused(sc.apply_lines, repo, payload(episode_key=key)) == {"name_mismatch"}
    assert tree(repo) == before


def test_files_without_a_manifest_entry_are_not_overwritten(repo):
    path = repo / "subtitles" / f"{KEY}.srt"
    path.parent.mkdir(parents=True)
    path.write_text("someone's work")
    assert refused(sc.apply_lines, repo, payload()) == {"unlisted_files"}
    assert path.read_text() == "someone's work"


@pytest.mark.parametrize("content", ["not json", "{}", '[{"no": "title"}]'])
def test_a_damaged_manifest_stops_instead_of_reading_as_empty(repo, content):
    (repo / "manifest").mkdir()
    (repo / "manifest" / f"{SHOW}.json").write_text(content)
    with pytest.raises(sc.RepoError):
        sc.apply_lines(repo, payload())
    assert tree(repo) == {f"manifest/{SHOW}.json": content.encode()}


def test_a_blocklisted_episode_is_refused(repo):
    (repo / "blocklist.json").write_text(json.dumps([KEY.upper()]))
    assert refused(sc.apply_lines, repo, payload()) == {"removed"}


def test_a_damaged_blocklist_stops(repo):
    (repo / "blocklist.json").write_text("{")
    with pytest.raises(sc.RepoError):
        sc.apply_lines(repo, payload())


# --- the more-corrected rule ------------------------------------------------------------------


def test_a_correction_replaces_an_uncorrected_file_and_is_counted(repo):
    publish(repo)
    change = publish(repo, changed(CARDS, l1="The ferry leaves from the north pier."))
    assert not change.new_show
    assert "north pier" in (repo / "subtitles" / f"{KEY}.srt").read_text()
    assert len(entries(repo)[0]["corrections"]["lines"]) == 1
    assert len(entries(repo)) == 1


def test_as_many_corrected_lines_keeps_the_published_file(repo):
    """Undoing one earlier correction while making another is a tie, not a gain."""
    publish(repo)
    two = changed(CARDS, l1="Corrected one.", l2="Corrected two.")
    publish(repo, two)
    before = tree(repo)
    swapped = changed(two, l1=CARDS[1][2], l3="Corrected three.")
    with pytest.raises(sc.Refused) as exc:
        publish(repo, swapped)
    assert [r.split(":")[0] for r in exc.value.reasons] == ["not_more_corrected"]
    assert tree(repo) == before


def test_more_corrected_lines_wins_and_earlier_ones_still_count(repo):
    publish(repo)
    publish(repo, changed(CARDS, l1="Corrected one."))
    publish(repo, changed(CARDS, l1="Corrected one.", l2="Corrected two."))
    assert len(entries(repo)[0]["corrections"]["lines"]) == 2


def test_checked_lines_count_toward_the_published_file(repo):
    publish(repo)
    entry = entries(repo)[0]
    path = repo / entry["review"]["path"]
    record = rr.load_record(path.read_bytes())
    record = rr.set_checked(record, [line["id"] for line in record["lines"][:2]])
    data, pointer = export_subtitles._record_file(KEY, record)
    path.write_bytes(data)
    entry.update(review=pointer, status="partially_reviewed")
    export_subtitles.write_manifest(str(repo / "manifest" / f"{SHOW}.json"), [entry])
    # One new correction: 2 checked + 1 corrected beats 2 checked.
    publish(repo, changed(CARDS, l4="Corrected."))
    assert entries(repo)[0]["status"] == "partially_reviewed"


def test_a_correction_keeps_the_entry_source(repo):
    publish(repo)
    entry = dict(entries(repo)[0], source="123:456.0")
    export_subtitles.write_manifest(str(repo / "manifest" / f"{SHOW}.json"), [entry])
    publish(repo, changed(CARDS, l1="Corrected."))
    assert entries(repo)[0]["source"] == "123:456.0"


def test_a_correction_to_a_merged_ass_keeps_its_signs(repo):
    publish(repo)
    head = (
        "[Script Info]\nScriptType: v4.00+\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize\n"
        "Style: Dubtitles,Arial,48\nStyle: Sign,Arial,48\n\n[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        "Dialogue: 1,0:00:00.50,0:00:59.00,Sign,,0,0,0,,HARBOR OFFICE\n"
    )
    rows = [f"Dialogue: 0,0:00:{a / 1000:05.2f},0:00:{b / 1000:05.2f},Dubtitles,,0,0,0,,{t}" for a, b, t in CARDS]
    ass = (head + "\n".join(rows) + "\n").encode()
    base = repo / "subtitles" / SHOW / SEASON
    (base / f"{TITLE}.ass.xz").write_bytes(export_subtitles.compress_ass(ass))
    srt = (base / f"{TITLE}.srt").read_bytes()
    record = rr.new_record(
        KEY,
        export_subtitles._subtitle_hashes(ass, srt),
        [dict(zip(("start_ms", "end_ms", "text"), c, strict=True)) for c in CARDS],
    )
    data, pointer = export_subtitles._record_file(KEY, record)
    (base / f"{TITLE}.review.json").write_bytes(data)
    entry = entries(repo)[0]
    entry.update(review=pointer, sha256=export_subtitles.content_hash(ass.decode(), srt.decode()))
    entry["files"]["ass"] = {
        "path": f"subtitles/{KEY}.ass.xz",
        "sha256": export_subtitles._sha256_bytes(export_subtitles.compress_ass(ass)),
        "uncompressed_sha256": export_subtitles._sha256_bytes(ass),
    }
    export_subtitles.write_manifest(str(repo / "manifest" / f"{SHOW}.json"), [entry])

    publish(repo, changed(CARDS, l1="Corrected."))
    written = published_state(repo)["files"]["ass"].decode()
    assert "HARBOR OFFICE" in written and "Corrected." in written


# --- glossaries ------------------------------------------------------------------------------

SHOW_FILE = "Maple Harbor (2024) {tvdb-1}.json"


def word_list(monkeypatch, path):
    """Point the ordinary-word rule at `path` for one test."""
    monkeypatch.setattr(glossary, "WORDLIST_PATH", str(path))
    monkeypatch.setattr(glossary, "_ORDINARY", None)
    monkeypatch.setattr(glossary, "_ORDINARY_STATUS", None)


@pytest.fixture
def glossaries(tmp_path, monkeypatch):
    words = tmp_path / "words"
    words.write_text("lantern\n")
    word_list(monkeypatch, words)
    root = tmp_path / "gloss"
    (root / "scripts").mkdir(parents=True)
    for name in ("check_glossaries.py", "build_index.py"):
        shutil.copy(Path(__file__).parent / "fixtures" / "glossary_repo" / name, root / "scripts" / name)
    (root / "index.json").write_text("stale")
    (root / SHOW_FILE).write_text(json.dumps({"show": "Maple Harbor", "names": ["Vell"], "_curated": True}, indent=2) + "\n")
    return root


def glossary_payload(names, filename=SHOW_FILE, **extra):
    return {"rights_confirmed": True, "show_file": filename, "glossary": {"show": "Maple Harbor", "names": names, **extra}}


def test_glossary_names_are_added_and_ordinary_words_dropped_from_the_new_ones(glossaries):
    change = sc.apply_glossary(glossaries, glossary_payload(["Quorra", "lantern"]))
    doc = json.loads((glossaries / SHOW_FILE).read_text())
    assert doc["names"] == ["Vell", "Quorra"] and doc["_curated"] is True
    assert "lantern" in " ".join(change.notes)
    assert (glossaries / "index.json").read_text() == "indexed\n"


def test_a_new_show_glossary_is_created(glossaries):
    name = "Tin Orchard (2025) {tvdb-2}.json"
    change = sc.apply_glossary(glossaries, glossary_payload(["Quorra"], filename=name))
    assert change.new_show and json.loads((glossaries / name).read_text())["names"] == ["Quorra"]


def test_glossary_with_nothing_new_is_refused(glossaries):
    before = tree(glossaries)
    assert refused(sc.apply_glossary, glossaries, glossary_payload(["vell", "lantern"])) == {
        "nothing_new",
        "ordinary words not added",
    }
    assert tree(glossaries) == before


@pytest.mark.parametrize(
    "filename",
    ["../x.json", "a/b.json", ".x.json", "-x.json", "index.json", "x.txt", "é" * 150 + ".json", "x\n.json", "x\ud800.json", 3],
)
def test_hostile_glossary_filename_is_refused(glossaries, filename):
    before = tree(glossaries)
    assert refused(sc.apply_glossary, glossaries, glossary_payload(["Quorra"], filename=filename)) == {"bad_filename"}
    assert tree(glossaries) == before


@pytest.mark.parametrize(
    "content",
    [
        glossary_payload(["Quorra"], verified=["lantern"]),
        glossary_payload(["Quorra"], wiki="http://127.0.0.1/api.php"),
        glossary_payload(["x" * 70000]),
        {"rights_confirmed": False, "show_file": SHOW_FILE, "glossary": {"names": ["Quorra"]}},
        {"rights_confirmed": True, "show_file": SHOW_FILE, "glossary": []},
        {"rights_confirmed": True, "show_file": SHOW_FILE},
    ],
)
def test_invalid_glossary_is_refused(glossaries, content):
    before = tree(glossaries)
    refused(sc.apply_glossary, glossaries, content)
    assert tree(glossaries) == before


def test_glossary_the_repository_check_rejects_is_refused(glossaries):
    refused_names = glossary_payload(["REPOREJECT"])
    assert refused(sc.apply_glossary, glossaries, refused_names) == {"glossary_check"}


def test_a_repository_that_already_fails_its_check_stops(glossaries):
    (glossaries / "Bad.json").write_text("REPOREJECT")
    with pytest.raises(sc.RepoError):
        sc.apply_glossary(glossaries, glossary_payload(["Quorra"]))


def test_repository_scripts_never_see_the_job_secrets(glossaries, monkeypatch):
    monkeypatch.setenv("SUBMIT_GITHUB_TOKEN", "made-up")
    (glossaries / "scripts" / "build_index.py").write_text(
        "import os, pathlib\n"
        "assert not any(n.startswith(('SUBMIT_', 'DISCORD_')) for n in os.environ)\n"
        "pathlib.Path(__file__).parents[1].joinpath('index.json').write_text('indexed\\n')\n"
    )
    sc.apply_glossary(glossaries, glossary_payload(["Quorra"]))


def test_without_the_word_list_no_glossary_is_merged(glossaries, monkeypatch, tmp_path):
    word_list(monkeypatch, tmp_path / "absent")
    before = tree(glossaries)
    with pytest.raises(sc.RepoError):
        sc.apply_glossary(glossaries, glossary_payload(["Quorra"]))
    assert tree(glossaries) == before


# --- takedown ----------------------------------------------------------------------------------


def test_takedown_removes_files_record_entry_and_blocks_the_episode(repo):
    publish(repo)
    change = sc.apply_takedown(repo, KEY)
    assert change.changed
    assert sorted(tree(repo)) == ["blocklist.json", f"manifest/{SHOW}.json"]
    assert entries(repo) == []
    assert refused(sc.apply_lines, repo, payload()) == {"removed"}


def test_takedown_again_changes_nothing(repo):
    publish(repo)
    sc.apply_takedown(repo, KEY)
    before = tree(repo)
    assert not sc.apply_takedown(repo, KEY).changed
    assert tree(repo) == before


def test_takedown_of_a_hostile_key_is_refused(repo):
    assert refused(sc.apply_takedown, repo, "../x/y") == {"bad_episode_key"}


# --- contributed ordinary words (#230) ---------------------------------------------------------


def publish_glossary(root, **keys):
    (root / SHOW_FILE).write_text(json.dumps({"show": "Maple Harbor", "names": ["Vell"], **keys}, indent=2) + "\n")


def test_a_name_the_published_glossary_has_verified_is_added_though_it_is_an_ordinary_word(glossaries):
    publish_glossary(glossaries, verified=["Lantern"])
    change = sc.apply_glossary(glossaries, glossary_payload(["Lantern"]))
    assert json.loads((glossaries / SHOW_FILE).read_text())["names"] == ["Vell", "Lantern"]
    assert change.notes == ()


def test_the_job_drops_the_names_the_clean_tool_would(glossaries, tmp_path):
    words = tmp_path / "more"
    words.write_text("lantern\ncastle\n")
    glossary.WORDLIST_PATH, glossary._ORDINARY = str(words), None  # restored by the fixture's monkeypatch
    offered = ["lantern", "Castle", "Lantern Hill", "Quorra"]
    publish_glossary(glossaries, verified=["castle"])
    cleaned, _removed = community_glossary.clean_glossary({"names": offered, "verified": ["castle"]})
    sc.apply_glossary(glossaries, glossary_payload(offered))
    assert json.loads((glossaries / SHOW_FILE).read_text())["names"] == ["Vell", *cleaned["names"]]


def test_a_refusal_keeps_every_dropped_word_however_long_the_list(glossaries, tmp_path):
    many = ["".join(("zz", "abcdefghij"[n // 10], "abcdefghij"[n % 10], "word")) for n in range(80)]
    words = tmp_path / "many"
    words.write_text("\n".join(many))
    glossary.WORDLIST_PATH, glossary._ORDINARY = str(words), None  # restored by the fixture's monkeypatch
    with pytest.raises(sc.Refused) as exc:
        sc.apply_glossary(glossaries, glossary_payload(many))
    (note,) = exc.value.notes
    assert all(word in note for word in many) and "word list" in note and "verified" in note


def test_a_glossary_the_repository_rejects_still_says_which_words_were_dropped(glossaries):
    with pytest.raises(sc.Refused) as exc:
        sc.apply_glossary(glossaries, glossary_payload(["REPOREJECT", "lantern"]))
    assert "lantern" in " ".join(exc.value.notes)


# --- removals count as corrections ----------------------------------------------------------


def without(cards, *indexes):
    return [card for n, card in enumerate(cards) if n not in indexes]


# Dense enough that dropping half of it still passes the absolute floors (coverage, lines per minute).
DENSE = [(1000 + 2000 * n, 2500 + 2000 * n, f"Crate {n} goes to the boat.") for n in range(30)]


def test_a_contribution_that_only_removes_a_line_is_accepted(repo):
    publish(repo)
    publish(repo, without(CARDS, 2))
    assert "pier 2." not in (repo / "subtitles" / f"{KEY}.srt").read_text()
    assert len(entries(repo)[0]["corrections"]["removed"]) == 1


@pytest.mark.parametrize("shift", [0, 10], ids=["exact", "retimed"])
def test_putting_a_removed_line_back_is_refused(repo, shift):
    publish(repo)
    publish(repo, without(CARDS, 2))
    start, end, text = CARDS[2]
    back = [*CARDS[:2], (start + shift, end, text), *CARDS[3:]]
    assert refused(publish, repo, back) == {"not_more_corrected"}


def test_an_edit_is_not_also_counted_as_a_removal(repo):
    publish(repo)
    publish(repo, changed(CARDS, l1="Corrected."))
    assert entries(repo)[0]["corrections"]["removed"] == []


def test_deleting_a_line_another_contribution_corrected_does_not_count(repo):
    publish(repo)
    publish(repo, changed(CARDS, l1="Corrected."))
    assert refused(publish, repo, without(changed(CARDS, l1="Corrected."), 1)) == {"not_more_corrected"}


def test_an_entry_from_before_removals_still_loads(repo):
    publish(repo)
    publish(repo, changed(CARDS, l1="Corrected."))
    entry = entries(repo)[0]
    del entry["corrections"]["removed"]
    export_subtitles.write_manifest(str(repo / "manifest" / f"{SHOW}.json"), [entry])
    publish(repo, without(changed(CARDS, l1="Corrected."), 3))
    assert len(entries(repo)[0]["corrections"]["removed"]) == 1


@pytest.mark.parametrize("damage", [5, [["x"]], [[1, 2, 3, 4]]])
def test_unreadable_removals_stop(repo, damage):
    publish(repo)
    entry = entries(repo)[0]
    entry["corrections"]["removed"] = damage
    export_subtitles.write_manifest(str(repo / "manifest" / f"{SHOW}.json"), [entry])
    with pytest.raises(sc.RepoError):
        publish(repo, without(CARDS, 2))


def test_a_mass_deletion_is_refused(repo):
    publish(repo, DENSE)
    before = tree(repo)
    half = without(DENSE, *range(1, 29, 2))
    assert refused(publish, repo, half) == {"mass_removal"}
    assert refused(publish, repo, changed(half, l0="Edited.")) == {"mass_removal"}
    assert tree(repo) == before


def test_repeated_small_deletions_cannot_add_up_to_a_mass_deletion(repo):
    publish(repo, DENSE)
    publish(repo, without(DENSE, 1, 3, 5))
    publish(repo, without(DENSE, 1, 3, 5, 7, 9, 11))  # 6 of 30: the limit
    assert refused(publish, repo, without(DENSE, 1, 3, 5, 7, 9, 11, 13)) == {"mass_removal"}


# --- attacks on the cap and the score -------------------------------------------------------


def dots(indexes, length=500, at=0):
    """A placeholder cue of `length` ms at the start of each `DENSE` line of `indexes`, shifted by `at`."""
    return [(DENSE[n][0] + at, DENSE[n][0] + at + length, ".") for n in indexes]


def gap_cues(count, text):
    """`count` 20 ms cues in the gaps between `DENSE` lines."""
    return [(2510 + 2000 * (n % 29) + 40 * (n // 29), 2530 + 2000 * (n % 29) + 40 * (n // 29), text) for n in range(count)]


@pytest.mark.parametrize("text", [".", "x"])
def test_placeholder_cues_cannot_hide_a_mass_deletion(repo, text):
    publish(repo, DENSE)
    cards = sorted(DENSE[20:] + gap_cues(80, text))
    assert refused(publish, repo, cards) == {"mass_removal"}


def test_padding_the_file_first_does_not_raise_the_allowance(repo):
    publish(repo, DENSE)
    padded = changed(DENSE, l29="Corrected.") + gap_cues(80, "x")
    publish(repo, sorted(padded))
    assert refused(publish, repo, sorted(padded[10:])) == {"mass_removal"}


@pytest.mark.parametrize("length", [20, 1500], ids=["tiny", "full-length"])
def test_placeholders_in_place_of_lines_are_removals(repo, length):
    publish(repo, DENSE)
    odd = range(1, 30, 2)
    assert refused(publish, repo, sorted(without(DENSE, *odd) + dots(odd, length))) == {"mass_removal"}


@pytest.mark.parametrize("text, length", [(".", 20), ("x", 200)])
def test_filling_removed_slots_does_not_reset_the_allowance(repo, text, length):
    publish(repo, DENSE)
    publish(repo, without(DENSE, *range(6)))
    fill = [(DENSE[n][0], DENSE[n][0] + length, text) for n in range(6)]
    assert refused(publish, repo, sorted(without(DENSE, *range(12)) + fill)) == {"mass_removal"}


@pytest.mark.parametrize("edit", [False, True], ids=["same-text", "edited"])
def test_stretching_lines_over_removed_ones_is_still_removal(repo, edit):
    publish(repo, DENSE)
    stretched = [(DENSE[n][0], DENSE[n + 2][1], DENSE[n][2] + (" Now." if edit else "")) for n in range(0, 30, 3)]
    assert refused(publish, repo, stretched) == {"mass_removal"}


def test_repeated_merges_cannot_erode_the_file(repo):
    publish(repo, DENSE)
    cards = list(DENSE)
    for n in range(6):
        cards[n : n + 2] = [(cards[n][0], cards[n + 1][1], f"Merged {n}.")]
    publish(repo, cards)
    assert refused(publish, repo, without(changed(cards, l20="Edited."), 10)) == {"mass_removal"}


def test_dropping_corrected_lines_counts_towards_the_allowance(repo):
    publish(repo, DENSE)
    corrected = changed(DENSE, **{f"l{n}": f"Barrel {n}." for n in range(6)})
    publish(repo, corrected)
    edits = {f"l{n}": f"Sack {n}." for n in range(8)}
    publish(repo, changed(without(corrected, *range(6)), **edits))
    more = changed(without(corrected, *range(7)), **{f"l{n}": f"Bale {n}." for n in range(10)})
    assert refused(publish, repo, more) == {"mass_removal"}


def restored_late(*, also_drop=None, also_edit=False):
    start, end, text = CARDS[2]
    cards = [*CARDS[:2], (start + 1, end, text), *CARDS[3:]]
    if also_edit:
        cards = changed(cards, l0="The ferry is late.")
    return without(cards, also_drop) if also_drop is not None else cards


@pytest.mark.parametrize("extra", [{"also_edit": True}, {"also_drop": 3}])
def test_a_removed_line_put_back_one_millisecond_late_earns_nothing(repo, extra):
    publish(repo)
    publish(repo, without(CARDS, 2))
    assert refused(publish, repo, restored_late(**extra)) == {"not_more_corrected"}


def test_retiming_by_a_millisecond_corrects_nothing(repo):
    publish(repo)
    assert refused(publish, repo, [(a + 1, b, t) for a, b, t in CARDS]) == {"not_more_corrected"}


def test_a_replaced_line_put_back_a_millisecond_late_earns_nothing(repo):
    publish(repo)
    publish(repo, changed(CARDS, l2="Corrected."))
    assert refused(publish, repo, restored_late(also_edit=True)) == {"not_more_corrected"}


def test_adding_and_then_removing_tiny_cues_earns_nothing(repo):
    publish(repo, DENSE)
    padded = sorted(changed(DENSE, l29="Corrected.") + gap_cues(5, "x"))
    publish(repo, padded)
    assert refused(publish, repo, changed(DENSE, l29="Corrected.")) == {"not_more_corrected"}


def test_a_split_is_accepted(repo):
    publish(repo, DENSE)
    start, end, _text = DENSE[4]
    publish(repo, [*DENSE[:4], (start, start + 700, "Crate four."), (start + 750, end, "To the boat."), *DENSE[5:]])
    assert entries(repo)[0]["corrections"]["removed"] == []


def test_a_merge_is_accepted(repo):
    publish(repo, DENSE)
    merged = (DENSE[4][0], DENSE[5][1], "Crates four and five go to the boat.")
    publish(repo, [*DENSE[:4], merged, *DENSE[6:]])
    assert entries(repo)[0]["corrections"]["removed"] == []


def test_a_whole_file_shift_is_accepted(repo):
    publish(repo, DENSE, duration_seconds=64.0)
    publish(repo, [(a + 1000, b + 1000, t) for a, b, t in DENSE], duration_seconds=64.0)
    assert entries(repo)[0]["corrections"]["removed"] == []


@pytest.mark.parametrize("damage", ["30", True, [1]])
def test_an_unreadable_baseline_stops(repo, damage):
    publish(repo, DENSE)
    entry = entries(repo)[0]
    entry["corrections"]["baseline"] = damage
    export_subtitles.write_manifest(str(repo / "manifest" / f"{SHOW}.json"), [entry])
    with pytest.raises(sc.RepoError):
        publish(repo, without(DENSE, 2))


def stretch_round(cards, starts):
    """Stretch each line of `starts` over its neighbour, and pad the count with a 200 ms cue in a gap."""
    cards = sorted(cards)
    for start in starts:
        n = next(i for i, card in enumerate(cards) if card[0] == start)
        cards[n : n + 2] = [(cards[n][0], cards[n + 1][1], cards[n][2])]
    return sorted(cards + [(start - 300, start - 100, "x") for start in starts])


def test_stretching_and_padding_in_rounds_cannot_erode_the_file(repo):
    publish(repo, DENSE, duration_seconds=64.0)
    first = stretch_round(DENSE, [DENSE[n][0] for n in range(1, 13, 2)])
    publish(repo, first, duration_seconds=64.0)
    second = stretch_round(first, [DENSE[n][0] for n in range(13, 25, 2)])
    assert refused(publish, repo, changed(second, l0="Edited.")) == {"mass_removal"}


def test_short_same_text_cues_do_not_bring_removed_lines_back(repo):
    publish(repo, DENSE)
    publish(repo, without(DENSE, *range(6)))
    stubs = [(DENSE[n][0], DENSE[n][0] + 200, DENSE[n][2]) for n in range(6)]
    cards = changed(without(DENSE, *range(12)), l0="Edited.")
    assert refused(publish, repo, stubs + cards) == {"mass_removal"}


@pytest.mark.parametrize("pieces", [1, 2])
def test_putting_part_of_a_removed_line_back_earns_nothing(repo, pieces):
    publish(repo)
    publish(repo, without(CARDS, 2))
    start = CARDS[2][0]
    back = [(start + 950 * n, start + 950 * n + 900, f"Pier two, part {n}.") for n in range(pieces)]
    assert refused(publish, repo, [*CARDS[:2], *back, *CARDS[3:]]) == {"not_more_corrected"}


def test_tiny_cues_cannot_stand_for_a_line(repo):
    publish(repo)
    start = CARDS[2][0]
    tiny = [(start + 20 * n, start + 20 * n + 20, "x") for n in range(75)]
    publish(repo, [*CARDS[:2], *tiny, *CARDS[3:]])
    corrections = entries(repo)[0]["corrections"]
    assert corrections["lines"] == [] and len(corrections["removed"]) == 1


def test_a_removed_slot_filled_with_a_full_line_is_no_longer_gone(repo):
    publish(repo, DENSE)
    publish(repo, without(DENSE, *range(6)))
    refill = [(DENSE[n][0], DENSE[n][1], f"Barrel {n}.") for n in range(6)]
    cards = changed(without(DENSE, *range(12)), **{f"l{n}": f"Sack {n}." for n in range(8)})
    publish(repo, refill + cards)
    corrections = entries(repo)[0]["corrections"]
    assert len(corrections["removed"]) + len(corrections["dropped"]) == 6


def test_thousands_of_identical_lines_are_matched_quickly():
    """A stranger chooses the text: matching must not grow with the square of the lines."""
    digest = rr.text_sha256("x")
    old = [
        {"id": f"o{n}", "start_ms": 100 * n, "end_ms": 100 * n + 50, "text_sha256": digest, "checked": False} for n in range(4500)
    ]
    new = [{**line, "id": f"n{n}", "start_ms": line["start_ms"] + 1, "end_ms": line["end_ms"] + 1} for n, line in enumerate(old)]
    entry = {"corrections": {"lines": [], "replaced": [[line["start_ms"], line["end_ms"], digest] for line in old]}}
    began = time.process_time()
    sc._check_mass_removal(entry, old, new, {digest})
    sc._corrections(entry, old, new, {digest})
    assert time.process_time() - began < 5


def test_shrinking_lines_step_by_step_cannot_uncount_them(repo):
    publish(repo, DENSE)
    cards = DENSE
    for length, edited in ((750, "l20"), (375, "l21")):
        cards = [*[(start, start + length, text) for start, _end, text in cards[:12]], *cards[12:]]
        cards = changed(cards, **{edited: "Edited."})
        publish(repo, cards)
    shrunk = [(start, start + 188, text) for start, _end, text in cards[:12]]
    padding = [(DENSE[n][0] + 1600, DENSE[n][0] + 1800, "x") for n in range(12)]
    assert refused(publish, repo, sorted([*shrunk, *cards[12:], *padding])) == {"mass_removal"}


def test_thousands_of_replaced_lines_of_one_text_are_searched_quickly():
    digest = rr.text_sha256("x")
    gone = [[1000 * n, 1000 * n + 200, digest] for n in range(4500)]
    old = [{"id": "o", "start_ms": 0, "end_ms": 200, "text_sha256": rr.text_sha256("Vell"), "checked": False}]
    new = [
        {"id": f"n{n}", "start_ms": 1000 * n + 500, "end_ms": 1000 * n + 700, "text_sha256": digest, "checked": False}
        for n in range(4500)
    ]
    entry = {"corrections": {"lines": [], "replaced": gone}}
    began = time.process_time()
    sc._corrections(entry, old, new, {digest})
    assert time.process_time() - began < 1
