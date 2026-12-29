"""Text written to subtitles is normalized: glossary term validation refuses override
characters and the writers strip override blocks before rendering dialogue."""

import hashlib
import json

import pytest

import community_glossary
import decisions
import glossary
import repair
import review_apply
import review_glossary
from tools import reapply_glossary as rg

SHOW = "One Pace"


def _raw(data):
    return json.dumps(data).encode("utf-8")


def _version(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def gdir(tmp_path, monkeypatch):
    d = tmp_path / "glossaries"
    d.mkdir()
    monkeypatch.setattr(decisions, "GLOSSARY_DIR", str(d))
    monkeypatch.setenv("GLOSSARY_LOCK_WAIT", "0")
    return d


def _put(gdir, data=None):
    p = gdir / f"{SHOW}.json"
    base = {"show": SHOW, "names": ["Luffy"], "phrases": ["Straw Hat"], "hard_fixes": {"lufi": "Luffy"}}
    p.write_text(json.dumps(base if data is None else data, indent=2) + "\n", encoding="utf-8")
    return p


def _post(p, **kw):
    body = {"show": SHOW, "op": "add", "key": "names", "term": "Nami", "expected_version": _version(p)}
    body.update(kw)
    return review_glossary.handle("POST", "/api/glossary", body)


@pytest.mark.parametrize(
    "key, term, value",
    [
        ("names", "{Kuro}", None),
        ("names", "Zoro{\\an8}", None),
        ("phrases", "Straw {Hat}", None),
        ("hard_fixes", "{zorro}", "Zoro"),
        ("hard_fixes", "zorro", "{\\fs90\\pos(0,0)}Zoro"),
        ("hard_fixes", "zorro", "{hidden} Zoro"),
        ("hard_fixes", "zorro", "Zo\\ro"),
        ("hard_fixes", "zo\\rro", "Zoro"),
    ],
)
def test_editor_refuses_override_characters_in_every_term_kind(gdir, key, term, value):
    p = _put(gdir)
    before = p.read_bytes()
    status, payload = _post(p, key=key, term=term, value=value)
    assert status == 400 and "must not contain" in payload["error"]
    assert p.read_bytes() == before


@pytest.mark.parametrize(
    "data",
    [
        {"names": ["{Kuro}"]},
        {"names": ["Zoro{\\an8}"]},
        {"phrases": ["Straw {Hat}"]},
        {"hard_fixes": {"{zorro}": "Zoro"}},
        {"hard_fixes": {"zorro": "{\\fs90\\pos(0,0)}Zoro"}},
        {"hard_fixes": {"zorro": "{hidden} Zoro"}},
        {"hard_fixes": {"zo\\rro": "Zoro"}},
    ],
)
def test_shared_validation_refuses_override_characters_in_every_term_kind(data):
    shared, rejected = community_glossary.validate_shared(_raw(data))
    assert rejected
    assert not shared.get("names") and not shared.get("phrases") and not shared.get("hard_fixes")


def test_glossary_correction_does_not_emit_override_syntax():
    g = glossary.load_dict(
        {
            "names": ["{Kuro}"],
            "hard_fixes": {
                "kuro": "{\\fs90\\pos(0,0)}Kuro",
                "hidden": "{hidden} Sanji",
                "zorro": "{Doflamingo} Zoro",
            },
        }
    )
    assert glossary.correct("Look at kuro over there.", g)[0] == "Look at Kuro over there."
    assert glossary.correct("It was hidden today.", g)[0] == "It was Sanji today."
    assert glossary.correct("It was zorro now.", g)[0] == "It was Zoro now."
    for line in ("Kuro was here.", "Doflamingo spoke."):
        out, _ = glossary.correct(line, g)
        assert "{" not in out and "\\" not in out


def test_model_backends_drop_replies_with_override_syntax(monkeypatch):
    monkeypatch.setattr(repair, "_post_json", lambda url, body: {"response": "{\\an8}Hello there, friend.\nignored"})
    assert repair.llm_ollama("p") == ""

    monkeypatch.setattr(
        repair,
        "_post_json",
        lambda url, body, timeout=180: {"choices": [{"message": {"content": "{\\fs99}Hello there, friend."}}]},
    )
    assert repair.llm_llamacpp("p", "m") == ""

    monkeypatch.setattr(repair, "OPENAI_URL", "https://api.example.test/v1/chat/completions")
    monkeypatch.setattr(repair, "OPENAI_KEY_ENV", "TEST_NORM_KEY")
    monkeypatch.setenv("TEST_NORM_KEY", "test-key-not-real")
    monkeypatch.setattr(repair, "MODEL", "default-model")
    monkeypatch.setattr(
        repair,
        "_post_json",
        lambda url, body, timeout=180, headers=None: {"choices": [{"message": {"content": "{\\an8}Hello there, friend."}}]},
    )
    assert repair.llm_openai("p", None) == ""


@pytest.mark.parametrize(
    "proposed",
    [
        "{\\an8}Hello there, friend.",
        "{\\fs99}Hello there, friend.",
        "Hello {there}, friend.",
        "Hello there, friend.\\N",
    ],
)
def test_rejecting_guard_refuses_override_syntax(proposed):
    g = glossary.load_dict({"names": [], "hard_fixes": {}})
    assert repair.rejecting_guard("Hello there, friend.", proposed, "", 6.0, g) == "override_syntax"
    assert repair.accept_repair("Hello there, friend.", proposed, "", 6.0, g) is False


def test_review_apply_srt_write_normalizes_override_syntax(tmp_path, monkeypatch):
    monkeypatch.setenv("MERGE_ROOTS", str(tmp_path))
    stem = str(tmp_path / "ep")
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump(
            [
                {"start": 0.0, "end": 2.0, "text": "{\\fs90\\pos(0,0)}Hello there."},
                {"start": 2.0, "end": 4.0, "text": "I saw spondum"},
            ],
            f,
        )
    with open(stem + ".dubtitles.done", "w") as f:
        json.dump({"muxed": True, "version": 7}, f)

    store = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")
    review_apply.apply_episode(stem, store, apply=True)

    body = open(stem + ".eng.dubtitles.srt", encoding="utf-8").read()
    assert "{" not in body and "\\" not in body
    assert "Hello there." in body


def test_reapply_glossary_render_normalizes_override_syntax():
    out = rg.render_srt([{"start": 0.0, "end": 1.0, "text": "{\\an8}Hello there."}])
    assert "{" not in out and "\\" not in out
    assert "Hello there." in out


def test_dialogue_normalization_removes_line_break_escapes():
    assert glossary.strip_override_syntax("Hello\\Nthere and\\hmore") == "Hellothere andmore"
