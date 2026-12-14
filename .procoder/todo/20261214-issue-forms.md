# chore(github): issue forms so bug reports carry version, install, GPU and logs

Status: closed 2026-12-14
Created: 2026-12-14
Type: code
Assigned: coder (first free seat)
Reason: phase 1 of the 2026-12-14 automation plan (user: a); the most common triage reply is needs-info asking for these fields.
Owns: .github/ISSUE_TEMPLATE/ (bug_report.md may be replaced), .procoder/todo/20261214-issue-forms.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-issue-forms, branch `chore/issue-forms`, from origin/main d49f293

## Description

Replace `.github/ISSUE_TEMPLATE/bug_report.md` with GitHub issue forms (read GitHub's current issue-forms syntax docs first and cite them):

1. **`bug.yml`.** Required fields:
   - DubTitlerr version or image tag;
   - install method, a dropdown: Docker compose, docker run, bare metal;
   - GPU or CPU, with the GPU model as text;
   - `COMPUTE_TYPE` if changed;
   - what happened, and the steps to reproduce;
   - a logs textarea (`render: shell`), with a note to redact paths and keys.

   Optional: media server (Plex, Jellyfin, Emby, Kodi, other) and show type (dub with fansub track, dub only, other). Label it `bug`.

2. **`feature_request.yml`:** states the scope up front (English dubs, self-hosted, GPL-3.0), then asks for the problem, the proposal and alternatives. Label `enhancement`.
3. **`config.yml`:** `blank_issues_enabled: false`, and a contact link to the docs site https://dubtitlerr.com for usage questions (no Discord link: user decision 2026-12-14). Use a URL from the repo; don't invent one.
4. Keep the existing bug template's useful prompts; drop nothing that matters.

**Checks:**

- every file parses as YAML and validates against the SchemaStore schema for GitHub issue forms (`uvx check-jsonschema`);
- every label used exists (`gh label list`; if the seat has no gh auth, list them in Result for the lead to check).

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

- [x] `bug.yml` has the required fields listed (version, install method, GPU/CPU, what happened, steps, logs) and labels `bug`; `feature_request.yml` states the scope; `config.yml` disables blank issues and links the docs site from repo sources (no Discord link: user, 2026-12-14).
- [x] All three validate against the issue-forms and config schemas (outputs pasted); the GitHub docs used are cited.
- [x] Gate passes (output pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=1c8c8da3da0c7d9fcfe41cee0efdf7e685a86d6ac32c5405d9962c80ec5d9011 -->

Head: 2e00347a304c1b09d6015a0238f9d9919fc65d3f
Criteria sha256: e07d3bc318865dd9b5a424d0befe944e032787ac248d50f09d77147b42dfc52f

- reviewer: code-reviewer; review_sha 22cabd800834ad720578a3b72c4b3232fc958216; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-issue-forms/reviewer-22cabd8.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: critic; review_sha e2ccb67085f61b3b5ad691cf5f965f573585126d; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-issue-forms/critic-e2ccb67.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49412095851/job/152089849993 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49412095851/job/152089850011 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49412095851/job/152089849488 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49412095851/job/152089849886 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49412095851/job/152089849870 |

<!-- close-gate:end -->

## Result

**Outcome: done, except the Discord link.** Issue forms replace `bug_report.md` in commit b9625d0 on `chore/issue-forms`, not pushed. The repo has no DubTitlerr Discord invite URL, so `config.yml` links the docs site only (escalation 1).

**What changed**

- `.github/ISSUE_TEMPLATE/bug.yml` (new), labelled `bug`.
  - **Required:**
    - version or image tag (input);
    - install method (dropdown: Docker Compose, docker run, bare metal);
    - GPU or CPU (dropdown);
    - GPU model (input, `none` for CPU);
    - `COMPUTE_TYPE` (input prefilled `int8`, so an unchanged install leaves it as is);
    - what happened;
    - steps to reproduce;
    - logs (`render: shell`, with a note to redact library paths and any key or token, including one inside a URL).
  - **Optional:**
    - show and release;
    - config (env vars that differ from the defaults);
    - media server (Plex, Jellyfin, Emby, Kodi, Other);
    - show type (dub with a fansub track, dub only, other).
- `.github/ISSUE_TEMPLATE/feature_request.yml` (new), labelled `enhancement`. A markdown block first states the scope (English dubs, self-hosted, GPL-3.0); then problem and proposal (required) and alternatives (optional).
- `.github/ISSUE_TEMPLATE/config.yml` (new): `blank_issues_enabled: false`, with two contact links:
  - https://dubtitlerr.com for usage questions;
  - `https://github.com/XenaRathon/DubTitlerr/security/policy`, so a sensitive report doesn't land in a public issue (SECURITY.md is in the repo). Both URLs returned HTTP 200 on 2026-12-14.
- `.github/ISSUE_TEMPLATE/bug_report.md` removed. All four of its prompts are kept in `bug.yml`:
  - "What happened" (expected vs got);
  - "Show and release", with the beta-validation note updated to README's current list of One Pace, Sword Art Online and Digimon;
  - "Logs" (`docker logs`, redact PLEX_TOKEN and REVIEW_TOKEN in URLs);
  - "Config" (non-default env vars, model names, VRAM settings, GLOSSARY_DIR/DECISIONS_DIR).

**GitHub docs used** (ctx7 `/github/docs`):

- `syntax-for-issue-forms.md`:
  - top-level keys: `name`, `description` and `body` are required; `labels` is optional;
  - "If a label does not already exist in the repository, it will not be automatically added to the issue."
- `syntax-for-githubs-form-schema.md`: the element types `markdown`, `textarea`, `input`, `dropdown` and `checkboxes`; the keys `id`, `attributes` and `validations.required`; dropdown `options`; textarea `render`.
- `configuring-issue-templates-for-your-repository.md`: `config.yml` in `.github/ISSUE_TEMPLATE`, `blank_issues_enabled: false` (write-access users still see "Blank issue", labelled Maintainers only), and `contact_links` with `name`/`url`/`about`.

**Proof, per criterion**

1. **Fields, labels, scope and links:** as listed above, in commit b9625d0.
2. **Schema validation** against SchemaStore `github-issue-forms.json` and `github-issue-config.json`, downloaded 2026-12-14:
   ```
   $ uvx check-jsonschema --schemafile github-issue-forms.json .github/ISSUE_TEMPLATE/bug.yml
   ok -- validation done
   $ uvx check-jsonschema --schemafile github-issue-forms.json .github/ISSUE_TEMPLATE/feature_request.yml
   ok -- validation done
   $ uvx check-jsonschema --schemafile github-issue-config.json .github/ISSUE_TEMPLATE/config.yml
   ok -- validation done
   ```
   Negative check: `bug.yml` with the install dropdown's options removed fails with `$.body[2].attributes.options: None is not of type 'array'`. GitHub's own form parser wasn't run, since that needs a push.
   **Labels:** `curl https://api.github.com/repos/XenaRathon/DubTitlerr/labels` (public, no auth) lists `bug` and `enhancement` among 14 labels.
3. **Gate and suites:**
   - `PATH=$PWD/.venv/bin:$PATH procoder check .github/ISSUE_TEMPLATE/bug.yml .github/ISSUE_TEMPLATE/feature_request.yml .github/ISSUE_TEMPLATE/config.yml` gave "3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 3 hygiene finding(s) (0 blocking)".
   - `npx prettier --check .github/ISSUE_TEMPLATE/*.yml`: "All matched files use Prettier code style!"
   - `python -m pytest -p no:cacheprovider -o addopts="" -q` gave **5187 passed in 279.74s**.
   - `git diff --stat origin/main...HEAD` lists `.github/ISSUE_TEMPLATE/{bug.yml,bug_report.md (deleted),config.yml,feature_request.yml}` and the task file, all in Owns.

**Escalations**

1. **No Discord link in the repo.** The task says to take it from README, but README has none. A search of the whole repo for `discord.gg`/`discord.com` URLs found none, and neither does the dubtitlerr.com site repo. The repo only mentions Discord in prose (a maintainer handle in `docs/asr-bakeoff/cohere-transcribe-2.md:316`, and the ops plan's fasc bot). I didn't invent a URL. If there's an invite, add a third `contact_links` entry with the invite URL and the `about` text "Chat and quick questions".
2. **The security contact link is my addition,** beyond the task's list. Drop it if unwanted.
3. **Task header:** "Assigned: coder (first free seat)"; this seat ran Opus.

## Review

f0926af reviewer @ code-reviewer: REJECT, verdict file reviews/20261214-issue-forms/reviewer-f0926af.json

- [blocker] `.github/ISSUE_TEMPLATE/config.yml:1-8`: Criterion 1 requires `config.yml` to link Discord from repo sources, but `.github/ISSUE_TEMPLATE/config.yml` omits Discord because no Discord invite URL exists in `README.md` or anywhere in the repository (confirmed via `rg -i discord`), and inventing a URL is forbidden. Spec/escalation blocker for the lead/user: either provide the Discord invite URL to add to `contact_links` or update the criteria section to drop Discord (and confirm whether the added `security/policy` contact link stays). `bug.yml`, `feature_request.yml`, and the rest of `config.yml` have no findings.

22cabd8 reviewer @ code-reviewer: PASS, verdict file reviews/20261214-issue-forms/reviewer-22cabd8.json

e2ccb67 critic @ critic: PASS, verdict file reviews/20261214-issue-forms/critic-e2ccb67.json

Checked:

- HEAD is e2ccb67 (matches REVIEW_SHA); the criteria hash matches. 22cabd8..e2ccb67 touches only this task file.
- `git diff --stat origin/main...HEAD` lists the three new forms, the removed `bug_report.md` and this task file, all in Owns.
- `uvx check-jsonschema --builtin-schema vendor.github-issue-forms` on `bug.yml` and `feature_request.yml` → `ok -- validation done`; `--builtin-schema vendor.github-issue-config` on `config.yml` → `ok -- validation done`.
- The public labels API lists both `bug` and `enhancement`.
- `procoder check` on the three files → `3 clean … (0 blocking)`.

- **Fields:**
  - Required: version or tag, install method (Compose, docker run, bare metal), GPU or CPU, GPU model, `COMPUTE_TYPE`, what happened, steps to reproduce, and logs (`render: shell`, with a redaction note naming the token variables and keys inside URLs).
  - Optional: media server and show type.
  - The old template's four prompts (what happened, show and release, logs, config) all survive.
- **Claims match the repo:**
  - `int8` is gen_loop's `COMPUTE_TYPE` default (`gen_loop.sh:291`, `:417`).
  - The CPU fallback without the NVIDIA runtime is `README.md:72`.
  - The validated shows and the `ghcr.io/xenarathon/dubtitlerr:v0.3.0` example are `README.md:90`.
- **Links:**
  - `config.yml` disables blank issues and links https://dubtitlerr.com, with no Discord link, as amended.
  - The security-policy link is backed by a `SECURITY.md` in the repo (the lead accepted it).
- **Feature form:** `feature_request.yml` states the scope (English dubs, self-hosted, GPL-3.0) before the questions.
