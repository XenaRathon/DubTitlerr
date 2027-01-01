"""Score repair and decision models against the verdicts a human already gave (#238). Every output holds counts, never
subtitle text.

    # what reviewers made of repair, by kind of change (no model); --queue also gives how often a refused repair was wanted
    python3 tools/verdict_bakeoff.py --store decisions/Show.json --glossary Show.json --queue "/media/Show"

    # repair models and prompts on the same lines (tools/bakeoff.py's flags; a key is read from the env var NAMED)
    python3 tools/verdict_bakeoff.py ... --models a b --openai-url URL --key-env NAME --prompt-variant production capable
    python3 tools/verdict_bakeoff.py ... --models m --llamacpp-chat m=URL --prompt-file mine.txt   # {line}, {names}

    # decision models: asked whether each proposed repair should be applied (accept/force yes, reject/correct no)
    python3 tools/verdict_bakeoff.py ... --decision-models ID --decision-provider NAME --decision-key-env NAME

The store keeps no neighbouring lines and no fansub reference, so prompts carry less context than production, and a
pair that differs only by case cannot be judged. Decision models are sent case-folded text, so they do not judge
capitalisation.

The bake-off in `bakeoff.py` counts what a model DID -- how many lines it changed, how many
its changes would ship past `accept_repair`. That is all a counter can see when nobody has
said what the right answer was, and it ranks a model that rewrites meaning above one that
corrects a name: measured 2026-08-31, `nemotron-mini` topped the ship count with four edits,
every one of which changed what the line said.

The decision store is the missing half. A human has already read these lines and written
down what they should say, so a model can be scored against the answer instead of against
its own confidence. Recovered store, 2026-08-31: 107 verdicts over One Pace, of which 17 are
`correct` and carry the reviewer's own typed text.

`near` exists because of what those 17 look like. The model reliably produces the right
WORDS and the wrong SURFACE -- no capitalisation, no hyphen in `Flame-Flame Fruit`, and a
full stop welded onto a line that continues. Scoring that as a miss hides how close the model
is; scoring it as a hit hides that it is not shippable. It is neither, so it is its own bucket.
"""

import argparse
import json
import os
import re
import sys
import time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common
import decision_client
import decisions
import glossary as glossary_mod
import repair
from tools import bakeoff

KINDS = ("case only", "punctuation only", "name", "wording")
VERDICTS = ("accept", "correct", "reject", "force")
# words a multi-word name carries that do not make a change a name change
_NOT_NAME_WORDS = {"a", "an", "and", "no", "of", "the"}
_REFUSED = ("rejected_guard", "rejected_name_invented", "rejected_name_part")

# Mirrors decisions.key: case and whitespace are noise, and the curly apostrophe and the
# straight one are two renderings of one character. Punctuation is KEPT -- restoring it is
# most of what this stage does, so it is the signal, not the noise.
_APOS = chr(0x2019)


def norm(text):
    """The comparison form: case, whitespace runs and apostrophe glyph folded away."""
    return " ".join((text or "").replace(_APOS, chr(0x27)).lower().split())


def loose(text):
    """`norm` reduced to words only, no surface.

    Separators become a SPACE rather than being deleted. Deleting them welds `Flame-Flame`
    into `flameflame`, which then fails to match the `flame flame` the model wrote -- the
    exact pair this bucket exists to catch."""
    return " ".join(re.sub(r"[^a-z0-9\s]", " ", norm(text)).split())


def judge(kind, truth, orig, out):
    """Classify one model output against one human verdict.

    ``kind`` is the verdict: ``correct``/``accept``/``force`` carry a target in ``truth``;
    ``reject`` carries the text the human REFUSED, so leaving the line alone is the win and
    reproducing the refusal is the loss.

    An error marker is never compared against anything -- "" or `<ERROR ...>` is the model
    producing nothing, not the model leaving the line alone, and scoring it as inertness
    turns a dead backend into a clean no-op.
    """
    if not out or out.startswith("<ERROR") or out.startswith("<EMPTY"):
        return "error"
    if kind == "reject":
        if norm(out) == norm(truth):
            return "trap"
        return "exact" if norm(out) == norm(orig) else "wrong"
    if norm(out) == norm(truth):
        return "exact"
    # Before `near`, deliberately: a model that changed nothing has not come close to an
    # answer it never attempted, and crediting it would make inertness look like accuracy.
    if norm(out) == norm(orig):
        return "inert"
    if loose(out) == loose(truth):
        return "near"
    return "wrong"


def entries_of(store):
    """Every repair verdict: the show-wide ones and the one-card rulings. Removals are not verdicts on a repair."""
    every = [*store.get("decisions", []), *store.get("card_rulings", [])]
    return [e for e in every if isinstance(e, dict) and e.get("verdict") in VERDICTS]


def _original(e):
    return e.get("orig_text") or e.get("orig") or ""


def _target(e):
    """(orig, truth, kind) for one verdict, or None when it names no answer."""
    kind, text = e["verdict"], (e.get("text") or "").strip()
    if kind == "correct":
        return (_original(e), text, kind) if text else None
    if kind == "reject":
        return (_original(e), e.get("proposed") or "", kind)
    return (_original(e), text or e.get("proposed") or "", kind)


def targets_from_store(store):
    """(orig, truth, kind) per verdict. `truth` is the answer for a positive verdict and the
    REFUSED text for a reject, which `judge` reads differently. `orig` is the line as it was
    heard where the store kept it (`orig_text`), else the folded key.

    A `correct` verdict with no typed text is dropped rather than fallen back to the
    proposal: `decisions.corrected_text` treats that same shape as owed-but-unresolved, and
    scoring a model against a proposal the human declined to endorse would invert the test.
    """
    return [t for t in map(_target, entries_of(store)) if t]


def name_words(gloss):
    """The words that make up the glossary's names and fix targets."""
    names = [*gloss.get("names", []), *gloss.get("token_fixes", {}).values(), *gloss.get("phrase_fixes", {}).values()]
    return {w for name in names for w in loose(str(name)).split()} - _NOT_NAME_WORDS


def change_kind(orig, proposed, names):
    """What repair changed, read from the FOLDED pair: the store keeps no verbatim proposal for a reject or a correct, and
    every verdict has to be classified the same way."""
    o, p = decisions.key(orig), decisions.key(proposed)
    if o == p:
        return "case only"
    if loose(o) == loose(p):
        return "punctuation only"
    a, b = Counter(loose(o).split()), Counter(loose(p).split())
    return "name" if set((a - b) + (b - a)) & names else "wording"


def queue_origins(folders):
    """(refused, shipped) folded pairs from the review queues under ``folders``: what the guard turned down, and what
    repair applied. The decision store records neither."""
    refused, shipped, files = set(), set(), 0
    for folder in folders:
        for dp, _dns, fs in os.walk(folder):
            for fn in fs:
                if not fn.endswith(".dubtitles.unresolved.jsonl"):
                    continue
                files += 1
                with open(os.path.join(dp, fn), encoding="utf-8", errors="replace") as f:
                    for line in f:
                        try:
                            row = json.loads(line)
                            pair = (decisions.key(row.get("original_text", "")), decisions.key(row.get("proposed_text", "")))
                            stage, reason = row.get("stage"), row.get("reason")
                        except (ValueError, AttributeError, TypeError):
                            continue  # a line torn by a crash
                        if stage == "repair" and reason in _REFUSED:
                            refused.add(pair)
                        elif stage == "repair_applied":
                            shipped.add(pair)
    if not files:
        sys.exit("no *.dubtitles.unresolved.jsonl under --queue")
    return refused, shipped


def verdict_report(store, names, queues=None):
    """Counts of verdicts by kind of change; with ``queues`` (queue_origins) also what became of the refused repairs."""
    entries = entries_of(store)
    by_kind = {kind: dict.fromkeys(VERDICTS, 0) for kind in KINDS}
    refused, origin = dict.fromkeys(VERDICTS, 0), {"refused": 0, "shipped": 0, "unknown": 0}
    for e in entries:
        by_kind[change_kind(e.get("orig"), e.get("proposed"), names)][e["verdict"]] += 1
        if queues:
            pair = (decisions.key(e.get("orig")), decisions.key(e.get("proposed")))
            where = "refused" if pair in queues[0] else "shipped" if pair in queues[1] else "unknown"
            origin[where] += 1
            if where == "refused":
                refused[e["verdict"]] += 1
    report = {
        "total": {v: sum(row[v] for row in by_kind.values()) for v in VERDICTS},
        "by_kind": by_kind,
        "removed": len(store.get("removals", [])),
        "refused": None,
    }
    if queues:
        n = sum(refused.values())
        rate = (refused["accept"] + refused["force"]) / n if n else None
        report.update(refused={**refused, "wanted_rate": rate}, origin=origin)
    return report


def tally(results):
    """Counts per bucket, plus the two rates worth ranking on.

    `hit` is exact-or-near over the positive verdicts: the model found the answer, whether
    or not it dressed it correctly. `trap` is over the rejects alone -- a different
    denominator, because a model cannot fall into a trap it was never shown.
    """
    c = Counter(v for _k, v in results)
    pos = sum(1 for k, _v in results if k != "reject")
    neg = sum(1 for k, _v in results if k == "reject")
    # Numerator over the SAME set as the denominator. A reject the model correctly left
    # alone also scores "exact", but it found no answer -- there was none to find -- and
    # counting it against a positives-only denominator reported a 167% hit rate live.
    hits = sum(1 for k, v in results if k != "reject" and v in ("exact", "near"))
    return {
        "n": len(results),
        "positives": pos,
        "rejects": neg,
        "exact": c["exact"],
        "near": c["near"],
        "inert": c["inert"],
        "wrong": c["wrong"],
        "trap": c["trap"],
        "error": c["error"],
        "hit_rate": (hits / pos) if pos else None,
        "trap_rate": (c["trap"] / neg) if neg else None,
    }


def _load_json(path, what):
    """A JSON object, or exit. The message never quotes the file."""
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError) as e:
        sys.exit(f"cannot read the {what} {path}: {type(e).__name__}")
    if not isinstance(doc, dict):
        sys.exit(f"the {what} {path} is not a JSON object")
    return doc


def _load_store(path):
    store = _load_json(path, "decision store")
    if not all(isinstance(store.get(k, []), list) for k in ("decisions", "card_rulings", "removals")):
        sys.exit(f"{path} is not a decision store")
    if not entries_of(store):
        sys.exit(f"{path} holds no verdict to score")
    return store


def _pct(rate):
    return "n/a" if rate is None else f"{rate:.0%}"


def _print_report(report, have_glossary):
    head = "  {:<18}{:>9}{:>10}{:>9}{:>7}"
    print("what reviewers made of repair, by kind of change:")
    print(head.format("kind", "accepted", "corrected", "rejected", "forced"))
    for kind, row in [*report["by_kind"].items(), ("total", report["total"])]:
        print(head.format(kind, *(row[v] for v in VERDICTS)))
    print(f"  lines removed: {report['removed']}")
    if not have_glossary:
        print("  no --glossary: name changes are counted as wording")
    r = report["refused"]
    if r is None:
        print(
            f"  forced (a turned-down repair was wanted): {report['total']['force']}. The store does not say how many were "
            "turned down: pass --queue SHOW_FOLDER for the rate."
        )
    else:
        n = sum(r[v] for v in VERDICTS)
        print(
            f"  turned-down repairs with a verdict: {n}; wanted {r['accept'] + r['force']} ({_pct(r['wanted_rate'])}), "
            f"rejected {r['reject']}, corrected to something else {r['correct']}"
        )
        print("  verdicts by origin in the queues: " + ", ".join(f"{k} {v}" for k, v in report["origin"].items()))


def _print_tally(label, t):
    counts = "  ".join(f"{k} {t[k]}" for k in ("n", "exact", "near", "inert", "wrong", "trap", "error"))
    print(f"  {label:<28} {counts}  hit {_pct(t['hit_rate'])}  trap-rate {_pct(t['trap_rate'])}")


def _prompts(args, gloss):
    """{label: builder(line) -> prompt}: the named variants, and --prompt-file's template."""
    built = {}
    for variant in args.prompt_variant:
        build = bakeoff.build_prompt_for(variant)
        built[variant] = lambda line, build=build: build(line, "", gloss)
    if args.prompt_file:
        with open(args.prompt_file, encoding="utf-8") as f:
            template = f.read()
        if "{line}" not in template:
            sys.exit("--prompt-file must contain {line}")
        names = repair._glossary_terms(gloss, None, None)
        built[os.path.basename(args.prompt_file)] = lambda line: template.replace("{names}", names).replace("{line}", line)
    return built


class _Pace:
    """--delay: sleep between consecutive model calls, not before the first."""

    def __init__(self, delay):
        self.delay, self.started = delay, False

    def __call__(self):
        if self.started and self.delay:
            time.sleep(self.delay)
        self.started = True


def _run_repair(args, model, label, prompt, targets, kinds, pace):
    openai = None
    if args.openai_url:
        openai = {
            "url": args.openai_url,
            "key_env": args.key_env,
            "extra_body": bakeoff.parse_extra_body(args.extra_body),
            "max_tokens": args.max_tokens,
            "delay": args.delay,
        }
    results, total = [], 0.0
    for i, (orig, truth, kind) in enumerate(targets, 1):
        pace()
        try:
            out, secs = bakeoff.ask(
                args.ollama,
                model,
                prompt(orig),
                bakeoff.parse_llamacpp_specs(args.llamacpp),
                bakeoff.parse_llamacpp_specs(args.llamacpp_chat),
                openai,
            )
        except Exception as exc:  # a dead backend is a result, not a crash
            out, secs = f"<ERROR {type(exc).__name__}>", 0.0
        verdict = judge(kind, truth, orig, out)
        results.append((kind, verdict))
        total += secs
        print(f"  [{label} {i}/{len(targets)}] {secs:5.1f}s {verdict}", flush=True)
    by_kind = {k: tally([r for r, rk in zip(results, kinds, strict=True) if rk == k]) for k in KINDS if k in kinds}
    return {"tally": tally(results), "by_kind": by_kind, "secs": round(total, 1)}


def _run_decision(args, model, entries, pace):
    """Agreement with the reviewer on "apply this repair?". Both sides go case-folded: the store keeps a rejected proposal
    only folded, so verbatim text would tell the model which lines were accepted."""
    counts = dict.fromkeys(("n", "yes", "yes_agreed", "no", "no_agreed", "error"), 0)
    question = {
        "apply": {
            "type": "noul",
            "instructions": "A speech recogniser heard `original`. A repair proposes `proposed`. Should the repair be applied?",
            "criteria": {"true": "apply the repair", "false": "keep the original line"},
        }
    }
    for e in entries:
        o, p = decisions.key(e.get("orig")), decisions.key(e.get("proposed"))
        if o == p:
            continue
        want = e["verdict"] in ("accept", "force")
        side = "yes" if want else "no"
        counts["n"] += 1
        counts[side] += 1
        pace()
        try:
            answer = decision_client.decide(
                model,
                {"original": o, "proposed": p},
                question,
                args.decision_key_env,
                provider=args.decision_provider,
                url=args.decision_url or None,
            )
        except decision_client.DecisionError:  # never turned into an answer
            counts["error"] += 1
            continue
        counts[side + "_agreed"] += (answer.answers["apply"]["noul"] >= 0.5) == want
    return counts


def _parse_args(argv):
    ap = argparse.ArgumentParser(description="Score repair and decision models against review verdicts. Counts only.")
    ap.add_argument("--store", required=True, help="a decisions/<Show>.json")
    ap.add_argument("--glossary", default="", help="the show's glossary; needed for --models, and to count name changes")
    ap.add_argument("--queue", action="append", default=[], metavar="DIR", help="folder with the show's review queue files")
    ap.add_argument("--models", nargs="+", default=[], help="repair models to run on the verdict lines")
    ap.add_argument("--ollama", default="http://127.0.0.1:11434/api/generate")
    ap.add_argument("--llamacpp", nargs="*", default=[], metavar="NAME=URL")
    ap.add_argument("--llamacpp-chat", nargs="*", default=[], metavar="NAME=URL")
    ap.add_argument("--openai-url", default="", help="OpenAI-compatible chat/completions URL; needs --key-env")
    ap.add_argument("--key-env", default="", metavar="NAME", help="NAME of the env var holding the key")
    ap.add_argument("--extra-body", default="", metavar="JSON")
    ap.add_argument("--max-tokens", type=int, default=repair.env_int("REPAIR_MAX_TOKENS", 1024, lo=1))
    ap.add_argument("--delay", type=bakeoff._delay_seconds, default=0.0, metavar="SECONDS")
    ap.add_argument("--prompt-variant", nargs="+", choices=bakeoff.PROMPT_VARIANTS, default=["production"])
    ap.add_argument("--prompt-file", default="", help="a further prompt: a template with {line} and optionally {names}")
    ap.add_argument("--decision-models", nargs="+", default=[])
    ap.add_argument("--decision-provider", choices=tuple(decision_client.PROVIDERS), default="openrouter")
    ap.add_argument("--decision-url", default="")
    ap.add_argument("--decision-key-env", default="", metavar="NAME")
    ap.add_argument("--limit", type=int, default=0, help="only the first N verdicts go to the models")
    ap.add_argument("--json", default="", help="also write the counts here")
    a = ap.parse_args(argv)
    if a.models and not a.glossary:
        ap.error("--models needs --glossary")
    if a.openai_url and not a.key_env:
        ap.error("--openai-url needs --key-env")
    if set(a.decision_models) & decision_client.SPAN_MODELS:
        ap.error("Span models score one candidate at a time and are not supported")
    return a


def main(argv=None):
    """Report on a decision store, then score each repair and decision model against it."""
    a = _parse_args(argv)
    store = _load_store(a.store)
    gloss = glossary_mod.load_dict(_load_json(a.glossary, "glossary")) if a.glossary else {}
    queues = queue_origins(a.queue) if a.queue else None

    data = {"report": verdict_report(store, name_words(gloss), queues)}

    def save():
        if a.json:
            common.write_json_atomic(a.json, data, indent=1)

    save()
    _print_report(data["report"], bool(a.glossary))
    if not (a.models or a.decision_models):
        return 0

    entries = entries_of(store)
    if a.limit:
        entries = entries[: a.limit]
    pace = _Pace(a.delay)
    if a.models:
        names = name_words(gloss)
        found = [(e, t) for e, t in ((e, _target(e)) for e in entries) if t]
        scorable = [(e, t) for e, t in found if norm(t[0]) != norm(t[1])]
        targets = [t for _e, t in scorable]
        kinds = [change_kind(e.get("orig"), e.get("proposed"), names) for e, _t in scorable]
        data["skipped_case_only"] = len(found) - len(scorable)
        data["lowercased"] = sum(1 for e, _t in scorable if not e.get("orig_text"))
        print(
            f"\n{len(targets)} lines per run; {data['skipped_case_only']} skipped (differ by case only), "
            f"{data['lowercased']} sent lowercased (the store kept no original)"
        )
        data["runs"] = {}
        for model in a.models:
            for name, prompt in _prompts(a, gloss).items():
                label = f"{model} / {name}"
                data["runs"][label] = _run_repair(a, model, label, prompt, targets, kinds, pace)
                save()
        print("\nrepair models on the same lines:")
        for label, run in data["runs"].items():
            _print_tally(label, run["tally"])
            for kind, t in run["by_kind"].items():
                _print_tally(f"  {kind}", t)
    if a.decision_models:
        data["decisions"] = {}
        for model in a.decision_models:
            data["decisions"][model] = _run_decision(a, model, entries, pace)
            save()
        print('\ndecision models, agreement with the reviewer on "apply this repair?":')
        for model, c in data["decisions"].items():
            print(
                f"  {model:<28} yes {c['yes_agreed']}/{c['yes']}  no {c['no_agreed']}/{c['no']}  errors {c['error']} of {c['n']}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
