# Code health later

Status: roadmap, not started
Created: 2026-11-05

## Description

Deferred code-health work, listed by user decision on 2026-11-05 (#51). Written on 2026-12-31; the file and line references are from `main` on that day.

## Deferred items

- **Env-parsing helpers**, several variants to merge: `repair.py:146` (`env_int`), `mine_glossary.py:212` (`_env_num`), `publish_gate.py:77` and `:87` (`_env_int`, `_env_float`), `asr_audiocpp.py:311` (`_env_int`), `glossary_decision.py:141` and `:154` (`_fraction`, `_count`).
- **Bare `int()` / `float()` of an environment value at import:** `generate.py:208-212`, `review_server.py:88`, `:113`, `:120`, `:179`.
- **`WHISPER_BEAM_SIZE` read in seven places:** `generate.py:253`, `:954`, `:2101`, `:2169`, `:2221`, `:2247` (parsed with `int()`) and `:2797` (kept as a string).
- **Split `repair._process_episode`:** `repair.py:1805-2464`.
- **Dead code:** `tools/glossary_score.py:450` (`_common_pairs`) and `:953` (`_review`).
- **Used only by tests:** `tools/bakeoff.py:828` (`format_comparison`), `tools/glossary_doctor.py:84` (`drop_prompt_terms`).
- **Duplicate duration probes:** `generate.py:622`, `mux.py:386`, `mux.py:487`, `publish_gate.py:274`, `tools/export_subtitles.py:508`, `tools/export_reviewed.py:21`.
- **Duplicate English-stream filters:** `generate.py:610`, `mine_glossary.py:144`, `review_server.py:2073`, next to `common.py:1432` (`eng_sub_streams`).
- **Jev tier-C adjudicator bake-off:** `docs/IMPROVEMENTS.md` section 8 (from line 297), to run after the Runs work. The Jev arms in `tools/glossary_bakeoff.py` answer verify's and acquire's questions; check what they already cover before starting.
