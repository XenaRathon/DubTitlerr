#!/usr/bin/env python3
"""Glossary bake-off, ASR side: the full glossary pipeline vs a per-episode baseline, measured on subtitle names.

The plan is ``docs/glossary-bakeoff/PLAN.md`` (§2 data, §3 metric, §4 run commands, §5 decision rule); this file is the
code §6 sizes. Read the plan first: it says what each arm is and why the score is taken where it is. In short:

* three ARMS, each a pair (decoder prompt, correction glossary): Full (the show's stored prompt + the deployed glossary),
  Baseline (a Verbatim-style prompt built from the episode's own fansub track + a terms-only glossary), None (the neutral
  prompt + an empty glossary);
* a GPU layer (``transcribe``): one pass per distinct prompt, saved as a word list, production decoder arguments, only
  ``initial_prompt`` varies;
* a CPU layer (``replay``): ``generate.text_stages`` re-run from each saved word list with ``generate.GLOSS`` swapped per
  correction glossary: 3 prompts x 3 glossaries = 9 cells, plus Verbatim's own difflib correction as a tenth;
* ``score``: name recall (primary), false names per 100 cards and WER relative to the None arm (guards), per stratum, with a
  paired bootstrap over episodes.

Subcommands (the §4 CLI, unchanged)::

  prep       --episodes FILE --glossaries DIR --out prep.jsonl
  transcribe --prep prep.jsonl --arm full|baseline|none --out DIR [--model M] [--compute-type C] [--replicate N] [--limit N]
  replay     --prep prep.jsonl --words DIR --glossaries DIR --out DIR
  score      --prep prep.jsonl --cards DIR --out report.md --json report.json [--seed N]

Resumable, per episode: ``prep`` appends one JSONL row as each episode finishes and skips ids it already holds; ``transcribe``
writes one words file per episode as it finishes and skips files that are complete and were decoded with the same prompt;
``replay`` writes one cards file per episode and skips complete ones; ``score`` is a pure aggregation of those files (it
writes nothing per episode; re-running it is the resume). An error is a row or a file saying so, never a guess, and an errored
episode is retried by the next run.

Baseline extractor
------------------
``verbatim_terms`` / ``verbatim_prompt`` follow the approach of Verbatim (MIT, (c) 2026 wastedpadre), described in
PLAN.md §3 from its ``backend/app/pipeline/glossary.py`` and ``runner.py``. They are written fresh from that description;
no Verbatim code is copied.

Imports
-------
The report-shaping half (extractor, metrics, bootstrap, report) imports no GPU stack. ``generate`` imports faster_whisper at
module scope, so it is imported lazily, inside ``transcribe`` and ``replay`` only (the pattern of ``tools/asr_bakeoff.py``).
WER math is reused from ``tools/asr_bakeoff.py``; the reference comes from ``mine_glossary.eng_sub_text``, which already
excludes DubTitlerr's own muxed track and signs/songs tracks.

Not measured here, on purpose (PLAN.md §3): repair. Scoring after repair would score the fansub reference against itself.
Transcripts and reference text stay in the scratch directory; only metrics may be published.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import random
import re
import sys
import tempfile
import time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asr_result  # noqa: E402
import common  # noqa: E402
import glossary  # noqa: E402
import mine_glossary  # noqa: E402
from tools import asr_bakeoff as ab  # noqa: E402

ARMS = ("full", "baseline", "none")
STRATA = ("S1", "S3")  # what an episodes file may name; S2 is derived at score time from S1 (baseline denied the track)
VERBATIM_CELL = "baseline|verbatim"  # the baseline words, corrected by Verbatim's own difflib match instead of glossary.correct
BOOTSTRAP_RESAMPLES = 2000
EPSILON_FLOOR = 0.02  # PLAN.md §5: epsilon is the larger of 2 points and the run-to-run spread (a proposal the lead confirms)
REPLICATE_DIR = re.compile(r"^(full|baseline|none)-r(\d+)$")

# --- the Baseline extractor (PLAN.md §3) ----------------------------------------------------------------------------

PROMPT_PREFIX = "Names and terms used in this episode: "
MIN_OCCURRENCES = 2
MAX_TERMS = 120
PROMPT_TERMS = 60
VERBATIM_CUTOFF = 0.82  # the difflib cutoff of Verbatim's own post-decode correction (PLAN.md §3)

# About 120 function words and interjections that are capitalised at a sentence start or in shouting. Lowercase compare.
STOPLIST = frozenset(
    """
    the and but for not you are was were will would could should can may might must shall have has had did does
    don't didn't doesn't can't won't isn't wasn't aren't weren't couldn't wouldn't shouldn't haven't hasn't hadn't
    i'm i'll i've i'd you're you'll you've you'd he's he'll she's she'll we're we'll we've they're they'll they've
    it's that's what's there's here's who's let's
    this that these those there here when where why how what which who whom whose while with without within about above
    after again against all also always among any because been before being between both down during each either else
    even ever every few from further get got him her his hers its our ours their theirs them they she
    however into just like more most much new now off once only other out over own please really same since some still
    such than then though through too under until upon very well yes yeah yet your yours oh okay hey wait come
    """.split()
)

_ASS_OVERRIDE = re.compile(r"\{[^}]*\}")
_HTML_TAG = re.compile(r"<[^>]*>")
_TIMECODE = re.compile(r"\d{1,2}:\d{2}:\d{2}[,.]\d{1,3}\s*-->")
_SENTENCE_END = re.compile(r"[.!?]+")
_CAPITALISED = re.compile(r"\b[A-Z][a-zA-Z'-]{2,}")


def verbatim_terms(text: str) -> list[str]:
    """The per-episode term list the Baseline arm uses, most frequent first (at most ``MAX_TERMS``).

    The approach of Verbatim (MIT, (c) 2026 wastedpadre), written fresh from PLAN.md §3, no code copied:

    * strip ASS override blocks and HTML tags; skip subtitle index and timecode lines;
    * split each line into sentences on ``.``, ``!`` or ``?`` and drop the first word of each sentence (it is capitalised
      for being first, not for being a name);
    * count capitalised words of three or more letters (``[A-Z][a-zA-Z'-]{2,}``) that are not on ``STOPLIST``;
    * keep terms seen at least ``MIN_OCCURRENCES`` times, the ``MAX_TERMS`` most frequent, ties broken alphabetically so the
      list is deterministic.

    Terms are single words, so "Monkey D. Luffy" enters as separate tokens, and a possessive stays part of the token. A trailing
    apostrophe or hyphen is trimmed (``Luffy'`` -> ``Luffy``); that is the one liberty taken with the described regex."""
    counts: Counter[str] = Counter()
    for raw in text.splitlines():
        line = _HTML_TAG.sub("", _ASS_OVERRIDE.sub("", raw)).strip()
        if not line or line.isdigit() or _TIMECODE.search(line):
            continue
        for sentence in _SENTENCE_END.split(line):
            rest = sentence.split()[1:]
            for tok in _CAPITALISED.findall(" ".join(rest)):
                tok = tok.rstrip("'-")
                if len(tok) >= 3 and tok.lower() not in STOPLIST:
                    counts[tok] += 1
    kept = sorted(((t, c) for t, c in counts.items() if c >= MIN_OCCURRENCES), key=lambda tc: (-tc[1], tc[0]))
    return [t for t, _ in kept[:MAX_TERMS]]


def verbatim_prompt(terms: list[str]) -> str:
    """The Baseline decoder prompt: the prefix plus the first ``PROMPT_TERMS`` terms. Empty for no terms, because the arm then
    falls back to the neutral prompt and is the None arm (PLAN.md §2, strata S2/S3)."""
    if not terms:
        return ""
    return PROMPT_PREFIX + ", ".join(terms[:PROMPT_TERMS])


def verbatim_correct(text: str, terms: list[str]) -> str:
    """Verbatim's own post-decode correction as PLAN.md §3 describes it: each capitalised word that is not already a term is
    replaced by its closest term at difflib ratio >= ``VERBATIM_CUTOFF``. A secondary cell, reported and not decisive."""
    known = set(terms)

    def fix(m: re.Match) -> str:
        w = m.group(0)
        if w in known:
            return w
        close = difflib.get_close_matches(w, terms, n=1, cutoff=VERBATIM_CUTOFF)
        return close[0] if close else w

    return _CAPITALISED.sub(fix, text)


# --- small shared helpers -------------------------------------------------------------------------------------------


def log(*a) -> None:
    print(*a, flush=True)


def episode_key(video_id: str) -> str:
    """A file-name key unique per episode: a short hash of the full path plus the readable basename (S01E01.mkv collides
    across shows, the hash does not)."""
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", os.path.splitext(os.path.basename(video_id))[0])[:60]
    return hashlib.sha1(video_id.encode("utf-8")).hexdigest()[:8] + "-" + base


def append_jsonl(path: str, row: dict) -> None:
    """Append one row and fsync it. A file whose last line was torn by a crash gets its newline first, so the torn line stays
    one unreadable line and the new row stays readable (the resumable-JSONL pattern of tools/glossary_bakeoff.py)."""
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    lead = b""
    if os.path.exists(path) and os.path.getsize(path):
        with open(path, "rb") as f:
            f.seek(-1, os.SEEK_END)
            if f.read(1) != b"\n":
                lead = b"\n"
    with open(path, "ab") as f:
        f.write(lead + json.dumps(row, ensure_ascii=False).encode("utf-8") + b"\n")
        f.flush()
        os.fsync(f.fileno())


def read_jsonl(path: str) -> dict[str, dict]:
    """{id: row} from a JSONL file, the latest row per id winning, file order kept. A torn or non-row line is skipped."""
    rows: dict[str, dict] = {}
    if not os.path.exists(path):
        return rows
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
                rows[r["id"]] = r
            except (ValueError, KeyError, TypeError):
                continue
    return rows


def good_rows(prep_path: str) -> list[dict]:
    rows = read_jsonl(prep_path)
    bad = [r["id"] for r in rows.values() if r.get("error")]
    if bad:
        log(f"prep: {len(bad)} episode(s) with an error row are skipped (re-run prep to retry them): {bad[:3]}")
    return [r for r in rows.values() if not r.get("error")]


def write_json(path: str, doc: dict) -> None:
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    common.atomic_write(path, lambda f: json.dump(doc, f, ensure_ascii=False), mode=0o644)


def read_json(path: str) -> dict | None:
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
        return doc if isinstance(doc, dict) else None
    except (OSError, ValueError):
        return None


def _production():
    """The production module, imported on first use: it pulls in faster_whisper, which the report half must not need."""
    import generate

    return generate


# --- prep -----------------------------------------------------------------------------------------------------------


def parse_episodes(path: str) -> list[tuple[str, str | None]]:
    """(video, stratum or None) per line of the episodes file. A line is ``path`` or ``path<TAB>stratum`` (S1 or S3; S2 is
    derived at score time); blank lines and ``#`` comments are skipped. A bad stratum raises, naming the line."""
    out = []
    with open(path, encoding="utf-8") as f:
        for n, raw in enumerate(f, 1):
            line = raw.rstrip("\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            video, tab, stratum = line.rpartition("\t") if "\t" in line else (line, "", "")
            stratum = stratum.strip() or None
            if stratum is not None and stratum not in STRATA:
                raise ValueError(f"{path}:{n}: stratum {stratum!r} is not one of {STRATA} (S2 is derived, not listed)")
            out.append((os.path.abspath(video.strip()), stratum))
    return out


def find_glossary(video: str, gloss_dir: str) -> tuple[str, str] | None:
    """(show, glossary path) for an episode: the first ancestor directory with a ``<name>.json`` in ``gloss_dir``, the
    convention of ``repair.glossary_for``; production hands that directory's name to the decoder as SHOW_NAME (gen_loop.sh)."""
    d = os.path.dirname(os.path.abspath(video))
    while d and d != os.path.dirname(d):
        gp = os.path.join(gloss_dir, os.path.basename(d) + ".json")
        if os.path.exists(gp):
            return os.path.basename(d), gp
        d = os.path.dirname(d)
    return None


def inventory_of(gloss: dict, cfg: dict) -> list[str]:
    """The glossary part of a show's name inventory (PLAN.md §3): names, phrases and the canonical values of hard_fixes."""
    names = [*gloss["names"], *gloss["phrases"], *(v for v in (cfg.get("hard_fixes") or {}).values() if isinstance(v, str))]
    seen, out = set(), []
    for n in names:
        if isinstance(n, str) and n.strip() and n.lower() not in seen:
            seen.add(n.lower())
            out.append(n)
    return out


def prep_episode(video: str, stratum: str | None, gloss_dir: str) -> dict:
    """One prep row, or an error row naming what failed."""
    row: dict = {"id": video, "episode": os.path.basename(video), "key": episode_key(video)}
    found = find_glossary(video, gloss_dir)
    if found is None:
        return {**row, "error": f"no glossary named after an ancestor directory of the episode in {gloss_dir}"}
    show, gp = found
    try:
        with open(gp, "rb") as f:
            raw = f.read()
        cfg = json.loads(raw)
        if not isinstance(cfg, dict):
            raise ValueError("not a JSON object")
    except (OSError, ValueError) as e:
        return {**row, "error": f"glossary {gp} unreadable: {e}"}
    full = glossary.load_dict(cfg)
    none = glossary.load_dict({"show": full["show"] or show})
    reference = mine_glossary.eng_sub_text(video).strip() or None
    if stratum is None:
        stratum = "S1" if reference else "S3"
        log(
            f"prep: {row['episode']}: no stratum given, defaulting to {stratum} ({'has' if reference else 'has no'} fansub track)"
        )
    terms = verbatim_terms(reference) if reference else []
    none_prompt = glossary.prompt_for(none, show)
    return {
        **row,
        "stratum": stratum,
        "show": show,
        "glossary": os.path.basename(gp),
        "glossary_sha256": hashlib.sha256(raw).hexdigest(),
        "has_acquired": bool(cfg.get("acquired")),
        "has_hard_fixes": bool(cfg.get("hard_fixes")),
        "prompt_kind": "stored" if full["initial_prompt"] else "neutral",
        "mine_template": "a Japanese anime (English dub). Spell names correctly:" in full["initial_prompt"],
        "no_reference": reference is None,
        "reference": reference,
        "baseline_terms": terms,
        "baseline_prompt": verbatim_prompt(terms) or none_prompt,
        "full_prompt": glossary.prompt_for(full, show),
        "none_prompt": none_prompt,
        "inventory": inventory_of(full, cfg),
    }


def cmd_prep(args) -> int:
    done = {i for i, r in read_jsonl(args.out).items() if not r.get("error")}
    episodes = parse_episodes(args.episodes)
    n_ok = n_skip = n_err = 0
    for video, stratum in episodes:
        if video in done:
            n_skip += 1
            continue
        row = prep_episode(video, stratum, args.glossaries)
        append_jsonl(args.out, row)
        if row.get("error"):
            n_err += 1
            log(f"prep: {row['episode']}: ERROR {row['error']}")
        else:
            n_ok += 1
            log(
                f"prep: {row['episode']}: {row['stratum']} show={row['show']!r} terms={len(row['baseline_terms'])} "
                f"reference={'none' if row['no_reference'] else 'yes'} full-prompt={row['prompt_kind']}"
                f"{' (mine template)' if row['mine_template'] else ''}"
            )
    log(f"prep: {n_ok} written, {n_skip} already done, {n_err} errored -> {args.out}")
    return 1 if n_err else 0


# --- transcribe -----------------------------------------------------------------------------------------------------


def decode_kwargs(prompt: str, beam: int) -> dict:
    """The production ``WMODEL.transcribe`` arguments (generate.process), with only ``initial_prompt`` free to vary. A test
    parses generate.py and fails when this drifts from it."""
    return {
        "language": "en",
        "task": "transcribe",
        "beam_size": beam,
        "best_of": beam,
        "word_timestamps": True,
        "vad_filter": False,
        "condition_on_previous_text": False,
        "no_speech_threshold": 0.9,
        "log_prob_threshold": -2.0,
        "initial_prompt": prompt,
    }


def pick_rows(rows: list[dict], limit: int | None) -> list[dict]:
    """Rows in a stable order; with ``limit``, the first N taken round-robin across shows so a small subset still spreads."""
    ordered = sorted(rows, key=lambda r: (r["show"], r["id"]))
    if limit is None:
        return ordered
    by_show: dict[str, list[dict]] = {}
    for r in ordered:
        by_show.setdefault(r["show"], []).append(r)
    out: list[dict] = []
    queues = list(by_show.values())
    while len(out) < limit and any(queues):
        for q in queues:
            if q and len(out) < limit:
                out.append(q.pop(0))
    return out


def words_path(out_dir: str, row: dict) -> str:
    return os.path.join(out_dir, row["key"] + ".words.json")


def _decoded_result(segs) -> asr_result.ASRResult:
    """Adapt decoded segments through asr_result without Whisper's production 1.0 coercion.

    The bake-off keeps a real 0.0 probability and writes a missing one as None; production's
    ``from_faster_whisper`` intentionally coerces those to 1.0 for byte-identity (#180), so use
    the shared non-coercing adapter behind the public helpers rather than a second copy."""
    return asr_result._adapt_segments(segs)


def _result_words_and_segments(result: asr_result.ASRResult) -> tuple[list[dict], list[dict]]:
    """ASRResult segments as the plain word and segment dicts reflow expects (a segment with no word
    timestamps becomes one whole-segment "word")."""
    import math

    words, segments = [], []
    for si, s in enumerate(result.segments):
        segments.append({"start": s.start, "end": s.end, "no_speech_prob": s.no_speech_prob})
        if s.words:
            for w in s.words:
                words.append({"text": w.word, "start": w.start, "end": w.end, "prob": w.prob, "seg": si})
        else:
            prob = None if s.avg_logprob is None else min(1.0, math.exp(s.avg_logprob))
            words.append({"text": s.text, "start": s.start, "end": s.end, "prob": prob, "seg": si})
    return words, segments


def _decoded_words(segs) -> tuple[list[dict], list[dict]]:
    """faster-whisper's lazy segment generator as the plain word and segment dicts reflow expects: generate.process's adaptation
    (a segment with no word timestamps becomes one whole-segment "word"). Unknown confidence stays None."""
    return _result_words_and_segments(_decoded_result(segs))


def transcribe_episode(wm, prod, row: dict, arm: str, replicate: int, ident: dict) -> dict:
    """One episode's words doc, or a doc with ``error``. Mirrors generate.process from the audio probe to the saved word list:
    same audio path, same decoder arguments, same start-offset correction, and the punctuation restoration that runs before
    the word list is saved, so the replay starts from the same input production's does."""
    video = row["id"]
    doc = {
        "schema": 1,
        "id": video,
        "key": row["key"],
        "arm": arm,
        "replicate": replicate,
        "prompt": row[arm + "_prompt"],
        **ident,
    }
    t0 = time.monotonic()
    try:
        result = _decode_episode(wm, prod, video, doc, ident)
    except Exception as e:  # one bad episode must not throw away an expensive model load
        result = {**doc, "error": f"{type(e).__name__}: {e}"}
    result["wall_s"] = round(time.monotonic() - t0, 1)
    return result


def _decode_episode(wm, prod, video: str, doc: dict, ident: dict) -> dict:
    idx = prod.eng_audio_index(video)
    if idx is None:
        return {**doc, "error": "no-eng-dub"}
    with tempfile.TemporaryDirectory() as td:
        wav = os.path.join(td, "a.wav")
        if not prod.extract_wav(video, idx, wav):
            return {**doc, "error": "extract-failed"}
        audio_duration = prod.media_duration(wav)
        segs, _info = wm.transcribe(wav, **decode_kwargs(doc["prompt"], ident["beam_size"]))
        result = _decoded_result(segs)  # lazy generator: consume while the wav lives
        words, segments = _result_words_and_segments(result)
    audio_duration = prod._apply_audio_start_offset(words, segments, audio_duration, prod.audio_start_time(video, idx))
    import punctuation

    # stem=None on purpose: with a stem, restore() records unresolved cases beside the media.
    punctuation.restore(words, segments, None, stem=None)
    return {
        **doc,
        "confidence_source": result.confidence_source,
        "audio_duration": audio_duration,
        "segments": segments,
        "words": words,
    }


def punctuation_state() -> dict:
    import punctuation

    problem = getattr(punctuation, "RESTORE_PROBLEM", "") or ""
    enabled = getattr(punctuation, "RESTORE_PUNCTUATION", "1") != "0" and not problem
    return {"punctuation_restore": enabled, "punctuation_problem": problem}


def run_transcribe(args, prod=None, loader=None) -> int:
    prod = prod or _production()
    if args.model is None:
        args.model = prod.MODEL
        log(f"transcribe: --model not given, using generate.MODEL={args.model!r} (env WHISPER_MODEL, else the built-in default)")
    if args.compute_type is None:
        args.compute_type = prod.COMPUTE
        log(f"transcribe: --compute-type not given, using generate.COMPUTE={args.compute_type!r} (env COMPUTE_TYPE)")
    beam = int(os.environ.get("WHISPER_BEAM_SIZE", "7"))
    ident = {
        "model": args.model,
        "compute_type": args.compute_type,
        "beam_size": beam,
        **punctuation_state(),
    }
    if not ident["punctuation_restore"]:
        log(
            "transcribe: punctuation restoration is OFF "
            f"({ident['punctuation_problem'] or 'RESTORE_PUNCTUATION=0'}): words saved without it"
        )
    rows = pick_rows(good_rows(args.prep), args.limit)
    if args.limit is not None:
        log(f"transcribe: --limit {args.limit}: {len(rows)} episode(s), spread across shows")
    arm = args.arm
    todo = []
    for row in rows:
        if arm == "baseline" and row["baseline_prompt"] == row["none_prompt"]:
            log(f"transcribe: {row['episode']}: baseline prompt equals the None prompt, pass skipped (replay reuses words/none)")
            continue
        prior = read_json(words_path(args.out, row))
        if prior and not prior.get("error") and prior.get("arm") == arm and prior.get("prompt") == row[arm + "_prompt"]:
            log(f"transcribe: {row['episode']}: already done")
            continue
        if prior and not prior.get("error") and prior.get("prompt") != row[arm + "_prompt"]:
            log(f"transcribe: {row['episode']}: saved words used a different prompt, redoing")
        todo.append(row)
    if not todo:
        log("transcribe: nothing to do (no model load)")
        return 0
    wm = (loader or _load_whisper)(prod, args.model, args.compute_type)
    n_ok = n_err = 0
    for row in todo:
        doc = transcribe_episode(wm, prod, row, arm, args.replicate, ident)
        write_json(words_path(args.out, row), doc)  # as soon as the episode finishes
        if doc.get("error"):
            n_err += 1
            log(f"transcribe: {row['episode']}: ERROR {doc['error']} ({doc['wall_s']}s)")
        else:
            n_ok += 1
            log(f"transcribe: {row['episode']}: {arm} ok, {len(doc['words'])} words ({doc['wall_s']}s)")
    log(f"transcribe: arm={arm} {n_ok} written, {n_err} errored -> {args.out}")
    return 1 if n_err else 0


def _load_whisper(prod, model: str, compute_type: str):
    """One model load per arm, the way generate.main loads it (device and model directory from the same settings)."""
    from faster_whisper import WhisperModel  # lazy: GPU stack

    return WhisperModel(model, device=prod.ASR_DEVICE, compute_type=compute_type, download_root=prod.MODEL_DIR)


# --- replay ---------------------------------------------------------------------------------------------------------


def cell_name(prompt_arm: str, gloss_arm: str) -> str:
    return f"{prompt_arm}|{gloss_arm}"


def correction_glossary(row: dict, which: str) -> dict:
    """The correction glossary for an arm. Full is loaded from the frozen glossary file named in the prep row's directory
    layout (re-read at replay time so a drifted file is caught by the sha check); Baseline holds only the episode's terms as
    names; None is empty (correct() is a no-op)."""
    if which == "baseline":
        return glossary.load_dict({"show": row["show"], "names": row["baseline_terms"]})
    if which == "none":
        return glossary.load_dict({"show": row["show"]})
    raise ValueError(which)


def load_full_glossary(row: dict, gloss_dir: str) -> dict:
    gp = os.path.join(gloss_dir, row["glossary"])
    with open(gp, "rb") as f:
        raw = f.read()
    if hashlib.sha256(raw).hexdigest() != row["glossary_sha256"]:
        raise ValueError(f"glossary {gp} changed since prep (sha256 differs): re-run prep")
    return glossary.load_dict(json.loads(raw))


def run_cell(prod, scratch: str, words_doc: dict, gloss: dict) -> list[str] | str:
    """Card texts for one (words, glossary) cell via the production text tier, or an error string. ``generate.GLOSS`` is swapped
    for the call and restored after, and every file text_stages writes goes to ``scratch``, never beside the media."""
    stem = os.path.join(scratch, "ep")
    conf = stem + ".dubtitles.conf.json"
    for leftover in os.listdir(scratch):
        os.remove(os.path.join(scratch, leftover))
    if common.out_path(stem) != stem:
        raise RuntimeError(f"OUTPUT_ROOT/MEDIA_ROOT would redirect the scratch stem {stem!r}; unset OUTPUT_ROOT for replay")
    saved = (prod.GLOSS, prod.UID, prod.GID)
    # text_stages chowns its files to the media owner and logs a line per failure; the scratch files are ours.
    prod.GLOSS, prod.UID, prod.GID = gloss, os.getuid(), os.getgid()
    try:
        import qc

        status = prod.text_stages(
            stem,
            words_doc["words"],
            words_doc.get("segments") or [],
            words_doc.get("audio_duration"),
            qc.Recorder(),
            stem + ".fail",
        )
    finally:
        prod.GLOSS, prod.UID, prod.GID = saved
    if status != "ok":
        return f"text_stages returned {status!r}"
    with open(conf, encoding="utf-8") as f:
        return [c["text"] for c in json.load(f)]


def words_for(words_dir: str, row: dict, arm: str) -> dict | None:
    """The saved words for a prompt arm; the baseline falls back to the none pass when its prompt equals the None prompt."""
    uses = (arm, "none") if arm == "baseline" and row["baseline_prompt"] == row["none_prompt"] else (arm,)
    for use in uses:
        doc = read_json(words_path(os.path.join(words_dir, use), row))
        if doc and not doc.get("error") and "words" in doc:
            return doc
    return None


def replay_row(prod, row: dict, words_dir: str, gloss_dir: str, scratch: str, arms=ARMS) -> dict:
    full = load_full_glossary(row, gloss_dir)
    glossaries = {"full": full, "baseline": correction_glossary(row, "baseline"), "none": correction_glossary(row, "none")}
    cells: dict[str, dict] = {}
    missing = []
    for p in arms:
        doc = words_for(words_dir, row, p)
        if doc is None:
            missing.append(p)
            continue
        for g in ARMS:
            res = run_cell(prod, scratch, doc, glossaries[g])
            cells[cell_name(p, g)] = {"error": res} if isinstance(res, str) else {"cards": res}
        if p == "baseline" and "cards" in cells[cell_name("baseline", "none")]:
            plain = cells[cell_name("baseline", "none")]["cards"]
            cells[VERBATIM_CELL] = {"cards": [verbatim_correct(t, row["baseline_terms"]) for t in plain]}
    return {"schema": 1, "id": row["id"], "key": row["key"], "cells": cells, "missing": missing}


def cmd_replay(args, prod=None) -> int:
    prod = prod or _production()
    rows = good_rows(args.prep)
    n_ok = n_skip = n_inc = 0
    with tempfile.TemporaryDirectory(prefix="gab-replay-") as scratch:
        for row in sorted(rows, key=lambda r: (r["show"], r["id"])):
            out = os.path.join(args.out, row["key"] + ".cards.json")
            prior = read_json(out)
            if prior is not None and not prior.get("missing") and not any("error" in c for c in prior["cells"].values()):
                n_skip += 1
                continue
            try:
                doc = replay_row(prod, row, args.words, args.glossaries, scratch)
            except (OSError, ValueError) as e:
                log(f"replay: {row['episode']}: ERROR {e}")
                continue
            write_json(out, doc)
            if doc["missing"]:
                n_inc += 1
                log(
                    f"replay: {row['episode']}: no words yet for {doc['missing']}, "
                    "partial cards written (re-run after transcribe)"
                )
            else:
                n_ok += 1
                log(f"replay: {row['episode']}: {len(doc['cells'])} cells")
        # replicate passes (full-r2, ...): the diagonal only, to measure run-to-run spread
        if os.path.isdir(args.words):
            for d in sorted(os.listdir(args.words)):
                m = REPLICATE_DIR.match(d)
                if not m:
                    continue
                for row in rows:
                    doc = read_json(words_path(os.path.join(args.words, d), row))
                    out = os.path.join(args.out, "replicates", d, row["key"] + ".cards.json")
                    if not doc or doc.get("error") or "words" not in doc or os.path.exists(out):
                        continue
                    glossaries = {"full": load_full_glossary(row, args.glossaries)}
                    glossaries["baseline"] = correction_glossary(row, "baseline")
                    glossaries["none"] = correction_glossary(row, "none")
                    arm = m.group(1)
                    res = run_cell(prod, scratch, doc, glossaries[arm])
                    write_json(
                        out,
                        {
                            "schema": 1,
                            "id": row["id"],
                            "key": row["key"],
                            "replicate": m.group(2),
                            "arm": arm,
                            "cells": {cell_name(arm, arm): {"error": res} if isinstance(res, str) else {"cards": res}},
                            "missing": [],
                        },
                    )
                    log(f"replay: {row['episode']}: replicate {d} diagonal cell")
    log(f"replay: {n_ok} complete, {n_inc} partial, {n_skip} already done -> {args.out}")
    return 0


# --- score ----------------------------------------------------------------------------------------------------------

_is_english = glossary.is_english  # indirection: tests swap it, because CI has only the 228-word bundled list
_NAME_TOKEN = re.compile(r"\b[A-Z][a-z][A-Za-z'-]*")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("’", "'")).strip()


def name_regex(name: str) -> re.Pattern:
    return re.compile(r"(?<!\w)" + re.escape(_norm(name)) + r"(?!\w)", re.IGNORECASE)


def build_inventories(rows: list[dict]) -> dict[str, dict[str, dict]]:
    """{show: {lowercase name: {"name", "source"}}}: the union of each show's glossary names, phrases and hard_fixes values with
    every Baseline term from the show's episodes (PLAN.md §3). ``source`` is ``both``, ``full`` (glossary only) or
    ``baseline``."""
    shows: dict[str, dict[str, dict]] = {}
    for r in rows:
        inv = shows.setdefault(r["show"], {})
        for n in r["inventory"]:
            inv.setdefault(n.lower(), {"name": n, "in_full": False, "in_baseline": False})["in_full"] = True
        for n in r["baseline_terms"]:
            inv.setdefault(n.lower(), {"name": n, "in_full": False, "in_baseline": False})["in_baseline"] = True
    for inv in shows.values():
        for e in inv.values():
            e["source"] = "both" if e["in_full"] and e["in_baseline"] else "full" if e["in_full"] else "baseline"
    return shows


def name_counts(inventory: dict[str, dict], text: str) -> dict[str, int]:
    t = _norm(text)
    return {k: len(name_regex(e["name"]).findall(t)) for k, e in inventory.items()}


def recall(ref_counts: dict[str, int], hyp_counts: dict[str, int], keys=None) -> float | None:
    """Sum of min(r, h) over the names, divided by the sum of r: counts are capped because dub and fansub mention a name a
    different number of times. None when the reference holds none of the names."""
    ks = list(ref_counts) if keys is None else keys
    total = sum(ref_counts[k] for k in ks)
    if not total:
        return None
    return sum(min(ref_counts[k], hyp_counts.get(k, 0)) for k in ks) / total


def false_names(cards_text: str, reference: str, inventory: dict[str, dict]) -> int:
    """Capitalised tokens in the cards that are not ordinary English and appear in neither the reference's vocabulary nor the
    inventory: a name the arm invented. Counted per occurrence. A possessive or contraction is judged on the part before the
    apostrophe.

    A hyphenated token (`Gum-Gum`, `Luffy-san`) is judged by its parts, because `known` is built with normalise_words,
    which splits on '-': it is one false name when any part of 3+ letters is unknown and not English, and none when every
    such part is known. So cards that reproduce the reference's own hyphenated spelling count the same as the unhyphenated
    one, and an invented `Zorbo-kun` still counts once."""
    known = {w.split("'")[0] for w in ab.normalise_words(_norm(reference))}
    for e in inventory.values():
        known |= {w.split("'")[0] for w in ab.normalise_words(e["name"])}
    n = 0
    for tok in _NAME_TOKEN.findall(_norm(cards_text)):
        parts = [p for p in tok.split("'")[0].lower().split("-") if len(p) >= 3]
        if any(p not in known and not _is_english(p) for p in parts):
            n += 1
    return n


def episode_metrics(cards: list[str], reference: str, inventory: dict[str, dict], ref_counts: dict[str, int]) -> dict:
    text = " ".join(cards)
    hyp = name_counts(inventory, text)
    by_source = {}
    for src in ("both", "full", "baseline"):
        keys = [k for k, e in inventory.items() if e["source"] == src]
        by_source[src] = recall(ref_counts, hyp, keys)
    return {
        "recall": recall(ref_counts, hyp),
        "recall_by_source": by_source,
        "false_per_100": (100.0 * false_names(text, reference, inventory) / len(cards)) if cards else None,
        "wer": ab.wer(reference, text),
        "cards": len(cards),
    }


def bootstrap_ci(values: list[float], seed: int, resamples: int = BOOTSTRAP_RESAMPLES) -> dict | None:
    """Mean and 95% percentile bootstrap CI over episodes (each counts once), seeded so a rerun is byte-identical."""
    n = len(values)
    if not n:
        return None
    rng = random.Random(seed)
    means = sorted(sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(resamples))
    return {
        "mean": sum(values) / n,
        "lo": means[int(resamples * 0.025)],
        "hi": means[int(resamples * 0.975) - 1],
        "n": n,
    }


def paired(a: dict[str, float | None], b: dict[str, float | None], seed: int) -> dict | None:
    """Bootstrap of a - b over the episodes where both exist."""
    diffs = [a[k] - b[k] for k in a if a[k] is not None and b.get(k) is not None]
    return bootstrap_ci(diffs, seed)


def relative_wer(cell_wer: dict[str, float | None], none_wer: dict[str, float | None]) -> dict[str, float | None]:
    """Per episode: this arm's WER against the fansub minus the None arm's against the same fansub. The reference is a different
    script from the dub, so the absolute value is mostly script difference; the difference between arms is meaningful."""
    return {k: (None if w is None or none_wer.get(k) is None else w - none_wer[k]) for k, w in cell_wer.items()}


def load_cards(cards_dir: str, rows: list[dict]) -> dict[str, dict]:
    out = {}
    for r in rows:
        doc = read_json(os.path.join(cards_dir, r["key"] + ".cards.json"))
        if doc:
            out[r["id"]] = doc
    return out


def _cell_cards(doc: dict, cell: str) -> list[str] | None:
    c = doc["cells"].get(cell)
    return c.get("cards") if c else None


STRATUM_ARMS = {
    # stratum: (label, prompt|glossary cell) per arm; S2 is S1 with the baseline denied the fansub track, so it is the None cell
    "S1": {"Full": "full|full", "Baseline": "baseline|baseline", "None": "none|none"},
    "S2": {"Full": "full|full", "Baseline": "none|none", "None": "none|none"},
    "S3": {"Full": "full|full", "Baseline": "baseline|baseline", "None": "none|none"},
}


def score_rows(rows: list[dict], cards: dict[str, dict], seed: int) -> dict:
    inventories = build_inventories(rows)
    all_cells = [cell_name(p, g) for p in ARMS for g in ARMS] + [VERBATIM_CELL]
    per_ep: dict[str, dict[str, dict]] = {}  # id -> cell -> metrics
    unscored = []
    for r in rows:
        doc = cards.get(r["id"])
        if doc is None or r["no_reference"]:
            unscored.append({"id": r["id"], "reason": "no reference" if r["no_reference"] else "no cards"})
            continue
        inv = inventories[r["show"]]
        ref_counts = name_counts(inv, r["reference"])
        per_ep[r["id"]] = {}
        for cell in all_cells:
            cc = _cell_cards(doc, cell)
            if cc is not None:
                per_ep[r["id"]][cell] = episode_metrics(cc, r["reference"], inv, ref_counts)
    report: dict = {"seed": seed, "resamples": BOOTSTRAP_RESAMPLES, "unscored": unscored, "strata": {}}
    for stratum, arms in STRATUM_ARMS.items():
        ids = [r["id"] for r in rows if r["id"] in per_ep and r["stratum"] == ("S3" if stratum == "S3" else "S1")]
        need = set(arms.values())
        ids = [i for i in ids if need <= set(per_ep[i])]
        if not ids:
            continue
        none_wer = {i: per_ep[i]["none|none"]["wer"] for i in ids}

        def series(cell, field, ids=ids):
            return {i: per_ep[i][cell][field] for i in ids}

        def sub(cell, src, ids=ids):
            return {i: per_ep[i][cell]["recall_by_source"][src] for i in ids}

        arm_stats, recall_s, false_s, wer_s = {}, {}, {}, {}
        for label, cell in arms.items():
            recall_s[label], false_s[label] = series(cell, "recall"), series(cell, "false_per_100")
            wer_s[label] = relative_wer(series(cell, "wer"), none_wer)
            arm_stats[label] = {
                "cell": cell,
                "recall": bootstrap_ci([v for v in recall_s[label].values() if v is not None], seed),
                "false_per_100": bootstrap_ci([v for v in false_s[label].values() if v is not None], seed),
                "relative_wer": bootstrap_ci([v for v in wer_s[label].values() if v is not None], seed),
                "recall_by_source": {
                    s: bootstrap_ci([v for v in sub(cell, s).values() if v is not None], seed)
                    for s in ("both", "full", "baseline")
                },
            }
        deltas = {}
        for a, b in (("Full", "Baseline"), ("Full", "None"), ("Baseline", "None")):
            deltas[f"{a}-{b}"] = {
                "recall": paired(recall_s[a], recall_s[b], seed),
                "false_per_100": paired(false_s[a], false_s[b], seed),
                "relative_wer": paired(wer_s[a], wer_s[b], seed),
            }
        entry = {"episodes": len(ids), "arms": arm_stats, "deltas": deltas}
        if stratum != "S2":
            grid = {}
            for cell in all_cells:
                vals = [per_ep[i][cell]["recall"] for i in ids if cell in per_ep[i] and per_ep[i][cell]["recall"] is not None]
                grid[cell] = bootstrap_ci(vals, seed)
            entry["cells"] = grid
        report["strata"][stratum] = entry
    return report


def noise_floor(cards_dir: str, rows: list[dict], cards: dict[str, dict], inventories: dict) -> dict:
    """Run-to-run spread of name recall (PLAN.md R2): each replicate pass against the first pass of the same arm on the same
    episodes. The spread is the mean absolute per-episode difference in recall; epsilon is the larger of it and 2 points."""
    out: dict = {"epsilon_floor": EPSILON_FLOOR, "replicates": {}}
    base = os.path.join(cards_dir, "replicates")
    if not os.path.isdir(base):
        out["epsilon"] = EPSILON_FLOOR
        return out
    spreads = []
    for d in sorted(os.listdir(base)):
        m = REPLICATE_DIR.match(d)
        if not m:
            continue
        diffs = []
        for r in rows:
            rep = read_json(os.path.join(base, d, r["key"] + ".cards.json"))
            first = cards.get(r["id"])
            if not rep or not first or r["no_reference"]:
                continue
            cell = cell_name(m.group(1), m.group(1))
            a, b = _cell_cards(rep, cell), _cell_cards(first, cell)
            if a is None or b is None:
                continue
            inv = inventories[r["show"]]
            rc = name_counts(inv, r["reference"])
            ra, rb = recall(rc, name_counts(inv, " ".join(a))), recall(rc, name_counts(inv, " ".join(b)))
            if ra is not None and rb is not None:
                diffs.append(abs(ra - rb))
        if diffs:
            out["replicates"][d] = {"episodes": len(diffs), "mean_abs_recall_diff": sum(diffs) / len(diffs)}
            spreads.append(sum(diffs) / len(diffs))
    out["epsilon"] = max([EPSILON_FLOOR, *spreads])
    return out


def _pct(x: float | None) -> str:
    return "-" if x is None else f"{100 * x:.1f}"


def _ci(s: dict | None, scale: float = 100.0, nd: int = 1) -> str:
    if not s:
        return "-"
    return f"{s['mean'] * scale:.{nd}f} [{s['lo'] * scale:.{nd}f}, {s['hi'] * scale:.{nd}f}]"


def render_markdown(report: dict) -> str:
    L = [
        "# Glossary bake-off report",
        "",
        f"Seed {report['seed']}, {report['resamples']} paired bootstrap resamples over episodes, 95% intervals. Recall and "
        "relative WER in points (x100); false names per 100 cards. Each episode counts once. Inventory terms match whole "
        "words, case-insensitively, so a term that is also a common word (`Captain`, `Will`) counts in lowercase speech too; "
        "a possessive such as `Luffy's` is its own inventory term, separate from `Luffy`. Both dilute differences between "
        "arms rather than favour one.",
        "",
    ]
    for stratum, e in report["strata"].items():
        L += [
            f"## {stratum}: {e['episodes']} episode(s)",
            "",
            "| Arm | cell | recall | false names/100 cards | WER vs None |",
            "|---|---|---|---|---|",
        ]
        for label, a in e["arms"].items():
            L.append(
                f"| {label} | `{a['cell']}` | {_ci(a['recall'])} | {_ci(a['false_per_100'], 1.0, 2)} | {_ci(a['relative_wer'])} |"
            )
        L += ["", "| Difference | recall | false names/100 | relative WER |", "|---|---|---|---|"]
        for k, d in e["deltas"].items():
            L.append(f"| {k} | {_ci(d['recall'])} | {_ci(d['false_per_100'], 1.0, 2)} | {_ci(d['relative_wer'])} |")
        L += ["", "Recall by name source:", "", "| Arm | both | full-only | baseline-only |", "|---|---|---|---|"]
        for label, a in e["arms"].items():
            s = a["recall_by_source"]
            L.append(f"| {label} | {_ci(s['both'])} | {_ci(s['full'])} | {_ci(s['baseline'])} |")
        if "cells" in e:
            L += [
                "",
                "Recall for every prompt x correction cell (the diagonal is the three arms):",
                "",
                "| prompt \\ correction | full | baseline | none |",
                "|---|---|---|---|",
            ]
            for p in ARMS:
                L.append(f"| {p} | " + " | ".join(_ci(e["cells"].get(cell_name(p, g))) for g in ARMS) + " |")
            L += ["", f"Verbatim difflib cell (`{VERBATIM_CELL}`, secondary): {_ci(e['cells'].get(VERBATIM_CELL))}"]
        L.append("")
    if report["unscored"]:
        L += [
            f"Unscored episodes: {len(report['unscored'])} ({', '.join(sorted({u['reason'] for u in report['unscored']}))}).",
            "",
        ]
    nf = report.get("noise_floor")
    if nf:
        L += [
            f"Noise floor: epsilon = {_pct(nf['epsilon'])} points "
            f"(larger of {_pct(nf['epsilon_floor'])} and the replicate spread).",
            "",
        ]
        for d, v in nf["replicates"].items():
            L.append(
                f"- {d}: mean absolute recall difference {_pct(v['mean_abs_recall_diff'])} points over {v['episodes']} episode(s)"
            )
        L.append("")
    return "\n".join(L)


def cmd_score(args) -> int:
    rows = good_rows(args.prep)
    cards = load_cards(args.cards, rows)
    log(f"score: seed={args.seed}{' (default)' if args.seed_defaulted else ''}, {len(rows)} episode(s), {len(cards)} with cards")
    report = score_rows(rows, cards, args.seed)
    report["noise_floor"] = noise_floor(args.cards, rows, cards, build_inventories(rows))
    for path in (args.json, args.out):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    common.atomic_write(args.json, lambda f: json.dump(report, f, indent=2, sort_keys=True), mode=0o644)
    common.atomic_write(args.out, lambda f: f.write(render_markdown(report)), mode=0o644)
    log(f"score: wrote {args.out} and {args.json}")
    return 0


# --- CLI ------------------------------------------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("prep", help="reference, Baseline terms, prompts and inventory per episode")
    a.add_argument("--episodes", required=True)
    a.add_argument("--glossaries", required=True)
    a.add_argument("--out", required=True)
    t = sub.add_parser("transcribe", help="GPU: one pass per prompt arm")
    t.add_argument("--prep", required=True)
    t.add_argument("--arm", required=True, choices=ARMS)
    t.add_argument("--out", required=True)
    t.add_argument("--model")
    t.add_argument("--compute-type", dest="compute_type")
    t.add_argument("--replicate", type=int, default=1)
    t.add_argument("--limit", type=int)
    r = sub.add_parser("replay", help="CPU: the text tier from saved words, per correction glossary")
    r.add_argument("--prep", required=True)
    r.add_argument("--words", required=True)
    r.add_argument("--glossaries", required=True)
    r.add_argument("--out", required=True)
    s = sub.add_parser("score", help="stratified report")
    s.add_argument("--prep", required=True)
    s.add_argument("--cards", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--json", required=True)
    s.add_argument("--seed", type=int, default=None)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "prep":
        return cmd_prep(args)
    if args.cmd == "transcribe":
        return run_transcribe(args)
    if args.cmd == "replay":
        return cmd_replay(args)
    args.seed_defaulted = args.seed is None
    if args.seed is None:
        args.seed = 0
    return cmd_score(args)


if __name__ == "__main__":
    sys.exit(main())
