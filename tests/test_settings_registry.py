"""[S-1] The settings registry: schema, first-wave coverage, validation and the environment round trip."""

import os
import re

import pytest

import settings_registry as reg

FIRST_WAVE = {
    "general": ["REVIEW_PORT", "REVIEW_BIND", "FEEDBACK_PROMPT"],
    "library": ["REQUIRE_ENG", "SKIP_IF_SRT", "KEEP_LANGS", "SUB_LANGS", "MIN_FREE_GB", "REMOTE_PATH_MAPPINGS"],
    "transcription": [
        "WHISPER_MODEL",
        "COMPUTE_TYPE",
        "WHISPER_BEAM_SIZE",
        "ASR_DEVICE",
        "ASR_MONTHLY_LIMIT_USD",
        "ASR_FALLBACK_TO_LOCAL",
        "ASR_BACKEND",
        "ASR_PROVIDER_TEST_CLIP",
        "ASR_API_KEY_ENV",
    ],
    "glossary": [
        "ACQUIRE",
        "ACQUIRE_APPLY",
        "VERIFY",
        "GLOSSARY_ARC_TAGS",
        "VERIFY_ARC_GATE",
        "MINE_MIN_COUNT",
        "ACQUIRE_MIN_SIM",
        "VERIFY_DECISION_TAU",
    ],
    "repair": [
        "REPAIR",
        "DECISIONS_APPLY",
        "REPAIR_UNANCHORED",
        "RESTORE_PUNCTUATION",
        "REPAIR_AUTO_DISMISS_WORDS",
        "REPAIR_KEEP_NAME_PARTS",
        "REPAIR_EPISODE_DEADLINE",
    ],
    "output": [
        "DUB_FANSUB_FONT",
        "SIGNS_CROSS_TRACK_DEDUP",
        "OUTPUT_MODE",
        "OUTPUT_SUFFIX",
        "MUX_BACKUP_DAYS",
        "MUX_BACKUP_MIN_FREE_PCT",
        "REVIEW_GATE_SHOWS",
        "REVIEW_GATE_STALE_DAYS",
        "MERGE_INTERVAL",
    ],
    "schedule": ["MERGE_WINDOW", "WATCH_QUEUE_WINDOW_DAYS", "WATCH_QUEUE_PIN", "LIBRARY_SWEEP"],
    "connect": [
        "PLEX_URL",
        "PLEX_TOKEN",
        "PLEX_SECTION",
        "WATCHSTATE_URL",
        "WATCHSTATE_API_KEY",
        "CONTRIBUTE_URL",
        "WEBHOOK_TOKEN",
    ],
}
FIELDS = ("key", "category", "label", "help", "type", "default", "advanced", "applies", "scope", "editable", "secret")


def test_schema_lists_every_first_wave_key_with_the_spec_fields():
    schema = reg.schema()
    by_key = {s["key"]: s for s in schema["settings"]}
    for category, keys in FIRST_WAVE.items():
        for key in keys:
            entry = by_key[key]
            assert entry["category"] == category and entry["editable"] is True, key
            assert all(field in entry for field in FIELDS), key
            assert entry["help"].strip() and entry["label"].strip(), key


def test_the_categories_are_the_nine_in_the_spec_order():
    assert [c["id"] for c in reg.schema()["categories"]] == [
        "general",
        "library",
        "transcription",
        "glossary",
        "repair",
        "connections",
        "output",
        "schedule",
        "connect",
    ]
    assert all(c["label"] and c["summary"] for c in reg.CATEGORIES)


def test_only_the_three_spec_keys_are_advanced_in_the_first_wave():
    advanced = {k for k, e in reg.REGISTRY.items() if e["first_wave"] and e["advanced"]}
    assert advanced == {"ACQUIRE_MIN_SIM", "VERIFY_DECISION_TAU", "REPAIR_EPISODE_DEADLINE"}


def test_restart_means_a_server_or_container_scope_and_back():
    for key, entry in reg.REGISTRY.items():
        reads_at_boot = set(entry["scope"]) <= {"server", "container"}
        assert (entry["applies"] == "restart") == reads_at_boot, key


def test_celeris_api_key_is_a_bootstrap_secret_row():
    entry = reg.REGISTRY["CELERIS_API_KEY"]
    assert entry["category"] == "connections" and entry["type"] == "secret" and entry["secret"] is True
    assert entry["managed_by"] == "bootstrap" and entry["editable"] is False
    assert entry["applies"] == "next_show" and set(entry["scope"]) == {"gen", "merge"}
    assert entry["label"] and entry["help"]


def test_the_local_decision_provider_settings_have_registry_rows():
    provider = reg.REGISTRY["VERIFY_DECISION_PROVIDER"]
    assert provider["category"] == "connections" and provider["default"] == ""
    assert provider["managed_by"] == "connections" and provider["editable"] is False
    key = reg.REGISTRY["LOCAL_DECISION_API_KEY"]
    assert key["category"] == "connections" and key["type"] == "secret" and key["secret"] is True
    assert key["managed_by"] == "bootstrap" and key["applies"] == "next_show" and set(key["scope"]) == {"gen", "merge"}


def test_only_first_wave_entries_are_editable_and_secrets_are_flagged():
    assert {k for k, e in reg.REGISTRY.items() if e["editable"]} == {k for keys in FIRST_WAVE.values() for k in keys}
    assert {k for k, e in reg.REGISTRY.items() if e["secret"] and e["editable"]} == {
        "PLEX_TOKEN",
        "WATCHSTATE_API_KEY",
        "WEBHOOK_TOKEN",
    }


def test_verify_decision_model_has_no_default():
    entry = reg.REGISTRY["VERIFY_DECISION_MODEL"]
    assert entry["default"] == "" and entry["managed_by"] == "connections"


def test_validate_accepts_canonical_values_and_rejects_the_rest():
    assert reg.validate("REQUIRE_ENG", False) is False
    assert reg.validate("WHISPER_BEAM_SIZE", 5) == 5
    assert reg.validate("MIN_FREE_GB", 5) == 5.0
    assert reg.validate("COMPUTE_TYPE", "float16") == "float16"
    assert reg.validate("REVIEW_GATE_SHOWS", "Show A:Show B") == "Show A:Show B"
    for key, bad, message in [
        ("REQUIRE_ENG", 1, "must be true or false"),
        ("WHISPER_BEAM_SIZE", True, "must be a whole number"),
        ("WHISPER_BEAM_SIZE", 99, "must be between 1 and 20"),
        ("COMPUTE_TYPE", "int3", "must be one of"),
        ("ACQUIRE_MIN_SIM", 1.5, "must be between 0 and 1"),
        ("REVIEW_PORT", 0, "must be between 1 and 65535"),
        ("MERGE_WINDOW", "9-5", "use HH:MM-HH:MM"),
        ("PLEX_URL", "http://user:pw@plex.lan:32400", "must not contain a user name or password"),
        ("PLEX_URL", "ftp://plex.lan", "must be an http(s) URL"),
        ("PLEX_URL", "http://plex.lan/$(id)", "must be an http(s) URL"),
        ("WATCH_QUEUE_PIN", "two\nlines", "one line"),
        ("NOT_A_KEY", 1, "unknown setting"),
        ("PLEX_TOKEN", "abc", "secret field"),
        ("REVIEW_GATE_SHOWS", "One,Two", "use colon-separated show folder names"),
    ]:
        with pytest.raises(reg.Invalid, match=re.escape(message)):
            reg.validate(key, bad)


def test_environment_strings_round_trip_through_the_registry():
    assert reg.from_env("REQUIRE_ENG", "0") == (False, True)
    assert reg.from_env("REQUIRE_ENG", "banana") == ("banana", False)
    assert reg.from_env("ACQUIRE_APPLY", "dry-run") == (False, True)
    assert reg.from_env("WHISPER_BEAM_SIZE", "7") == (7, True)
    assert reg.from_env("WHISPER_BEAM_SIZE", "") == (None, True)
    assert reg.from_env("MIN_FREE_GB", "2.5") == (2.5, True)
    assert reg.to_env(True) == "1" and reg.to_env(False) == "0" and reg.to_env(7) == "7" and reg.to_env(0.72) == "0.72"


def test_keys_for_scope_hands_a_merge_pass_the_gen_keys_too():
    assert "WHISPER_BEAM_SIZE" in reg.keys_for_scope("gen")
    assert "REPAIR_UNANCHORED" not in reg.keys_for_scope("gen")
    assert {"WHISPER_BEAM_SIZE", "REPAIR_UNANCHORED"} <= set(reg.keys_for_scope("merge"))
    assert "REVIEW_PORT" in reg.keys_for_scope("server") and "MERGE_INTERVAL" in reg.keys_for_scope("container")


def test_anime_order_is_read_only_and_not_first_wave():
    assert "ANIME_ORDER" in reg.REGISTRY
    entry = reg.REGISTRY["ANIME_ORDER"]
    assert entry["editable"] is False
    assert entry["first_wave"] is False
    assert entry["category"] == "schedule"
    assert entry["type"] == "string"


def test_review_gate_shows_and_stale_days_help_and_rules():
    shows = reg.REGISTRY["REVIEW_GATE_SHOWS"]
    assert "colon-separated" in shows["help"].lower()
    assert "comma" not in shows["help"].lower()
    stale = reg.REGISTRY["REVIEW_GATE_STALE_DAYS"]
    assert "log line" in stale["help"].lower()


def test_pinned_scopes_for_decisions_requests_schedule_heartbeat():
    assert set(reg.REGISTRY["DECISIONS_DIR"]["scope"]) == {"merge", "server"}
    assert set(reg.REGISTRY["REQUESTS_DIR"]["scope"]) == {"gen", "server"}
    assert set(reg.REGISTRY["SCHEDULE_FILE"]["scope"]) == {"gen", "server"}
    assert set(reg.REGISTRY["HEARTBEAT_PATH"]["scope"]) == {"container", "gen", "merge", "server"}


def test_path_list_validation_accepts_absolute_and_rejects_relative():
    assert reg.validate("MUX_ROOTS", "/data/a:/data/b") == "/data/a:/data/b"
    assert reg.validate("MUX_ROOTS", "") == ""
    for bad in ("relative/path", "/absolute:relative", "rel/one:/data/two"):
        with pytest.raises(reg.Invalid, match="must be absolute paths separated by colons"):
            reg.validate("MUX_ROOTS", bad)


def test_from_env_rejects_bad_enum_and_malformed_numbers():
    assert reg.from_env("COMPUTE_TYPE", "invalid_enum") == ("invalid_enum", False)
    assert reg.from_env("WHISPER_BEAM_SIZE", "not_an_int") == ("not_an_int", False)
    assert reg.from_env("MIN_FREE_GB", "not_a_float") == ("not_a_float", False)
    assert reg.from_env("MIN_FREE_GB", "nan") == ("nan", False)
    assert reg.from_env("MIN_FREE_GB", "inf") == ("inf", False)
    assert reg.from_env("MIN_FREE_GB", "-inf") == ("-inf", False)


def test_url_help_mentions_tokens():
    for key in ("PLEX_URL", "WATCHSTATE_URL", "GITHUB_WIKI", "FORGEJO_WIKI"):
        assert "tokens belong in a secret field" in reg.REGISTRY[key]["help"]


def test_the_web_category_list_matches_the_registry():
    """web/src/lib/route.js hard-codes the nine categories so the sidebar can render before the schema loads."""
    text = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "src", "lib", "route.js")).read()
    listed = re.findall(r"\{ id: '([a-z]+)', label: '([A-Za-z]+)' \}", text)
    assert listed == [(c["id"], c["label"]) for c in reg.CATEGORIES]


def test_a_url_with_a_query_or_fragment_is_refused_everywhere():
    assert "query" in reg.url_problem("http://127.0.0.1:32400/?X-Plex-Token=abc")
    assert "query" in reg.url_problem("http://127.0.0.1:32400/#frag")
    assert reg.url_problem("http://127.0.0.1:32400/path") == ""
    with pytest.raises(reg.Invalid):
        reg.validate("PLEX_URL", "http://127.0.0.1:32400/?X-Plex-Token=abc")


def test_rescan_interval_is_read_by_the_server_too():
    assert set(reg.REGISTRY["RESCAN_INTERVAL"]["scope"]) == {"gen", "server"}


def test_library_sweep_is_an_editable_bool_read_by_the_builder_and_the_merge_pass():
    entry = reg.REGISTRY["LIBRARY_SWEEP"]
    assert (entry["type"], entry["default"], entry["applies"]) == ("bool", True, "next_sweep")
    assert set(entry["scope"]) == {"gen", "merge"}
    assert entry["label"] == "Sweep the whole library"
    assert "only runs queued requests" in entry["help"]
    assert reg.from_env("LIBRARY_SWEEP", "off") == (False, True)


def test_verify_and_repair_stage_switches_are_admin_editable_default_on():
    verify = reg.REGISTRY["VERIFY"]
    assert (verify["category"], verify["type"], verify["default"], verify["scope"], verify["applies"]) == (
        "glossary",
        "bool",
        True,
        ["gen"],
        "next_show",
    )
    assert verify["label"] == "Verify glossary" and verify["editable"] is True and verify["secret"] is False
    assert "Off skips" in verify["help"] and "arc tagging" in verify["help"].lower()
    repair = reg.REGISTRY["REPAIR"]
    assert (repair["category"], repair["type"], repair["default"], repair["scope"], repair["applies"]) == (
        "repair",
        "bool",
        True,
        ["merge"],
        "next_merge_pass",
    )
    assert repair["label"] == "Repair" and repair["editable"] is True and repair["secret"] is False
    assert "Off holds episodes before repair; nothing is muxed or stamped until it is back on" in repair["help"]
    for key in ("VERIFY", "REPAIR"):
        assert reg.validate(key, True) is True and reg.validate(key, False) is False
        assert reg.from_env(key, "off") == (False, True) and reg.from_env(key, "1") == (True, True)


def test_keep_langs_default_drops_dutch_in_the_registry_and_in_mux():
    """One default, two places (mux.py reads the env itself, the registry documents it): they must agree, and neither keeps
    Dutch, which a muxed file only needs when its original language is Dutch (detected per file and added anyway)."""
    import subprocess
    import sys

    env = {k: v for k, v in os.environ.items() if k != "KEEP_LANGS"}
    out = subprocess.run(
        [sys.executable, "-c", "import mux; print(','.join(sorted(mux.KEEP_LANGS)))"],
        env=env,
        cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    registry_default = reg.REGISTRY["KEEP_LANGS"]["default"]
    assert registry_default == "eng,en,und,"
    assert set(out.split(",")) == set(registry_default.split(","))
    assert not {"dut", "nld", "nl"} & set(out.split(","))


def test_review_gate_shows_help_says_it_holds_unreviewed_repairs_not_every_episode():
    help_text = reg.REGISTRY["REVIEW_GATE_SHOWS"]["help"]
    assert "repair" in help_text
    assert "every other episode" in help_text
    assert "wait for review before muxing" not in help_text, "the old text promised every episode of the show waits"


@pytest.mark.parametrize("good", ["", ".en", ".eng.dubtitles", "." + "x" * 63])
def test_output_suffix_accepts_empty_or_a_leading_dot(good):
    assert reg.validate("OUTPUT_SUFFIX", good) == good


@pytest.mark.parametrize("bad", ["_en", "en", "-x", "." + "x" * 64, "a b", ".a/b"])
def test_output_suffix_refuses_a_name_without_a_leading_dot_and_the_rest(bad):
    with pytest.raises(reg.Invalid):
        reg.validate("OUTPUT_SUFFIX", bad)


def test_mux_backup_settings_have_rows_with_honest_help():
    days, pct = reg.REGISTRY["MUX_BACKUP_DAYS"], reg.REGISTRY["MUX_BACKUP_MIN_FREE_PCT"]
    assert (days["type"], days["default"], days["scope"], days["applies"]) == ("int", 14, ["merge"], "next_merge_pass")
    assert (pct["type"], pct["default"], pct["scope"]) == ("float", 10.0, ["merge"])
    for entry in (days, pct):
        assert "can no longer restore the original video" in entry["help"]
    assert "0 deletes it as soon as the mux is verified" in days["help"]
    assert "0 turns this off" in pct["help"]


@pytest.mark.parametrize(
    "key, good, bad",
    [("MUX_BACKUP_DAYS", [0, 14, 365], [-1, 366, "x", 1.5]), ("MUX_BACKUP_MIN_FREE_PCT", [0, 10, 12.5, 50], [-1, 50.5, "x"])],
)
def test_mux_backup_settings_validate_their_range(key, good, bad):
    for v in good:
        reg.validate(key, v)
    for v in bad:
        with pytest.raises(reg.Invalid):
            reg.validate(key, v)
