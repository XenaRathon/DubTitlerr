# chore(deps): Dependabot version updates for uv, npm, Docker and GitHub Actions

Status: closed 2026-12-14
Created: 2026-12-14
Type: code
Assigned: coder@claude sonnet (code-coder2)
Reason: an idle Claude coder; config-only task that needs current docs read carefully.
Owns: .github/dependabot.yml (new), .procoder/todo/20261214-dependabot.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-dependabot, branch `chore/dependabot`, from origin/main d49f293

## Description

DubTitlerr has no Jules any more, so dependency bumps come from Dependabot from now on (user, 2026-12-14). Dependabot alerts, malware alerts and security updates are already on in the repo settings. Grouped security updates are off, so security PRs arrive one at a time and at once. This task adds the version-update config only.

1. Read the current Dependabot docs first: the `dependabot.yml` reference on docs.github.com, or `npx ctx7@latest` for it. Cite them in Result: the ecosystem name for uv, the `groups` syntax, and `schedule`.
2. Write `.github/dependabot.yml` with one `updates` entry per manifest:
   - **uv:** `pyproject.toml` + `uv.lock`, at `/`.
   - **npm:** `web/package.json` + its lock, at `/web`.
   - **docker:** `Dockerfile.builder`. Check whether Dependabot finds a non-default Dockerfile name. If it doesn't, say so in Result and don't rename anything.
   - **docker-compose:** `compose.yaml`, if the docs support that ecosystem. Otherwise say so.
   - **github-actions:** at `/`.

   Each entry:
   - runs **weekly on Monday** (before the lead's Monday triage);
   - groups all version updates of that ecosystem into **one PR** (`groups` with `applies-to: version-updates`, `patterns: ["*"]`);
   - uses Conventional Commit prefixes (`commit-message.prefix: chore(deps)`, plus `prefix-development` where the ecosystem has dev deps);
   - keeps `open-pull-requests-limit` small.

   Security updates stay ungrouped (the repo setting).

3. Validate the file: YAML parses, and every directory and manifest it names exists in the repo (show the command). If GitHub's schema is available offline, validate against it. Otherwise say it was checked against the docs only.

`.github/workflows` is not touched: the lead's token can't push workflow changes.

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

- [x] `.github/dependabot.yml` covers uv, npm (`/web`), docker, docker-compose (or says why not) and github-actions, weekly on Monday, one grouped version-update PR per ecosystem, `chore(deps)` commit prefixes.
- [x] Ecosystem names and grouping syntax are cited from current Dependabot docs.
- [x] The YAML parses and every directory it names exists (command and output pasted).
- [x] `procoder check` on the changed files reports 0 BLOCKING; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=f983c65b5bfc0a1c36380386d3353deaf70479f3a11157bd6456ec4fa4c3eba2 -->

Head: 8f34d1ae6b2aca05e392df7db5cb0d335396dfbc
Criteria sha256: b6be627d63eec5f1ae2416ac26da7f4f1741c6e5a72038f6000ceebfa6fc510a

- reviewer: code-reviewer; review_sha 832c57baacca897917b8a59e89320690a4de854f; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-dependabot/reviewer-832c57b.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: critic; review_sha cb140251a717890bc76b29542b0258feb166c799; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-dependabot/critic-cb14025.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49397682738/job/152038629683 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49397682738/job/152038630279 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49397682738/job/152038630610 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49397682738/job/152038630304 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49397682738/job/152038630540 |

<!-- close-gate:end -->

## Result

**Outcome: done.** `.github/dependabot.yml` adds weekly-Monday version updates for uv, npm (`/web`), docker, docker-compose and github-actions, one grouped PR per ecosystem, with `chore(deps)` prefixes. It is in commit b48de27 on `chore/dependabot`, not pushed.

**What changed**

- `.github/dependabot.yml` (new): five `updates` entries. Each one has:
  - `schedule: {interval: weekly, day: monday}` (no `time`, so the default applies; GitHub reads times as UTC);
  - `open-pull-requests-limit: 2`;
  - one group with `applies-to: version-updates` and `patterns: ["*"]`;
  - `commit-message.prefix: chore(deps)`, plus `prefix-development: chore(deps-dev)` for uv and npm.

  Security updates are not grouped by this file. They follow the repo setting.

**Docs cited** (via `npx ctx7@latest docs /github/docs ...`, source `content/code-security/reference/supply-chain-security/dependabot-options-reference.md`, and `/dependabot/dependabot-core`):

- **Ecosystem names:** the `package-ecosystem` table lists uv as `uv` (supported v0.11), Docker as `docker`, Docker Compose as `docker-compose` (v2, v3), GitHub Actions as `github-actions`, and npm as `npm`.
- **`groups`:** `IDENTIFIER` with `applies-to` ("Supported values: `version-updates` or `security-updates`", default version updates), `patterns`, `dependency-type`, `exclude-patterns` and `update-types`.
- **`schedule`:** `interval: "weekly"` and `day` ("Supported values: `monday` … `sunday`"); `time` is `hh:mm`, read as UTC by default.
- **`commit-message`:** `prefix`, and `prefix-development` ("Supported for `bundler`, `composer`, `mix`, `maven`, `npm`, `pip`, and `uv`"). docker, docker-compose and github-actions don't support `prefix-development`, so those entries set only `prefix`.
- **Non-default Dockerfile name:** supported. dependabot-core `docker/lib/dependabot/docker/file_fetcher.rb:12` has `DOCKER_REGEXP = /dockerfile|containerfile/i`, which matches `Dockerfile.builder`. The 2018 changelog says "Fetch custom named files (as long as they contain "dockerfile")". Nothing was renamed.
- **Compose:** supported. The `docker_compose/file_fetcher.rb` regex `/(docker-)?compose(-[\w]+)?(?>\.[\w-]+)?\.ya?ml/i` matches `compose.yaml`.

**Proof, per criterion**

1. **Coverage, schedule, grouping and prefixes.** The YAML/paths check below prints every entry's schedule and group.
2. **Docs cited:** see above.
3. **The YAML parses and every directory and manifest exists**, checked with `uvx --from pyyaml python -I -c '<load .github/dependabot.yml; check each directory and its manifests>'`:
   ```
   uv              /      {'interval': 'weekly', 'day': 'monday'} group=['uv-version-updates'] files=['pyproject.toml', 'uv.lock'] -> OK
   npm             /web   {'interval': 'weekly', 'day': 'monday'} group=['npm-version-updates'] files=['package.json', 'package-lock.json'] -> OK
   docker          /      {'interval': 'weekly', 'day': 'monday'} group=['docker-version-updates'] files=['Dockerfile.builder'] -> OK
   docker-compose  /      {'interval': 'weekly', 'day': 'monday'} group=['docker-compose-version-updates'] files=['compose.yaml'] -> OK
   github-actions  /      {'interval': 'weekly', 'day': 'monday'} group=['github-actions-version-updates'] files=['.github/workflows'] -> OK
   ```
   **Schema:**
   - `uvx check-jsonschema --schemafile <SchemaStore dependabot-2.0.json, downloaded 2026-12-14> .github/dependabot.yml` gave `ok -- validation done`.
   - This is SchemaStore's community schema; GitHub publishes no official one.
   - Negative check: the same file with `uvv` in place of `uv` fails with `'uvv' is not one of ['apm', … 'uv', …]`.
4. **Gate:**
   - `PATH=$PWD/.venv/bin:$PATH procoder check .github/dependabot.yml` gave "1 clean, 0 unformatted, 0 unchecked, 0 out of scope, 8 hygiene finding(s) (0 blocking)".
   - `python -m pytest -p no:cacheprovider -o addopts="" -q` (venv on PATH) gave **5187 passed in 281.27s**.
   - `git diff --stat origin/main...HEAD` lists `.github/dependabot.yml` and `.procoder/todo/20261214-dependabot.md` only.

**Escalations**

1. **The compose entry will likely open no PRs.** `compose.yaml`'s only image is the project's own `ghcr.io/xenarathon/dubtitlerr:${DUBTITLERR_TAG:-latest}`: a variable tag defaulting to `latest`, with no pinned version to bump. The `build:` section points at `Dockerfile.builder`, which the docker entry already covers. The entry is harmless and will start working if a pinned third-party image is ever added; the lead may prefer to drop it.
2. **`prefix-development` for uv.** Dependabot's uv support may not treat `[project.optional-dependencies] dev` as development dependencies. If it doesn't, pytest/ruff bumps get `chore(deps)` rather than `chore(deps-dev)`. Unverified; the first PR will show it.
3. **Dependabot can't push workflow changes either.** GitHub Actions bumps will arrive as PRs that touch `.github/workflows/*`. Merging them through the GitHub UI is fine, but a seat rebasing them locally would hit the same workflow-scope token limit the task mentions.
4. **`gh pr list` returned HTTP 401** (no gh auth in this seat). The AGENTS.md check for open PRs on shared files doesn't cover `.github/dependabot.yml`, so it wasn't needed. Noted in case the lead wants to confirm no open PR adds a Dependabot config.
5. **Task header:** it says "coder@claude sonnet"; this seat ran Opus.

## Review

537447a reviewer @ code-reviewer: PASS, verdict file reviews/20261214-dependabot/reviewer-537447a.json

283b118 critic @ critic: REJECT, verdict file reviews/20261214-dependabot/critic-283b118.json

Checked: HEAD is 283b118 (matches REVIEW_SHA); the criteria hash matches; 537447a..283b118 touches only this task file, so the reviewer's PASS at 537447a (no findings) covers the same config. The YAML parses (five entries, all `weekly`/`monday`); every directory and manifest exists (`pyproject.toml`, `uv.lock`, `web/package.json`, `web/package-lock.json`, `Dockerfile.builder`, `compose.yaml`, `.github/workflows`); `git diff --stat origin/main...HEAD` lists only Owns files. The ecosystem names, `groups`/`applies-to`, and `prefix-development` support (uv and npm only) match the options reference.

- [should-fix] K1 `.github/dependabot.yml:10` (all five `schedule` blocks): the task asks for weekly on Monday _before the Monday triage_. The Result says that with no `time` "the default applies", but the current options reference says otherwise: "By default, Dependabot randomly assigns a time to apply all the updates in the configuration file. You can use the `time` and `timezone` parameters to set a specific runtime" (`dependabot-options-reference.md`, `schedule` > `interval`; ctx7 `/github/docs`). The triage runs once each morning, so a randomly timed Monday run lands after it about half the time, and that week's grouped PRs wait a day. Fix: add `time: "05:00"` (UTC, the default timezone) or another early-Monday time to each `schedule`.
- [info] I1 `Dockerfile.builder:5`: `FROM node:24-alpine` is a major-only tag, so the docker group will propose the next major (`node:25-alpine`, an odd-numbered non-LTS line) as soon as it exists. If the image should stay on LTS, add `ignore: [{dependency-name: "node", update-types: ["version-update:semver-major"]}]` to the docker entry, or review those bumps by hand.
- [info] I2 The digest work in 20261214-triage-dependencies marks a dependabot PR `security` by a `security` label or the title. This config sets no `labels`, and security updates come from the repo setting, so they get Dependabot's default labels. Whether those include anything that says security is unverified; check it on the first security PR.

**Round 2** (critic findings K1 and I1). Commit c7e9be6 on `chore/dependabot`, not pushed.

- **K1: every `schedule` now has `time: "05:00"`, with no `timezone` key, so it runs at 05:00 UTC.**
  - My round-1 line "no `time`, so the default applies" was wrong. The docs say: "By default, Dependabot balances its workload by assigning a random time to check and raise pull requests for dependency updates" (`optimizing-pr-creation-version-updates.md`).
  - The reference also says `schedule.time` is "Format: `hh:mm` … By default, times are interpreted as UTC" (`dependabot-options-reference.md`, `schedule` > `time`).
- **I1: the docker entry ignores semver-major updates for `node`**: `ignore: [{dependency-name: "node", update-types: ["version-update:semver-major"]}]`. Minor and patch updates still come through.
  - Docs (ctx7 `/github/docs`, `dependabot-options-reference.md` > `ignore`): `dependency-name` will "Ignore updates for dependencies with matching names, optionally using `*`"; `update-types` will "Ignore updates to one or more semantic versioning levels. Supported values: `version-update:semver-patch`, `version-update:semver-minor`, and `version-update:semver-major`".
  - Example form: `controlling-dependencies-updated.md`, "Ignore patch updates for a dependency".
- **I2 (labels on security PRs):** no change. It needs the first real security PR to check, as the critic noted.

**Proof**

- `uvx check-jsonschema --schemafile <SchemaStore dependabot-2.0.json> .github/dependabot.yml` gave `ok -- validation done`.
- Loading the YAML (`uvx --from pyyaml python -I -c ...`) prints, per entry:
  ```
  uv {'interval': 'weekly', 'day': 'monday', 'time': '05:00'} None
  npm {'interval': 'weekly', 'day': 'monday', 'time': '05:00'} None
  docker {'interval': 'weekly', 'day': 'monday', 'time': '05:00'} [{'dependency-name': 'node', 'update-types': ['version-update:semver-major']}]
  docker-compose {'interval': 'weekly', 'day': 'monday', 'time': '05:00'} None
  github-actions {'interval': 'weekly', 'day': 'monday', 'time': '05:00'} None
  ```
- `PATH=$PWD/.venv/bin:$PATH procoder check .github/dependabot.yml` gave "1 clean, 0 unformatted, 0 unchecked, 0 out of scope, 9 hygiene finding(s) (0 blocking)".
- The change is config only, so the Python suite was not re-run: round 1 ran it on the same tree apart from this YAML (5187 passed).

cb14025 critic @ critic: PASS, verdict file reviews/20261214-dependabot/critic-cb14025.json

Checked: HEAD is cb14025 (matches REVIEW_SHA); the criteria hash matches; 283b118..cb14025 changes only `.github/dependabot.yml` (c7e9be6) and this task file; `git diff --name-only origin/main...HEAD` lists only Owns files. The YAML parses: all five entries are `weekly`/`monday`/`05:00`, and each has its one `version-updates` group. No reviewer verdict exists for this round (only reviewer-537447a), which is the lead's call for a config-only change.

- K1 (283b118) fixed: every `schedule` has `time: "05:00"` and no `timezone`, so it runs at 05:00 UTC, which is before an early-morning triage in any US timezone. The cited reference text ("By default, times are interpreted as UTC"; random time when unset) matches what I read at 283b118.
- I1 (283b118) addressed: the docker entry ignores `version-update:semver-major` for `node`, which is the documented `ignore` form.
- [nit] N1 `.github/dependabot.yml:44`: the comment says "Minor/patch base-image updates still come through". For `node:24-alpine` there are none: Dependabot keeps a tag's precision, so a major-only tag only ever gets major bumps, and the ignore turns node updates off entirely. That's the intent, but the comment overstates it. The minor and patch updates it describes are the other image's (`mccloud/subgen:2026.06.2`). Optional rewording.

832c57b reviewer @ code-reviewer: PASS, verdict file reviews/20261214-dependabot/reviewer-832c57b.json
