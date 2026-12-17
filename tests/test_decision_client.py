"""decision_client.py: OpenRouter's alpha decisions API. No network: the transport is faked."""

import json
import unicodedata

import pytest

import decision_client as dc
import repair

KEY = "sk-SENTINEL-KEY-12345"  # gitleaks:allow -- test fixture, not a real credential
MODEL = "upstage/solar-decide-flash"
CHOICE_Q = {
    "pick": {"type": "choice", "instructions": "Which?", "criteria": {"c1": "Zoro", "c2": "Luffy", "none": "no candidate"}}
}
NOUL_Q = {"same": {"type": "noul", "instructions": "Same entity?", "criteria": {"true": "yes", "false": "no"}}}
SPAN_STATE = {"input": [{"role": "user", "content": "term"}], "output": {"role": "assistant", "content": "Zoro"}}


def _ok(choice="c1", model=MODEL):
    return {
        "model": model,
        "answers": {
            "pick": {
                "type": "choice",
                "choice": choice,
                "probabilities": {"c1": 0.9, "c2": 0.05, "none": 0.05},
                "confidence": 0.9,
            }
        },
        "usage": {"input_tokens": 10, "output_tokens": 2},
    }


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("TEST_DECISION_KEY", KEY)


def _post_returning(resp, seen=None):
    def post(url, body, headers=None):
        if seen is not None:
            seen.append((url, body, headers))
        return resp

    return post


def test_request_shape_headers_and_result():
    seen = []
    res = dc.decide(MODEL, {"show": "S", "term": "T"}, CHOICE_Q, "TEST_DECISION_KEY", post=_post_returning(_ok(), seen))
    url, body, headers = seen[0]
    assert url == "https://openrouter.ai/api/alpha/decisions"
    assert body == {"model": MODEL, "state": {"show": "S", "term": "T"}, "questions": CHOICE_Q}
    assert headers["Authorization"] == f"Bearer {KEY}" and headers["User-Agent"] == "DubTitlerr-glossary-bakeoff/1.0"
    assert res.answers["pick"]["choice"] == "c1" and res.usage == {"input_tokens": 10, "output_tokens": 2}
    assert res.model == MODEL and res.latency_s >= 0


def test_the_key_comes_from_the_named_env_var_only(monkeypatch):
    monkeypatch.delenv("TEST_DECISION_KEY")
    with pytest.raises(dc.DecisionError) as e:
        dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=lambda *a, **k: pytest.fail("no key, no request"))
    assert "openrouter API key is missing from the environment" in str(e.value)
    assert "TEST_DECISION_KEY" not in str(e.value)  # the env var NAME is never in the text
    monkeypatch.setenv("TEST_DECISION_KEY", "bad key\nwith newline")
    with pytest.raises(dc.DecisionError) as e:
        dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=lambda *a, **k: pytest.fail("bad key, no request"))
    assert "bad key" not in str(e.value) and "TEST_DECISION_KEY" not in str(e.value)
    monkeypatch.setenv("TEST_DECISION_KEY", KEY + "\r")  # CRLF .env: stripped
    seen = []
    dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=_post_returning(_ok(), seen))
    assert seen[0][2]["Authorization"] == f"Bearer {KEY}"


def test_the_key_never_reaches_an_exception_a_log_or_a_traceback(capsys):
    def leaky(url, body, headers=None):
        raise ValueError(f"Invalid header value b'Bearer {KEY}'")  # what http.client does

    with pytest.raises(dc.DecisionError) as e:
        dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=leaky)
    assert KEY not in str(e.value) and KEY not in repr(e.value)
    assert "ValueError" in str(e.value)
    assert e.value.__cause__ is None and e.value.__context__ is None
    out = capsys.readouterr()
    assert KEY not in out.out + out.err


def test_http_errors_carry_the_status_only(capsys):
    def boom(url, body, headers=None):
        raise repair._HttpError(401, f"HTTP 401: b'bad key {KEY}'")

    with pytest.raises(dc.DecisionHTTPError) as e:
        dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=boom)
    assert str(e.value) == "HTTP 401" and e.value.status == 401 and KEY not in repr(e.value)


def test_the_withdrawn_mercury_default_is_rejected_before_any_request():
    assert "inception/mercury-decide:free" not in dc.ALLOWED_MODELS
    with pytest.raises(dc.DecisionError, match="allowlist"):
        dc.decide(
            "inception/mercury-decide:free",
            {},
            CHOICE_Q,
            "TEST_DECISION_KEY",
            post=lambda *a, **k: pytest.fail("no request"),
        )


def test_an_unknown_model_is_rejected_before_any_request():
    with pytest.raises(dc.DecisionError, match="allowlist"):
        dc.decide("someone/else", {}, CHOICE_Q, "TEST_DECISION_KEY", post=lambda *a, **k: pytest.fail("no request"))
    assert {"typesafe/jev-1.13", "perplexity/pplx-decider-v1.3:free", "perplexity/pplx-decider-v1.2"} <= dc.ALLOWED_MODELS
    assert len(dc.ALLOWED_MODELS) == 8


@pytest.mark.parametrize("model", ["perplexity/pplx-decider-v1.3:free", "perplexity/pplx-decider-v1.2"])
def test_the_new_perplexity_ids_are_allowed_on_openrouter_only(model):
    assert model in dc.ALLOWED_MODELS and model not in dc.COMMANDCODE_MODELS and model not in dc.CELERIS_MODELS
    seen = []
    res = dc.decide(model, {"show": "S"}, CHOICE_Q, "TEST_DECISION_KEY", post=_post_returning(_ok(model=model), seen))
    assert res.model == model and seen[0][0] == dc.DECISIONS_URL
    for provider, key_env in (("commandcode", "COMMANDCODE_API_KEY"), ("celeris", "CELERIS_API_KEY")):
        with pytest.raises(dc.DecisionError, match="allowlist"):
            dc.decide(model, {"show": "S"}, CHOICE_Q, key_env, provider=provider, post=lambda *a, **k: pytest.fail("no request"))
    for other in ("typesafe/jev", "celeris-1.1-decision"):
        with pytest.raises(dc.DecisionError, match="allowlist"):
            dc.decide(other, {}, CHOICE_Q, "TEST_DECISION_KEY", post=lambda *a, **k: pytest.fail("no request"))


def test_429_then_200_is_retried_and_honours_retry_after():
    calls, slept = [], []

    def post(url, body, headers=None):
        calls.append(1)
        if len(calls) == 1:
            raise repair._HttpError(429, "HTTP 429: x", "7")
        return _ok()

    res = dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=post, sleep=slept.append)
    assert res.answers and len(calls) == 2 and slept == [7.0]


def test_5xx_is_retried_at_most_twice_with_backoff():
    calls, slept = [], []

    def post(url, body, headers=None):
        calls.append(1)
        raise repair._HttpError(503, "HTTP 503: x")

    with pytest.raises(dc.DecisionHTTPError) as e:
        dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=post, sleep=slept.append)
    assert e.value.status == 503 and len(calls) == 3 and slept == [2.0, 4.0]


def test_the_total_sleep_budget_stops_the_retries():
    calls, slept = [], []

    def post(url, body, headers=None):
        calls.append(1)
        raise repair._HttpError(429, "x", "30")

    with pytest.raises(dc.DecisionHTTPError):
        dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=post, sleep=slept.append, sleep_budget=40)
    assert slept == [30.0] and len(calls) == 2


@pytest.mark.parametrize("status", [400, 401, 403, 404, 422])
def test_other_client_errors_are_not_retried(status):
    calls = []

    def post(url, body, headers=None):
        calls.append(1)
        raise repair._HttpError(status, "x")

    with pytest.raises(dc.DecisionHTTPError):
        dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=post, sleep=lambda s: pytest.fail("no sleep"))
    assert len(calls) == 1


def test_transport_errors_are_not_retried():
    calls = []

    def post(url, body, headers=None):
        calls.append(1)
        raise TimeoutError("deadline")

    with pytest.raises(dc.DecisionError, match="TimeoutError"):
        dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=post, sleep=lambda s: pytest.fail("no sleep"))
    assert len(calls) == 1


@pytest.mark.parametrize(
    "resp",
    [
        None,
        [],
        {"answers": {}},
        {"model": MODEL},
        {"model": MODEL, "answers": {}},
        {"model": MODEL, "answers": {"pick": {"type": "noul"}}},
        {"model": MODEL, "answers": {"pick": {"type": "choice", "choice": "c9"}}},
        {"model": MODEL, "answers": {"pick": {"type": "choice", "choice": "c1", "probabilities": {"c1": "high"}}}},
        {"model": MODEL, "answers": {"pick": {"type": "choice", "choice": "c1", "confidence": "high"}}},
        {"model": 7, "answers": {}},
    ],
)
def test_a_bad_response_shape_raises_and_never_guesses(resp):
    with pytest.raises(dc.DecisionError):
        dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=_post_returning(resp))


def test_a_non_json_body_is_a_decision_error():
    def post(url, body, headers=None):
        raise json.JSONDecodeError("x", "y", 0)

    with pytest.raises(dc.DecisionError, match="JSONDecodeError"):
        dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=post)


@pytest.mark.parametrize(
    "questions",
    [
        {},
        {"q": {"type": "essay", "instructions": "x", "criteria": {}}},
        {"q": {"type": "choice", "instructions": "x", "criteria": {"only": "one"}}},
        {"q": {"type": "choice", "instructions": 5, "criteria": {"a": "b", "c": "d"}}},
        {"q": {"type": "noul", "instructions": "x", "criteria": {"true": "yes"}}},
    ],
)
def test_malformed_questions_are_rejected_before_a_request(questions):
    with pytest.raises(dc.DecisionError):
        dc.decide(MODEL, {}, questions, "TEST_DECISION_KEY", post=lambda *a, **k: pytest.fail("no request"))


def test_span_01_lite_needs_its_own_state_and_noul_questions():
    span = "respan/span-01-lite"
    seen = []
    resp = {"model": span, "answers": {"same": {"type": "noul", "noul": 0.32}}, "usage": {}}
    res = dc.decide(span, SPAN_STATE, NOUL_Q, "TEST_DECISION_KEY", post=_post_returning(resp, seen))
    assert res.answers == {"same": {"type": "noul", "noul": 0.32}} and seen[0][1]["state"] == SPAN_STATE
    with pytest.raises(dc.DecisionError, match="state"):
        dc.decide(span, {"show": "S"}, NOUL_Q, "TEST_DECISION_KEY", post=lambda *a, **k: pytest.fail("no request"))
    with pytest.raises(dc.DecisionError, match="noul"):
        dc.decide(span, SPAN_STATE, CHOICE_Q, "TEST_DECISION_KEY", post=lambda *a, **k: pytest.fail("no request"))


def test_the_default_transport_is_repairs_post_json(monkeypatch):
    seen = []
    monkeypatch.setattr(repair, "_post_json", lambda url, body, headers=None: seen.append(url) or _ok())
    dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY")
    assert seen == [dc.DECISIONS_URL]


# --- fail closed: the reviewer's probes (every one of these used to be accepted as a real answer) -------------


def _choice_resp(**over):
    ans = {"type": "choice", "choice": "c1", "probabilities": {"c1": 0.9, "c2": 0.05, "none": 0.05}, "confidence": 0.9}
    ans.update(over)
    return {"model": MODEL, "answers": {"pick": ans}, "usage": {}}


@pytest.mark.parametrize(
    "over",
    [
        {"probabilities": {"c1": 1.0, "c2": 1.0, "none": 1.0}},  # sums to 3
        {"probabilities": {"c1": 0.5, "c9": 0.5}},  # an option that was never offered
        {"probabilities": {"c1": 1.5, "c2": -0.5}},  # outside 0..1
        {"probabilities": {"c1": 0.4, "c2": 0.4}},  # sums to 0.8
        {"probabilities": {"c1": float("nan"), "c2": 0.5}},
        {"confidence": 7},
        {"confidence": -1},
        {"confidence": float("nan")},
        {"confidence": float("inf")},
        {"confidence": True},
        {"choice": ["c1"]},
        {"choice": {"c1": 1}},
        {"choice": 1},
        {"choice": None},
    ],
)
def test_choice_answers_that_do_not_hold_together_are_rejected(over):
    with pytest.raises(dc.DecisionError):
        dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=_post_returning(_choice_resp(**over)))


def test_a_clean_choice_answer_with_the_probabilities_summing_to_one_is_accepted():
    """GUARD: passes on the old code."""
    res = dc.decide(
        MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=_post_returning(_choice_resp(probabilities={"c1": 0.98, "c2": 0.01}))
    )
    assert res.answers["pick"]["choice"] == "c1"


@pytest.mark.parametrize(
    "answer", [{"error": "rate limited"}, 5, -3, 1.5, float("nan"), "yes", None, True, [0.3], {"probability": 2}]
)
def test_noul_answers_must_be_a_probability(answer):
    resp = {"model": "respan/span-01-lite", "answers": {"same": answer}, "usage": {}}
    with pytest.raises(dc.DecisionError):
        dc.decide("respan/span-01-lite", SPAN_STATE, NOUL_Q, "TEST_DECISION_KEY", post=_post_returning(resp))


def test_the_served_model_must_be_the_requested_one():
    with pytest.raises(dc.DecisionError, match="model"):
        dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=_post_returning(_ok(model="other/cheap-model")))


def test_a_dated_version_suffix_is_accepted_and_the_served_id_is_kept():
    jev = "typesafe/jev-1.13"
    res = dc.decide(jev, {}, CHOICE_Q, "TEST_DECISION_KEY", post=_post_returning(_ok(model="typesafe/jev-1.13-20260917")))
    assert res.model == "typesafe/jev-1.13-20260917"
    for bad in ("typesafe/jev-1.13-beta", "typesafe/jev-1.130", "typesafe/jev-1.13-"):
        with pytest.raises(dc.DecisionError):
            dc.decide(jev, {}, CHOICE_Q, "TEST_DECISION_KEY", post=_post_returning(_ok(model=bad)))


def test_the_free_tag_is_a_routing_tag_not_part_of_the_identity():
    res = dc.decide(
        "perplexity/pplx-decider-v1.3:free",
        {},
        CHOICE_Q,
        "TEST_DECISION_KEY",
        post=_post_returning(_ok(model="perplexity/pplx-decider-v1.3")),
    )
    assert res.model == "perplexity/pplx-decider-v1.3"


def test_non_finite_numbers_anywhere_in_the_response_are_rejected():
    resp = _ok()
    resp["usage"] = {"input_tokens": float("inf")}
    with pytest.raises(dc.DecisionError, match="finite"):
        dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=_post_returning(resp))


def test_the_user_agent_is_the_honest_constant():
    assert dc.USER_AGENT == "DubTitlerr-glossary-bakeoff/1.0"
    seen = []
    dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=_post_returning(_ok(), seen))
    assert seen[0][2]["User-Agent"] == "DubTitlerr-glossary-bakeoff/1.0"


# --- CommandCode's Provider API (the `jev` arm) -------------------------------------------------------------

import http.server  # noqa: E402
import threading  # noqa: E402

CC_MODEL = "typesafe/jev"


def _cc_ok(model=CC_MODEL):
    return {
        "model": model,
        "answers": {
            "pick": {"type": "choice", "choice": "c1", "probabilities": {"c1": 0.9, "c2": 0.05, "none": 0.05}, "confidence": 0.9}
        },
        "usage": {"input_tokens": 10, "output_tokens": 2},
    }  # no id / provider / usage.cost: that is what CommandCode's 200 lacks


def test_commandcode_endpoint_constant_is_the_verified_one():
    assert dc.COMMANDCODE_URL == "https://api.commandcode.ai/provider/v1/systemone"  # .../v1/v1/systemone is a 404
    assert dc.COMMANDCODE_MODELS == frozenset({"typesafe/jev"})


def test_the_commandcode_provider_defaults_url_and_accepts_jev(monkeypatch):
    monkeypatch.setenv("TEST_CC_KEY", KEY)
    seen = []
    res = dc.decide(CC_MODEL, {}, CHOICE_Q, "TEST_CC_KEY", provider="commandcode", post=_post_returning(_cc_ok(), seen))
    assert seen[0][0] == "https://api.commandcode.ai/provider/v1/systemone" and res.model == CC_MODEL
    assert seen[0][2]["User-Agent"] == "DubTitlerr-glossary-bakeoff/1.0" and seen[0][2]["Authorization"] == f"Bearer {KEY}"


def test_the_two_providers_have_disjoint_model_ids():
    post = lambda *a, **k: pytest.fail("no request")  # noqa: E731
    with pytest.raises(dc.DecisionError, match="allowlist"):
        dc.decide(CC_MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=post)  # typesafe/jev is CommandCode-only
    with pytest.raises(dc.DecisionError, match="allowlist"):
        dc.decide("typesafe/jev-1.13", {}, CHOICE_Q, "TEST_DECISION_KEY", provider="commandcode", post=post)  # OpenRouter-only
    with pytest.raises(dc.DecisionError, match="allowlist"):
        dc.decide("upstage/solar-decide-flash", {}, CHOICE_Q, "TEST_DECISION_KEY", provider="commandcode", post=post)
    with pytest.raises(dc.DecisionError, match="provider"):
        dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", provider="elsewhere", post=post)


def test_openrouter_is_still_the_default_provider_and_url():
    """GUARD: passes on the old code (every existing arm stays byte-identical)."""
    seen = []
    dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=_post_returning(_ok(), seen))
    assert seen[0][0] == "https://openrouter.ai/api/alpha/decisions"


class _FakeCC:
    """A 127.0.0.1 server standing in for CommandCode: records what it receives."""

    def __init__(self, status=200, body=None, retry_after=None):
        outer = self
        self.requests = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                outer.requests.append(
                    {
                        "path": self.path,
                        "auth": self.headers.get("Authorization"),
                        "ua": self.headers.get("User-Agent"),
                        "body": json.loads(self.rfile.read(length)),
                    }  # fmt: skip
                )
                payload = json.dumps(body if body is not None else _cc_ok()).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                if retry_after is not None:
                    self.send_header("Retry-After", str(retry_after))
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *a):
                pass

        self.srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_port}/provider/v1/systemone"

    def close(self):
        self.srv.shutdown()


def test_a_fake_commandcode_server_sees_the_right_path_bearer_agent_and_body(monkeypatch):
    monkeypatch.setenv("COMMANDCODE_API_KEY", KEY)
    cc = _FakeCC()
    try:
        res = dc.decide(CC_MODEL, {"show": "S"}, CHOICE_Q, "COMMANDCODE_API_KEY", provider="commandcode", url=cc.url)
    finally:
        cc.close()
    r = cc.requests[0]
    assert r["path"] == "/provider/v1/systemone" and r["auth"] == f"Bearer {KEY}" and r["ua"] == "DubTitlerr-glossary-bakeoff/1.0"
    assert r["body"] == {"model": CC_MODEL, "state": {"show": "S"}, "questions": CHOICE_Q}
    assert (
        res.answers["pick"]["choice"] == "c1" and res.usage == {"input_tokens": 10, "output_tokens": 2} and res.model == CC_MODEL
    )


def test_a_commandcode_429_with_a_quota_message_is_a_status_only_error_and_never_leaks_the_key(monkeypatch):
    monkeypatch.setenv("COMMANDCODE_API_KEY", KEY)
    slept = []
    cc = _FakeCC(
        status=429, body={"error": f"daily request cap reached for key {KEY}", "plan": "credits exhausted"}, retry_after=1
    )
    try:
        with pytest.raises(dc.DecisionHTTPError) as e:
            dc.decide(CC_MODEL, {}, CHOICE_Q, "COMMANDCODE_API_KEY", provider="commandcode", url=cc.url, sleep=slept.append)
    finally:
        cc.close()
    assert str(e.value) == "HTTP 429" and KEY not in repr(e.value) and "cap" not in str(e.value)
    assert len(cc.requests) == 3 and slept == [1.0, 1.0]  # retried twice like any 429, then gave up


# --- round 2d: self-consistent answers, strict model ids, provider hosts ---------------------------------------------


def test_a_choice_that_contradicts_its_own_probabilities_is_rejected():
    over = {"choice": "c1", "probabilities": {"c1": 0.1, "c2": 0.8, "none": 0.1}}
    with pytest.raises(dc.DecisionError, match="probabilit"):
        dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=_post_returning(_choice_resp(**over)))
    over = {"choice": "c1", "probabilities": {"c2": 0.9, "none": 0.1}}  # the picked option is not even listed
    with pytest.raises(dc.DecisionError):
        dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=_post_returning(_choice_resp(**over)))


def test_a_tie_for_the_top_probability_is_consistent():
    over = {"choice": "c2", "probabilities": {"c1": 0.45, "c2": 0.45, "none": 0.1}}
    assert (
        dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", post=_post_returning(_choice_resp(**over))).answers["pick"]["choice"]
        == "c2"
    )


@pytest.mark.parametrize(
    "served", ["typesafe/jev-2", "typesafe/jev-20260917x", "typesafe/jev-2026091", "typesafe/jev-202609171", "typesafe/jev-"]
)
def test_only_an_eight_digit_date_suffix_is_accepted(served):
    with pytest.raises(dc.DecisionError, match="model"):
        dc.decide(CC_MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", provider="commandcode", post=_post_returning(_cc_ok(model=served)))


def test_an_eight_digit_dated_suffix_is_accepted():
    res = dc.decide(
        CC_MODEL,
        {},
        CHOICE_Q,
        "TEST_DECISION_KEY",
        provider="commandcode",
        post=_post_returning(_cc_ok(model="typesafe/jev-20260917")),
    )
    assert res.model == "typesafe/jev-20260917"


@pytest.mark.parametrize(
    "provider,model,url",
    [
        (
            "commandcode",
            "typesafe/jev",
            "https://openrouter.ai/api/alpha/decisions",
        ),  # a CommandCode key must never reach OpenRouter
        ("openrouter", MODEL, "https://api.commandcode.ai/provider/v1/systemone"),  # ...nor an OpenRouter key CommandCode
        ("openrouter", MODEL, "https://evil.example/api/alpha/decisions"),
        ("commandcode", "typesafe/jev", "https://api.commandcode.ai.evil.example/provider/v1/systemone"),
        ("openrouter", MODEL, "http://user@evil.example/x"),
    ],
)
def test_the_request_host_must_be_the_providers_own(provider, model, url):
    with pytest.raises(dc.DecisionError, match="host"):
        dc.decide(
            model, {}, CHOICE_Q, "TEST_DECISION_KEY", provider=provider, url=url, post=lambda *a, **k: pytest.fail("no request")
        )


@pytest.mark.parametrize("url", ["http://127.0.0.1:9999/x", "http://localhost:9999/x"])
def test_loopback_is_allowed_for_tests(url):
    seen = []
    dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", url=url, post=_post_returning(_ok(), seen))
    assert seen[0][0] == url


def test_the_default_hosts_are_accepted():
    """GUARD: passes on the old code."""
    for provider, model, resp in (("openrouter", MODEL, _ok()), ("commandcode", "typesafe/jev", _cc_ok())):
        assert dc.decide(model, {}, CHOICE_Q, "TEST_DECISION_KEY", provider=provider, post=_post_returning(resp)).answers


# --- the LIVE noul answer shape (captured 2026-10-08): {"type": "noul", "noul": <float in 0..1>} ----------------------

QNOUL = {"q": {"type": "noul", "instructions": "Same entity?", "criteria": {"true": "yes", "false": "no"}}}
REAL_NOUL = [
    # (requested model, provider, served model echoed by the server, the answer as captured)
    ("respan/span-01-lite", "openrouter", "respan/span-01-lite-20260925", {"type": "noul", "noul": 0.11070899}),
    ("typesafe/jev", "commandcode", "typesafe/jev", {"type": "noul", "noul": 0.79}),
]


def _state_for(model):
    return SPAN_STATE if model.startswith("respan/") else {"show": "S", "term": "T"}


@pytest.mark.parametrize("model,provider,served,answer", REAL_NOUL)
def test_the_real_captured_noul_answers_are_accepted_with_their_dated_served_ids(model, provider, served, answer):
    resp = {"model": served, "answers": {"q": answer}, "usage": {"input_tokens": 12, "output_tokens": 1}}
    res = dc.decide(model, _state_for(model), QNOUL, "TEST_DECISION_KEY", provider=provider, post=_post_returning(resp))
    assert res.answers["q"]["noul"] == answer["noul"] and res.model == served


@pytest.mark.parametrize(
    "answer",
    [
        {"type": "noul"},  # no `noul` field
        {"type": "noul", "noul": "0.9"},
        {"type": "noul", "noul": None},
        {"type": "noul", "noul": True},
        {"type": "noul", "noul": 1.5},
        {"type": "noul", "noul": -0.1},
        {"type": "noul", "noul": float("nan")},
        {"type": "noul", "noul": float("inf")},
        {"type": "noul", "probability": 0.9},  # the old assumed field is not the live one
        {"type": "choice", "noul": 0.9},
        {"noul": 0.9},  # no type
        0.9,  # the bare-number form is gone
        [0.9],
        "yes",
        None,
    ],
)
def test_a_noul_answer_must_be_the_live_shape(answer):
    resp = {"model": "respan/span-01-lite-20260925", "answers": {"q": answer}, "usage": {}}
    with pytest.raises(dc.DecisionError):
        dc.decide("respan/span-01-lite", SPAN_STATE, QNOUL, "TEST_DECISION_KEY", post=_post_returning(resp))


def test_extra_fields_in_a_noul_answer_do_not_make_it_invalid():
    resp = {"model": "respan/span-01-lite-20260925", "answers": {"q": {"type": "noul", "noul": 0.2, "trace": "x"}}, "usage": {}}
    assert (
        dc.decide("respan/span-01-lite", SPAN_STATE, QNOUL, "TEST_DECISION_KEY", post=_post_returning(resp)).answers["q"]["noul"]
        == 0.2
    )


def test_score_answers_keep_their_previous_strict_rule():
    """GUARD: passes on the old code. The `score` shape was not captured live, so it is not widened."""
    q = {"s": {"type": "score", "instructions": "How well?", "criteria": {"a": "x", "b": "y"}}}
    ok = {"model": MODEL, "answers": {"s": 0.5}, "usage": {}}
    assert dc.decide(MODEL, {}, q, "TEST_DECISION_KEY", post=_post_returning(ok)).answers["s"] == 0.5
    bad = {"model": MODEL, "answers": {"s": {"type": "noul", "noul": 0.5}}, "usage": {}}
    with pytest.raises(dc.DecisionError):
        dc.decide(MODEL, {}, q, "TEST_DECISION_KEY", post=_post_returning(bad))


# --- https and the default port only, for the provider hosts ----------------------------------------------------------------


@pytest.mark.parametrize(
    "provider,model,url",
    [
        ("commandcode", "typesafe/jev", "http://api.commandcode.ai/provider/v1/systemone"),  # the key would travel in clear text
        ("commandcode", "typesafe/jev", "https://api.commandcode.ai:8443/provider/v1/systemone"),
        ("commandcode", "typesafe/jev", "https://api.commandcode.ai:80/provider/v1/systemone"),
        ("openrouter", MODEL, "http://openrouter.ai/api/alpha/decisions"),
        ("openrouter", MODEL, "https://openrouter.ai:8443/api/alpha/decisions"),
        ("openrouter", MODEL, "https://openrouter.ai:abc/api/alpha/decisions"),
        ("openrouter", MODEL, "https://openrouter.ai:99999/api/alpha/decisions"),
        ("openrouter", MODEL, "ftp://openrouter.ai/api/alpha/decisions"),
    ],
)
def test_a_provider_host_needs_https_and_the_default_port(provider, model, url):
    with pytest.raises(dc.DecisionError, match="https"):
        dc.decide(
            model, {}, CHOICE_Q, "TEST_DECISION_KEY", provider=provider, url=url, post=lambda *a, **k: pytest.fail("no request")
        )


@pytest.mark.parametrize("url", ["https://openrouter.ai/api/alpha/decisions", "https://openrouter.ai:443/api/alpha/decisions"])
def test_https_on_the_default_or_explicit_443_port_is_accepted(url):
    seen = []
    dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", url=url, post=_post_returning(_ok(), seen))
    assert seen[0][0] == url


def test_loopback_may_still_use_plain_http_on_any_port():
    """GUARD: passes on the old code (the fake servers in the tests depend on it)."""
    seen = []
    dc.decide(MODEL, {}, CHOICE_Q, "TEST_DECISION_KEY", url="http://127.0.0.1:8123/x", post=_post_returning(_ok(), seen))
    assert seen[0][0] == "http://127.0.0.1:8123/x"


def test_the_client_is_a_top_level_production_module():
    """Production (glossary_verify / glossary_acquire) imports it; the tools import it from the same place."""
    import pathlib

    root = pathlib.Path(__file__).resolve().parent.parent
    assert pathlib.Path(dc.__file__).resolve() == root / "decision_client.py"
    assert not (root / "tools" / "decision_client.py").exists()


# --- Celeris celeris-1.1-decision (OpenAI Decisions API format) ------------------------------------------------


CK_KEY = "ck_test_SENTINEL_CELERIS_KEY_456"  # gitleaks:allow -- test fixture, not a real credential
CELERIS_MODEL = "celeris-1.1-decision"
CELERIS_CHOICE_Q = {"pick": {"type": "choice", "instructions": "Which?", "criteria": {"c1": "Zoro", "c2": "Luffy"}}}
CELERIS_NOUL_Q = {"same": {"type": "noul", "instructions": "Same entity?", "criteria": {"true": "yes", "false": "no"}}}


def _celeris_choice_resp(served=CELERIS_MODEL, choice="c1", probabilities=None, confidence=0.8):
    if probabilities is None:
        probabilities = [{"value": "c1", "probability": 0.9}, {"value": "c2", "probability": 0.1}]
    return {
        "model": served,
        "answers": [
            {"type": "choice", "name": "pick", "choice": choice, "probabilities": probabilities, "confidence": confidence}
        ],
        "usage": {
            "input_tokens": 10,
            "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0},
            "output_tokens": 0,
            "output_tokens_details": {"reasoning_tokens": 0},
            "total_tokens": 10,
        },
    }


def _celeris_predicate_resp(probability=0.95, served=CELERIS_MODEL):
    return {
        "model": served,
        "answers": [{"type": "predicate", "name": "same", "probability": probability}],
        "usage": {"input_tokens": 12, "input_tokens_details": {"cached_tokens": 0}, "output_tokens": 0, "total_tokens": 12},
    }


def test_celeris_endpoint_constants_and_disjoint_model_ids():
    assert dc.CELERIS_URL == "https://inference.celeris.ai/celeris-1-decision/v1/decisions"
    assert dc.CELERIS_MODELS == frozenset({"celeris-1.1-decision"})
    post = lambda *a, **k: pytest.fail("no request")  # noqa: E731
    for provider, model in (
        ("openrouter", CELERIS_MODEL),
        ("commandcode", CELERIS_MODEL),
        ("celeris", "typesafe/jev"),
        ("celeris", MODEL),
    ):
        with pytest.raises(dc.DecisionError, match="allowlist"):
            dc.decide(model, {}, CHOICE_Q, "CELERIS_API_KEY", provider=provider, post=post)
    with pytest.raises(dc.DecisionError, match="provider"):
        dc.decide(CELERIS_MODEL, {}, CHOICE_Q, "CELERIS_API_KEY", provider="elsewhere", post=post)


def test_celeris_defaults_url_uses_its_env_key_and_sends_the_decisions_request_shape(monkeypatch):
    monkeypatch.setenv("CELERIS_API_KEY", CK_KEY)
    seen = []
    res = dc.decide(
        CELERIS_MODEL,
        {"show": "S", "term": "T"},
        CELERIS_CHOICE_Q,
        "CELERIS_API_KEY",
        provider="celeris",
        post=_post_returning(_celeris_choice_resp(), seen),
    )
    url, body, headers = seen[0]
    assert url == dc.CELERIS_URL
    assert body == {
        "model": CELERIS_MODEL,
        "input": json.dumps({"show": "S", "term": "T"}),
        "questions": [
            {
                "type": "choice",
                "name": "pick",
                "instructions": "Which?",
                "choices": [{"value": "c1", "description": "Zoro"}, {"value": "c2", "description": "Luffy"}],
            }
        ],
    }
    assert headers == {"Authorization": f"Bearer {CK_KEY}", "User-Agent": dc.USER_AGENT}
    assert res.answers["pick"] == {
        "type": "choice",
        "choice": "c1",
        "probabilities": {"c1": 0.9, "c2": 0.1},
        "confidence": 0.8,
    }
    assert res.usage["input_tokens"] == 10 and res.usage["output_tokens"] == 0 and res.usage["total_tokens"] == 10
    assert res.model == CELERIS_MODEL and res.latency_s >= 0


def test_celeris_predicate_maps_to_the_internal_noul_answer(monkeypatch):
    monkeypatch.setenv("CELERIS_API_KEY", CK_KEY)
    seen = []
    res = dc.decide(
        CELERIS_MODEL,
        {"show": "S", "spelling_a": "a", "spelling_b": "b"},
        CELERIS_NOUL_Q,
        "CELERIS_API_KEY",
        provider="celeris",
        post=_post_returning(_celeris_predicate_resp(0.95), seen),
    )
    assert seen[0][1]["questions"] == [{"type": "predicate", "name": "same", "instructions": "Same entity?"}]
    assert res.answers["same"] == {"type": "noul", "noul": 0.95}


@pytest.mark.parametrize(
    "resp",
    [
        None,
        [],
        {"model": CELERIS_MODEL, "answers": None},
        {"model": CELERIS_MODEL, "answers": []},
        {"model": CELERIS_MODEL, "answers": [{"type": "predicate", "name": "same", "probability": 0.5}]},
        {"model": CELERIS_MODEL, "answers": [{"type": "choice", "name": "pick", "choice": "c1"}]},
        {
            "model": CELERIS_MODEL,
            "answers": [
                {"type": "choice", "name": "pick", "choice": "c9", "probabilities": [{"value": "c1", "probability": 1.0}]}
            ],
        },
        {
            "model": CELERIS_MODEL,
            "answers": [{"type": "choice", "name": "pick", "choice": "c1", "probabilities": []}],
        },
        {
            "model": CELERIS_MODEL,
            "answers": [
                {
                    "type": "choice",
                    "name": "pick",
                    "choice": "c1",
                    "probabilities": [{"value": "c1", "probability": 0.5}, {"value": "c2", "probability": 0.2}],
                }
            ],
        },
        {
            "model": CELERIS_MODEL,
            "answers": [
                {
                    "type": "choice",
                    "name": "pick",
                    "choice": "c2",
                    "probabilities": [{"value": "c1", "probability": 0.9}, {"value": "c2", "probability": 0.1}],
                }
            ],
        },
        {
            "model": CELERIS_MODEL,
            "answers": [
                {
                    "type": "choice",
                    "name": "pick",
                    "choice": "c1",
                    "probabilities": [{"value": "c1", "probability": 0.9}, {"value": "c2", "probability": 0.1}],
                    "confidence": 2,
                }
            ],
        },
        {
            "model": "other/model",
            "answers": [
                {
                    "type": "choice",
                    "name": "pick",
                    "choice": "c1",
                    "probabilities": [{"value": "c1", "probability": 0.9}, {"value": "c2", "probability": 0.1}],
                }
            ],
        },
    ],
)
def test_celeris_bad_responses_fail_closed(monkeypatch, resp):
    monkeypatch.setenv("CELERIS_API_KEY", CK_KEY)
    with pytest.raises(dc.DecisionError):
        dc.decide(
            CELERIS_MODEL,
            {"show": "S", "term": "T"},
            CELERIS_CHOICE_Q,
            "CELERIS_API_KEY",
            provider="celeris",
            post=_post_returning(resp),
        )


@pytest.mark.parametrize("kind", ["choice", "score"])
@pytest.mark.parametrize("confidence", ["missing", None, "high", float("nan"), float("inf"), -0.1, 1.1, True])
def test_celeris_confidence_must_be_present_and_finite_in_range(monkeypatch, kind, confidence):
    monkeypatch.setenv("CELERIS_API_KEY", CK_KEY)
    if kind == "choice":
        q, ans = CELERIS_CHOICE_Q, _celeris_choice_resp()["answers"][0]
    else:
        q = {
            "frustration": {
                "type": "score",
                "instructions": "How frustrated?",
                "criteria": {"Calm": "calm", "Annoyed": "annoyed", "Angry": "angry"},
            }
        }
        ans = {
            "type": "score",
            "name": "frustration",
            "score": 1,
            "probabilities": [
                {"value": 0, "label": "Calm", "probability": 0.1},
                {"value": 1, "label": "Annoyed", "probability": 0.8},
                {"value": 2, "label": "Angry", "probability": 0.1},
            ],
            "confidence": 0.8,
        }
    if confidence == "missing":
        ans.pop("confidence", None)
    else:
        ans["confidence"] = confidence
    resp = {"model": CELERIS_MODEL, "answers": [ans]}
    with pytest.raises(dc.DecisionError, match="confidence|non-finite"):
        dc.decide(
            CELERIS_MODEL,
            {"show": "S"},
            q,
            "CELERIS_API_KEY",
            provider="celeris",
            post=_post_returning(resp),
        )


@pytest.mark.parametrize("probability", [-0.1, 1.1, "0.5", None, True, float("nan"), float("inf")])
def test_celeris_predicate_probability_must_be_in_range(monkeypatch, probability):
    monkeypatch.setenv("CELERIS_API_KEY", CK_KEY)
    resp = {"model": CELERIS_MODEL, "answers": [{"type": "predicate", "name": "same", "probability": probability}]}
    with pytest.raises(dc.DecisionError):
        dc.decide(
            CELERIS_MODEL,
            {"show": "S"},
            CELERIS_NOUL_Q,
            "CELERIS_API_KEY",
            provider="celeris",
            post=_post_returning(resp),
        )


def test_celeris_missing_key_hides_the_variable_name_and_makes_no_request(monkeypatch):
    monkeypatch.delenv("CELERIS_API_KEY", raising=False)
    with pytest.raises(dc.DecisionError) as e:
        dc.decide(
            CELERIS_MODEL,
            {},
            CELERIS_CHOICE_Q,
            "CELERIS_API_KEY",
            provider="celeris",
            post=lambda *a, **k: pytest.fail("no request"),
        )
    msg = str(e.value)
    assert "celeris" in msg and "API key is missing from the environment" in msg
    assert "CELERIS_API_KEY" not in msg


def test_celeris_bad_key_hides_the_variable_name(monkeypatch):
    monkeypatch.setenv("CELERIS_API_KEY", "bad key")
    with pytest.raises(dc.DecisionError) as e:
        dc.decide(
            CELERIS_MODEL,
            {},
            CELERIS_CHOICE_Q,
            "CELERIS_API_KEY",
            provider="celeris",
            post=lambda *a, **k: pytest.fail("no request"),
        )
    msg = str(e.value)
    assert "celeris" in msg and "API key" in msg and "spaces or control characters" in msg
    assert "CELERIS_API_KEY" not in msg


def test_celeris_explain_adds_only_x_celeris_to_the_request_body(monkeypatch):
    monkeypatch.setenv("CELERIS_API_KEY", CK_KEY)
    seen = []
    res_plain = dc.decide(
        CELERIS_MODEL,
        {"show": "S", "term": "T"},
        CELERIS_CHOICE_Q,
        "CELERIS_API_KEY",
        provider="celeris",
        post=_post_returning(_celeris_choice_resp(), seen),
    )
    res_explain = dc.decide(
        CELERIS_MODEL,
        {"show": "S", "term": "T"},
        CELERIS_CHOICE_Q,
        "CELERIS_API_KEY",
        provider="celeris",
        explain=True,
        post=_post_returning(_celeris_choice_resp(), seen),
    )
    plain, explained = seen[0][1], seen[1][1]
    assert "x_celeris" not in plain
    assert explained == {**plain, "x_celeris": {"explain": True}}
    assert set(explained) - set(plain) == {"x_celeris"}
    assert res_plain.explanations == {} and res_explain.explanations == {}


def test_celeris_explanations_list_is_mapped_by_question_name_and_cleaned(monkeypatch):
    monkeypatch.setenv("CELERIS_API_KEY", CK_KEY)
    questions = {**CELERIS_CHOICE_Q, **CELERIS_NOUL_Q}
    resp = _celeris_choice_resp()
    resp["answers"].append({"type": "predicate", "name": "same", "probability": 0.9})
    resp["x_celeris"] = {"explanations": ["  Picked\x00 c1.\nNext line  ", "  Same entity.  "]}
    res = dc.decide(
        CELERIS_MODEL,
        {"show": "S"},
        questions,
        "CELERIS_API_KEY",
        provider="celeris",
        explain=True,
        post=_post_returning(resp),
    )
    assert res.explanations == {"pick": "Picked c1. Next line", "same": "Same entity."}


def test_celeris_explanations_object_is_keyed_by_question_name(monkeypatch):
    monkeypatch.setenv("CELERIS_API_KEY", CK_KEY)
    resp = _celeris_choice_resp()
    resp["x_celeris"] = {"explanations": {"other": "ignored", "pick": "Chose Zoro."}}
    res = dc.decide(
        CELERIS_MODEL,
        {"show": "S"},
        CELERIS_CHOICE_Q,
        "CELERIS_API_KEY",
        provider="celeris",
        explain=True,
        post=_post_returning(resp),
    )
    assert res.explanations == {"pick": "Chose Zoro."}


def test_celeris_explanation_is_length_capped_and_strips_control_characters(monkeypatch):
    monkeypatch.setenv("CELERIS_API_KEY", CK_KEY)
    resp = _celeris_choice_resp()
    resp["x_celeris"] = {"explanations": ["\x00\x07\x1b" + ("word\nnext \u202e" * 200)]}
    res = dc.decide(
        CELERIS_MODEL,
        {"show": "S"},
        CELERIS_CHOICE_Q,
        "CELERIS_API_KEY",
        provider="celeris",
        explain=True,
        post=_post_returning(resp),
    )
    got = res.explanations["pick"]
    assert 400 < len(got) <= dc.MAX_EXPLANATION_CHARS
    assert got.startswith("word next word next")
    assert not any(unicodedata.category(c) in {"Cc", "Cf", "Cs", "Co", "Zl", "Zp"} for c in got)


@pytest.mark.parametrize(
    "extra",
    [
        {},
        {"x_celeris": None},
        {"x_celeris": "bad"},
        {"x_celeris": {}},
        {"x_celeris": {"explanations": None}},
        {"x_celeris": {"explanations": "bad"}},
        {"x_celeris": {"explanations": []}},
        {"x_celeris": {"explanations": [42]}},
        {"x_celeris": {"explanations": {"pick": 42}}},
        {"x_celeris": {"explanations": [float("nan")]}},
    ],
)
def test_celeris_bad_or_missing_x_celeris_keeps_the_answer_and_empty_explanation(monkeypatch, extra):
    monkeypatch.setenv("CELERIS_API_KEY", CK_KEY)
    resp = {**_celeris_choice_resp(), **extra}
    res = dc.decide(
        CELERIS_MODEL,
        {"show": "S"},
        CELERIS_CHOICE_Q,
        "CELERIS_API_KEY",
        provider="celeris",
        explain=True,
        post=_post_returning(resp),
    )
    assert res.answers["pick"]["choice"] == "c1" and res.answers["pick"]["confidence"] == 0.8
    assert res.explanations.get("pick", "") == ""


def test_explain_is_rejected_for_a_non_celeris_provider():
    with pytest.raises(dc.DecisionError, match="explain.*celeris"):
        dc.decide(
            MODEL,
            {},
            CHOICE_Q,
            "TEST_DECISION_KEY",
            provider="openrouter",
            explain=True,
            post=lambda *a, **k: pytest.fail("no request"),
        )


class _FakeCelerisClientServer:
    """127.0.0.1 stand-in for Celeris /celeris-1-decision/v1/decisions."""

    def __init__(self, status=200, body=None, retry_after=None):
        outer = self
        self.requests = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                raw = self.rfile.read(length)
                outer.requests.append(
                    {
                        "path": self.path,
                        "auth": self.headers.get("Authorization"),
                        "ua": self.headers.get("User-Agent"),
                        "body": json.loads(raw),
                    }
                )
                payload = json.dumps(body if body is not None else outer.make_ok()).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                if retry_after is not None:
                    self.send_header("Retry-After", str(retry_after))
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *a):
                pass

        self.srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_port}/celeris-1-decision/v1/decisions"

    def make_ok(self):
        return _celeris_choice_resp()

    def close(self):
        self.srv.shutdown()


def test_a_fake_celeris_server_sees_the_documented_request_and_the_result_maps(monkeypatch):
    monkeypatch.setenv("CELERIS_API_KEY", CK_KEY)
    srv = _FakeCelerisClientServer()
    try:
        res = dc.decide(
            CELERIS_MODEL,
            {"show": "S", "term": "T"},
            CELERIS_CHOICE_Q,
            "CELERIS_API_KEY",
            provider="celeris",
            url=srv.url,
        )
    finally:
        srv.close()
    r = srv.requests[0]
    assert r["path"] == "/celeris-1-decision/v1/decisions"
    assert r["auth"] == f"Bearer {CK_KEY}" and r["ua"] == dc.USER_AGENT
    assert set(r["body"]) == {"model", "input", "questions"} and r["body"]["model"] == CELERIS_MODEL
    assert res.answers["pick"]["choice"] == "c1" and res.answers["pick"]["confidence"] == 0.8


def test_a_celeris_429_honours_retry_after_then_gives_up_and_never_leaks_the_key(monkeypatch, capsys):
    monkeypatch.setenv("CELERIS_API_KEY", CK_KEY)
    slept = []
    srv = _FakeCelerisClientServer(
        status=429, body={"error": {"message": f"slow down {CK_KEY}", "code": "service_busy"}}, retry_after=1
    )
    try:
        with pytest.raises(dc.DecisionHTTPError) as e:
            dc.decide(
                CELERIS_MODEL,
                {"show": "S"},
                CELERIS_CHOICE_Q,
                "CELERIS_API_KEY",
                provider="celeris",
                url=srv.url,
                sleep=slept.append,
            )
    finally:
        srv.close()
    assert e.value.status == 429 and str(e.value) == "HTTP 429" and len(srv.requests) == 3 and slept == [1.0, 1.0]
    out = capsys.readouterr()
    assert CK_KEY not in str(e.value) + repr(e.value) + out.out + out.err


def test_a_celeris_402_is_a_hard_stop_without_retry(monkeypatch, capsys):
    monkeypatch.setenv("CELERIS_API_KEY", CK_KEY)
    srv = _FakeCelerisClientServer(status=402, body={"error": {"message": f"no credit {CK_KEY}", "code": "insufficient_quota"}})
    try:
        with pytest.raises(dc.DecisionHTTPError) as e:
            dc.decide(
                CELERIS_MODEL,
                {"show": "S"},
                CELERIS_CHOICE_Q,
                "CELERIS_API_KEY",
                provider="celeris",
                url=srv.url,
                sleep=lambda s: pytest.fail("must not sleep or retry a 402"),
            )
    finally:
        srv.close()
    assert e.value.status == 402 and str(e.value) == "HTTP 402" and len(srv.requests) == 1
    out = capsys.readouterr()
    assert CK_KEY not in str(e.value) + repr(e.value) + out.out + out.err


def test_a_408_timeout_status_is_retried(monkeypatch):
    monkeypatch.setenv("CELERIS_API_KEY", CK_KEY)
    calls, slept = [], []

    def post(url, body, headers=None):
        calls.append(1)
        if len(calls) == 1:
            raise repair._HttpError(408, "HTTP 408")
        return _celeris_choice_resp()

    res = dc.decide(
        CELERIS_MODEL,
        {"show": "S"},
        CELERIS_CHOICE_Q,
        "CELERIS_API_KEY",
        provider="celeris",
        post=post,
        sleep=slept.append,
    )
    assert res.answers["pick"]["choice"] == "c1" and len(calls) == 2 and slept == [2.0]


def test_celeris_model_and_key_are_bound_to_its_own_host_and_https(monkeypatch):
    monkeypatch.setenv("CELERIS_API_KEY", CK_KEY)
    post = lambda *a, **k: pytest.fail("no request")  # noqa: E731
    for provider, model, url in (
        ("celeris", CELERIS_MODEL, "https://openrouter.ai/api/alpha/decisions"),
        ("celeris", CELERIS_MODEL, "https://api.commandcode.ai/provider/v1/systemone"),
        ("commandcode", "typesafe/jev", dc.CELERIS_URL),
        ("openrouter", MODEL, dc.CELERIS_URL),
    ):
        with pytest.raises(dc.DecisionError, match="host"):
            dc.decide(model, {"show": "S"}, CELERIS_NOUL_Q, "CELERIS_API_KEY", provider=provider, url=url, post=post)
    with pytest.raises(dc.DecisionError, match="https"):
        dc.decide(
            CELERIS_MODEL,
            {"show": "S"},
            CELERIS_NOUL_Q,
            "CELERIS_API_KEY",
            provider="celeris",
            url="http://inference.celeris.ai/celeris-1-decision/v1/decisions",
            post=post,
        )


def test_celeris_score_question_sends_levels_and_maps_the_documented_answer(monkeypatch):
    monkeypatch.setenv("CELERIS_API_KEY", CK_KEY)
    q = {
        "frustration": {
            "type": "score",
            "instructions": "How frustrated?",
            "criteria": {"Calm": "calm", "Annoyed": "annoyed", "Angry": "angry"},
        }
    }
    resp = {
        "model": CELERIS_MODEL,
        "answers": [
            {
                "type": "score",
                "name": "frustration",
                "score": 1.37,
                "probabilities": [
                    {"value": 0, "label": "Calm", "probability": 0.03},
                    {"value": 1, "label": "Annoyed", "probability": 0.57},
                    {"value": 2, "label": "Angry", "probability": 0.40},
                ],
                "confidence": 0.36,
            }
        ],
        "usage": {"input_tokens": 5, "output_tokens": 0, "total_tokens": 5},
    }
    seen = []
    res = dc.decide(
        CELERIS_MODEL,
        {"show": "S"},
        q,
        "CELERIS_API_KEY",
        provider="celeris",
        post=_post_returning(resp, seen),
    )
    assert seen[0][1]["questions"] == [
        {
            "type": "score",
            "name": "frustration",
            "instructions": "How frustrated?",
            "levels": [
                {"label": "Calm", "description": "calm"},
                {"label": "Annoyed", "description": "annoyed"},
                {"label": "Angry", "description": "angry"},
            ],
        }
    ]
    assert res.answers["frustration"] == {
        "type": "score",
        "score": 1.37,
        "probabilities": {"0": 0.03, "1": 0.57, "2": 0.4},
        "confidence": 0.36,
    }


# --- the local decision provider (llama.cpp /v1/systemone) ------------------------------------------------------

LOCAL_MODEL = "laya-q8"
LOCAL_URL = "http://127.0.0.1:8080/v1/systemone"


def _local_ok(model=LOCAL_MODEL, choice="c1"):
    return {
        "model": model,
        "answers": {
            "pick": {
                "type": "choice",
                "choice": choice,
                "probabilities": {"c1": 0.8, "c2": 0.1, "none": 0.1},
                "confidence": 0.8,
            }
        },
        "usage": {"input_tokens": 12, "output_tokens": 0},
    }


def test_local_provider_sends_the_documented_systemone_request_and_no_model_field(monkeypatch):
    monkeypatch.delenv("LOCAL_DECISION_API_KEY", raising=False)
    seen = []
    res = dc.decide(
        LOCAL_MODEL,
        {"show": "S"},
        CHOICE_Q,
        "LOCAL_DECISION_API_KEY",
        provider="local",
        url=LOCAL_URL,
        post=_post_returning(_local_ok(), seen),
    )
    url, body, headers = seen[0]
    assert url == LOCAL_URL
    assert body == {"state": {"show": "S"}, "questions": CHOICE_Q}
    assert "Authorization" not in headers and headers["User-Agent"] == dc.USER_AGENT
    assert res.answers["pick"]["choice"] == "c1" and res.model == LOCAL_MODEL
    assert res.usage == {"input_tokens": 12, "output_tokens": 0}


def test_local_provider_accepts_any_model_id_and_maps_noul_reply():
    resp = {"model": "my-own/model-Q8", "answers": {"same": {"type": "noul", "noul": 0.7}}, "usage": {"input_tokens": 4}}
    res = dc.decide(
        "my-own/model-Q8",
        {"show": "S"},
        NOUL_Q,
        "LOCAL_DECISION_API_KEY",
        provider="local",
        url="https://llama.example.com:8443/v1/systemone",
        post=_post_returning(resp),
    )
    assert res.answers == {"same": {"type": "noul", "noul": 0.7}} and res.model == "my-own/model-Q8"


@pytest.mark.parametrize(
    "resp",
    [
        None,
        [],
        {"model": LOCAL_MODEL},
        {"model": LOCAL_MODEL, "answers": {}},
        {"model": "other-model", "answers": _local_ok()["answers"], "usage": {}},
        {"model": LOCAL_MODEL, "answers": {"pick": {"type": "choice", "choice": "c9"}}},
        {"model": LOCAL_MODEL, "answers": {"pick": {"type": "choice", "choice": "c1", "confidence": 2}}},
    ],
)
def test_local_provider_malformed_replies_are_refused_not_crashed(resp):
    with pytest.raises(dc.DecisionError, match="bad response"):
        dc.decide(
            LOCAL_MODEL,
            {},
            CHOICE_Q,
            "LOCAL_DECISION_API_KEY",
            provider="local",
            url=LOCAL_URL,
            post=_post_returning(resp),
        )


@pytest.mark.parametrize(
    "url",
    [
        "https://llama.example.com/v1/systemone",
        "https://203.0.113.10:8443/v1/systemone",
        "http://127.0.0.1:8080/v1/systemone",
        "http://localhost:8080/v1/systemone",
        "http://[::1]:8080/v1/systemone",
        "http://10.0.0.4:8080/v1/systemone",
        "http://172.16.5.4:8080/v1/systemone",
        "http://192.168.1.5:8080/v1/systemone",
        "http://[fd00::1]:8080/v1/systemone",
    ],
)
def test_local_provider_url_safety_allows_https_and_http_loopback_or_private(url):
    res = dc.decide(
        LOCAL_MODEL,
        {},
        CHOICE_Q,
        "LOCAL_DECISION_API_KEY",
        provider="local",
        url=url,
        post=_post_returning(_local_ok()),
    )
    assert res.answers["pick"]["choice"] == "c1"


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/v1/systemone",
        "http://8.8.8.8:8080/v1/systemone",
        "http://169.254.1.1:8080/v1/systemone",
        "http://[fe80::1]:8080/v1/systemone",
        "http://[fd00:ec2::254]:8080/v1/systemone",
        "http://100.100.100.200:8080/v1/systemone",
        "ftp://127.0.0.1/v1/systemone",
        "http://user:pw@127.0.0.1:8080/v1/systemone",
    ],
)
def test_local_provider_refuses_unsafe_http_hosts(url):
    with pytest.raises(dc.DecisionError, match=r"refused|http|private|loopback|scheme"):
        dc.decide(
            LOCAL_MODEL,
            {},
            CHOICE_Q,
            "LOCAL_DECISION_API_KEY",
            provider="local",
            url=url,
            post=lambda *a, **k: pytest.fail("no request"),
        )


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:abc/v1/systemone",
        "http://127.0.0.1:99999/v1/systemone",
        "https://llama.example.com:abc/v1/systemone",
        "https://llama.example.com:99999/v1/systemone",
    ],
)
def test_local_provider_bad_port_is_a_refusal_not_a_crash(url):
    with pytest.raises(dc.DecisionError, match="port"):
        dc.decide(
            LOCAL_MODEL,
            {},
            CHOICE_Q,
            "LOCAL_DECISION_API_KEY",
            provider="local",
            url=url,
            post=lambda *a, **k: pytest.fail("no request"),
        )


def test_local_provider_optional_key_header_is_sent_only_when_set_and_never_logged(monkeypatch, capsys):
    monkeypatch.delenv("LOCAL_DECISION_API_KEY", raising=False)
    seen = []
    dc.decide(
        LOCAL_MODEL,
        {},
        CHOICE_Q,
        "LOCAL_DECISION_API_KEY",
        provider="local",
        url=LOCAL_URL,
        post=_post_returning(_local_ok(), seen),
    )
    assert "Authorization" not in seen[0][2]
    monkeypatch.setenv("LOCAL_DECISION_API_KEY", "local-secret-0123456789")
    seen.clear()
    dc.decide(
        LOCAL_MODEL,
        {},
        CHOICE_Q,
        "LOCAL_DECISION_API_KEY",
        provider="local",
        url=LOCAL_URL,
        post=_post_returning(_local_ok(), seen),
    )
    assert seen[0][2]["Authorization"] == "Bearer local-secret-0123456789"
    monkeypatch.setenv("LOCAL_DECISION_API_KEY", "bad key")
    with pytest.raises(dc.DecisionError) as e:
        dc.decide(
            LOCAL_MODEL,
            {},
            CHOICE_Q,
            "LOCAL_DECISION_API_KEY",
            provider="local",
            url=LOCAL_URL,
            post=lambda *a, **k: pytest.fail("no request"),
        )
    assert "bad key" not in str(e.value) and "LOCAL_DECISION_API_KEY" not in str(e.value)
    out = capsys.readouterr().out + capsys.readouterr().err
    assert "local-secret-0123456789" not in out


def test_local_provider_does_not_follow_redirects(monkeypatch):
    calls = []

    def post(url, body, headers=None):
        calls.append(url)
        raise repair._HttpError(302, "HTTP 302")

    with pytest.raises(dc.DecisionHTTPError) as e:
        dc.decide(LOCAL_MODEL, {}, CHOICE_Q, "LOCAL_DECISION_API_KEY", provider="local", url=LOCAL_URL, post=post)
    assert e.value.status == 302 and len(calls) == 1


@pytest.mark.parametrize(
    "url",
    [
        "http://[::1",
        "http://[::ffff:127.0.0.1]@evil.com/x",
        "http://[v1]/x",
        "https://[::1",
    ],
)
def test_local_provider_malformed_ipv6_urls_are_refusals_not_crashes(url):
    with pytest.raises(dc.DecisionError, match="local endpoint"):
        dc.decide(
            LOCAL_MODEL,
            {},
            CHOICE_Q,
            "LOCAL_DECISION_API_KEY",
            provider="local",
            url=url,
            post=lambda *a, **k: pytest.fail("no request"),
        )


@pytest.mark.parametrize(
    "url",
    [
        "http://[::ffff:10.0.0.1]:8080/v1/systemone",
        "http://[::ffff:192.168.1.5]:8080/v1/systemone",
        "http://[2002:0a00:0001::]:8080/v1/systemone",
        "http://[64:ff9b::a00:1]:8080/v1/systemone",
    ],
)
def test_local_provider_treats_mapped_or_6to4_private_addresses_as_private(url):
    res = dc.decide(
        LOCAL_MODEL,
        {},
        CHOICE_Q,
        "LOCAL_DECISION_API_KEY",
        provider="local",
        url=url,
        post=_post_returning(_local_ok()),
    )
    assert res.answers["pick"]["choice"] == "c1"


@pytest.mark.parametrize(
    "url",
    [
        "http://[::ffff:8.8.8.8]:8080/v1/systemone",
        "http://[2002:0808:0808::]:8080/v1/systemone",
        "http://[64:ff9b::808:808]:8080/v1/systemone",
        "http://[64:ff9b:1:808:8:800:a00:1]:8080/v1/systemone",
        "http://[::ffff:169.254.1.1]:8080/v1/systemone",
        "http://[::ffff:100.100.100.200]:8080/v1/systemone",
    ],
)
def test_local_provider_refuses_mapped_or_6to4_public_or_link_local_addresses(url):
    with pytest.raises(dc.DecisionError, match="local endpoint"):
        dc.decide(
            LOCAL_MODEL,
            {},
            CHOICE_Q,
            "LOCAL_DECISION_API_KEY",
            provider="local",
            url=url,
            post=lambda *a, **k: pytest.fail("no request"),
        )
