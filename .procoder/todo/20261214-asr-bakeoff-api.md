# feat(asr-bakeoff): OpenAI-compatible transcription API entrant (#68)

Status: open
Created: 2026-12-14
Type: code
Assigned: coder@claude (code-coder2)
Reason: user request relayed by homelab-lead (2026-12-14): add OpenRouter fish-audio/transcribe-2-pro:free to the #68 ASR tests, "since we'll be adding asr openai compatible api". Same seat that wrote the Cohere entrant.
Issue: XenaRathon/DubTitlerr#68
Owns: tools/asr_bakeoff.py, tests/test_asr_bakeoff.py (additions), docs/asr-bakeoff/README.md (a new section only), .procoder/todo/20261214-asr-bakeoff-api.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-asr-api, branch `feat/asr-bakeoff-api`, from origin/main 34dcd3b

## Description

Add an entrant that transcribes through any OpenAI-compatible audio transcription endpoint. The first target is OpenRouter `fish-audio/transcribe-2-pro:free`. Other models listed there, which the same entrant should handle by name alone:
- `cohere/transcribe-2` and `cohere/transcribe-2-nano`, hosted;
- `openai/whisper-large-v3`;
- `mistralai/voxtral-*-transcribe-3-0`;
- `nvidia/nemotron-3.5-transcribe`;
- `google/gemini-3.5-transcribe`.

**Read the docs first and cite them in Result:**
- OpenRouter's current API docs for audio transcription: endpoint, request shape, size and duration limits, response format, whether word or segment timestamps come back, and the rate limits for `:free`;
- OpenAI's audio transcription API reference, for the compatible shape.

Use `npx ctx7@latest` or the official pages, as AGENTS.md says. Don't guess the request shape.

1. **Config by flags:** `--api-base` (default `https://openrouter.ai/api/v1`, logged as a default), `--api-key-env` (default `OPENROUTER_API_KEY`), and the model through `--models`, e.g. an `api:<model>` prefix or another clear marker. The key is read from the environment only, never logged or written to a report.
2. **Chunking:** episodes run 25 to 142 minutes. Split the audio into chunks under the provider's documented size and duration limits, reusing the harness's existing audio extraction. Put chunk times back on one timeline, as the Cohere entrant does.
3. **Rate limits:** exponential backoff with jitter on 429 and 5xx, honouring `Retry-After`; a capped retry count; each retry logged. A chunk that finally fails is an error row for that episode, never a guess.
4. **Report fields:** the same as the other entrants, including per-episode wall time. Use word timestamps if the API returns them, otherwise segment timings, and say which in the report. Count `unaligned_words` the way the Cohere entrant does when only text comes back.
5. **Persist** each episode's result as it finishes (resumable, as the harness already is).
6. **Stdlib HTTP or an existing dependency only.** Keep the harness import-light: it must still import without torch, transformers or numpy.

**Tests** use a fake HTTP server or an injected transport, with no network:
- request shape;
- chunk offsets merged in order;
- 429 then success, honouring Retry-After;
- a final failure becomes an error row;
- the key never appears in logs or the report;
- a CI-only-packages run, pasted.

Add a short README section on how to run it. Make **no live API call** from tests or by hand. Homelab runs it after merge.

**Privacy note for the README:** the episode audio is sent to a third-party provider, and free tiers may log inputs. Say so plainly.

### House rules

- **Checkout:** the git worktree named in the task, created by the lead from `origin/main` at the commit named there, with `.venv` and `web/node_modules` linked. Commit only on that branch; never push, rebase or switch branches.
- **Commits:** Conventional Commit messages (`feat(...)`, `fix(...)`, `chore(...)`, `docs(...)`, `test(...)`). No `Co-Authored-By` or other AI-attribution trailer, because the repo's procoder gate blocks them.
- **Task file:** write only under `## Result`. Leave the criteria boxes and the close-time section to the lead.
- **Gate before Result:** `procoder check` on your changed files reports 0 BLOCKING; `python -m pytest -q` passes with the worktree's `.venv/bin` first on PATH. For web changes also run, in `web/`: `npx prettier --check <changed files> && npm run check && npm test && npm run build`. Paste each command and its outcome.
- **Bug fixes** land with a test that fails without the fix (show the failing run).
- **Visible defaults:** when code falls back to a default, it logs or reports that it did.
- **No locking:** AGENTS.md:12 — nothing locks across workers. Don't add flock/fcntl/O_EXCL; use rename atomicity and tmp+replace.
- **Docs freeze:** README, `docs/wiki/`, `docs/IMPROVEMENTS.md` and CHANGELOG are out of scope unless the task says otherwise; they go in the 0.4.0 release docs pass.
- **Public repo:** write nothing private in the task file (no secrets, host credentials or personal data).
- **Outside Owns:** anything you notice outside `Owns:` goes in Result as an escalation; don't fix it.

## Acceptance criteria

- [ ] An OpenAI-compatible API entrant (base URL, model, key env name by flag; defaults logged) transcribes chunked audio within the documented provider limits and merges chunk times; docs for each limit and the request shape are cited.
- [ ] 429/5xx backoff with Retry-After and a retry cap; final failure is an error row; the key never reaches logs or reports (tests).
- [ ] Report fields match the other entrants (wall time, timing source, unaligned words); results persist per episode; harness stays import-light (CI-only venv run pasted).
- [ ] README section with run steps and the privacy note; gate and suites pass (outputs pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
