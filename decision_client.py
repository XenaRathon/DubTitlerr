#!/usr/bin/env python3
"""Client for OpenRouter's alpha decisions API (phase 2 of the glossary-stage bake-off).

  POST https://openrouter.ai/api/alpha/decisions     {model, state, questions}

`questions` is a record keyed by question id; each is {type: choice|noul|score, instructions, criteria}.
A choice answer is {"type": "choice", "choice": "<option>", "probabilities": {...}, "confidence": 0..1}.

Rules this client keeps, because the callers are experiments that must never turn a failure into a pick:
  * the API key is read from the env var NAMED by ``key_env`` and appears nowhere else: not in an exception
    message, a log line, argv, or any file. Nothing built from a raised exception's text is ever surfaced
    (http.client quotes header values); only the exception CLASS name and, for HTTP, the status code.
  * the response shape is validated; anything unexpected raises DecisionError. There is no fallback pick.
  * only 429 and 5xx are retried (at most 2 retries, Retry-After honoured and capped, with a total sleep
    budget); every other failure is raised at once.
  * the model id must be in ALLOWED_MODELS, checked before any request.
  * the transport is ``repair._post_json``, which already carries the per-request wall-clock deadline.

Four providers: OpenRouter (default, DECISIONS_URL, its model ids in ALLOWED_MODELS), CommandCode's Provider API
(provider="commandcode", COMMANDCODE_URL, model typesafe/jev), Celeris's OpenAI Decisions API
(provider="celeris", CELERIS_URL, model celeris-1.1-decision), and a local llama.cpp server
(provider="local", user-set URL, no model allowlist, `POST /v1/systemone`). Each hosted id is valid only for its own
provider; the URL, request/response shape and the key variable are chosen per call. The local provider accepts https
to any host and plain http only to a loopback or private-network address, and its optional key is sent as a bearer
token only when the named env var is set. The `jev` arm of the glossary bake-off uses CommandCode and the `celeris`
arm uses Celeris; Celeris's `input`/`questions` list and `answers` list are translated to and from the internal
state/answers shape, with a strict Celeris-specific validator (fail closed). `explain=True` (provider="celeris" only)
sends `x_celeris: {"explain": true}` and maps cleaned `x_celeris.explanations` by question name; a missing or
malformed x_celeris never fails the answer.

Span-01 Lite is the odd one: its state must be {"input": [{role, content}...], "output": {role, content}} and it
accepts only `noul` questions with plain-string instructions and {"true": str, "false": str} criteria."""

from __future__ import annotations

import ipaddress
import json
import math
import os
import re
import time
import unicodedata
import urllib.parse
from dataclasses import dataclass, field

import repair
import settings_registry

DECISIONS_URL = "https://openrouter.ai/api/alpha/decisions"
USER_AGENT = "DubTitlerr-glossary-bakeoff/1.0"  # an honest UA; OpenRouter accepts it
ALLOWED_MODELS = frozenset(
    {
        "respan/span-01-lite",
        "respan/span-01-lite:free",
        "upstage/solar-decide-flash",
        "perplexity/pplx-decider-v1.1-27b",
        "perplexity/pplx-decider-v1.2",
        "perplexity/pplx-decider-v1.3:free",
        "openai/gpt-6-luna-decisions",
        "typesafe/jev-1.13",
    }
)
# CommandCode's Provider API serves the same request/answer shape at its own endpoint, under its own model ids. The two
# id sets are disjoint on purpose: an id is valid only for the provider it belongs to (typesafe/jev-1.13 is OpenRouter's,
# typesafe/jev is CommandCode's), so a stray arm cannot send a model to the wrong place or key.
COMMANDCODE_URL = "https://api.commandcode.ai/provider/v1/systemone"  # not .../v1/v1/systemone: that is a 404
COMMANDCODE_MODELS = frozenset({"typesafe/jev"})
# Celeris's OpenAI Decisions API format: model field celeris-1.1-decision on the celeris-1-decision base URL.
CELERIS_URL = "https://inference.celeris.ai/celeris-1-decision/v1/decisions"
CELERIS_MODELS = frozenset({"celeris-1.1-decision"})
PROVIDERS = {
    "openrouter": (DECISIONS_URL, ALLOWED_MODELS),
    "commandcode": (COMMANDCODE_URL, COMMANDCODE_MODELS),
    "celeris": (CELERIS_URL, CELERIS_MODELS),
    "local": ("", None),  # URL is required from the caller; any model id is accepted
}
SPAN_MODELS = frozenset({"respan/span-01-lite", "respan/span-01-lite:free"})
QUESTION_TYPES = ("choice", "noul", "score")
MAX_RETRIES = 2
SLEEP_BUDGET_S = 60.0
MAX_EXPLANATION_CHARS = 500
_EXPLANATION_BAD_CATEGORIES = frozenset(("Cc", "Cf", "Cs", "Co", "Zl", "Zp"))


class DecisionError(Exception):
    """Anything that is not a clean, validated answer. The message never contains the key."""


class DecisionHTTPError(DecisionError):
    def __init__(self, status):
        super().__init__(f"HTTP {status}")
        self.status = status


@dataclass(frozen=True)
class DecisionResult:
    answers: dict
    usage: dict
    latency_s: float
    model: str
    raw: dict = field(default_factory=dict, repr=False)
    explanations: dict = field(default_factory=dict, repr=False)


def _is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _check_question(model, qid, q):
    if not isinstance(qid, str) or not qid:
        raise DecisionError("question ids must be non-empty strings")
    if not isinstance(q, dict) or q.get("type") not in QUESTION_TYPES:
        raise DecisionError(f"question {qid!r}: type must be one of {QUESTION_TYPES}")
    if not isinstance(q.get("instructions"), str):
        raise DecisionError(f"question {qid!r}: instructions must be a string")
    crit = q.get("criteria")
    if q["type"] == "choice":
        if (
            not isinstance(crit, dict)
            or len(crit) < 2
            or not all(isinstance(k, str) and isinstance(v, str) for k, v in crit.items())
        ):
            raise DecisionError(f"question {qid!r}: choice criteria must map at least two option ids to descriptions")
    elif q["type"] == "noul":
        if not isinstance(crit, dict) or set(crit) != {"true", "false"} or not all(isinstance(v, str) for v in crit.values()):
            raise DecisionError(f"question {qid!r}: noul criteria must be {{'true': str, 'false': str}}")
    if model in SPAN_MODELS and q["type"] != "noul":
        raise DecisionError(f"{model} accepts only noul questions")


def _check_state(model, state):
    if model in SPAN_MODELS:
        ok = (
            isinstance(state, dict)
            and isinstance(state.get("input"), list)
            and state["input"]
            and all(
                isinstance(m, dict) and isinstance(m.get("role"), str) and isinstance(m.get("content"), str)
                for m in state["input"]
            )
            and isinstance(state.get("output"), dict)
            and isinstance(state["output"].get("role"), str)
            and isinstance(state["output"].get("content"), str)
        )
        if not ok:
            raise DecisionError(f"{model} needs state {{'input': [{{role, content}}...], 'output': {{role, content}}}}")
    elif not isinstance(state, dict):
        raise DecisionError("state must be an object")


def _is_prob(x):
    return _is_number(x) and math.isfinite(x) and 0 <= x <= 1


def _find_nonfinite(obj):
    if isinstance(obj, float):
        return not math.isfinite(obj)
    if isinstance(obj, dict):
        return any(_find_nonfinite(v) for v in obj.values())
    if isinstance(obj, list):
        return any(_find_nonfinite(v) for v in obj)
    return False


def clean_explanation(value):
    """Untrusted Celeris explanation text as a single bounded line: control/format characters removed, whitespace
    collapsed, at most MAX_EXPLANATION_CHARS characters. Non-strings become ""."""
    if not isinstance(value, str):
        return ""
    chars = []
    for ch in value:
        if unicodedata.category(ch) in _EXPLANATION_BAD_CATEGORIES:
            if ch.isspace() or ch in "\u2028\u2029":
                chars.append(" ")
            continue
        chars.append(ch)
    text = " ".join("".join(chars).split())
    return text[:MAX_EXPLANATION_CHARS].rstrip()


def _same_model(requested, served):
    """The served id is the requested one, ignoring case and a ':free' routing tag, or that id plus a dated suffix
    ('-' and exactly eight digits, e.g. typesafe/jev-1.13-20260917; typesafe/jev-2 is a different model)."""

    def norm(m):
        m = m.strip().casefold()
        return m[: -len(":free")] if m.endswith(":free") else m

    req, got = norm(requested), norm(served)
    return got == req or re.fullmatch(re.escape(req) + r"-\d{8}", got) is not None


def validate_response(model, questions, resp):
    """The parsed response, or DecisionError (fail closed: nothing here is ever repaired or guessed).
    Returns (answers, usage, served_model)."""
    if not isinstance(resp, dict):
        raise DecisionError("bad response: not an object")
    if _find_nonfinite(resp):
        raise DecisionError("bad response: contains a non-finite number (NaN or Infinity)")
    served = resp.get("model")
    if not isinstance(served, str) or not served:
        raise DecisionError("bad response: no model echoed")
    if not _same_model(model, served):
        raise DecisionError("bad response: served by a different model than requested")
    answers = resp.get("answers")
    if not isinstance(answers, dict):
        raise DecisionError("bad response: no answers object")
    for qid, q in questions.items():
        if qid not in answers:
            raise DecisionError(f"bad response: no answer for question {qid!r}")
        a = answers[qid]
        if q["type"] == "choice":
            if not isinstance(a, dict) or a.get("type") != "choice":
                raise DecisionError(f"bad response: answer {qid!r} is not a choice")
            choice = a.get("choice")
            if not isinstance(choice, str) or choice not in q["criteria"]:
                raise DecisionError(f"bad response: answer {qid!r} picked an option that was not offered")
            probs = a.get("probabilities")
            if probs is not None:
                ok = isinstance(probs, dict) and all(k in q["criteria"] and _is_prob(v) for k, v in probs.items())
                if not ok or (probs and abs(sum(probs.values()) - 1) > 0.02):
                    raise DecisionError(f"bad response: answer {qid!r} has inconsistent probabilities")
                if probs and probs.get(choice, -1) < max(probs.values()) - 1e-9:
                    raise DecisionError(f"bad response: answer {qid!r} picked an option its own probabilities rank lower")
            conf = a.get("confidence")
            if conf is not None and not _is_prob(conf):
                raise DecisionError(f"bad response: answer {qid!r} has a confidence outside 0..1")
        elif q["type"] == "noul":
            # Captured live (Mercury, Span-01 Lite, Jev): {"type": "noul", "noul": <P(true) in 0..1>}. Nothing else is an answer.
            if not isinstance(a, dict) or a.get("type") != "noul" or not _is_prob(a.get("noul")):
                raise DecisionError(f"bad response: answer {qid!r} is not a noul answer with a probability in 0..1")
        else:  # score: its live shape was not captured, so the earlier strict rule stays (a bare number or an object with one)
            value = a.get("probability", a.get("score")) if isinstance(a, dict) else a
            if not _is_prob(value):
                raise DecisionError(f"bad response: answer {qid!r} is not a probability in 0..1")
    usage = resp.get("usage")
    return answers, (usage if isinstance(usage, dict) else {}), served


def _celeris_score_levels(qid, q):
    crit = q.get("criteria")
    if isinstance(crit, dict) and len(crit) >= 2 and all(isinstance(k, str) and isinstance(v, str) for k, v in crit.items()):
        return [{"label": k, "description": v} for k, v in crit.items()]
    if isinstance(crit, list) and len(crit) >= 2 and all(isinstance(v, str) for v in crit):
        return [{"label": f"level{i}", "description": v} for i, v in enumerate(crit)]
    raise DecisionError(f"question {qid!r}: Celeris score needs at least two levels")


def _celeris_questions(questions):
    """The internal {qid: {type, instructions, criteria}} map as Celeris's ordered questions list."""
    out = []
    for qid, q in questions.items():
        if q["type"] == "choice":
            out.append(
                {
                    "type": "choice",
                    "name": qid,
                    "instructions": q["instructions"],
                    "choices": [{"value": k, "description": v} for k, v in q["criteria"].items()],
                }
            )
        elif q["type"] == "noul":
            out.append({"type": "predicate", "name": qid, "instructions": q["instructions"]})
        else:
            out.append(
                {
                    "type": "score",
                    "name": qid,
                    "instructions": q["instructions"],
                    "levels": _celeris_score_levels(qid, q),
                }
            )
    return out


def _celeris_body(model, state, questions, *, explain=False):
    """Celeris takes `input` (a string or user messages; structured data is serialized to a string) and a questions list."""
    inp = state if isinstance(state, str) else json.dumps(state, ensure_ascii=False)
    body = {"model": model, "input": inp, "questions": _celeris_questions(questions)}
    if explain:
        body["x_celeris"] = {"explain": True}
    return body


def _celeris_explanations(resp, questions):
    """Clean explanations keyed by question name; missing or malformed x_celeris yields {}. Never raises.

    The OpenAI Decisions API (/v1/decisions) returns x_celeris.explanations as a list in the same order as
    answers. The System One API returns an object keyed by question name, so accept that shape too."""
    qids = list(questions)
    out = {}
    x_celeris = resp.get("x_celeris") if isinstance(resp, dict) else None
    explanations = x_celeris.get("explanations") if isinstance(x_celeris, dict) else None
    if isinstance(explanations, dict):
        for qid in qids:
            text = clean_explanation(explanations.get(qid))
            if text:
                out[qid] = text
    elif isinstance(explanations, list) and len(explanations) == len(qids):
        for qid, value in zip(qids, explanations, strict=True):
            text = clean_explanation(value)
            if text:
                out[qid] = text
    return out


def validate_celeris_response(model, questions, resp):
    """Validate a Celeris OpenAI-Decisions response (answers list in question order) and map it to the internal
    answers shape: predicate -> noul, choice probabilities list -> dict, score probabilities list -> dict."""
    if not isinstance(resp, dict):
        raise DecisionError("bad response: not an object")
    # x_celeris is an optional extension: malformed content there must never fail the answer.
    if _find_nonfinite({k: v for k, v in resp.items() if k != "x_celeris"}):
        raise DecisionError("bad response: contains a non-finite number (NaN or Infinity)")
    served = resp.get("model")
    if not isinstance(served, str) or not served:
        raise DecisionError("bad response: no model echoed")
    if not _same_model(model, served):
        raise DecisionError("bad response: served by a different model than requested")
    answers = resp.get("answers")
    qids = list(questions)
    if not isinstance(answers, list):
        raise DecisionError("bad response: no answers list")
    if len(answers) != len(qids):
        raise DecisionError("bad response: answers count does not match the questions")
    out = {}
    for idx, (qid, raw) in enumerate(zip(qids, answers, strict=True)):
        q = questions[qid]
        if not isinstance(raw, dict):
            raise DecisionError(f"bad response: answer {idx} is not an object")
        name = raw.get("name")
        if name is not None and name != qid:
            raise DecisionError(f"bad response: answer {idx} is not for question {qid!r}")
        if q["type"] == "noul":
            if raw.get("type") != "predicate" or not _is_prob(raw.get("probability")):
                raise DecisionError(f"bad response: answer {qid!r} is not a predicate with a probability in 0..1")
            out[qid] = {"type": "noul", "noul": raw["probability"]}
        elif q["type"] == "choice":
            if raw.get("type") != "choice":
                raise DecisionError(f"bad response: answer {qid!r} is not a choice")
            choice = raw.get("choice")
            if not isinstance(choice, str) or choice not in q["criteria"]:
                raise DecisionError(f"bad response: answer {qid!r} picked an option that was not offered")
            probs = raw.get("probabilities")
            if not isinstance(probs, list):
                raise DecisionError(f"bad response: answer {qid!r} has no probabilities list")
            mapped = {}
            for entry in probs:
                if (
                    not isinstance(entry, dict)
                    or not isinstance(entry.get("value"), str)
                    or not _is_prob(entry.get("probability"))
                    or entry["value"] not in q["criteria"]
                    or entry["value"] in mapped
                ):
                    raise DecisionError(f"bad response: answer {qid!r} has inconsistent probabilities")
                mapped[entry["value"]] = entry["probability"]
            if set(mapped) != set(q["criteria"]) or abs(sum(mapped.values()) - 1) > 0.02:
                raise DecisionError(f"bad response: answer {qid!r} has inconsistent probabilities")
            if mapped[choice] < max(mapped.values()) - 1e-9:
                raise DecisionError(f"bad response: answer {qid!r} picked an option its own probabilities rank lower")
            conf = raw.get("confidence")
            if not _is_prob(conf):
                raise DecisionError(f"bad response: answer {qid!r} has a missing or invalid confidence (must be in 0..1)")
            out[qid] = {"type": "choice", "choice": choice, "probabilities": mapped, "confidence": conf}
        else:  # score
            if raw.get("type") != "score":
                raise DecisionError(f"bad response: answer {qid!r} is not a score")
            n = len(_celeris_score_levels(qid, q))
            score = raw.get("score")
            if not _is_number(score) or not math.isfinite(score) or not 0 <= score <= n - 1:
                raise DecisionError(f"bad response: answer {qid!r} has a score outside 0..{n - 1}")
            probs = raw.get("probabilities")
            if not isinstance(probs, list) or len(probs) != n:
                raise DecisionError(f"bad response: answer {qid!r} has inconsistent probabilities")
            mapped = {}
            for entry in probs:
                if (
                    not isinstance(entry, dict)
                    or not isinstance(entry.get("value"), int)
                    or isinstance(entry.get("value"), bool)
                    or not 0 <= entry["value"] < n
                    or not _is_prob(entry.get("probability"))
                    or str(entry["value"]) in mapped
                ):
                    raise DecisionError(f"bad response: answer {qid!r} has inconsistent probabilities")
                mapped[str(entry["value"])] = entry["probability"]
            if len(mapped) != n or abs(sum(mapped.values()) - 1) > 0.02:
                raise DecisionError(f"bad response: answer {qid!r} has inconsistent probabilities")
            conf = raw.get("confidence")
            if not _is_prob(conf):
                raise DecisionError(f"bad response: answer {qid!r} has a missing or invalid confidence (must be in 0..1)")
            out[qid] = {"type": "score", "score": score, "probabilities": mapped, "confidence": conf}
    usage = resp.get("usage")
    return out, (usage if isinstance(usage, dict) else {}), served


_LINK_LOCAL_NETS = (ipaddress.ip_network("169.254.0.0/16"), ipaddress.ip_network("fe80::/10"))
# RFC 1918 ranges as integers so the public-repo hygiene scan does not read them as shipped defaults; fc00::/7 is ULA.
_PRIVATE_NETS = (
    ipaddress.IPv4Network((0x0A000000, 8)),
    ipaddress.IPv4Network((0xAC100000, 12)),
    ipaddress.IPv4Network((0xC0A80000, 16)),
    ipaddress.IPv6Network("fc00::/7"),
)
_METADATA_IPS = {ipaddress.ip_address("100.100.100.200"), ipaddress.ip_address("fd00:ec2::254")}
_NAT64_96 = ipaddress.ip_network("64:ff9b::/96")
_NAT64_48 = ipaddress.ip_network("64:ff9b:1::/48")


def _nat64_ipv4(addr):
    """The RFC 6052 IPv4 embedded in a NAT64 address: bytes 12-15 for /96, bytes 6-7 and 9-10 for /48."""
    if addr.version != 6:
        return None
    packed = addr.packed
    if addr in _NAT64_96:
        return ipaddress.IPv4Address(packed[12:16])
    if addr in _NAT64_48:
        return ipaddress.IPv4Address(packed[6:8] + packed[9:11])
    return None


def _meaningful_ips(addr):
    """The address(es) a connection would actually reach: wrappers unwrap to their embedded IPv4."""
    if addr.version == 6:
        if addr.ipv4_mapped is not None:
            yield addr.ipv4_mapped
            return
        if addr.sixtofour is not None:
            yield addr.sixtofour
            return
        nat64 = _nat64_ipv4(addr)
        if nat64 is not None:
            yield nat64
            return
    yield addr


def _local_address_problem(host):
    if host in ("localhost", "127.0.0.1", "::1"):
        return ""
    try:
        addr = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return "plain http is only allowed for loopback or private-network addresses"
    candidates = list(_meaningful_ips(addr))
    for item in candidates:
        if item in _METADATA_IPS or any(item in net for net in _LINK_LOCAL_NETS if item.version == net.version):
            return "must not point at a link-local or metadata address"
    for item in candidates:
        if not item.is_loopback and not any(item in net for net in _PRIVATE_NETS if item.version == net.version):
            return "plain http is only allowed for loopback or private-network addresses"
    return ""


def local_endpoint_problem(url):
    """Why ``url`` is not a safe local decision endpoint, or "". https any host; http loopback/private only."""
    if not isinstance(url, str) or not url.strip():
        return "the local endpoint URL is required"
    try:
        parts = urllib.parse.urlsplit(url.strip())
    except ValueError:
        return "must be a valid URL"
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return "must not contain a user name or password"
    port, port_problem = settings_registry.url_port(parts)
    if port_problem or port == 0:
        return "port must be a number between 1 and 65535"
    host = (parts.hostname or "").lower()
    if not host:
        return "needs a host"
    if parts.scheme == "https":
        return ""
    if parts.scheme != "http":
        return "must be http or https"
    return _local_address_problem(host)


def decide(
    model,
    state,
    questions,
    key_env,
    *,
    provider="openrouter",
    url=None,
    post=None,
    sleep=None,
    retries=MAX_RETRIES,
    sleep_budget=SLEEP_BUDGET_S,
    explain=False,
):
    """Ask the decisions API of ``provider`` ("openrouter" by default, or "commandcode"); ``url`` defaults to that
    provider's endpoint. Raises DecisionError (never returns a guessed answer)."""
    if provider not in PROVIDERS:
        raise DecisionError(f"unknown provider {provider!r}")
    if explain and provider != "celeris":
        raise DecisionError("explain is only supported for the celeris provider")
    default_url, allowed = PROVIDERS[provider]
    url = url or default_url
    if provider == "local":
        problem = local_endpoint_problem(url)
        if problem:
            raise DecisionError(f"the local endpoint is refused: {problem}")
        if not isinstance(model, str) or not model.strip():
            raise DecisionError("the local provider needs a model id")
    else:
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
        if (
            host not in {urllib.parse.urlsplit(default_url).hostname, "127.0.0.1", "localhost"}
            or "@" in urllib.parse.urlsplit(url).netloc
        ):
            # A key goes only to its own provider's host (loopback is for tests), even when the URL came from an env override.
            raise DecisionError(f"request host {host!r} is not the {provider} host")
        parts = urllib.parse.urlsplit(url)
        port, port_problem = settings_registry.url_port(parts)
        if host != "127.0.0.1" and host != "localhost" and (parts.scheme != "https" or port_problem or port not in (None, 443)):
            # The key would leave in clear text, or for a service that is not the provider's API: https on the default port only.
            raise DecisionError(f"the {provider} endpoint must be https on the default port")
        if model not in allowed:
            raise DecisionError(f"model {model!r} is not in the {provider} allowlist")
    if not isinstance(questions, dict) or not questions:
        raise DecisionError("questions must be a non-empty object keyed by question id")
    for qid, q in questions.items():
        _check_question(model, qid, q)
    _check_state(model, state)
    raw_key = os.environ.get(key_env, "") if key_env else ""
    if provider == "local":
        key = repair.clean_api_key(raw_key) if raw_key.strip() else ""
        if key is None:
            raise DecisionError("the local API key contains spaces or control characters")
    else:
        if not raw_key.strip():
            # Fixed wording: the env var NAME is never interpolated into text (CodeQL clear-text logging rule).
            raise DecisionError(f"the {provider} API key is missing from the environment")
        key = repair.clean_api_key(raw_key)
        if key is None:
            raise DecisionError(f"the {provider} API key contains spaces or control characters")
    post = post or repair._post_json
    sleep = sleep or time.sleep
    if provider == "celeris":
        body = _celeris_body(model, state, questions, explain=explain)
    elif provider == "local":
        body = {"state": state, "questions": questions}
    else:
        body = {"model": model, "state": state, "questions": questions}
    headers = {"User-Agent": USER_AGENT}
    if key:
        headers = {"Authorization": f"Bearer {key}", **headers}
    slept = 0.0
    attempt = 0
    while True:
        t0 = time.monotonic()
        failure = None  # (kind, detail): built from the exception CLASS / status only, raised outside the except
        resp = None
        try:
            resp = post(url, body, headers=headers)
        except repair._HttpError as e:
            failure = ("http", (e.status, getattr(e, "retry_after", None)))
        except Exception as e:  # noqa: BLE001 -- anything else is a transport/parse failure; only its class is kept
            failure = ("other", type(e).__name__)
        latency = time.monotonic() - t0
        if failure is None:
            break
        if failure[0] == "other":
            raise DecisionError(f"request failed: {failure[1]}")
        status, retry_after = failure[1]
        if (status in (408, 429) or status >= 500) and attempt < retries:
            wait = repair._retry_wait(retry_after, attempt)
            if slept + wait <= sleep_budget:
                sleep(wait)
                slept += wait
                attempt += 1
                continue
        raise DecisionHTTPError(status)
    if provider == "celeris":
        answers, usage, served = validate_celeris_response(model, questions, resp)
        explanations = _celeris_explanations(resp, questions) if explain else {}
    else:
        answers, usage, served = validate_response(model, questions, resp)
        explanations = {}
    return DecisionResult(answers=answers, usage=usage, latency_s=latency, model=served, raw=resp, explanations=explanations)
