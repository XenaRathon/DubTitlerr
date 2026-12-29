import json

import pytest

import glossary_acquire as ga


def test_normalize_title_strips_disambiguator_and_subpage():
    assert ga.normalize_title("Misty (anime)") == "Misty"
    assert ga.normalize_title("Ash Ketchum/Sun & Moon") == "Ash Ketchum"
    assert ga.normalize_title("Satoshi (PMZ)") == "Satoshi"
    assert ga.normalize_title("Shirahoshi") == "Shirahoshi"


def test_reduce_form_drops_spacing_and_punctuation():
    assert ga.reduce_form("Van der Decken") == "vanderdecken"
    assert ga.reduce_form("Kin" + chr(0x2019) + "emon") == "kinemon"
    assert ga.reduce_form("Kin" + chr(0x27) + "emon") == "kinemon"
    assert ga.reduce_form("Portgas D. Ace") == "portgasd.ace"


@pytest.mark.parametrize(
    "k,n,expected",
    [
        (56, 58, 0.883),  # Shirahoshi vs Syrahose -- applies
        (21, 37, 0.409),  # Smoker vs Smokey -- legitimate nickname, must NOT apply
        (8, 29, 0.147),  # Decken vs Deccan -- correct form is the minority, flagged
        (5, 6, 0.436),  # thin evidence clears 5:1 but must NOT apply
        (0, 12, 0.0),  # canonical never seen -- handled by the escape clause, not here
    ],
)
def test_wilson_lower_matches_spec_values(k, n, expected):
    assert ga.wilson_lower(k, n) == pytest.approx(expected, abs=0.001)


def test_wilson_lower_of_empty_cluster_is_zero():
    assert ga.wilson_lower(0, 0) == 0.0


def _write_conf(tmp_path, name, texts):
    p = tmp_path / f"{name}.dubtitles.conf.json"
    p.write_text(json.dumps([{"start": i, "end": i + 1, "text": t} for i, t in enumerate(texts)]))
    return p


def test_harvest_counts_capitalised_tokens_and_tracks_midsentence(tmp_path):
    _write_conf(tmp_path, "Ep01", ["I saw Shirahoshi today.", "Shirahoshi ran away."])
    counts, mid, n = ga.harvest(str(tmp_path))
    assert n == 1
    assert counts["Shirahoshi"] == 2
    assert "Shirahoshi" in mid  # mid-sentence in the first line


def test_harvest_falls_back_to_srt_when_conf_is_gone(tmp_path):
    (tmp_path / "Ep02.eng.dubtitles.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nWe fought Vergo here.\n\n")
    counts, mid, n = ga.harvest(str(tmp_path))
    assert n == 1
    assert counts["Vergo"] == 1


def test_harvest_prefers_conf_over_srt_for_the_same_episode(tmp_path):
    _write_conf(tmp_path, "Ep03", ["Caesar laughed."])
    (tmp_path / "Ep03.eng.dubtitles.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nMonet laughed.\n\n")
    counts, _mid, n = ga.harvest(str(tmp_path))
    assert n == 1
    assert counts.get("Caesar") == 1 and "Monet" not in counts


@pytest.mark.parametrize(
    "variant,canonical",
    [
        ("Warlords", "Seven Warlords of the Sea"),
        ("Vander", "Van der Decken"),
        ("Hoshi", "Shirahoshi"),
        ("Ace", "Portgas D. Ace"),
    ],
)
def test_is_expansion_rejects_growing_a_token_into_a_phrase(variant, canonical):
    assert ga.is_expansion(variant, canonical) is True


@pytest.mark.parametrize(
    "variant,canonical",
    [
        ("Syrahose", "Shirahoshi"),
        ("Deccan", "Decken"),
        ("Brooke", "Brook"),
        ("Kinemon", "Kin'emon"),
        ("Vanderdecken", "Van der Decken"),
    ],
)
def test_is_expansion_allows_genuine_respellings(variant, canonical):
    assert ga.is_expansion(variant, canonical) is False


def test_similarity_floor_admits_every_true_pair():
    for a, b in [
        ("Syrahose", "Shirahoshi"),
        ("Deccan", "Decken"),
        ("Hirohoshi", "Shirahoshi"),
        ("Brooke", "Brook"),
        ("Kinemon", "Kin'emon"),
        ("Momonoske", "Momonosuke"),
    ]:
        assert ga.similarity(a, b) >= ga.MIN_SIM, f"{a}/{b} would be dropped"


def test_similarity_rejects_unrelated_names():
    assert ga.similarity("Robin", "Brook") < ga.MIN_SIM
    assert ga.similarity("Monet", "Momonosuke") < ga.MIN_SIM


def _best_title(token, titles):
    index = ga._title_index(titles)
    return ga._best_title_indexed(token, index, ga._word_index(index))


def test_best_title_picks_the_closest_normalised_title():
    titles = ["Shirahoshi", "Hody Jones", "Neptune (character)", "Van der Decken"]
    name, score = _best_title("Syrahose", titles)
    assert name == "Shirahoshi" and score >= ga.MIN_SIM


def test_best_title_strips_the_disambiguator_from_what_it_returns():
    name, _score = _best_title("Neptune", ["Neptune (character)"])
    assert name == "Neptune"


def test_best_title_returns_empty_when_nothing_is_close():
    name, score = _best_title("Surrender", ["Shirahoshi", "Hody Jones"])
    assert name == "" and score == 0.0


def test_title_index_drops_titles_whose_reduced_form_is_empty():
    # "-" reduces to "" (reduce_form strips hyphens): such a title can never win (similarity
    # returns 0.0 for it, below MIN_SIM), so the index drops it -- fewer entries, same result.
    titles = ["-", "Shirahoshi"]
    index = ga._title_index(titles)
    assert [n for n, *_ in index] == ["Shirahoshi"]
    name, score = ga._best_title_indexed("Syrahose", index)
    assert name == "Shirahoshi" and score >= ga.MIN_SIM


def test_title_index_collapses_duplicate_normalised_titles():
    # Two disambiguated articles for the same name normalise identically; every extra
    # occurrence would score identically to the first, so only one entry is kept.
    titles = ["Neptune (character)", "Neptune (anime)", "Shirahoshi"]
    index = ga._title_index(titles)
    assert [n for n, *_ in index] == ["Neptune", "Shirahoshi"]
    assert ga._best_title_indexed("Surrender", index) == ("", 0.0)


def test_decide_applies_a_lopsided_mishearing():
    d = ga.decide("Syrahose", 2, "Shirahoshi", 56, 0.755, True)
    assert d["verdict"] == "apply" and d["bound"] == pytest.approx(0.883, abs=0.001)


def test_decide_applies_when_the_canonical_never_appears():
    # Whisper said 'Kinemon' 12x and 'Kin'emon' never. Wilson is 0.0; the escape clause carries it.
    # 0.90 is stale as a *score* now that canonical-unseen has a similarity bar (this pair's
    # real similarity() is 1.000, see test_decide_still_applies_a_reduced_form_match_with_no_
    # competing_evidence) -- but 'Kinemon'/'Kin'emon' are reduce_form-equal, so this still
    # applies via the orthographic half of the bar regardless of the (unrealistic) 0.90 passed.
    d = ga.decide("Kinemon", 12, "Kin'emon", 0, 0.90, True)
    assert d["verdict"] == "apply" and d["reason"] == "canonical-unseen"


# --- 2026-08-19 dry-run reproduction: canonical-unseen corrupted 11 correctly-spelled names
# (Zoro, Doflamingo, Momonosuke, Akainu, Aokiji, Wano, Traffy, Toshiki, Kung, Gotta -- plus a
# below-floor case) because "canonical never appears" was read as evidence on its own. It
# isn't: with no competing evidence, the only safe fix is one that isn't really a phonetic
# claim (an apostrophe, spacing, a doubled letter) -- ACQUIRE_UNSEEN_SIM draws that line.
# Scores below are ga.similarity()'s real output for each pair (see task notes), not guesses.


def test_decide_flags_a_phonetic_leap_with_no_competing_evidence():
    # 'Akainu' (a main-cast admiral, spelled correctly) scored 0.858 against 'Akisu' (an
    # obscure, unrelated wiki article) with canonical_count 0 in the real dry run. The old
    # escape clause applied this and would have corrupted every future 'Akainu' in the dub.
    d = ga.decide("Akainu", 16, "Akisu", 0, 0.858, True)
    assert d["verdict"] == "flag" and d["reason"] == "unseen-needs-evidence" and d["bound"] == 0.0


@pytest.mark.parametrize(
    "variant,canonical,score",
    [
        ("Zoro", "Zoryu", 0.868),
        ("Doflamingo", "Domino", 0.893),
        ("Momonosuke", "Momoo", 0.900),
        ("Aokiji", "Akibi", 0.840),
        ("Wano", "Wany", 0.903),
        ("Traffy", "Troff", 0.878),
        ("Toshiki", "Shiki", 0.905),
        ("Kung", "Kuni", 0.883),
        ("Gotta", "Gotti", 0.940),
    ],
)
def test_decide_holds_every_real_corruption_from_the_2026_08_19_dry_run(variant, canonical, score):
    d = ga.decide(variant, 16, canonical, 0, score, True)
    assert d["verdict"] == "flag" and d["reason"] == "unseen-needs-evidence"


def test_decide_still_applies_a_near_respelling_with_no_competing_evidence():
    # Brooke -> Brook, 0.987: NOT reduce_form-equal (a genuinely added letter), but close
    # enough that UNSEEN_SIM's score half of the bar admits it. This is the case the bar is
    # calibrated to still let through, not just the trivially-orthographic ones.
    d = ga.decide("Brooke", 14, "Brook", 0, 0.987, True)
    assert d["verdict"] == "apply" and d["reason"] == "canonical-unseen"


def test_decide_still_applies_a_reduced_form_match_with_no_competing_evidence():
    d = ga.decide("Vanderdecken", 9, "Van der Decken", 0, ga.similarity("Vanderdecken", "Van der Decken"), True)
    assert d["verdict"] == "apply" and d["reason"] == "canonical-unseen"


def test_decide_flags_a_legitimate_nickname():
    d = ga.decide("Smokey", 16, "Smoker", 21, 0.933, True)
    assert d["verdict"] == "flag" and d["reason"] == "share-too-close"


def test_decide_flags_when_the_correct_form_is_the_minority():
    # Deccan 21 vs Decken 8 -- motivates the spec but is NOT auto-fixable; same shape as Smokey.
    d = ga.decide("Deccan", 21, "Decken", 8, 0.844, True)
    assert d["verdict"] == "flag" and d["reason"] == "share-too-close"


def test_decide_marks_a_short_form_of_a_title_as_known():
    d = ga.decide("Yuji", 40, "Yuji Itadori", 0, 0.80, True)
    assert d["verdict"] == "known" and d["reason"] == "short-form"


def test_decide_marks_a_phrase_component_as_known_too():
    # Same relationship as Yuji/Yuji Itadori -- leave the dialogue alone either way.
    d = ga.decide("Warlords", 10, "Seven Warlords of the Sea", 0, 0.80, True)
    assert d["verdict"] == "known" and d["reason"] == "short-form"


def test_decide_flags_below_the_frequency_floor():
    d = ga.decide("Vergo", 2, "Vergo", 0, 1.0, True)
    assert d["verdict"] == "flag" and d["reason"] == "below-floor"


def test_decide_flags_a_token_never_seen_mid_sentence():
    d = ga.decide("Surrender", 22, "Surrender", 0, 1.0, False)
    assert d["verdict"] == "flag" and d["reason"] == "sentence-initial-only"


def test_decide_is_a_noop_when_variant_already_equals_canonical():
    d = ga.decide("Shirahoshi", 56, "Shirahoshi", 56, 1.0, True)
    assert d["verdict"] == "flag" and d["reason"] == "already-canonical"


def test_propose_emits_one_proposal_per_variant_with_the_canonical_count(monkeypatch):
    monkeypatch.setattr(ga.glossary, "is_english", lambda w: False)
    titles = ["Shirahoshi", "Hody Jones"]
    counts = {"Shirahoshi": 56, "Syrahose": 2, "Hirohoshi": 1, "Hody": 9}
    mid = {"Shirahoshi", "Syrahose", "Hirohoshi", "Hody"}
    props = ga.propose(counts, mid, titles)
    by_variant = {p["variant"]: p for p in props}
    assert by_variant["Syrahose"]["canonical"] == "Shirahoshi"
    assert by_variant["Syrahose"]["canonical_count"] == 56
    assert by_variant["Syrahose"]["verdict"] == "apply"
    # Hirohoshi (1) + Shirahoshi (56) clears the floor as a cluster, and Wilson(56, 57)
    # clears dominance -- amended from the brief, whose test predates the cluster-total floor.
    assert by_variant["Hirohoshi"]["verdict"] == "apply"
    assert by_variant["Hirohoshi"]["reason"] == "dominant"


def test_resolve_tokens_does_not_prefilter_below_floor_variants(monkeypatch):
    # Perf refactor pin: R6's floor gate is on variant_count + canonical_count, not
    # variant_count alone, so _resolve_tokens must still resolve a token whose OWN count
    # (1) is below MIN_COUNT -- dropping it early would silently turn this cluster's
    # "apply"/"dominant" verdict into a wrongly-skipped "below-floor" one.
    monkeypatch.setattr(ga.glossary, "is_english", lambda w: False)
    titles = ["Shirahoshi", "Hody Jones"]
    counts = {"Shirahoshi": 56, "Syrahose": 2, "Hirohoshi": 1, "Hody": 9}
    resolved = ga._resolve_tokens(counts, titles)
    assert resolved["Hirohoshi"][0] == "Shirahoshi" and resolved["Hirohoshi"][1] >= ga.MIN_SIM
    assert "Syrahose" in resolved


def test_propose_and_unmatched_agree_whether_resolved_is_shared_or_recomputed(monkeypatch):
    # Perf refactor pin: acquire() now computes _resolve_tokens() once and passes it to
    # both propose() and unmatched(); the shared-resolved call must produce exactly what
    # each function's own from-scratch (resolved=None) call would have.
    monkeypatch.setattr(ga.glossary, "is_english", lambda w: False)
    titles = ["Shirahoshi", "Hody Jones"]
    counts = {"Shirahoshi": 56, "Syrahose": 2, "Hirohoshi": 1, "Hody": 9, "Maybe": 20}
    mid = {"Shirahoshi", "Syrahose", "Hirohoshi", "Hody", "Maybe"}
    resolved = ga._resolve_tokens(counts, titles)
    assert ga.propose(counts, mid, titles, resolved=resolved) == ga.propose(counts, mid, titles)
    assert ga.unmatched(counts, mid, titles, resolved=resolved) == ga.unmatched(counts, mid, titles)
    assert ga.unmatched(counts, mid, titles) == ["Maybe"]  # never resolves -> tier B


def test_propose_ignores_tokens_that_match_no_title():
    props = ga.propose({"Surrender": 22, "Maybe": 20}, {"Surrender", "Maybe"}, ["Shirahoshi"])
    assert props == []


# --- Fix 2 (2026-08-19 dry run): a correctly-spelled given name is a WHOLE WORD of its own
# full-name wiki title ('Zoro' of 'Roronoa Zoro'), which a plain highest-similarity
# pick was losing to a short, unrelated, phonetically-closer decoy article -- exactly the
# five real corruptions below (see test_decide_holds_every_real_corruption... for the other
# five, which Fix 1's similarity bar catches instead since they have no containing title).


@pytest.mark.parametrize(
    "variant,titles,decoy",
    [
        ("Zoro", ["Roronoa Zoro", "Zoryu"], "Zoryu"),
        ("Doflamingo", ["Donquixote Doflamingo", "Domino"], "Domino"),
        ("Momonosuke", ["Kouzuki Momonosuke", "Momoo"], "Momoo"),
        ("Wano", ["Wano Country", "Wany"], "Wany"),
        ("Kung", ["Kung Fu Point", "Kuni"], "Kuni"),
    ],
)
def test_propose_prefers_a_containing_title_over_a_closer_fuzzy_decoy(monkeypatch, variant, titles, decoy):
    # Confirmed against the unindexed fuzzy path (no word_index) that each decoy really is
    # the higher-scoring pick pre-fix: Zoro/Zoryu 0.868, Doflamingo/Domino 0.893,
    # Momonosuke/Momoo 0.900, Wano/Wany 0.903, Kung/Kuni 0.883 -- all above MIN_SIM, all
    # picked over the correct containing title by the old highest-score-wins rule.
    monkeypatch.setattr(ga.glossary, "is_english", lambda w: False)
    props = ga.propose({variant: 20}, {variant}, titles)
    assert len(props) == 1
    p = props[0]
    assert p["canonical"] != decoy
    assert p["verdict"] == "known" and p["reason"] == "short-form"


def test_best_title_prefers_a_whole_word_containing_title_over_the_fuzzy_winner():
    name, score = _best_title("Zoro", ["Roronoa Zoro", "Zoryu"])
    assert name == "Roronoa Zoro" and score == 1.0


def test_word_index_does_not_override_a_genuine_respelling():
    # 'Vargo' is not a whole word of anything here -- Fix 2 must not touch a real tier-C
    # fix; it should still resolve through the ordinary fuzzy path untouched.
    name, score = _best_title("Vargo", ["Vergo", "Roronoa Zoro"])
    assert name == "Vergo" and score == pytest.approx(ga.similarity("Vargo", "Vergo"))


def test_propose_flags_an_ordinary_english_word(monkeypatch):
    monkeypatch.setattr(ga.glossary, "is_english", lambda w: w == "name")
    props = ga.propose({"Name": 9, "Nami": 50}, {"Name", "Nami"}, ["Nami"])
    by = {p["variant"]: p for p in props}
    assert by["Name"]["verdict"] == "flag"
    assert by["Name"]["reason"] == "english-word"
    assert by["Name"]["bound"] == 0.0


def test_apply_proposals_writes_hard_fixes_and_provenance():
    gloss = {"show": "One Pace", "names": ["Luffy"], "hard_fixes": {"zolo": "Zoro"}}
    props = [
        {
            "variant": "Syrahose",
            "canonical": "Shirahoshi",
            "variant_count": 2,
            "canonical_count": 56,
            "score": 0.755,
            "verdict": "apply",
            "reason": "dominant",
            "bound": 0.883,
        }
    ]
    g = ga.apply_proposals(gloss, props, run_id="run1")
    assert g["hard_fixes"]["Syrahose"] == "Shirahoshi"
    assert g["hard_fixes"]["zolo"] == "Zoro"  # curated entries preserved
    assert g["acquired"]["Syrahose"]["canonical"] == "Shirahoshi"
    assert g["acquired"]["Syrahose"]["run"] == "run1"
    assert gloss.get("acquired") is None  # input not mutated


def test_apply_proposals_tags_episodes_keyed_on_canonical():
    gloss = {"show": "One Pace"}
    props = [
        {
            "variant": "Dothamingo",
            "canonical": "Doflamingo",
            "variant_count": 3,
            "canonical_count": 0,
            "score": 0.9,
            "verdict": "apply",
            "reason": "canonical-unseen",
            "bound": 0.0,
            "contributing_stems": {"/a/S31E01", "/a/S31E02"},
        }
    ]
    g = ga.apply_proposals(
        gloss,
        props,
        run_id="run1",
        episode_keys_by_stem={"/a/S31E01": "S31E01", "/a/S31E02": "S31E02"},
    )
    assert g["episode_tags"]["doflamingo"] == ["S31E01", "S31E02"]
    assert "dothamingo" not in g.get("episode_tags", {})  # keyed on canonical, not variant


def test_apply_proposals_without_episode_keys_writes_no_episode_tags():
    gloss = {"show": "One Pace"}
    props = [
        {
            "variant": "Dothamingo",
            "canonical": "Doflamingo",
            "variant_count": 3,
            "canonical_count": 0,
            "score": 0.9,
            "verdict": "apply",
            "reason": "canonical-unseen",
            "bound": 0.0,
            "contributing_stems": {"/a/S31E01"},
        }
    ]
    g = ga.apply_proposals(gloss, props, run_id="run1")  # episode_keys_by_stem omitted
    assert "episode_tags" not in g


def test_apply_proposals_records_flagged_with_its_reason():
    props = [
        {
            "variant": "Smokey",
            "canonical": "Smoker",
            "variant_count": 16,
            "canonical_count": 21,
            "score": 0.933,
            "verdict": "flag",
            "reason": "share-too-close",
            "bound": 0.409,
        }
    ]
    g = ga.apply_proposals({"show": "One Pace"}, props, run_id="run1")
    assert "Smokey" not in g.get("hard_fixes", {})
    assert g["flagged"]["Smokey"]["reason"] == "share-too-close"
    assert g["flagged"]["Smokey"]["canonical"] == "Smoker"


def test_apply_proposals_records_known_and_never_flags_it():
    props = [
        {
            "variant": "Yuji",
            "canonical": "Yuji Itadori",
            "variant_count": 40,
            "canonical_count": 0,
            "score": 0.8,
            "verdict": "known",
            "reason": "short-form",
            "bound": 0.0,
        }
    ]
    g = ga.apply_proposals({"show": "JJK"}, props, run_id="run1")
    assert g["known"] == ["Yuji"]
    assert "Yuji" not in g.get("flagged", {})
    assert "Yuji" not in g.get("hard_fixes", {})


def test_apply_proposals_never_adds_acquired_names_to_the_initial_prompt():
    gloss = {"show": "One Pace", "names": ["Luffy"], "initial_prompt": "Spell names correctly: Luffy."}
    props = [
        {
            "variant": "Syrahose",
            "canonical": "Shirahoshi",
            "variant_count": 2,
            "canonical_count": 56,
            "score": 0.755,
            "verdict": "apply",
            "reason": "dominant",
            "bound": 0.883,
        }
    ]
    g = ga.apply_proposals(gloss, props, run_id="run1")
    assert "Shirahoshi" not in g["initial_prompt"]
    assert "Shirahoshi" not in g["names"]


def test_revert_removes_only_acquired_entries():
    gloss = {
        "hard_fixes": {"zolo": "Zoro", "Syrahose": "Shirahoshi"},
        "acquired": {"Syrahose": {"canonical": "Shirahoshi", "run": "run1"}},
    }
    g = ga.revert(gloss)
    assert g["hard_fixes"] == {"zolo": "Zoro"}
    assert g.get("acquired", {}) == {}


def test_revert_can_target_a_single_run():
    gloss = {
        "hard_fixes": {"a": "A", "b": "B"},
        "acquired": {"a": {"canonical": "A", "run": "run1"}, "b": {"canonical": "B", "run": "run2"}},
    }
    g = ga.revert(gloss, run_id="run1")
    assert g["hard_fixes"] == {"b": "B"}
    assert list(g["acquired"]) == ["b"]


def test_revert_leaves_a_hard_fix_a_human_has_since_changed():
    gloss = {"hard_fixes": {"Syrahose": "SomethingElse"}, "acquired": {"Syrahose": {"canonical": "Shirahoshi", "run": "run1"}}}
    g = ga.revert(gloss)
    assert g["hard_fixes"]["Syrahose"] == "SomethingElse"


def test_acquire_is_a_noop_when_the_wiki_cannot_be_resolved(tmp_path, monkeypatch):
    gp = tmp_path / "One Pace.json"
    gp.write_text(json.dumps({"show": "One Pace"}))
    # harvest-first short-circuit means resolve_wiki is only reached once there is
    # something to score -- give it a token so this test actually exercises that call.
    _write_conf(tmp_path, "Ep01", ["I saw Shirahoshi today."] * 5)
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda *a, **k: None)
    rep = ga.acquire(str(gp), str(tmp_path), apply=True)
    assert rep["note"] == "wiki unresolved"
    assert json.loads(gp.read_text()) == {"show": "One Pace"}


def test_acquire_skips_the_wiki_entirely_when_nothing_was_harvested(tmp_path, monkeypatch):
    gp = tmp_path / "One Pace.json"
    gp.write_text(json.dumps({"show": "One Pace"}))
    called = []
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda *a, **k: called.append(1) or "https://x/api.php")
    rep = ga.acquire(str(gp), str(tmp_path), apply=True)
    assert rep["note"] == "nothing harvested"
    assert called == []


def test_acquire_dry_run_does_not_write(tmp_path, monkeypatch):
    gp = tmp_path / "One Pace.json"
    # D3: `Shirahoshi` must already be settled from an independent source, or Syrahose is a
    # NEW transcript term and the source gate sends it to review however dominant it is.
    gp.write_text(json.dumps({"show": "One Pace", "names": ["Shirahoshi"]}))
    # NOTE: brief's literal fixture (Syrahose x60 vs Shirahoshi x20) makes the VARIANT
    # dominate the CANONICAL, which R3 (dominance) correctly flags rather than applies --
    # verified against decide()/wilson_lower directly. Swapped to mirror the 56-vs-2 case
    # from test_wilson_lower_matches_spec_values / test_propose_emits_one_proposal_..., which
    # is the shape the design doc's dominance rule actually applies on. See task-10-report.md.
    _write_conf(tmp_path, "Ep01", ["I saw Shirahoshi today."] * 56 + ["I fear Syrahose."] * 2)
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda *a, **k: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda *a, **k: ["Shirahoshi"])
    rep = ga.acquire(str(gp), str(tmp_path), apply=False)
    assert rep["applied"] == 1
    assert json.loads(gp.read_text()) == {"show": "One Pace", "names": ["Shirahoshi"]}  # untouched


def test_acquire_never_escalates_a_gate_failure_to_the_llm(tmp_path, monkeypatch):
    calls = []
    gp = tmp_path / "One Pace.json"
    gp.write_text(json.dumps({"show": "One Pace"}))
    _write_conf(
        tmp_path,
        "Ep01",
        [
            "Hey Smokey.",
            "Smokey again.",
            "Smokey thrice.",
            "Smoker is here.",
            "Smoker again.",
            "Smoker thrice.",
            "Smoker once more.",
        ]
        * 6,
    )
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda *a, **k: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda *a, **k: ["Smoker"])
    monkeypatch.setattr(
        ga.glossary_verify,
        "adjudicate",
        lambda *a, **k: calls.append(a) or {"canonical": "", "confidence": "none", "dub_note": ""},
    )
    rep = ga.acquire(str(gp), str(tmp_path), apply=True)
    assert rep["applied"] == 0
    assert calls == []  # matched a title then failed R3 -> flagged, never adjudicated


def test_a_dry_run_and_an_apply_run_propose_the_same_terms(tmp_path, monkeypatch):
    """The regression this todo exists to close: an earlier acquire_cache cached the
    pipeline's FINAL verdict per token and folded a hit into `settled`, which skipped the
    token everywhere downstream. Measured 2026-08-29: two byte-identical dry runs over One
    Pace reported `proposed 641` then `proposed 0` -- the second run's cache silently
    suppressed everything the first had just computed, including flag verdicts that would
    never have reached the human review queue. A dry run must never change what a later run
    (dry or --apply) sees."""
    gp = tmp_path / "One Pace.json"
    gp.write_text(json.dumps({"show": "One Pace"}))
    _write_conf(
        tmp_path,
        "Ep01",
        [
            "Hey Smokey.",
            "Smokey again.",
            "Smokey thrice.",
            "Smoker is here.",
            "Smoker again.",
            "Smoker thrice.",
            "Smoker once more.",
        ]
        * 6,
    )
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda *a, **k: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda *a, **k: ["Smoker"])

    first = ga.acquire(str(gp), str(tmp_path), apply=False)
    second = ga.acquire(str(gp), str(tmp_path), apply=False)
    assert first["proposed"] == second["proposed"] and first["proposed"] > 0
    assert first["flagged"] == second["flagged"] > 0
    flagged_terms = lambda rep: {p["variant"] for p in rep["proposals"] if p["verdict"] == "flag"}  # noqa: E731
    assert flagged_terms(first) == flagged_terms(second)

    applied = ga.acquire(str(gp), str(tmp_path), apply=True)
    assert applied["proposed"] == first["proposed"]


def test_escalate_reuses_a_cached_adjudication_instead_of_calling_the_llm_again(monkeypatch):
    """acquire_cache exists because escalate()'s LLM call was 71% of the stage's measured
    runtime (371 calls at ~1.3s each on One Pace). Caching the ADJUDICATION -- not the
    proposal's final verdict -- is what lets a second run skip the call while still
    reaching propose()/source_gate() in full for every token; see acquire_cache's module
    docstring."""
    calls = []
    monkeypatch.setattr(
        ga, "adjudicate_merge", lambda v, c, cv, cc, s: calls.append(v) or {"same_entity": True, "confidence": "high"}
    )
    props = [
        {
            "variant": "Deccan",
            "canonical": "Decken",
            "variant_count": 21,
            "canonical_count": 8,
            "score": 0.844,
            "verdict": "flag",
            "reason": "share-too-close",
            "bound": 0.147,
        }
    ]
    ctx = {"Deccan": ["after Deccan."], "Decken": ["Van Der Decken."]}
    cache = {}
    first = ga.escalate(props, ctx, "One Pace", cache=cache)
    second = ga.escalate(props, ctx, "One Pace", cache=cache)
    assert calls == ["Deccan"]  # the LLM was asked once, not twice
    assert first[0]["verdict"] == second[0]["verdict"] == "apply"


def test_escalate_caches_by_the_pair_not_either_side_alone(monkeypatch):
    """The same variant escalated against a different canonical is a different question and
    must still reach the LLM."""
    calls = []
    monkeypatch.setattr(
        ga,
        "adjudicate_merge",
        lambda v, c, cv, cc, s: calls.append((v, c)) or {"same_entity": True, "confidence": "high"},
    )
    ctx = {"Deccan": [], "Decken": [], "Deckard": []}
    cache = {}
    ga.escalate(
        [{"variant": "Deccan", "canonical": "Decken", "verdict": "flag", "reason": "share-too-close"}],
        ctx,
        "One Pace",
        cache=cache,
    )
    ga.escalate(
        [{"variant": "Deccan", "canonical": "Deckard", "verdict": "flag", "reason": "share-too-close"}],
        ctx,
        "One Pace",
        cache=cache,
    )
    assert calls == [("Deccan", "Decken"), ("Deccan", "Deckard")]


def test_acquire_reports_titles_failure_without_raising(tmp_path, monkeypatch):
    gp = tmp_path / "One Pace.json"
    orig = json.dumps({"show": "One Pace"})
    gp.write_text(orig)
    _write_conf(tmp_path, "Ep01", ["I saw Shirahoshi today."] * 56 + ["I fear Syrahose."] * 2)
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda *a, **k: "https://x/api.php")

    def boom(*a, **k):
        raise RuntimeError("wiki down")

    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", boom)
    rep = ga.acquire(str(gp), str(tmp_path), apply=True)
    assert rep["note"].startswith("titles-failed")
    assert gp.read_text() == orig


def test_acquire_write_failure_leaves_original_glossary_intact(tmp_path, monkeypatch):
    gp = tmp_path / "One Pace.json"
    orig = json.dumps({"show": "One Pace"})
    gp.write_text(orig)
    _write_conf(tmp_path, "Ep01", ["I saw Shirahoshi today."] * 56 + ["I fear Syrahose."] * 2)
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda *a, **k: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda *a, **k: ["Shirahoshi"])

    def boom(*a, **k):
        raise TypeError("not serializable")

    monkeypatch.setattr(ga.json, "dump", boom)
    rep = ga.acquire(str(gp), str(tmp_path), apply=True)
    assert rep["note"].startswith("write-failed")
    assert json.loads(gp.read_text()) == {"show": "One Pace"}
    assert not (tmp_path / "One Pace.json.tmp").exists()


def test_acquire_run_id_differs_when_title_content_differs(tmp_path, monkeypatch):
    # "Kinemon" alone (never harvested as "Kin'emon"/"Kin-emon") hits the canonical-unseen
    # escape clause via the orthographic bar (reduce_form equal either way -- an apostrophe
    # vs a hyphen), so both runs still apply -- only the matched canonical spelling differs
    # between them, same title COUNT (1) either way.
    # NOTE: was "Syrahose"/"Shirahoshi"/"Shirahoshy" before the ACQUIRE_UNSEEN_SIM guard
    # (see test_decide_flags_a_phonetic_leap_with_no_competing_evidence): that pair's score
    # (0.755) no longer clears canonical-unseen's new similarity bar, so it would flag
    # instead of apply and never reach `acquired`. Swapped to a pair that is genuinely
    # orthographic so the run-id-differs behaviour this test actually pins is unaffected.
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda *a, **k: "https://x/api.php")
    texts = ["I fear Kinemon."] * 5
    dir_a, dir_b = tmp_path / "a", tmp_path / "b"
    dir_a.mkdir()
    dir_b.mkdir()
    _write_conf(dir_a, "Ep01", texts)
    _write_conf(dir_b, "Ep01", texts)
    gp_a, gp_b = dir_a / "One Pace.json", dir_b / "One Pace.json"
    # D3: each glossary already carries the settled spelling its wiki title corroborates,
    # so Kinemon stays a near-miss auto-apply rather than a new transcript term.
    gp_a.write_text(json.dumps({"show": "One Pace", "names": ["Kin" + chr(0x27) + "emon"]}))
    gp_b.write_text(json.dumps({"show": "One Pace", "names": ["Kin-emon"]}))
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda *a, **k: ["Kin'emon"])
    ga.acquire(str(gp_a), str(dir_a), apply=True)
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda *a, **k: ["Kin-emon"])
    ga.acquire(str(gp_b), str(dir_b), apply=True)
    run_a = json.loads(gp_a.read_text())["acquired"]["Kinemon"]["run"]
    run_b = json.loads(gp_b.read_text())["acquired"]["Kinemon"]["run"]
    assert run_a != run_b


def test_unmatched_lists_frequent_tokens_with_no_title_match():
    counts = {"Shirahoshi": 56, "Zunesha": 7, "Maybe": 20}
    mid = {"Shirahoshi", "Zunesha", "Maybe"}
    out = ga.unmatched(counts, mid, ["Shirahoshi", "Maybe"])
    assert out == ["Zunesha"]


def test_unmatched_respects_the_frequency_floor():
    assert ga.unmatched({"Zunesha": 2}, {"Zunesha"}, ["Shirahoshi"]) == []


def test_acquire_reports_tier_b_adjudications(tmp_path, monkeypatch):
    gp = tmp_path / "One Pace.json"
    gp.write_text(json.dumps({"show": "One Pace"}))
    # NOTE: brief's literal fixture puts "Zunesha" sentence-initial in every line, so it never
    # enters `midsentence` (see mine_glossary.mine_text) and unmatched() -- which gates on
    # midsentence exactly like decide() does for tier A -- would never see it. Reworded so the
    # token is genuinely mid-sentence. See task-11-report.md.
    # C1: tier B's canonical is now re-validated against the title set, so the fixture must
    # use a genuine dub-rename pair (like the spec's own Kasumi/Misty example) -- similarity
    # is too low for tier A to catch it (0.456 < MIN_SIM), but it is a real, comparable-length
    # title, so it clears the tier-B R1+R2 check. Using "Zunisha" here (near-identical to
    # "Zunesha") would let tier A resolve it directly and the test would never reach tier B
    # at all -- see the C1 rejection test below for the case where the canonical is invalid.
    _write_conf(tmp_path, "Ep01", ["I saw Kasumi walk.", "I saw Kasumi again.", "I saw Kasumi thrice."] * 3)
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda *a, **k: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda *a, **k: ["Shirahoshi", "Misty"])
    monkeypatch.setattr(
        ga.glossary_verify, "adjudicate", lambda *a, **k: {"canonical": "Misty", "confidence": "high", "dub_note": "dub"}
    )
    rep = ga.acquire(str(gp), str(tmp_path), apply=False)
    assert rep["tier_b"] == {"Kasumi": "Misty"}


def test_acquire_passes_cached_aliases_and_page_types_to_tier_b_candidates(tmp_path, monkeypatch):
    gp = tmp_path / "One Pace.json"
    gp.write_text(json.dumps({"show": "One Pace"}))
    _write_conf(tmp_path, "Ep01", ["I saw Sunday walk.", "I saw Sunday again.", "I saw Sunday thrice."] * 3)
    aliases = {"Miss All Sunday": "Robin"}
    page_types = {"Robin": "character"}
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda *a, **k: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda *a, **k: ["Robin"])
    monkeypatch.setattr(ga.glossary_verify, "wiki_metadata", lambda *a, **k: (aliases, page_types))
    real_candidates = ga.glossary_verify.candidates
    calls = []

    def recording(term, titles, k=ga.glossary_verify.TOPK, aliases=None, page_types=None):
        calls.append((term, aliases, page_types))
        return real_candidates(term, titles, k=k, aliases=aliases, page_types=page_types)

    monkeypatch.setattr(ga.glossary_verify, "candidates", recording)
    seen_cands = {}

    def fake_adjudicate(term, cands, show):
        seen_cands[term] = list(cands)
        return {"canonical": "Robin", "confidence": "high", "dub_note": ""}

    monkeypatch.setattr(ga.glossary_verify, "adjudicate", fake_adjudicate)
    rep = ga.acquire(str(gp), str(tmp_path), apply=False)
    assert calls == [("Sunday", aliases, page_types)]
    assert "Robin" in seen_cands["Sunday"]
    assert rep["tier_b"] == {"Sunday": "Robin"}


def test_c1_acquire_rejects_a_tier_b_canonical_that_is_not_a_real_wiki_title(tmp_path, monkeypatch):
    # C1 reproduction: the reviewer's exact scenario. adjudicate() returns free-form model
    # text carrying a parenthetical -- never a real title on this wiki -- and it must NOT
    # become the tier_b canonical (which apply=True would otherwise write into flagged as
    # an accept-able fix, and a human 'y' would then send straight to hard_fixes).
    gp = tmp_path / "One Pace.json"
    gp.write_text(json.dumps({"show": "One Pace"}))
    _write_conf(tmp_path, "Ep01", ["I saw Zunesha walk.", "I saw Zunesha again.", "I saw Zunesha thrice."] * 3)
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda *a, **k: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda *a, **k: ["Shirahoshi"])
    monkeypatch.setattr(
        ga.glossary_verify,
        "adjudicate",
        lambda *a, **k: {"canonical": "Zou Elephant (Zunisha)", "confidence": "high", "dub_note": ""},
    )
    rep = ga.acquire(str(gp), str(tmp_path), apply=True)
    assert rep["tier_b"] == {"Zunesha": ""}
    g = json.loads(gp.read_text())
    assert g["flagged"]["Zunesha"]["canonical"] == ""
    assert "Zou Elephant" not in json.dumps(g)
    # and a human 'y' on this entry must not turn it into a hard_fix either (record_decision's
    # own defence-in-depth, exercised directly in test_record_decision_... below).


def test_context_lines_returns_real_lines_per_token(tmp_path):
    _write_conf(tmp_path, "Ep01", ["Hey Smokey.", "Smoker is here.", "Nothing relevant."])
    ctx = ga.context_lines(str(tmp_path), ["Smokey", "Smoker"])
    assert ctx["Smokey"] == ["Hey Smokey."]
    assert ctx["Smoker"] == ["Smoker is here."]


def test_context_lines_caps_at_the_limit(tmp_path):
    _write_conf(tmp_path, "Ep01", ["Smokey one.", "Smokey two.", "Smokey three."])
    ctx = ga.context_lines(str(tmp_path), ["Smokey"], limit=2)
    assert len(ctx["Smokey"]) == 2


def test_context_lines_matches_whole_words_only(tmp_path):
    _write_conf(tmp_path, "Ep01", ["Shirahoshi waited."])
    ctx = ga.context_lines(str(tmp_path), ["Hoshi"])
    assert ctx["Hoshi"] == []


def test_build_merge_prompt_quotes_both_sets_of_lines():
    pr = ga.build_merge_prompt("Deccan", "Decken", ["after Deccan."], ["Van Der Decken is coming."], "One Pace")
    assert "after Deccan." in pr and "Van Der Decken is coming." in pr
    assert "One Pace" in pr


def test_adjudicate_merge_parses_a_merge_verdict(monkeypatch):
    monkeypatch.setattr(ga, "llm_chat", lambda *a, **k: '{"same_entity": true, "confidence": "high"}')
    out = ga.adjudicate_merge("Deccan", "Decken", ["x"], ["y"], "One Pace")
    assert out == {"same_entity": True, "confidence": "high"}


def test_adjudicate_merge_is_a_noop_when_the_llm_is_down(monkeypatch):
    """Shaped like a negative answer so every caller's same_entity/confidence read keeps
    working -- but carrying `unavailable`, which is what stops acquire_cache memoising a
    transport failure as though the model had ruled. Without the marker one outage strands
    the pair forever: the cache has no TTL and `escalate`'s `if not adj` would never retry."""
    monkeypatch.setattr(ga, "llm_chat", lambda *a, **k: "")
    assert ga.adjudicate_merge("a", "b", ["x"], ["y"], "S") == {
        "same_entity": False,
        "confidence": "none",
        "unavailable": True,
    }


def test_every_unusable_llm_response_is_marked_unavailable(monkeypatch):
    """All four paths, not just the empty one: a raising backend, an empty string, a
    response with no JSON object in it, and one whose object does not parse. None of them
    is an adjudication and none may be cached."""

    def boom(*a, **k):
        raise OSError("backend down")

    for name, fake in (
        ("raises", boom),
        ("empty", lambda *a, **k: ""),
        ("no json", lambda *a, **k: "I think they are the same person, honestly"),
        ("bad json", lambda *a, **k: '{"same_entity": tru'),
    ):
        monkeypatch.setattr(ga, "llm_chat", fake)
        got = ga.adjudicate_merge("a", "b", ["x"], ["y"], "S")
        assert got.get("unavailable") is True, f"{name} must be marked unavailable, got {got}"


def test_a_parsed_answer_is_never_marked_unavailable(monkeypatch):
    """The boundary. A model that looked and said "none" HAS adjudicated, and that answer is
    worth caching -- only the four unusable paths above are dropped."""
    monkeypatch.setattr(ga, "llm_chat", lambda *a, **k: '{"same_entity": false, "confidence": "none"}')
    assert ga.adjudicate_merge("a", "b", ["x"], ["y"], "S") == {"same_entity": False, "confidence": "none"}


@pytest.mark.parametrize(
    "raw,expect_merge",
    [
        ('{"same_entity": true, "confidence": "high"}', True),
        ('{"same_entity": false, "confidence": "high"}', False),
        ('{"same_entity": "no", "confidence": "high"}', False),
        ('{"same_entity": "false", "confidence": "high"}', False),
        ('{"same_entity": "true", "confidence": "high"}', False),
        ('{"same_entity": 1, "confidence": "high"}', False),
    ],
)
def test_adjudicate_merge_requires_a_literal_boolean(monkeypatch, raw, expect_merge):
    monkeypatch.setattr(ga, "llm_chat", lambda *a, **k: raw)
    assert ga.adjudicate_merge("Smokey", "Smoker", ["x"], ["y"], "S")["same_entity"] is expect_merge


def test_tier_c_runs_only_for_share_too_close(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(
        ga, "adjudicate_merge", lambda v, c, cv, cc, s: seen.append(v) or {"same_entity": True, "confidence": "high"}
    )
    props = [
        {
            "variant": "Deccan",
            "canonical": "Decken",
            "variant_count": 21,
            "canonical_count": 8,
            "score": 0.844,
            "verdict": "flag",
            "reason": "share-too-close",
            "bound": 0.147,
        },
        {
            "variant": "Warlords",
            "canonical": "Seven Warlords of the Sea",
            "variant_count": 10,
            "canonical_count": 0,
            "score": 0.8,
            "verdict": "known",
            "reason": "short-form",
            "bound": 0.0,
        },
    ]
    out = ga.escalate(props, {"Deccan": ["after Deccan."], "Decken": ["Van Der Decken."]}, "One Pace")
    assert seen == ["Deccan"]  # the short-form case never escalates
    assert out[0]["verdict"] == "apply" and out[0]["reason"] == "context-merged"


def test_acquire_report_counts_apply_known_and_flag_separately(tmp_path, monkeypatch):
    gp = tmp_path / "One Pace.json"
    gp.write_text(json.dumps({"show": "One Pace"}))
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda *a, **k: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda *a, **k: ["Shirahoshi"])
    monkeypatch.setattr(
        ga,
        "propose",
        lambda *a, **k: [
            {
                "variant": "Syrahose",
                "canonical": "Shirahoshi",
                "variant_count": 2,
                "canonical_count": 56,
                "score": 0.9,
                "verdict": "apply",
                "reason": "dominant",
                "bound": 0.9,
                "source": ga.SOURCE_TRANSCRIPT,
                "settled_target": "Shirahoshi",
            },
            {
                "variant": "Ace",
                "canonical": "Portgas D. Ace",
                "variant_count": 5,
                "canonical_count": 0,
                "score": 0.8,
                "verdict": "known",
                "reason": "short-form",
                "bound": 0.0,
            },
            {
                "variant": "Maybe",
                "canonical": "Nami",
                "variant_count": 4,
                "canonical_count": 1,
                "score": 0.75,
                "verdict": "flag",
                "reason": "english-word",
                "bound": 0.0,
            },
        ],
    )
    _write_conf(tmp_path, "Ep01", ["I saw Something today."])
    rep = ga.acquire(str(gp), str(tmp_path), apply=False)
    assert rep["applied"] == 1 and rep["known"] == 1 and rep["flagged"] == 1


def test_review_items_normalises_legacy_string_entries():
    gloss = {
        "flagged": {
            "Yuji": "no-match",
            "Deccan": {"reason": "share-too-close", "canonical": "Decken", "context": ["after Deccan."]},
        }
    }
    items = {i["term"]: i for i in ga.review_items(gloss)}
    assert items["Yuji"]["reason"] == "no-match" and items["Yuji"]["context"] == []
    assert items["Deccan"]["canonical"] == "Decken"


def test_record_decision_accept_writes_the_fix_and_clears_the_flag():
    gloss = {"flagged": {"Deccan": {"reason": "share-too-close", "canonical": "Decken"}}}
    g = ga.record_decision(gloss, "Deccan", accept=True)
    assert g["hard_fixes"]["Deccan"] == "Decken"
    assert "Deccan" not in g.get("flagged", {})
    assert g["acquired"]["Deccan"]["reason"] == "human-approved"


def test_record_decision_reject_marks_it_known_so_it_is_never_asked_again():
    gloss = {"flagged": {"Smokey": {"reason": "share-too-close", "canonical": "Smoker"}}}
    g = ga.record_decision(gloss, "Smokey", accept=False)
    assert g["known"] == ["Smokey"]
    assert "Smokey" not in g.get("flagged", {})
    assert "Smokey" not in g.get("hard_fixes", {})


def test_acquire_apply_persists_tier_b_into_flagged_as_no_wiki_match(tmp_path, monkeypatch):
    gp = tmp_path / "One Pace.json"
    orig = json.dumps({"show": "One Pace"})
    gp.write_text(orig)
    # See the C1 note on test_acquire_reports_tier_b_adjudications: Kasumi/Misty is a
    # genuine dub-rename pair tier A cannot catch, so this exercises the real tier-B path.
    _write_conf(tmp_path, "Ep01", ["I saw Kasumi walk.", "I saw Kasumi again.", "I saw Kasumi thrice."] * 3)
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda *a, **k: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda *a, **k: ["Shirahoshi", "Misty"])
    monkeypatch.setattr(
        ga.glossary_verify, "adjudicate", lambda *a, **k: {"canonical": "Misty", "confidence": "high", "dub_note": "dub"}
    )
    ga.acquire(str(gp), str(tmp_path), apply=False)
    assert gp.read_text() == orig  # dry run never writes tier_b either
    rep = ga.acquire(str(gp), str(tmp_path), apply=True)
    assert rep["tier_b"] == {"Kasumi": "Misty"}
    g = json.loads(gp.read_text())
    assert g["flagged"]["Kasumi"]["reason"] == "no-wiki-match"
    assert g["flagged"]["Kasumi"]["canonical"] == "Misty"
    assert "I saw Kasumi walk." in g["flagged"]["Kasumi"]["context"]


def test_record_decision_accept_clears_a_stale_known_entry():
    gloss = {"known": ["Deccan"], "flagged": {"Deccan": {"canonical": "Decken"}}}
    g = ga.record_decision(gloss, "Deccan", accept=True)
    assert g["hard_fixes"]["Deccan"] == "Decken"
    assert "Deccan" not in g.get("known", [])
    assert "Deccan" not in g.get("flagged", {})


def test_record_decision_reject_clears_a_stale_hard_fix():
    # an acquire-written fix (it has an `acquired` entry); a curated one is kept, see the curated tests
    gloss = {
        "hard_fixes": {"Deccan": "Decken"},
        "acquired": {"Deccan": {"canonical": "Decken"}},
        "flagged": {"Deccan": {"canonical": "Decken2"}},
    }
    g = ga.record_decision(gloss, "Deccan", accept=False)
    assert g["known"] == ["Deccan"]
    assert "Deccan" not in g.get("hard_fixes", {})
    assert "Deccan" not in g.get("acquired", {})
    assert "Deccan" not in g.get("flagged", {})


def test_main_review_asks_a_real_question_for_a_legacy_no_canonical_entry(tmp_path, monkeypatch):
    gp = tmp_path / "One Pace.json"
    gp.write_text(json.dumps({"flagged": {"Yuji": "no-match"}}))
    monkeypatch.setattr("sys.argv", ["glossary_acquire.py", str(gp), str(tmp_path), "--review", "--all", "--apply"])
    prompts = []

    def fake_input(prompt):
        prompts.append(prompt)
        return "y"

    monkeypatch.setattr("builtins.input", fake_input)
    ga.main()
    assert any("no fix proposed" in p for p in prompts)
    g = json.loads(gp.read_text())
    assert g["known"] == ["Yuji"]
    assert "Yuji" not in g.get("flagged", {})


def test_main_review_leaving_a_legacy_entry_pending_is_a_no_op(tmp_path, monkeypatch):
    gp = tmp_path / "One Pace.json"
    orig = json.dumps({"flagged": {"Yuji": "no-match"}})
    gp.write_text(orig)
    monkeypatch.setattr("sys.argv", ["glossary_acquire.py", str(gp), str(tmp_path), "--review", "--apply"])
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    ga.main()
    g = json.loads(gp.read_text())
    assert g["flagged"]["Yuji"] == "no-match"  # untouched: still pending, never dropped


# --- final-fix-brief.md: C1, C2, C3, I3, I4, I5, R4, R6e ---------------------------------


def test_c1_record_decision_refuses_a_canonical_that_is_not_a_bare_wiki_title():
    # Reproduction: a hand-edited/legacy flagged entry carries a disambiguator R1 exists to
    # strip. Even a human 'y' must not turn this into a hard_fix -- defence in depth for
    # the path record_decision cannot check against `titles` directly.
    gloss = {"flagged": {"Zunesha": {"reason": "no-wiki-match", "canonical": "Zou Elephant (Zunisha)"}}}
    g = ga.record_decision(gloss, "Zunesha", accept=True)
    assert "Zunesha" not in g.get("hard_fixes", {})
    assert g["flagged"]["Zunesha"]["reason"] == "unsafe-canonical-rejected"


def test_c1_record_decision_refuses_an_expansion_even_on_accept():
    gloss = {"flagged": {"Ace": {"reason": "no-wiki-match", "canonical": "Portgas D. Ace"}}}
    g = ga.record_decision(gloss, "Ace", accept=True)
    assert "Ace" not in g.get("hard_fixes", {})
    assert g["flagged"]["Ace"]["reason"] == "unsafe-canonical-rejected"


def test_c1_record_decision_still_accepts_a_safe_canonical():
    gloss = {"flagged": {"Deccan": {"reason": "share-too-close", "canonical": "Decken"}}}
    g = ga.record_decision(gloss, "Deccan", accept=True)
    assert g["hard_fixes"]["Deccan"] == "Decken"
    assert "Deccan" not in g.get("flagged", {})


def test_c2_propose_skips_a_settled_variant_entirely():
    # A human already rejected 'Smokey' via --review, so it is in `known`. Even though the
    # counts would otherwise dominate it into an 'apply', settled must suppress it -- no
    # proposal at all, not even a flag.
    counts = {"Smokey": 56, "Smoker": 2}
    mid = {"Smokey", "Smoker"}
    props = ga.propose(counts, mid, ["Smoker"], settled={"Smokey"})
    assert [p["variant"] for p in props] == []


def test_c2_propose_positional_call_still_works_without_settled():
    props = ga.propose({"Syrahose": 2, "Shirahoshi": 56}, {"Syrahose", "Shirahoshi"}, ["Shirahoshi"])
    assert any(p["variant"] == "Syrahose" for p in props)


def test_c2_acquire_never_reapplies_a_hard_fix_a_human_rejected(tmp_path, monkeypatch):
    # End-to-end reproduction of the brief's "rejected-then-reapplied" bug: a human said 'n'
    # on Smokey->Smoker (it landed in `known`); an unattended --apply sweep must not revert
    # that by writing hard_fixes['Smokey'] on the next run.
    gp = tmp_path / "One Pace.json"
    orig = json.dumps({"show": "One Pace", "known": ["Smokey"]})
    gp.write_text(orig)
    _write_conf(tmp_path, "Ep01", ["Hey Smokey."] * 16 + ["We saw Smoker today."] * 21)
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda *a, **k: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda *a, **k: ["Smoker"])
    rep = ga.acquire(str(gp), str(tmp_path), apply=True)
    assert rep["proposed"] == 0  # settled suppressed Smokey; Smoker==canonical is a no-op
    assert gp.read_text() == orig  # nothing to write -> original untouched
    g = json.loads(gp.read_text())
    assert "Smokey" not in g.get("hard_fixes", {})
    assert g.get("known") == ["Smokey"]


def test_c2_apply_proposals_clears_a_stale_known_when_verdict_flips_to_apply():
    gloss = {"known": ["Syrahose"]}
    props = [
        {
            "variant": "Syrahose",
            "canonical": "Shirahoshi",
            "variant_count": 2,
            "canonical_count": 56,
            "score": 0.9,
            "verdict": "apply",
            "reason": "dominant",
            "bound": 0.9,
        }
    ]
    g = ga.apply_proposals(gloss, props, run_id="run2")
    assert g["hard_fixes"]["Syrahose"] == "Shirahoshi"
    assert "Syrahose" not in g.get("known", [])


def test_c2_apply_proposals_clears_a_stale_hard_fix_when_verdict_flips_to_flag():
    gloss = {"hard_fixes": {"Smokey": "Smoker"}, "acquired": {"Smokey": {"canonical": "Smoker", "run": "old"}}}
    props = [
        {
            "variant": "Smokey",
            "canonical": "Smoker",
            "variant_count": 16,
            "canonical_count": 21,
            "score": 0.933,
            "verdict": "flag",
            "reason": "share-too-close",
            "bound": 0.409,
        }
    ]
    g = ga.apply_proposals(gloss, props, run_id="run2")
    assert "Smokey" not in g.get("hard_fixes", {})
    assert "Smokey" not in g.get("acquired", {})
    assert g["flagged"]["Smokey"]["reason"] == "share-too-close"


def test_i3_apply_proposals_clears_a_stale_flagged_entry_on_known():
    gloss = {"flagged": {"Yuji": "no-match"}}
    props = [
        {
            "variant": "Yuji",
            "canonical": "Yuji Itadori",
            "variant_count": 40,
            "canonical_count": 0,
            "score": 0.8,
            "verdict": "known",
            "reason": "short-form",
            "bound": 0.0,
        }
    ]
    g = ga.apply_proposals(gloss, props, run_id="run1")
    assert g["known"] == ["Yuji"]
    assert "Yuji" not in g.get("flagged", {})


def test_i4_flagged_proposals_carry_real_context_lines(tmp_path, monkeypatch):
    gp = tmp_path / "One Pace.json"
    gp.write_text(json.dumps({"show": "One Pace"}))
    _write_conf(
        tmp_path,
        "Ep01",
        [
            "Hey Smokey.",
            "Smokey again.",
            "Smokey thrice.",
            "Smoker is here.",
            "Smoker again.",
            "Smoker thrice.",
            "Smoker once more.",
        ]
        * 6,
    )
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda *a, **k: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda *a, **k: ["Smoker"])
    rep = ga.acquire(str(gp), str(tmp_path), apply=True)
    flagged = [p for p in rep["proposals"] if p["verdict"] == "flag"]
    assert flagged and all(p["context"] for p in flagged)
    g = json.loads(gp.read_text())
    assert g["flagged"]["Smokey"]["context"]  # I4: no longer an empty list


def test_i5_flagged_count_is_not_inflated_by_pre_existing_glossary_entries(tmp_path, monkeypatch):
    # I5 reproduction: a glossary_verify-authored `flagged` entry already on disk must not
    # be folded into acquire()'s reported flagged COUNT once tier_b shares the same dict.
    gp = tmp_path / "One Pace.json"
    gp.write_text(json.dumps({"show": "One Pace", "flagged": {"Preexisting": "low-confidence"}}))
    _write_conf(tmp_path, "Ep01", ["I saw Kasumi walk.", "I saw Kasumi again.", "I saw Kasumi thrice."] * 3)
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda *a, **k: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda *a, **k: ["Misty"])
    monkeypatch.setattr(
        ga.glossary_verify, "adjudicate", lambda *a, **k: {"canonical": "Misty", "confidence": "high", "dub_note": ""}
    )
    rep = ga.acquire(str(gp), str(tmp_path), apply=True)
    assert rep["flagged"] == 0  # no tier-A flag proposals here -- tier_b/pre-existing must not count
    g = json.loads(gp.read_text())
    assert len(g["flagged"]) == 2  # Preexisting + Kasumi both persisted on disk


def test_r4_revert_exempts_a_human_approved_entry():
    gloss = {
        "hard_fixes": {"Deccan": "Decken", "Syrahose": "Shirahoshi"},
        "acquired": {
            "Deccan": {"canonical": "Decken", "run": "review"},
            "Syrahose": {"canonical": "Shirahoshi", "run": "sweep1"},
        },
    }
    g = ga.revert(gloss)
    assert g["hard_fixes"] == {"Deccan": "Decken"}
    assert list(g["acquired"]) == ["Deccan"]


def test_r4_revert_with_a_run_id_still_exempts_review():
    gloss = {"hard_fixes": {"Deccan": "Decken"}, "acquired": {"Deccan": {"canonical": "Decken", "run": "review"}}}
    g = ga.revert(gloss, run_id="review")
    assert g["hard_fixes"] == {"Deccan": "Decken"}


def test_r6e_english_word_gate_demotes_apply_but_not_known(monkeypatch):
    # The interaction the contract calls out: is_english forced True must still let a
    # short-form ('known') verdict pass through untouched -- only 'apply' gets demoted.
    monkeypatch.setattr(ga.glossary, "is_english", lambda w: True)
    props = ga.propose({"Yuji": 40}, {"Yuji"}, ["Yuji Itadori"])
    assert props[0]["verdict"] == "known" and props[0]["reason"] == "short-form"


def test_r6e_english_word_gate_still_demotes_a_real_apply(monkeypatch):
    monkeypatch.setattr(ga.glossary, "is_english", lambda w: True)
    props = ga.propose({"Syrahose": 2, "Shirahoshi": 56}, {"Syrahose", "Shirahoshi"}, ["Shirahoshi"])
    by = {p["variant"]: p for p in props}
    assert by["Syrahose"]["verdict"] == "flag" and by["Syrahose"]["reason"] == "english-word"


def test_c3_write_json_is_atomic_utf8_and_leaves_no_tmp_behind(tmp_path):
    p = tmp_path / "g.json"
    p.write_text(json.dumps({"old": True}))
    ga._write_json(str(p), {"show": chr(0x30AB) + chr(0x30BF) + chr(0x30AB) + chr(0x30CA)})
    assert json.loads(p.read_text(encoding="utf-8"))["show"] == chr(0x30AB) + chr(0x30BF) + chr(0x30AB) + chr(0x30CA)
    assert not (tmp_path / "g.json.tmp").exists()


def test_c3_main_revert_reports_rather_than_tracebacks_on_a_malformed_glossary(tmp_path, monkeypatch):
    gp = tmp_path / "One Pace.json"
    gp.write_text("{not valid json")
    monkeypatch.setattr("sys.argv", ["glossary_acquire.py", str(gp), str(tmp_path), "--revert"])
    ga.main()  # must not raise
    assert gp.read_text() == "{not valid json"


def test_c3_main_review_apply_writes_through_write_json(tmp_path, monkeypatch):
    gp = tmp_path / "One Pace.json"
    gp.write_text(json.dumps({"flagged": {"Yuji": "no-match"}}))
    monkeypatch.setattr("sys.argv", ["glossary_acquire.py", str(gp), str(tmp_path), "--review", "--all", "--apply"])
    monkeypatch.setattr("builtins.input", lambda prompt: "y")
    ga.main()
    assert not (tmp_path / "One Pace.json.tmp").exists()
    assert json.loads(gp.read_text())["known"] == ["Yuji"]


def test_c3_main_revert_apply_writes_through_write_json(tmp_path, monkeypatch):
    gp = tmp_path / "One Pace.json"
    gp.write_text(
        json.dumps(
            {"hard_fixes": {"Syrahose": "Shirahoshi"}, "acquired": {"Syrahose": {"canonical": "Shirahoshi", "run": "run1"}}}
        )
    )
    monkeypatch.setattr("sys.argv", ["glossary_acquire.py", str(gp), str(tmp_path), "--revert", "--apply"])
    ga.main()
    assert not (tmp_path / "One Pace.json.tmp").exists()
    assert json.loads(gp.read_text()).get("hard_fixes", {}) == {}


# --- Task 13 / D1-D4: transcript-sourced candidates and the source-aware apply rule ---


def _apply_prop(**over):
    """A transcript-sourced proposal that has already reached verdict 'apply'."""
    p = {
        "variant": "Syrahose",
        "canonical": "Shirahoshi",
        "variant_count": 4,
        "canonical_count": 0,
        "score": 0.99,
        "verdict": "apply",
        "reason": "canonical-unseen",
        "bound": 0.0,
        "source": ga.SOURCE_TRANSCRIPT,
        "settled_target": "Shirahoshi",
    }
    p.update(over)
    return p


def test_harvest_scope_is_recorded_with_the_counts(tmp_path):
    # D3b: the floors are only the measured floors if the episode set is recorded too.
    _write_conf(tmp_path, "Ep01", ["I saw Hazzard today."])
    _write_conf(tmp_path, "Ep02", ["The Hazzard gate opened.", "We met Hazzard again."])
    cands, mid, scope = ga.harvest_candidates(str(tmp_path))
    assert [s.rsplit("/", 1)[-1] for s in scope] == ["Ep01", "Ep02"]
    c = cands["Hazzard"]
    assert c["occurrence_count"] == 3 and c["episode_count"] == 2
    assert "Hazzard" in mid


def test_candidate_record_carries_source_and_forms(tmp_path):
    # D3a: provenance must be representable -- aggregate counts alone cannot express it.
    _write_conf(tmp_path, "Ep01", ["We fought Hazzard here.", "The Hazzard" + chr(0x2019) + "s men fled."])
    cands, _mid, _scope = ga.harvest_candidates(str(tmp_path))
    c = cands["Hazzard"]
    assert set(c) == {
        "variant",
        "source",
        "raw_forms",
        "normalized_forms",
        "settled_target",
        "occurrence_count",
        "episode_count",
        "contexts",
        "contributing_stems",
    }
    assert c["source"] == ga.SOURCE_TRANSCRIPT
    assert c["raw_forms"] == {"Hazzard": 1, "Hazzard" + chr(0x2019) + "s": 1}
    assert c["normalized_forms"] == ["hazzard", "hazzards"]
    assert c["occurrence_count"] == 1  # bare lane only, as harvest() has always counted


def test_harvest_candidates_tracks_contributing_stems(tmp_path):
    _write_conf(tmp_path, "Ep01", ["We fought Hazzard here."])
    _write_conf(tmp_path, "Ep02", ["Hazzard returned."])
    cands, _mid, _scope = ga.harvest_candidates(str(tmp_path))
    c = cands["Hazzard"]
    stems = {s.rsplit("/", 1)[-1] for s in c["contributing_stems"]}
    assert stems == {"Ep01", "Ep02"}


def test_harvest_candidates_single_episode_token_has_one_stem(tmp_path):
    _write_conf(tmp_path, "Ep01", ["Only here: Marigold."])
    cands, _mid, _scope = ga.harvest_candidates(str(tmp_path))
    stems = {s.rsplit("/", 1)[-1] for s in cands["Marigold"]["contributing_stems"]}
    assert stems == {"Ep01"}


def test_admission_titles_unscoped_when_no_pattern_declared(tmp_path):
    video = str(tmp_path / "S01E05.mkv")
    open(video, "w").close()
    titles, method, detail = ga.episode_admission_titles(video, {}, "https://x/api.php", "Show")
    assert titles is None and method == "unscoped"


def test_admission_titles_absolute_wins_when_it_resolves(tmp_path, monkeypatch):
    video = str(tmp_path / "S31E01.mkv")
    open(video, "w").close()
    nfo = str(tmp_path / "S31E01.nfo")
    open(nfo, "w").write("Covers anime episode(s): 628")
    gloss = {"episode_page_pattern_absolute": "Episode {n}", "episode_page_pattern_relative": "Rel {e}"}
    monkeypatch.setattr(ga.glossary_verify, "episode_page_titles", lambda api, show, pages: ({"Rebecca"}, pages, []))
    titles, method, detail = ga.episode_admission_titles(video, gloss, "https://x/api.php", "Show")
    assert titles == {"Rebecca"} and method == "absolute"


def test_admission_titles_falls_back_and_reports_nfo_health(tmp_path, monkeypatch):
    video = str(tmp_path / "S31E02.mkv")
    open(video, "w").close()
    # no .nfo file at all
    gloss = {"episode_page_pattern_absolute": "Episode {n}"}
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda api, show: ["A", "B"])
    titles, method, detail = ga.episode_admission_titles(video, gloss, "https://x/api.php", "Show")
    assert method == "fallback-allpages"
    assert detail["nfo_present"] is False


def test_admission_titles_partial_mapping_keeps_resolved_pages(tmp_path, monkeypatch):
    video = str(tmp_path / "S31E01.mkv")
    open(video, "w").close()
    nfo = str(tmp_path / "S31E01.nfo")
    open(nfo, "w").write("Covers anime episode(s): 628-629")
    gloss = {"episode_page_pattern_absolute": "Episode {n}"}
    monkeypatch.setattr(
        ga.glossary_verify,
        "episode_page_titles",
        lambda api, show, pages: ({"Rebecca"}, ["Episode 628"], ["Episode 629"]),
    )
    titles, method, detail = ga.episode_admission_titles(video, gloss, "https://x/api.php", "Show")
    assert titles == {"Rebecca"} and method == "absolute"
    assert detail["partial_pages"] == ["Episode 629"]


def test_acquire_admission_scoping_removes_the_sao_noise(tmp_path, monkeypatch):
    """Re-run of the 2026-08-29 SAO measurement: What->Whale, Whose->Horse must no
    longer be proposed once admission is scoped per episode."""
    _write_conf(tmp_path, "S01E05", ["What happened to Yolko and Schmitt?"] * 200)
    open(str(tmp_path / "S01E05.mkv"), "w").close()  # find_video() needs a real file
    gp = tmp_path / "SAO.json"
    gp.write_text(json.dumps({"show": "SAO", "episode_page_pattern_relative": "SAO Episode {e:02d}"}))
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda show, override=None: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda api, show: ["Whale", "Horse", "Yolko", "Schmitt"])
    monkeypatch.setattr(
        ga.glossary_verify,
        "episode_page_titles",
        lambda api, show, pages: ({"Yolko", "Schmitt"}, pages, []),
    )
    out = ga.acquire(str(gp), str(tmp_path))
    variants = {p["variant"] for p in out.get("proposals", [])}
    assert "What" not in variants and "Whose" not in variants


def test_acquire_per_token_union_does_not_leak_across_tokens(tmp_path, monkeypatch):
    """The bug found during design: an unmapped episode's fallback must widen
    admission only for TOKENS THAT APPEAR THERE, not every token in the sweep."""
    _write_conf(tmp_path, "S01E05", ["Yolko appears here."] * 10)
    _write_conf(tmp_path, "S01E99", ["Caesar appears here too."] * 10)  # unmapped
    open(str(tmp_path / "S01E05.mkv"), "w").close()
    open(str(tmp_path / "S01E99.mkv"), "w").close()
    gp = tmp_path / "SAO.json"
    gp.write_text(json.dumps({"show": "SAO", "episode_page_pattern_relative": "SAO Episode {e:02d}"}))
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda show, override=None: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda api, show: ["Yolko", "Whale", "Caesar"])

    def fake_pages(api, show, pages):
        if pages == ["SAO Episode 05"]:
            return {"Yolko"}, pages, []
        return set(), [], pages  # S01E99's pattern never resolves -> fallback

    monkeypatch.setattr(ga.glossary_verify, "episode_page_titles", fake_pages)
    out = ga.acquire(str(gp), str(tmp_path))
    proposals = out.get("proposals", [])
    yolko = next(p for p in proposals if p["variant"] == "Yolko")
    assert yolko["admission_method"] == "tight"


def test_acquire_admission_method_tight_fallback_mixed(tmp_path, monkeypatch):
    gp = tmp_path / "S.json"
    gp.write_text(json.dumps({"show": "S", "episode_page_pattern_relative": "S Episode {e:02d}"}))
    _write_conf(tmp_path, "S01E01", ["Caesar seen here."] * 5)
    _write_conf(tmp_path, "S01E02", ["Caesar seen here too."] * 5)
    open(str(tmp_path / "S01E01.mkv"), "w").close()
    open(str(tmp_path / "S01E02.mkv"), "w").close()
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda show, override=None: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda api, show: ["Caesar"])

    def fake_pages(api, show, pages):
        if pages == ["S Episode 01"]:
            return {"Caesar"}, pages, []
        return set(), [], pages  # E02 unmapped

    monkeypatch.setattr(ga.glossary_verify, "episode_page_titles", fake_pages)
    out = ga.acquire(str(gp), str(tmp_path))
    caesar = next(p for p in out.get("proposals", []) if p["variant"] == "Caesar")
    assert caesar["admission_method"] == "mixed"


def test_acquire_admission_rejected_token_still_reaches_tier_b(tmp_path, monkeypatch):
    """The corrected S-8 claim: an admission-rejected token must reach
    unmatched()/adjudicate(), not silently vanish."""
    # "Exclusivename" must be MID-sentence: unmatched()'s own contract is mid-sentence
    # tokens only (repeats a sentence-initial capital reads as ordinary capitalisation,
    # not a name).
    _write_conf(tmp_path, "S01E05", ["We saw Exclusivename here."] * 5)
    open(str(tmp_path / "S01E05.mkv"), "w").close()
    gp = tmp_path / "S.json"
    gp.write_text(json.dumps({"show": "S", "episode_page_pattern_relative": "S Episode {e:02d}"}))
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda show, override=None: "https://x/api.php")
    # "Exclusivename" resolves against allpages but is NOT in E05's admitted set. The
    # admitted set must be NON-EMPTY (some other name) -- an empty union falls through
    # to fallback-allpages instead of a tight admission that excludes the token, which
    # is a different code path entirely.
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda api, show: ["Exclusivename"])
    monkeypatch.setattr(ga.glossary_verify, "episode_page_titles", lambda api, show, pages: ({"SomeOtherName"}, pages, []))
    adjudicated = []
    monkeypatch.setattr(
        ga.glossary_verify,
        "adjudicate",
        lambda term, cands, show: adjudicated.append(term) or {"confidence": "none", "canonical": ""},
    )
    ga.acquire(str(gp), str(tmp_path))
    assert "Exclusivename" in adjudicated


def test_acquire_partial_mapping_exclusive_name_reaches_unmatched(tmp_path, monkeypatch):
    """S-13's specific scenario: a name exclusive to a missing source page, in an
    otherwise-partially-resolved episode. Both a variant that still fuzzy-resolves
    against allpages and one that resolves to nothing must reach tier-B."""
    # Both names mid-sentence: unmatched()'s own contract is mid-sentence tokens only.
    _write_conf(tmp_path, "S31E01", ["We saw Missingpagename and Neverinwiki there."] * 5)
    open(str(tmp_path / "S31E01.mkv"), "w").close()
    nfo = str(tmp_path / "S31E01.nfo")
    open(nfo, "w").write("Covers anime episode(s): 628-629")
    gp = tmp_path / "Show.json"
    gp.write_text(json.dumps({"show": "Show", "episode_page_pattern_absolute": "Episode {n}"}))
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda show, override=None: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda api, show: ["Missingpagename"])

    def fake_pages(api, show, pages):
        # episode_admission_titles calls episode_page_titles ONCE with BOTH page
        # titles together, mirroring the real orchestrator's own per-page split:
        # 628 resolves, 629 (where Missingpagename lives) never does.
        assert set(pages) == {"Episode 628", "Episode 629"}
        return {"SomeOtherName"}, ["Episode 628"], ["Episode 629"]

    monkeypatch.setattr(ga.glossary_verify, "episode_page_titles", fake_pages)
    adjudicated = []
    monkeypatch.setattr(
        ga.glossary_verify,
        "adjudicate",
        lambda term, cands, show: adjudicated.append(term) or {"confidence": "none", "canonical": ""},
    )
    out = ga.acquire(str(gp), str(tmp_path))
    assert "S31E01" not in out.get("fallback_episodes", [])  # partial, not fallback
    assert "Missingpagename" in adjudicated
    assert "Neverinwiki" in adjudicated


def test_acquire_warns_when_nfo_present_but_none_parse(tmp_path, monkeypatch, capsys):
    """S-14: nfo_present > 0 and nfo_parsed == 0 must emit a warning distinct from
    the ordinary per-episode fallback log line."""
    _write_conf(tmp_path, "S31E01", ["Text here."] * 3)
    open(str(tmp_path / "S31E01.mkv"), "w").close()
    nfo = str(tmp_path / "S31E01.nfo")
    open(nfo, "w").write("no mapping line in this file at all")
    gp = tmp_path / "Show.json"
    gp.write_text(json.dumps({"show": "Show", "episode_page_pattern_absolute": "Episode {n}"}))
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda show, override=None: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda api, show: ["X"])
    out = ga.acquire(str(gp), str(tmp_path))
    assert out["nfo_present"] == 1 and out["nfo_parsed"] == 0
    captured = capsys.readouterr()
    assert "WARNING" in captured.out and ".nfo" in captured.out


def test_end_to_end_admission_tagging_and_repair_weighting(tmp_path, monkeypatch):
    """Task 13: the cross-stage fixture Luna's review (F8) found missing -- nothing else
    pins acquire() -> written glossary -> glossary.load() -> repair._glossary_terms() as
    ONE chain. Two mapped episodes (one partially) and one unmapped episode all contribute
    the same near-miss token ("Hazzard" -> the already-known anchor "Hazard"), so its
    overall admission_method must land on "mixed"."""
    import repair

    gp = tmp_path / "Show.json"
    gp.write_text(json.dumps({"show": "Show", "names": ["Hazard"], "episode_page_pattern_absolute": "Episode {n}"}))

    # S31E01: partial mapping (628 resolves, 629 doesn't).
    _write_conf(tmp_path, "S31E01", ["We reached Hazzard at dawn."])
    open(str(tmp_path / "S31E01.mkv"), "w").close()
    open(str(tmp_path / "S31E01.nfo"), "w").write("Covers anime episode(s): 628-629")

    # S31E02: fully mapped.
    _write_conf(tmp_path, "S31E02", ["Then Hazzard burned again."])
    open(str(tmp_path / "S31E02.mkv"), "w").close()
    open(str(tmp_path / "S31E02.nfo"), "w").write("Covers anime episode(s): 630")

    # S31E03: unmapped -- no .nfo at all.
    _write_conf(tmp_path, "S31E03", ["Then Hazzard appeared once more."])
    open(str(tmp_path / "S31E03.mkv"), "w").close()

    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda show, override=None: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda api, show: ["Hazard"])

    def fake_pages(api, show, pages):
        if set(pages) == {"Episode 628", "Episode 629"}:
            return {"Hazard"}, ["Episode 628"], ["Episode 629"]  # partial
        if pages == ["Episode 630"]:
            return {"Hazard"}, ["Episode 630"], []
        return set(), [], pages

    monkeypatch.setattr(ga.glossary_verify, "episode_page_titles", fake_pages)
    # No ACQUIRE_NO_CACHE needed here: acquire_cache only memoises escalate()'s LLM
    # adjudication now (tested in test_acquire_cache.py), never a proposal's final verdict,
    # so the dry run below and the apply run after it independently re-derive "Hazzard" as
    # a proposal -- see test_a_dry_run_and_an_apply_run_propose_the_same_terms for the
    # regression this guards (a per-token verdict cache used to fold a dry-run "apply"
    # into `settled`, so the apply run never saw the term to write).

    # Dry run: nothing written.
    dry = ga.acquire(str(gp), str(tmp_path), apply=False)
    assert dry["applied"] == 1
    on_disk_before = json.loads(gp.read_text())
    assert "episode_tags" not in on_disk_before and "hard_fixes" not in on_disk_before

    # Apply run: writes hard_fixes, acquired (with admission_method), and episode_tags.
    applied = ga.acquire(str(gp), str(tmp_path), apply=True)
    assert applied["applied"] == 1
    assert set(applied["fallback_episodes"]) == {"S31E03"}  # S31E01 is partial, not fallback
    on_disk = json.loads(gp.read_text())
    assert on_disk["hard_fixes"]["Hazzard"] == "Hazard"
    assert on_disk["acquired"]["Hazzard"]["admission_method"] == "mixed"
    assert set(on_disk["episode_tags"]["hazard"]) == {"S31E01", "S31E02", "S31E03"}

    # Reload through the REAL glossary.load() path and confirm repair._glossary_terms
    # actually consumes the written episode_tags -- the exact chain the load_dict bug
    # (Task 7) made impossible before this spec.
    gloss = ga.glossary.load(str(gp))
    terms = repair._glossary_terms(gloss, episode="S31E01").split(", ")
    assert "Hazard" in terms


def test_harvest_still_returns_the_same_counts_it_always_did(tmp_path):
    _write_conf(tmp_path, "Ep01", ["I saw Shirahoshi today.", "Shirahoshi ran away."])
    counts, mid, n = ga.harvest(str(tmp_path))
    assert n == 1 and counts["Shirahoshi"] == 2 and "Shirahoshi" in mid


def test_anchor_terms_never_include_a_spelling_a_human_rejected():
    gloss = {"names": ["Kin'emon"], "hard_fixes": {"Syrahose": "Shirahoshi"}, "known": ["Smokey"]}
    assert ga.anchor_terms(gloss) == {"Kin'emon", "Shirahoshi"}


def test_settled_target_anchors_a_near_miss_to_a_settled_term():
    assert ga.settled_target("Hazzard", "Hazard", {"Hazard"}) == "Hazard"
    assert ga.settled_target("Kinamon", "Kin'emon", {"Kin'emon"}) == "Kin'emon"


def test_settled_target_is_none_when_the_anchor_does_not_corroborate_the_canonical():
    # The anchor must be the SAME name the wiki proposes. A variant that merely sits near
    # some unrelated settled term corroborates nothing about the canonical being written.
    assert ga.settled_target("Zunesha", "Zou Elephant", {"Zunisha"}) is None
    assert ga.settled_target("Hazzard", "Hazard", set()) is None
    assert ga.settled_target("Hazard", "Hazard", {"Hazard"}) is None  # it IS the term


def test_new_transcript_term_never_auto_applies_at_any_tier():
    props = [
        _apply_prop(settled_target=None),
        _apply_prop(settled_target=None, reason="dominant", canonical_count=56, bound=0.9),
        _apply_prop(settled_target=None, reason="context-merged"),
    ]  # tier C, high confidence
    out = ga.source_gate(props)
    assert [p["verdict"] for p in out] == ["flag"] * 3
    assert {p["reason"] for p in out} == {"transcript-new-term"}


def test_near_miss_of_a_settled_term_may_auto_apply():
    out = ga.source_gate([_apply_prop()])
    assert out[0]["verdict"] == "apply" and out[0]["reason"] == "canonical-unseen"


def test_source_gate_leaves_a_fansub_candidate_to_the_existing_policy():
    out = ga.source_gate([_apply_prop(source=ga.SOURCE_FANSUB, settled_target=None)])
    assert out[0]["verdict"] == "apply"


def test_source_gate_defaults_to_the_safe_branch_when_provenance_is_missing():
    p = _apply_prop()
    p.pop("source")
    p["settled_target"] = None
    assert ga.source_gate([p])[0]["verdict"] == "flag"


def test_candidate_growth_over_two_chars_goes_to_review():
    over = ga.source_gate([_apply_prop(variant="Zunesha", canonical="Zou Elephant", settled_target="Zou Elephant")])
    assert over[0]["verdict"] == "flag" and over[0]["reason"] == "growth-over-cap"
    at_cap = ga.source_gate([_apply_prop()])  # Syrahose -> Shirahoshi is exactly +2
    assert at_cap[0]["verdict"] == "apply"


def test_split_floors():
    # D4: >= 2 for a near-miss of a settled term, >= 3 for a brand-new one.
    titles = ["Hazard", "Vergo"]
    near = ga.propose({"Hazzard": 2}, {"Hazzard"}, titles, anchors={"Hazard"})
    assert near[0]["reason"] != "below-floor"
    new_at_two = ga.propose({"Vurgo": 2}, {"Vurgo"}, titles, anchors=set())
    assert new_at_two[0]["reason"] == "below-floor"
    new_at_three = ga.propose({"Vurgo": 3}, {"Vurgo"}, titles, anchors=set())
    assert new_at_three[0]["reason"] != "below-floor"


def test_propose_attaches_the_candidate_provenance_to_every_proposal():
    cands = {
        "Hazzard": {
            "variant": "Hazzard",
            "source": ga.SOURCE_TRANSCRIPT,
            "raw_forms": {"Hazzard": 4},
            "normalized_forms": ["hazzard"],
            "settled_target": None,
            "occurrence_count": 4,
            "episode_count": 3,
            "contexts": [],
        }
    }
    p = ga.propose({"Hazzard": 4}, {"Hazzard"}, ["Hazard"], candidates=cands, anchors={"Hazard"})[0]
    assert p["source"] == ga.SOURCE_TRANSCRIPT and p["settled_target"] == "Hazard"
    assert p["episode_count"] == 3 and p["occurrence_count"] == 4


def test_acquire_sends_a_new_transcript_term_to_review_with_its_evidence(tmp_path, monkeypatch):
    gp = tmp_path / "One Pace.json"
    gp.write_text(json.dumps({"show": "One Pace", "names": ["Vergo"]}))
    _write_conf(tmp_path, "Ep01", ["We met Whitestrom there.", "Then Whitestrom left.", "Nobody trusts Whitestrom."])
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda *a, **k: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda *a, **k: ["Whitestorm"])
    rep = ga.acquire(str(gp), str(tmp_path), apply=True)
    assert rep["applied"] == 0
    g = json.loads(gp.read_text())
    assert g["flagged"]["Whitestrom"]["reason"] == "transcript-new-term"
    assert g["flagged"]["Whitestrom"]["canonical"] == "Whitestorm"
    assert g["flagged"]["Whitestrom"]["source"] == ga.SOURCE_TRANSCRIPT
    assert g["flagged"]["Whitestrom"]["episode_count"] == 1 and g["flagged"]["Whitestrom"]["scope"] == 1
    assert g["flagged"]["Whitestrom"]["context"]  # I4: evidence survives the new gate
    assert "Whitestrom" not in g.get("hard_fixes", {})


def test_acquire_auto_applies_a_near_miss_of_a_name_from_an_independent_source(tmp_path, monkeypatch):
    gp = tmp_path / "One Pace.json"
    gp.write_text(json.dumps({"show": "One Pace", "names": ["Hazard"]}))
    _write_conf(tmp_path, "Ep01", ["We reached Hazzard at dawn.", "Then Hazzard burned."])
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda *a, **k: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda *a, **k: ["Hazard"])
    rep = ga.acquire(str(gp), str(tmp_path), apply=True)
    assert rep["applied"] == 1 and rep["scope"] == 1
    g = json.loads(gp.read_text())
    assert g["hard_fixes"]["Hazzard"] == "Hazard"
    assert g["acquired"]["Hazzard"]["settled_target"] == "Hazard"
    assert g["acquired"]["Hazzard"]["scope"] == 1


def test_review_items_carries_the_possessive_crossing_evidence():
    # Task 12 carry-over: a queue entry that arrives without the counts it escalated on
    # cannot be reviewed. Every layer records WHY it escalated.
    gloss = {"flagged": {"Traffy": {"reason": "possessive_floor_crossing", "bare": 2, "possessive": 3}}}
    item = ga.review_items(gloss)[0]
    assert item["bare"] == 2 and item["possessive"] == 3
    assert item["reason"] == "possessive_floor_crossing"


def test_review_items_still_normalises_a_legacy_string_entry():
    item = ga.review_items({"flagged": {"Yuji": "no-match"}})[0]
    assert item["reason"] == "no-match" and item["context"] == [] and item["canonical"] == ""


# --- _write_json: mode and tmp hygiene ---------------------------------------------------


def test_write_json_preserves_the_existing_files_mode(tmp_path):
    import os

    gp = tmp_path / "g.json"
    gp.write_text("{}")
    os.chmod(gp, 0o640)

    ga._write_json(str(gp), {"a": 1})

    assert os.stat(gp).st_mode & 0o777 == 0o640
    assert json.loads(gp.read_text()) == {"a": 1}


def test_write_json_removes_the_tmp_on_any_exception_and_keeps_the_original(tmp_path):
    gp = tmp_path / "g.json"
    gp.write_text('{"keep": true}')

    with pytest.raises(TypeError):  # NOT an OSError
        ga._write_json(str(gp), {"bad": object()})

    assert not (tmp_path / "g.json.tmp").exists()
    assert json.loads(gp.read_text()) == {"keep": True}


# --- curated hard_fixes (keys NOT in `acquired`) are never popped or overwritten -----------


def _prop(variant, canonical, verdict, reason="dominant"):
    return {
        "variant": variant,
        "canonical": canonical,
        "variant_count": 5,
        "canonical_count": 50,
        "score": 0.9,
        "verdict": verdict,
        "reason": reason,
        "bound": 0.5,
    }


def test_a_flag_verdict_never_removes_a_curated_hard_fix():
    gloss = {"show": "Digimon", "hard_fixes": {"Edamon": "Etemon"}}
    g = ga.apply_proposals(gloss, [_prop("Edamon", "Datamon", "flag", "unseen-needs-evidence")], run_id="r1")
    assert g["hard_fixes"] == {"Edamon": "Etemon"}, "curated fix must survive a non-apply verdict"


def test_an_apply_verdict_never_overwrites_a_curated_hard_fix_and_records_the_conflict():
    gloss = {"show": "Digimon", "hard_fixes": {"Edimon": "Etemon"}}
    g = ga.apply_proposals(gloss, [_prop("Edimon", "Devimon", "apply", "context-merged")], run_id="r1")
    assert g["hard_fixes"] == {"Edimon": "Etemon"}
    assert "Edimon" not in g.get("acquired", {}), "a refused write must not claim ownership of the curated key"
    assert g["flagged"]["Edimon"]["reason"] == "conflicts-with-curated-fix"
    assert g["flagged"]["Edimon"]["canonical"] == "Devimon"


def test_an_apply_verdict_agreeing_with_a_curated_fix_changes_nothing():
    gloss = {"show": "Digimon", "hard_fixes": {"Edimon": "Etemon"}}
    g = ga.apply_proposals(gloss, [_prop("Edimon", "Etemon", "apply")], run_id="r1")
    assert g["hard_fixes"] == {"Edimon": "Etemon"}
    assert "Edimon" not in g.get("acquired", {}), "must stay curated, not become re-evaluable"
    assert not g.get("flagged")


def test_acquire_written_fixes_are_still_replaced_and_removed():  # guard: unchanged behaviour
    acq = {"A": {"canonical": "Old"}, "B": {"canonical": "Bee"}}
    gloss = {"show": "S", "hard_fixes": {"A": "Old", "B": "Bee"}, "acquired": acq}
    g = ga.apply_proposals(gloss, [_prop("A", "New", "apply"), _prop("B", "Bee", "flag", "share-too-close")], run_id="r2")
    assert g["hard_fixes"] == {"A": "New"}
    assert "B" not in g["acquired"] and g["flagged"]["B"]["reason"] == "share-too-close"


def test_rejecting_a_flag_keeps_a_curated_hard_fix_and_does_not_mark_it_known():
    flagged = {"Mojomon": {"reason": "share-too-close", "canonical": "Mojyamon"}}
    gloss = {"show": "S", "hard_fixes": {"Mojomon": "Mojyamon"}, "flagged": flagged}
    g = ga.record_decision(gloss, "Mojomon", accept=False)
    assert g["hard_fixes"] == {"Mojomon": "Mojyamon"}
    assert "Mojomon" not in g.get("known", []), "never both hard-fixed and known"
    assert "Mojomon" not in g.get("flagged", {})


def test_rejecting_a_flag_still_removes_an_acquire_written_fix():  # guard
    gloss = {
        "show": "S",
        "hard_fixes": {"Zolo": "Zoro"},
        "acquired": {"Zolo": {"canonical": "Zoro"}},
        "flagged": {"Zolo": {"reason": "x", "canonical": "Zoro"}},
    }
    g = ga.record_decision(gloss, "Zolo", accept=False)
    assert "hard_fixes" not in g and "acquired" not in g


def test_accepting_any_flag_is_the_explicit_override_of_a_curated_fix():
    # Round 3: a human who presses y has seen term and canonical, so the yes overrides in every case; the
    # earlier rule (only a conflicts-with-curated-fix flag could be accepted, others were re-labelled and
    # needed a second review) made the first y a silent no-op.
    gloss = {
        "show": "S",
        "hard_fixes": {"Edimon": "Etemon"},
        "flagged": {"Edimon": {"reason": "share-too-close", "canonical": "Devimon"}},
    }
    g = ga.record_decision(gloss, "Edimon", accept=True)
    assert g["hard_fixes"] == {"Edimon": "Devimon"}
    assert g["acquired"]["Edimon"]["run"] == "review"
    assert "Edimon" not in g.get("flagged", {})


def test_a_human_accepting_a_conflict_flag_overrides_the_curated_fix():  # guard: round-2 behaviour, passes on round-2 code
    gloss = {
        "show": "S",
        "hard_fixes": {"Edimon": "Etemon"},
        "flagged": {"Edimon": {"reason": "conflicts-with-curated-fix", "canonical": "Devimon"}},
    }
    g = ga.record_decision(gloss, "Edimon", accept=True)
    assert g["hard_fixes"] == {"Edimon": "Devimon"}
    assert g["acquired"]["Edimon"]["run"] == "review"
    assert "Edimon" not in g.get("flagged", {})
    assert "Edimon" not in g.get("known", [])


# --- round 2: case-insensitive keys, human-approved fixes, both-states, hand edits ---------


def test_a_lowercase_curated_key_blocks_a_differently_cased_apply():
    gloss = {"show": "S", "hard_fixes": {"zolo": "Zoro"}}
    g = ga.apply_proposals(gloss, [_prop("Zolo", "Devimon", "apply")], run_id="r1")
    assert g["hard_fixes"] == {"zolo": "Zoro"}, "no second key differing only by case"
    assert g["flagged"]["Zolo"]["reason"] == "conflicts-with-curated-fix"


def test_a_capitalised_curated_key_blocks_a_lowercase_apply():
    gloss = {"show": "S", "hard_fixes": {"Zolo": "Zoro"}}
    g = ga.apply_proposals(gloss, [_prop("zolo", "Devimon", "apply")], run_id="r1")
    assert g["hard_fixes"] == {"Zolo": "Zoro"}


def test_a_flag_verdict_keeps_a_case_variant_curated_key():
    gloss = {"show": "S", "hard_fixes": {"zolo": "Zoro"}}
    g = ga.apply_proposals(gloss, [_prop("Zolo", "Devimon", "flag", "share-too-close")], run_id="r1")
    assert g["hard_fixes"] == {"zolo": "Zoro"}
    assert g["flagged"]["Zolo"]["reason"] == "conflicts-with-curated-fix"


def test_replacing_an_acquire_written_fix_never_leaves_two_case_variants():
    gloss = {"show": "S", "hard_fixes": {"zolo": "Old"}, "acquired": {"zolo": {"canonical": "Old", "run": "r0"}}}
    g = ga.apply_proposals(gloss, [_prop("Zolo", "New", "apply")], run_id="r1")
    assert g["hard_fixes"] == {"Zolo": "New"}
    assert list(g["acquired"]) == ["Zolo"]


def test_human_approved_fixes_are_protected_like_curated_ones():
    gloss = {
        "show": "S",
        "hard_fixes": {"Vedamon": "Vademon"},
        "acquired": {"Vedamon": {"canonical": "Vademon", "run": "review"}},
    }
    g = ga.apply_proposals(gloss, [_prop("Vedamon", "Datamon", "flag", "unseen-needs-evidence")], run_id="r1")
    assert g["hard_fixes"] == {"Vedamon": "Vademon"}
    assert g["acquired"]["Vedamon"]["run"] == "review"
    g = ga.apply_proposals(g, [_prop("Vedamon", "Datamon", "apply")], run_id="r2")
    assert g["hard_fixes"] == {"Vedamon": "Vademon"}
    assert g["acquired"]["Vedamon"]["run"] == "review"
    assert g["flagged"]["Vedamon"]["reason"] == "conflicts-with-curated-fix"


def test_a_known_verdict_on_a_curated_key_does_not_also_mark_it_known():
    gloss = {"show": "S", "hard_fixes": {"Edamon": "Etemon"}}
    g = ga.apply_proposals(gloss, [_prop("Edamon", "Etemon", "known", "short-form")], run_id="r1")
    assert g["hard_fixes"] == {"Edamon": "Etemon"}
    assert "Edamon" not in g.get("known", [])


def test_a_flag_that_disagrees_with_a_curated_fix_is_recorded_as_a_conflict():
    gloss = {"show": "S", "hard_fixes": {"Edamon": "Etemon"}}
    g = ga.apply_proposals(gloss, [_prop("Edamon", "Datamon", "flag", "unseen-needs-evidence")], run_id="r1")
    assert g["flagged"]["Edamon"]["reason"] == "conflicts-with-curated-fix"
    assert g["flagged"]["Edamon"]["canonical"] == "Datamon"


def test_a_hand_edited_acquire_fix_is_left_alone():
    gloss = {"show": "S", "hard_fixes": {"A": "Mine"}, "acquired": {"A": {"canonical": "Orig", "run": "r1"}}}
    g = ga.apply_proposals(gloss, [_prop("A", "Orig", "flag", "share-too-close")], run_id="r2")
    assert g["hard_fixes"] == {"A": "Mine"}
    g = ga.apply_proposals(gloss, [_prop("A", "Other", "apply")], run_id="r2")
    assert g["hard_fixes"] == {"A": "Mine"}


def test_rejecting_a_review_approved_fix_keeps_it():
    gloss = {
        "show": "S",
        "hard_fixes": {"Vedamon": "Vademon"},
        "acquired": {"Vedamon": {"canonical": "Vademon", "run": "review"}},
        "flagged": {"Vedamon": {"reason": "x", "canonical": "Datamon"}},
    }
    g = ga.record_decision(gloss, "Vedamon", accept=False)
    assert g["hard_fixes"] == {"Vedamon": "Vademon"} and g["acquired"]["Vedamon"]["run"] == "review"
    assert "Vedamon" not in g.get("known", [])


# --- round 3: a rejected conflict stays rejected; flagged and settled are case-insensitive ---


def test_a_rejected_conflict_is_not_proposed_or_flagged_again():
    gloss = {
        "show": "S",
        "hard_fixes": {"Edimon": "Etemon"},
        "flagged": {"Edimon": {"reason": "conflicts-with-curated-fix", "canonical": "Devimon"}},
    }
    g = ga.record_decision(gloss, "Edimon", accept=False)
    assert g["hard_fixes"] == {"Edimon": "Etemon"} and "Edimon" not in g.get("known", [])
    assert "edimon" in ga._settled(g), "the next sweep must treat the term as settled"
    props = ga.propose({"Edimon": 9, "Devimon": 50}, {"Edimon", "Devimon"}, ["Devimon"], ga._settled(g))
    assert not [p for p in props if p["variant"] == "Edimon"]
    g2 = ga.apply_proposals(g, [_prop("Edimon", "Devimon", "apply")], run_id="r2")
    assert g2["hard_fixes"] == {"Edimon": "Etemon"}


def test_the_reject_record_is_protected_from_revert_and_acquire():
    gloss = {"show": "S", "hard_fixes": {"Edimon": "Etemon"}, "flagged": {"Edimon": {"reason": "x", "canonical": "Devimon"}}}
    g = ga.record_decision(gloss, "Edimon", accept=False)
    assert ga.revert(g)["hard_fixes"] == {"Edimon": "Etemon"}


def test_settled_matches_case_insensitively():
    g = {"acquired": {"zolo": {"canonical": "Zoro", "run": "r"}}}
    props = ga.propose({"Zolo": 9, "Zoro": 50}, {"Zolo", "Zoro"}, ["Zoro"], ga._settled(g))
    assert not [p for p in props if p["variant"] == "Zolo"]


def test_a_flag_verdict_replaces_a_case_variant_flag():
    gloss = {"show": "S", "flagged": {"zolo": {"reason": "old", "canonical": "Zoro"}}}
    g = ga.apply_proposals(gloss, [_prop("Zolo", "Zoro", "flag", "share-too-close")], run_id="r1")
    assert list(g["flagged"]) == ["Zolo"]


def test_a_review_decision_finds_a_flag_whose_case_differs():
    gloss = {"show": "S", "flagged": {"zolo": {"reason": "share-too-close", "canonical": "Zoro"}}}
    g = ga.record_decision(gloss, "Zolo", accept=True)
    assert g["hard_fixes"] == {"zolo": "Zoro"}, "round 4: the stored flag's case is reused, no second spelling"
    assert "flagged" not in g


# --- round 4: known is case-insensitive, null fields, settled records, stored-key case ---


def test_an_apply_verdict_clears_a_case_variant_known_entry():
    g = ga.apply_proposals({"show": "S", "known": ["edimon"]}, [_prop("Edimon", "Devimon", "apply")], run_id="r1")
    assert "known" not in g and g["hard_fixes"] == {"Edimon": "Devimon"}


def test_a_known_verdict_does_not_duplicate_a_case_variant():
    g = ga.apply_proposals({"show": "S", "known": ["edimon"]}, [_prop("Edimon", "Devimon", "known", "short-form")], run_id="r1")
    assert g["known"] == ["edimon"]


def test_accepting_a_flag_clears_a_case_variant_known_entry():
    gloss = {"show": "S", "known": ["edimon"], "flagged": {"Edimon": {"reason": "x", "canonical": "Devimon"}}}
    g = ga.record_decision(gloss, "Edimon", accept=True)
    assert "known" not in g and g["hard_fixes"] == {"Edimon": "Devimon"}


def test_rejecting_a_flag_does_not_duplicate_a_case_variant_known_entry():
    gloss = {"show": "S", "known": ["EDIMON"], "flagged": {"Edimon": {"reason": "x", "canonical": "Devimon"}}}
    assert ga.record_decision(gloss, "Edimon", accept=False)["known"] == ["EDIMON"]


NULLS = {"known": None, "acquired": None, "flagged": None, "hard_fixes": None}


def test_explicit_null_fields_do_not_crash_any_reader():
    assert ga._settled(dict(NULLS)) == set()
    assert ga.apply_proposals(dict(NULLS), [_prop("Zolo", "Zoro", "apply")], run_id="r1")["hard_fixes"] == {"Zolo": "Zoro"}
    ga.revert(dict(NULLS))  # must not raise
    g = {**NULLS, "flagged": {"Zolo": {"reason": "x", "canonical": "Zoro"}}}
    assert ga.record_decision(g, "Zolo", accept=True)["hard_fixes"] == {"Zolo": "Zoro"}
    rejected = ga.record_decision({**NULLS, "flagged": {"Zolo": {"reason": "x", "canonical": "Zoro"}}}, "Zolo", accept=False)
    assert rejected["known"] == ["Zolo"]


def test_accepting_a_flag_that_matches_the_curated_value_settles_it():
    gloss = {
        "show": "S",
        "hard_fixes": {"Edimon": "Etemon"},
        "flagged": {"Edimon": {"reason": "share-too-close", "canonical": "Etemon"}},
    }
    g = ga.record_decision(gloss, "Edimon", accept=True)
    assert g["hard_fixes"] == {"Edimon": "Etemon"} and "known" not in g and "flagged" not in g
    assert "edimon" in ga._settled(g), "else the next sweep re-proposes and re-flags it forever"


def test_a_settle_record_stops_counting_once_its_fix_is_deleted_by_hand():
    gloss = {"show": "S", "hard_fixes": {"Edimon": "Etemon"}, "flagged": {"Edimon": {"reason": "x", "canonical": "Devimon"}}}
    g = ga.record_decision(gloss, "Edimon", accept=False)
    assert "edimon" in ga._settled(g)
    del g["hard_fixes"]["Edimon"]
    assert "edimon" not in ga._settled(g)
    g["hard_fixes"] = {"edimon": "Etemon"}  # load_dict lowercases keys: still the same fix
    assert "edimon" in ga._settled(g)


def test_a_human_approved_additive_entry_still_settles_without_a_hard_fix():  # guard: unchanged behaviour
    assert "foo" in ga._settled({"acquired": {"Foo": {"canonical": "Foo Bar", "run": "review", "reason": "human-approved"}}})


def test_a_decision_reuses_the_stored_keys_case():
    gloss = {"show": "S", "hard_fixes": {"zolo": "Old"}, "flagged": {"zolo": {"reason": "x", "canonical": "Zoro"}}}
    g = ga.record_decision(gloss, "Zolo", accept=True)
    assert list(g["hard_fixes"]) == ["zolo"] and list(g["acquired"]) == ["zolo"]


def test_acquire_tier_b_skips_a_rejected_settled_term(tmp_path, monkeypatch):
    """#385: a term a person rejected (now in `known`) is not re-flagged by tier B."""
    gp = tmp_path / "One Pace.json"
    gp.write_text(json.dumps({"show": "One Pace", "known": ["Kasumi"]}))
    _write_conf(tmp_path, "Ep01", ["I saw Kasumi walk.", "I saw Kasumi again.", "I saw Kasumi thrice."] * 3)
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda *a, **k: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda *a, **k: ["Shirahoshi", "Misty"])
    called = []
    monkeypatch.setattr(
        ga.glossary_verify,
        "adjudicate",
        lambda term, *a, **k: called.append(term) or {"canonical": "Misty", "confidence": "high", "dub_note": ""},
    )
    rep = ga.acquire(str(gp), str(tmp_path), apply=True)
    assert called == [] and rep["tier_b"] == {}
    assert "Kasumi" not in json.loads(gp.read_text()).get("flagged", {})


def test_acquire_tier_b_does_not_replace_another_producers_flag(tmp_path, monkeypatch):
    """#385: tier B may not overwrite a flag another producer already owns."""
    gp = tmp_path / "One Pace.json"
    orig_flags = {"Kasumi": {"reason": "common-word", "canonical": "Kasumi"}}
    gp.write_text(json.dumps({"show": "One Pace", "flagged": orig_flags}))
    _write_conf(tmp_path, "Ep01", ["I saw Kasumi walk.", "I saw Kasumi again.", "I saw Kasumi thrice."] * 3)
    monkeypatch.setattr(ga.glossary_verify, "resolve_wiki", lambda *a, **k: "https://x/api.php")
    monkeypatch.setattr(ga.glossary_verify, "fetch_titles", lambda *a, **k: ["Shirahoshi", "Misty"])
    monkeypatch.setattr(
        ga.glossary_verify, "adjudicate", lambda *a, **k: {"canonical": "Misty", "confidence": "high", "dub_note": ""}
    )
    rep = ga.acquire(str(gp), str(tmp_path), apply=True)
    assert rep["tier_b"] == {"Kasumi": "Misty"}
    assert json.loads(gp.read_text())["flagged"]["Kasumi"] == orig_flags["Kasumi"]


def test_context_lines_matches_whole_words_for_words_with_punctuation(tmp_path):
    """#392: the faster matcher keeps whole-word semantics for hyphen, apostrophe and multi-word terms."""
    _write_conf(
        tmp_path,
        "Ep01",
        [
            "I saw Kin'emon and Xorvax-Kid today.",
            "Kinemon and Xorvax and Roronoa Zoro walked.",
            "Roronoa  Zoro and Kinemonx are not hits.",
        ],
    )
    ctx = ga.context_lines(str(tmp_path), ["Kin'emon", "Xorvax-Kid", "Roronoa Zoro", "Kinemon", "Xorvax"])
    assert ctx["Kin'emon"] == ["I saw Kin'emon and Xorvax-Kid today."]
    assert ctx["Xorvax-Kid"] == ["I saw Kin'emon and Xorvax-Kid today."]
    assert ctx["Roronoa Zoro"] == ["Kinemon and Xorvax and Roronoa Zoro walked."]
    assert ctx["Kinemon"] == ["Kinemon and Xorvax and Roronoa Zoro walked."]
    assert ctx["Xorvax"] == ["I saw Kin'emon and Xorvax-Kid today.", "Kinemon and Xorvax and Roronoa Zoro walked."]


def test_context_lines_scales_with_lines_plus_terms(tmp_path):
    """#392: 4,000 terms over 20,000 lines must not be a lines x terms regex scan (was ~13 s).

    Most terms never occur, as rare names do, so filled terms cannot shrink the old per-term scan."""
    import time

    lines = [f"I saw Token{i % 100} and Persona today." for i in range(20000)]
    _write_conf(tmp_path, "Ep01", lines)
    tokens = [f"Token{i}" for i in range(3999)] + ["Persona"]
    start = time.monotonic()
    ctx = ga.context_lines(str(tmp_path), tokens, limit=1)
    elapsed = time.monotonic() - start
    assert ctx["Token23"] == ["I saw Token23 and Persona today."]
    assert ctx["Token3000"] == []
    assert elapsed < 3.0, f"context_lines took {elapsed:.1f}s for 4,000 terms over 20,000 lines"


def test_context_lines_stays_linear_when_one_term_never_fills(tmp_path):
    """#392: the early-exit check must not rescan every filled term after each line (was ~2 s)."""
    import time

    _write_conf(tmp_path, "Ep01", [f"I saw Token{i % 3999} today." for i in range(20000)])
    tokens = [f"Token{i}" for i in range(3999)] + ["Absent"]
    start = time.monotonic()
    ctx = ga.context_lines(str(tmp_path), tokens, limit=1)
    elapsed = time.monotonic() - start
    assert ctx["Token3998"] == ["I saw Token3998 today."] and ctx["Absent"] == []
    assert elapsed < 0.7, f"context_lines took {elapsed:.1f}s with 3,999 filled terms and one absent"
