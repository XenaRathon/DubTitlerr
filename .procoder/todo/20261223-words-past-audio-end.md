# fix(reflow): word times past the end of the audio must not crash the episode

Status: open
Created: 2026-12-23
Type: code
Review: full
Route: none
Story: #216 (epic #202, sprint 016)
Assigned: coder2 (code-coder2)
Reason: pulled into sprint 016 to land before Gemini (#207); coder2 found the cause.
Owns: reflow.py, generate.py (only if needed), tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-tail, branch `fix/words-past-audio-end`

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md` and `/home/xena/.agents/skills/test-driven-development/SKILL.md`. Your finding from the Fish one-off: `reflow.time_cards()` assumes word starts are inside `audio_duration`; its tail clamp is skipped when `st[-1] >= audio_duration`, and `_cascade()` raises `CascadeInfeasible`. A speech backend can return such times. Fix it in the pipeline. Your reviewer's findings on the one-off apply here too: keep word order and monotonic times, and move only what needs moving. In-range input must produce byte-identical output.

Test first: commit the failing tests alone, record the failing run in Result, then fix and commit. Gate: the module's tests and callers', the full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). No AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/words-past-end.done`.

## Acceptance criteria

- [ ] A failing test reproduces the crash before the fix.
- [ ] Word times past the audio end are handled without dropping, changing or reordering words, and every card ends inside the audio.
- [ ] Output for input already inside the audio is unchanged.

## Evidence

## Result
