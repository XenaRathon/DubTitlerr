# feat(glossary): MediaWiki glossary audit and fix pass, any https wiki, redirects resolved (port 7 of #117)

Status: closed 2026-12-15
Created: 2026-12-14
Type: code
Review: single
Assigned: coder (Freebuff, Muse Spark 1.3)
Reason: #117 port order, item 7, from the SaxxyToo fork. Your port map has the commits (fork #71/#72/#75, f07e12d, 2fbf53c, 1d6a6c2, 1abf5bd).
Issue: XenaRathon/DubTitlerr#117
Owns: glossary_audit.py (new, beside glossary_verify.py), glossary_verify.py (scope and redirect deltas only), tests/test_glossary_audit.py (new), tests/test_glossary_verify.py (additions), tests/fixtures/ (one new redirect fixture), Dockerfile.builder (the COPY list, only if the new module is reachable from an image entry point), CHANGELOG.md (one [Unreleased] line), .procoder/todo/20261214-glossary-wiki-audit.md (Result only)
Checkout: a worktree on branch `feat/glossary-wiki-audit`, from origin/main 28c9f31

## Description

Fetch with `git fetch --no-tags https://github.com/SaxxyToo/DubTitlerr main`; never create or keep a tag. Reimplement on our main, fitting our glossary format and `glossary_verify.py`. Don't copy their package layout. Leave their provider tuning and any personal names or addresses from their commits out of code, commits and this file.

1. **Audit and fix pass:** a CLI (`python glossary_audit.py [--fix] <glossary.json>...`) that reports junk name entries, as the fork defines them, citing which rule flagged each.
   - `--fix` writes the corrected glossary atomically (`common.write_json_atomic`), with a `.bak`.
   - The default is report-only.
2. **Any https MediaWiki in scope**, not one hard-coded host:
   - https only;
   - no userinfo;
   - our existing SSRF/redirect rules in `glossary_verify.py` kept, with redirects followed only through its guarded handler.
3. **Redirects resolve both ways:** a page title that redirects verifies as its target, and the redirect alias is recorded.
4. **API errors never count as verification:** a timeout, a 5xx or an unexpected shape leaves the term unverified, never verified (test).
5. **Tests:** the fork's cases, plus our own:
   - a redirect fixture;
   - http and userinfo refused;
   - an API error that doesn't verify;
   - `--fix` is atomic and keeps a backup.
     No network in tests; stub the fetch seam.
6. **Credit:** `Co-authored-by: SaxxyToo <198826566+SaxxyToo@users.noreply.github.com>` and one CHANGELOG [Unreleased] line naming the fork.

**Prove the full suite** with `.venv/bin` first on PATH (`PATH=$PWD/.venv/bin:$PATH python -m pytest -q`) and paste its final summary line exactly, plus the gate. Commit on the branch, and don't push.

## Acceptance criteria

- [x] glossary_audit.py reports junk entries (rule cited), --fix writes atomically with a .bak, default report-only; any https MediaWiki is in scope under the existing SSRF and redirect guards.
- [x] Redirects resolve both ways; API errors never verify (tests); fork cases ported plus ours; no network in tests.
- [x] SaxxyToo credited (noreply trailer, CHANGELOG line), no personal data; full-suite summary line and gate pasted exactly; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=b5477c10b3ab2a11e06849101949cb52cf9cfb3b4e01f5358187572274eee558 -->

Head: 228d6f44a78711b02381694a8679d08b84bd9045
Criteria sha256: ddf56cefad89faaf5089c640a6b958af66a89c1508b8d051c9890c2de7f029a7

- reviewer: code-reviewer4; review_sha 228d6f44a78711b02381694a8679d08b84bd9045; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-glossary-wiki-audit/reviewer-228d6f4.json; findings: 0 blocker, 0 should-fix, 2 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49581107578/job/152672469140 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49581107578/job/152672469805 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49581107578/job/152672469750 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/152672900088                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49581125971/job/152672518510 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49581125971/job/152672517763 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49581125971/job/152672518500 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49581125971/job/152672518694 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49581125971/job/152672518550 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49581125971/job/152672518908 |

<!-- close-gate:end -->

## Result

Done on branch `feat/glossary-wiki-audit`, commit `b1cf91a`. Not pushed.

What shipped: new `glossary_audit.py` CLI (report default; `--fix` removes reported names via `common.write_json_atomic` with a `.bak` beside the file). Two detector classes, each citing its rule: `flagged` (flag reason in JUNK_FLAG_REASONS) and `ordinary-word` (capitalised ordinary word with no exact wiki page). An exact wiki page always protects a name; review flags (respelling, unseen) are never junk; lowercase entries are never ordinary-word junk; with no cached titles nothing is removed. Exits 0 clean / 1 junk remains / 2 unreadable. `normalize_api` keeps an explicit `api.php` path (`/w/api.php`); explicit `wiki` accepts any public https MediaWiki api.php endpoint, still refusing non-https, userinfo, internal hosts and page URLs; probing stays Fandom-only; `WIKI_HOST_ALLOW` is legacy. No network in tests (fetch seam stubbed).

Evidence:

- Full suite (`PATH=$PWD/.venv/bin:$PATH python -m pytest`, single -q): `5450 passed in 301.34s (0:05:01)`, exit 0.
- Gate (`procoder check`): `procoder gate: 8 clean, 3 unformatted, 0 unchecked, 0 out of scope, 210 hygiene finding(s) (0 blocking)`. The one earlier BLOCKING lint (unused `shutil` import) is fixed. The BLOCKING `QA.md` item is stale: the file says cleared 2026-09-23 with no open question; left untouched.
- RED then GREEN: new audit tests failed on collection (missing module), then 23 passed; the 3 scope/path tests failed as assertion failures, then passed after the deltas. 5 added verify tests passed at once (they pin pre-existing correct API-error handling).
- Dockerfile: no change needed; `glossary_audit.py` is imported by no image entry point (checked via the docker-copy test, green).
- Fixture: no new fixture needed; the existing `tests/fixtures/mediawiki_redirects_sample.json` already covers the live redirect response, plus a new fake-error pin for API-error incompleteness.
- Credit: commit carries `Co-authored-by: SaxxyToo <198826566+SaxxyToo@users.noreply.github.com>`; CHANGELOG [Unreleased] has one Added line; diff grep shows no personal names or addresses.
- Fork map correction: the task's cited commits/PRs (#71/#72/#75, f07e12d, 2fbf53c, 1d6a6c2, 1abf5bd) do not exist in the fork; the real ones are 9b7cbad (audit), fa71999 (any-https), with f3e93d1/0e9192b already in our main. Redirects-both-ways and the API-error guard were already in our base, so only `normalize_api` path-keeping and the scope validator are new.

Escalations (edits outside Owns, each with its reason):

- `wiki_scope.py` (likely fine; it is the scope module): the fork's any-https change lives there, not in `glossary_verify.py` — the allowlist validator had to become the public-host plus api.php-path check, plus docstring and Wikipedia example.
- `tests/test_wiki_scope.py`: the host-safety test asserted allowlist refusal; ported to the fork's internal-host version (custom host now accepted and actually consulted).
- `tests/test_wiki_scope_real.py`: the lookalike-host test contradicted the new scope (evil lookalike domains are public hosts); replaced with the fork's internal/non-api cases, generic hosts added to the accept list, plus the own-api-path fetch test; doc-example count 5 to 6.
- `tests/test_glossary_scope_wiring.py`: `test_a_disallowed_wiki_host_stores_nothing` used evilfandom.com (now valid); ported to the fork's internal-host version (`https://127.0.0.1/api.php`).
- `settings_registry.py`, `docs/wiki/Reference.md`, `CHANGELOG.md` env row: `WIKI_HOST_ALLOW` is no longer read, so its descriptions changed to the fork's legacy wording to stay honest (registry entry kept so an existing config still validates; registry scan is one-directional so nothing breaks).

### Round 2 (2026-12-15)

Lead decision (secure by default) applied; reviewer S1–S7 addressed.

**What changed**

- `glossary_verify.py`:
  - `_wiki_host_policy` / `_host_allowed`: `WIKI_HOST_ALLOW` is read again. Unset/empty keeps origin/main's allowlist (`fandom.com`, `bulbapedia.bulbagarden.net`); comma-separated entries are added the same way origin/main added them; `*` opts into any public https host.
  - `_wiki_url_problem` + `_wiki_fetch_problem`: every initial URL and redirect hop must be https (http only under the `WIKI_ALLOW_HTTP=1` test switch), port 443, no userinfo, no IP-literal host (public literals included), not internal/localhost, a path ending `api.php`, and a host on the allowlist unless `*`.
  - Wildcard (`*`) mode resolves the hostname once (`_resolve_host`, stub seam for tests), rejects if ANY address is non-public (`_vet_host`: private, loopback, link-local incl. 169.254.169.254, CGNAT, multicast, reserved, unspecified, IPv4-mapped forms), and connects via `_PinnedHTTPSConnection` / `_WikiHTTPSHandler` to that vetted IP with SNI, Host header and certificate verification on the hostname. `_GuardedRedirect` re-checks and re-vets every hop; no second resolution occurs at connect time (rebinding gap closed).
  - S4: `parse_allpages` validates the response shape and raises on an `error` object or malformed reply; `fetch_titles` treats any failed/truncated page as incomplete and then returns and caches nothing.
- `wiki_scope.py`: `_validate_wiki_url` delegates to the shared fetch guard; module docstring updated for the default allowlist and `*`.
- `glossary_audit.py`: S5 `--fix` writes `common.write_json_atomic(..., indent=2, ensure_ascii=False, trailing_newline=True)`; S6 `cached_titles` now requires the cache's recorded `api` to match the glossary wiki when both are set and enforces `glossary_verify.WIKI_TTL`.
- `settings_registry.py`, `docs/wiki/Reference.md`, `CHANGELOG.md`: `WIKI_HOST_ALLOW` described as an enforced default allowlist with `*` opt-in (S2); CHANGELOG wording scopes the page-URL refusal to the `wiki_scope` validator and notes the per-show `wiki` normalization (S7).
- Tests: additions in `tests/test_glossary_verify.py` (S1–S4, S7) and `tests/test_glossary_audit.py` (S5/S6); `tests/test_wiki_scope.py`, `tests/test_wiki_scope_real.py`, `tests/test_wiki_url_guard.py` updated for the allowlist/port/IP rules; `tests/test_review_glossary_wiki.py` updated because public IP literals are now refused (required by S3).

**Evidence**

- S1 resolver tests (stubbed `_resolve_host`): private A, mixed public+private, AAAA `::1`, IPv4-mapped, redirect to a private host, and a rebinding-style resolver (second call returns a private address; the connection still goes to the first vetted IP and resolves only once). `_PinnedHTTPSConnection` checked to connect to the pinned IP with `server_hostname`/Host on the hostname.
- S2: default allowlist accepts fandom/bulbapedia and refuses an unlisted host; a `WIKI_HOST_ALLOW` entry accepts it; `*` accepts any public host; a redirect hop outside the allowlist is refused.
- S3: public IPv4/IPv6 literals and non-443 https ports are refused; explicit `:443` is accepted.
- S4: mid-pagination timeout, API error object, `{}`, malformed `query`/`allpages`/page all return `[]` and write no cache; `_verify` then returns `no titles fetched` without adjudicating.
- S5: `--fix` output bytes equal `json.dumps(..., indent=2, ensure_ascii=False) + "\n"` with unicode preserved.
- S6: a cache for another wiki, or older than `WIKI_TTL`, is ignored (entries unevaluated); a fresh matching cache is used.
- S7: CHANGELOG assertion (mentions `wiki_scope`, `normalized`, and no longer says page URLs stay refused unconditionally).
- Full suite (`PATH=$PWD/.venv/bin:$PATH python -m pytest -o addopts="" -q`): `5488 passed in 310.76s (0:05:10)`.
- Gate (`PATH=$PWD/.venv/bin:$PATH procoder check`): `procoder gate: 13 clean, 0 unformatted, 0 unchecked, 0 out of scope, 246 hygiene finding(s) (0 blocking)`.
- `git diff --stat origin/main...HEAD` lists only the task's Owns/escalated files.

### Round 3 (2026-12-15)

Reviewer F1–F3 addressed in `glossary_verify.py` and `tests/test_glossary_verify.py` only.

- **F1 (plain-HTTP bypass in wildcard mode):** `_wiki_fetch_problem` now refuses plain `http` whenever `WIKI_HOST_ALLOW=*` and the host is not a literal loopback name (`_is_loopback_name`, which still fails the later `_internal_host`/`_is_ip_literal` checks in real fetches). This applies to both the initial URL and `_GuardedRedirect` redirect hops, so a vetted public hostname is fetched only through the pinned HTTPS connection. The rule is explicit in `_wiki_fetch_problem`, `_wiki_schemes`, and `_http_json` docstrings: `WIKI_ALLOW_HTTP=1` is a test-only switch for loopback or explicitly allowlisted test hosts, never for a vetted public hostname in wildcard mode. Tests: `test_plain_http_is_refused_in_wildcard_mode_even_with_the_test_switch`, `test_plain_http_redirect_is_refused_in_wildcard_mode`.
- **F2 (proxy env rewriting the pinned request):** `_urlopen` now builds the opener with `urllib.request.ProxyHandler({})`, so `HTTP(S)_PROXY` can never rewrite `req.host` or tunnel before `_WikiHTTPSHandler`/`_PinnedHTTPSConnection` run. Test `test_https_proxy_env_does_not_redirect_the_pinned_connection` sets `HTTPS_PROXY`/`https_proxy` and asserts the connection still goes to the vetted IP on port 443 with SNI and Host set to the wiki hostname.
- **F3 (opener-level coverage):** added `_fake_https_disk` (fake `socket.create_connection` + fake SSL context/socket returning scripted HTTP responses). `test_urlopen_pins_the_vetted_ip_sni_and_host_and_repins_on_redirect` drives `gv._urlopen` end to end through a real `_GuardedRedirect` hop to a second host, asserting the first connection uses the first vetted IP with SNI/Host `wiki.example.org`, and the redirect connection re-vets and uses the second vetted IP with SNI/Host `other.example`. The proxy test uses the same opener-level fixture.

Evidence:

- Targeted: `128 passed in 0.50s` (`tests/test_glossary_verify.py` + `tests/test_wiki_url_guard.py`); the four new round-3 tests pass.
- Full suite (`.venv/bin` first on PATH, single `-q`): `5492 passed in 308.74s (0:05:08)`
- `procoder lint glossary_verify.py tests/test_glossary_verify.py`: `procoder lint: 0 finding(s) (0 blocking)`
- Gate (`.venv/bin` first on PATH): `procoder gate: 2 clean, 0 unformatted, 0 unchecked, 0 out of scope, 111 hygiene finding(s) (0 blocking)`
- `git diff --stat` for round 3 touches only `glossary_verify.py`, `tests/test_glossary_verify.py`, and this task file (the earlier rounds' escalated files remain in the branch diff).

### Round 4 (2026-12-15)

Reviewer R1 addressed in `glossary_verify.py` and `tests/test_glossary_verify.py` only.

- **R1 (proxy disabled in default/allowlist mode):** `_urlopen` now branches on `_wiki_host_policy()[0]`. In wildcard (`WIKI_HOST_ALLOW=*`) mode it builds the opener with `ProxyHandler({})`, `_GuardedRedirect`, and `_WikiHTTPSHandler` so proxy env cannot rewrite the pinned host/tunnel. In default and allowlist mode it builds `build_opener(_GuardedRedirect)`, exactly as origin/main did, keeping urllib's default `ProxyHandler` so a deployment with `HTTPS_PROXY`/`HTTP_PROXY` continues to fetch allowed wiki hosts through its proxy. Docstring states the branch.
- **Wildcard test:** `test_https_proxy_env_does_not_redirect_the_pinned_connection` now also captures the built opener and asserts no active `ProxyHandler` (any `ProxyHandler` has empty `proxies`), while keeping the pinned-IP/SNI/Host assertions with `HTTPS_PROXY` set.
- **Default/allowlist test:** added parametrized `test_default_and_allowlist_modes_keep_the_proxy_handler_and_use_the_proxy` (default allowlist `x.fandom.com` and explicit allowlist `wiki.example.com`): with `HTTP_PROXY`/`HTTPS_PROXY` pointed at a local loopback proxy server and `WIKI_ALLOW_HTTP=1`, it asserts the built opener retains a non-empty `ProxyHandler`, the request goes through the local proxy (absolute-URI GET observed), and the JSON response is returned.

Evidence:

- Targeted: `tests/test_glossary_verify.py tests/test_wiki_url_guard.py tests/test_glossary_audit.py`: `157 passed in 0.71s`; new proxy/opener selection: `6 passed, 85 deselected`.
- Full suite (`.venv/bin` first on PATH, single `-q`): `5576 passed in 338.35s (0:05:38)`
- `procoder lint glossary_verify.py tests/test_glossary_verify.py`: `procoder lint: 0 finding(s) (0 blocking)`
- Gate (`.venv/bin` first on PATH): `procoder gate: 2 clean, 0 unformatted, 0 unchecked, 0 out of scope, 114 hygiene finding(s) (0 blocking)`

### Round 5 (critic K1/I1 + origin/main merge)

- **K1:** verified the already-committed `18f3eb0` proxy scope: `ProxyHandler({})` is used only in `WIKI_HOST_ALLOW=*` mode; default/allowlist mode builds `build_opener(_GuardedRedirect)` with the default proxy handler. Both modes are covered (`test_https_proxy_env_does_not_redirect_the_pinned_connection` and the parametrized default/allowlist local-proxy test).
- **I1:** removed the redundant `_CGNAT_V4` check and constant from `_is_public_ip`; `ipaddress` already reports `100.64.0.0/10` as not global, and the existing `100.64.0.1` wildcard test still passes.
- **Merge:** merged `origin/main`; resolved the `CHANGELOG.md` conflict by keeping the Granite line and re-adding the `glossary_audit.py` line under `## [Unreleased]` → `### Added`.
- Targeted: `239 passed in 0.60s` (`tests/test_glossary_verify.py`, `tests/test_wiki_url_guard.py`, `tests/test_wiki_scope.py`, `tests/test_wiki_scope_real.py`, `tests/test_glossary_audit.py`).
- Full suite (`.venv/bin` first on PATH, single `-q`): `5679 passed in 308.95s (0:05:08)`
- `procoder lint glossary_verify.py tests/test_glossary_verify.py CHANGELOG.md`: `procoder lint: 0 finding(s) (0 blocking)`

### Round 6 (Python 3.10/3.11 SSL context compatibility)

Tests only in `tests/test_glossary_verify.py`: imported `ssl`; `FakeCtx` in `test_a_rebinding_resolver_still_connects_to_the_first_vetted_ip` now exposes `verify_mode = ssl.CERT_REQUIRED` and `check_hostname = True`, and `_FakeSSLContext` now uses `ssl.CERT_REQUIRED` instead of `0` (CERT_NONE) while keeping `check_hostname = True`. That satisfies `http.client.HTTPSConnection.__init__` on Python 3.10/3.11, which reads `context.verify_mode` and `context.check_hostname` (`Lib/http/client.py:1477-1482`) and otherwise raised `AttributeError` / `ValueError`. Verification stays on; production `_PinnedHTTPSConnection` needed no change (it uses a real verifying SSL context with `wrap_socket(server_hostname=self.host)` over `socket.create_connection`, using attributes available on 3.10-3.13). No 3.10/3.11 interpreter was installed locally (only 3.14), so compatibility was checked against the CPython 3.10/3.11 `http/client.py` source.

- Full suite (`.venv/bin` first on PATH, single `-q`): `5696 passed in 306.99s (0:05:06)`
- `procoder lint tests/test_glossary_verify.py`: `procoder lint: 0 finding(s) (0 blocking)`

## Review

23081c1 reviewer @ code-reviewer4: REJECT, verdict file reviews/20261214-glossary-wiki-audit/reviewer-23081c1.json

Checked: HEAD is 23081c1 (matches REVIEW_SHA). Report-only default, `--fix` atomic write plus `.bak`, the two audit rule classes and existing redirect-both-ways tests are present. Result pastes the full suite line `5450 passed in 301.34s (0:05:01)` and gate `8 clean, 3 unformatted, 0 unchecked, 0 out of scope, 210 hygiene finding(s) (0 blocking)`. Outside-Owns edits judged: `wiki_scope.py` and the three updated test files are necessary for the widened scope; `settings_registry.py:215` and `docs/wiki/Reference.md:325` document the `WIKI_HOST_ALLOW` removal and should change with finding S2.

- **S1 [blocker] `glossary_verify.py:814-835` (used by `wiki_scope.py:110` and `glossary_verify.py:797-811,875-904`): the SSRF guard never resolves hostnames, so it does not protect against internal-network targets.** `_internal_host` deliberately checks only `localhost` and literal IPs (no DNS lookup), while `_http_json` later calls `urlopen` which resolves the name. A glossary `wiki` (or `wiki_scope.wiki` / the wiki-test route) of `https://attacker-controlled.example/api.php` whose A/AAAA record points at loopback, RFC1918, link-local/metadata, CGNAT or another non-global address passes `_validate_wiki_url`/`_wiki_url_problem` and is fetched; an attacker-controlled redirect hostname has the same bypass because `_GuardedRedirect.redirect_request` re-runs the same literal-only check on each hop. Even adding a separate resolution check would leave a TOCTOU/rebinding window unless the connection is pinned to the validated address. Resolve every hostname (IPv4 and IPv6, including IPv4-mapped), reject if any resolved address is non-global/private/loopback/link-local/CGNAT/multicast/reserved, and connect to the validated address on every request and redirect hop.
- **S2 [should-fix] `wiki_scope.py:94-115` (with `settings_registry.py:215` and `docs/wiki/Reference.md:325`): `WIKI_HOST_ALLOW` is silently ignored.** An operator who set `WIKI_HOST_ALLOW` to constrain the deployment's wiki hosts now has no host restriction: any public-looking host is accepted by `_validate_wiki_url` for `wiki_scope`, and by `_wiki_url_problem` for explicit `wiki`/redirects. Keep `WIKI_HOST_ALLOW` as an optional allowlist (when non-empty require the host, including every redirect hop, to match; when empty allow any public https `api.php` host), and describe it as optional rather than legacy.
- **S3 [should-fix] `glossary_verify.py:797-811` and `wiki_scope.py:102-115`: non-443 ports and public IP-literal hosts are accepted.** Neither validator inspects `parsed.port`, and `_internal_host` returns public IP literals as allowed (tests pin `https://1.1.1.1/` and `https://[2606:4700::1111]/` as accepted). `https://public.example:8443/api.php` and a public IP literal therefore reach `urlopen` on an arbitrary port and bypass hostname allowlist/DNS policy. Restrict the port to 443 and reject IP-literal hosts for the wiki endpoint (userinfo is already rejected).
- **S4 [should-fix] `glossary_verify.py:1212-1235` (and `parse_allpages` at `:866-868`, `_verify` at `:1621-1668`): an API error on a later allpages page can still verify terms.** If page 1 returns titles plus a continuation and page 2 times out, returns a 5xx, returns `{"error": ...}`, or returns an unexpected shape, `fetch_titles` breaks on the exception or treats the error dict as an empty page, then returns and caches the partial `titles` list; `_verify` proceeds and records terms absent from page 1 as verified/no-match. `parse_allpages` also raises on a non-dict `query`/response instead of treating it as a failed fetch. The new test at `tests/test_glossary_verify.py:626-631` covers only a single-response error, not a mid-pagination error. Treat any error or malformed response as incomplete: do not return/cache partial titles, validate the response shape, and leave the terms unverified.
- **S5 [should-fix] `glossary_audit.py:228`: `--fix` loses the glossary file format.** `common.write_json_atomic(gloss_path, doc)` is called with defaults (no `indent`, `ensure_ascii=True`, no trailing newline), unlike the other glossary writers (`glossary_acquire.py:1161-1163`, pinned by `tests/test_write_json_atomic.py:188-202`). A `--fix` run on any existing pretty-printed glossary rewrites it as one ASCII-escaped line without a POSIX newline and produces a huge diff. Pass `indent=2, ensure_ascii=False, trailing_newline=True`.
- **S6 [should-fix] `glossary_audit.py:64-80,178-183`: cached titles are used without checking the cached wiki or age.** `cached_titles` returns the first show-key cache regardless of its recorded `api` and `fetched_at`; `audit` only uses the cached api when the glossary has no `wiki`. After changing a glossary's `wiki` (or when the cache is expired), `--fix` can remove names that exist on the current wiki or protect names using another wiki's stale titles. Require `doc["api"] == glossary wiki` when both are set and honor `WIKI_TTL` (as `glossary_verify.fetch_titles:1218` does), or mark the audit unevaluated.
- **S7 [nit] `CHANGELOG.md:13`: "page URLs stay refused" is true only for `wiki_scope._validate_wiki_url`, not for the per-show `wiki` field.** `glossary_verify.normalize_api` converts `https://en.wikipedia.org/wiki/Frieren` to `https://en.wikipedia.org/api.php` (`tests/test_glossary_verify.py:572-573`) and the review UI accepts and normalizes `https://yugioh.fandom.com/wiki/Main` (`tests/test_review_glossary_wiki.py:56-64,123-125`). Reword to say page URLs are refused by the `wiki_scope` validator and normalized by the per-show `wiki` field.

84e0c1b reviewer @ code-reviewer4: REJECT, verdict file reviews/20261214-glossary-wiki-audit/reviewer-84e0c1b.json

Checked: HEAD is 84e0c1b (matches REVIEW_SHA). S2 is fixed (`WIKI_HOST_ALLOW` default allowlist, extra entries, `*` opt-in; `_wiki_fetch_problem` enforces it on the initial URL and redirects), S3 is fixed (port 443 only, IP literals refused), S4 is fixed (`parse_allpages` shape checks and all-or-nothing `fetch_titles` with tests), S5 is fixed (`--fix` indent/Unicode/newline), S6 is fixed (cache wiki/TTL checks), and S7 is fixed. For the normal HTTPS path in wildcard mode, `_vet_host` resolves once, checks every IPv4/IPv6/IPv4-mapped answer and returns an address passed to `_PinnedHTTPSConnection`, which connects to that IP with `server_hostname` and the HTTPSConnection host set to the hostname and the default verifying SSL context; redirects re-run `_wiki_fetch_problem` and `_vet_host` per hop. The remaining gaps are F1-F3 below. Result pastes the full suite line `5488 passed in 310.76s (0:05:10)` and gate `13 clean, 0 unformatted, 0 unchecked, 0 out of scope, 246 hygiene finding(s) (0 blocking)`. The diff includes the escalated `wiki_scope.py`, `settings_registry.py`, `docs/wiki/Reference.md` and test files outside the literal Owns list; they are needed for S1-S3, but the only-Owns clause is not literally met.

- **F1 [should-fix] `glossary_verify.py:1006-1045,1066-1090`: pinning is bypassed on the plain-HTTP path when `WIKI_ALLOW_HTTP=1` and `WIKI_HOST_ALLOW=*`.** `_http_json` vets the hostname and sets `_wiki_vetted_ip` for every scheme, but `_WikiHTTPSHandler` only handles HTTPS; `_urlopen` still has urllib's default `HTTPHandler`, which ignores `_wiki_vetted_ip`, resolves the hostname again in `socket.create_connection` and also has no port-443 restriction for http. A hostname that returns a public address to `_resolve_host` and a private/loopback address on the second lookup (DNS rebinding/TOCTOU) is fetched internally. Add a pinned HTTP connection/handler for the allowed scheme or reject plain HTTP when wildcard mode is on (and re-apply to HTTP redirect hops).
- **F2 [should-fix] `glossary_verify.py:1066-1068` (and `_WikiHTTPSHandler` at `:1030-1045`): proxy environment variables still alter the request before the pinned handler.** `build_opener` keeps urllib's default `ProxyHandler`; when `HTTPS_PROXY`/`HTTP_PROXY` is set, `ProxyHandler` rewrites `req.host` to the proxy host and sets `_tunnel_host` before `_WikiHTTPSHandler` runs. In wildcard mode `_PinnedHTTPSConnection` then uses the proxy's port and hostname for SNI and the Host header instead of the wiki hostname (and ignores the tunnel), so the pinned connection does not satisfy the SNI/Host/port guarantee; in default allowlist mode the proxy is still used as in origin/main. Disable proxy handling explicitly (`ProxyHandler({})`) or handle proxies within the pinning policy so the vetted destination is the only connection target.
- **F3 [nit] `tests/test_glossary_verify.py:693-741`: no test drives `_WikiHTTPSHandler`/`_urlopen` end to end.** Tests either stub `_urlopen` or construct `_PinnedHTTPSConnection` directly; a regression where `_WikiHTTPSHandler.https_open` falls back to `super().https_open` in wildcard mode, or where the opener wires the wrong host/port, would stay green. Add an opener-level test with a fake connection/socket asserting the pinned IP, SNI/Host hostname, and redirect re-pinning.

029eb81 reviewer @ code-reviewer4: REJECT, verdict file reviews/20261214-glossary-wiki-audit/reviewer-029eb81.json

Checked: HEAD is 029eb81 (matches REVIEW_SHA). F1/F2/F3 from 84e0c1b are fixed: plain HTTP is refused in wildcard mode (`_wiki_fetch_problem:874-875`), `_urlopen` disables proxy env handlers (`ProxyHandler({})` at `:1089`), and the opener-level test drives `_urlopen` through a redirect with pinned IP/SNI/Host assertions. The HTTPS wildcard path resolves once, vets every IPv4/IPv6/IPv4-mapped answer, pins the connection, re-vets and re-pins redirect hops, rejects non-443 ports and IP literals, and keeps certificate verification on; the default allowlist matches origin/main's fandom/bulbapedia defaults plus `WIKI_HOST_ALLOW` entries and `*` opt-in. Result pastes the full suite line `5492 passed in 308.74s (0:05:08)` and gate results. The merge conflict left both the publish-gate and glossary-audit CHANGELOG entries and the `WIKI_HOST_ALLOW` env row. One default-mode regression remains (R1), and the diff still includes escalated files outside the literal Owns list.

- **R1 [should-fix] `glossary_verify.py:1086-1091`: unconditional `ProxyHandler({})` changes origin/main behavior in default allowlist mode.** Origin/main `_urlopen` built an opener with the default proxy handler, so a deployment with `WIKI_HOST_ALLOW` unset and `HTTPS_PROXY`/`HTTP_PROXY` set fetched allowed hosts through that proxy. The round-3 opener discards proxy env in every mode, so such a deployment now connects directly (and fails if it has no direct egress, or violates an egress policy); the new proxy test only covers wildcard mode. Scope proxy disabling to wildcard mode (or restore the default proxy handler when `_wiki_host_policy()[0]` is false) and add a default-mode proxy test; if disabling proxies globally is intended, it needs explicit lead sign-off because it is not "exactly as before".

029eb81 critic @ critic: REJECT, verdict file reviews/20261214-glossary-wiki-audit/critic-029eb81.json

Checked: REVIEW_SHA 029eb81 and the criteria hash match. The full suite ran on a git-initialised `git archive 029eb81` copy, with `.venv/bin` first on PATH: `5574 passed in 317.77s (0:05:17)`. Without `.git`, 4 repo-hygiene tests fail because they call `git ls-files`.

- **K1 [should-fix] `glossary_verify.py:1089`: `_urlopen` builds `ProxyHandler({})` in every mode, so the default (allowlist) mode no longer honours `HTTPS_PROXY`/`HTTP_PROXY`.** Probe, with `HTTPS_PROXY` set: origin/main's opener had an active ProxyHandler; HEAD's has none. A deployment that reaches the wiki through a proxy silently loses wiki verification, and the brief requires the default mode to behave exactly as origin/main. This is the same finding as code-reviewer4's R1, reached independently. Fix: add `ProxyHandler({})` only in `WIKI_HOST_ALLOW=*` mode, and test both modes with the proxy env set.
- [info] I1 `glossary_verify.py:920`: the `_CGNAT_V4` check is redundant (`ipaddress` already reports 100.64.0.0/10 as not global), so removing it changes nothing and no test can catch it. Harmless.
- **The SSRF guard otherwise holds.** In wildcard mode each hop resolves the host once and connects to the vetted IP: I found no second resolution. Plain HTTP is refused, only port 443 is allowed, and IP literals are refused, including legacy and IPv6 forms. Redirects are re-vetted.
- Mutations, each against 318 targeted tests (base 318 passed):

  | Mutation                                       | Result                        |
  | ---------------------------------------------- | ----------------------------- |
  | unpinned connect                               | 3 failed                      |
  | ProxyHandler dropped                           | 1 failed                      |
  | wildcard HTTP rule off                         | 2 failed                      |
  | redirect not vetted, plus https fallback       | 2 failed                      |
  | only the first address checked                 | 1 failed                      |
  | redirect guard swapped for `_wiki_url_problem` | 2 failed                      |
  | CGNAT check removed                            | survives (equivalent, see I1) |

7677dab critic @ critic: PASS, verdict file reviews/20261214-glossary-wiki-audit/critic-7677dab.json

**Checks:**

- HEAD is 7677dab, matching REVIEW_SHA. The criteria hash is ddf56cef…
- 7677dab is one commit on ae2bd20. Its tree equals 2c27818 except for the one scrubbed line in the task file. Against 029eb81 (my last full review), the guard code changed only in two places: `_urlopen` and the removed CGNAT check.
- History: the only trailer is the SaxxyToo noreply Co-authored-by. Scanning `git log -p` for local paths finds nothing. The only addresses are the two noreply ones, plus test userinfo URLs.
- Main's side was kept. Of the touched files, main changed only CHANGELOG.md, docs/wiki/Reference.md and settings_registry.py since the branch point. In each, the branch rewrites only the `WIKI_HOST_ALLOW` row.
- CHANGELOG `[Unreleased]` › Added has the Granite line, then the one glossary_audit line.
- Full suite on a git-initialised 7677dab snapshot, `.venv/bin` first on PATH: `5679 passed in 304.30s (0:05:04)`. This matches the pasted line.

**Prior findings:**

- R1 (reviewer 029eb81) and K1 (critic 029eb81): fixed. `ProxyHandler({})` and the pinned handler are built only in `WIKI_HOST_ALLOW=*` mode. The default and allowlist modes build `build_opener(_GuardedRedirect)`, byte-identical to origin/main's opener. Tests cover both modes.
- I1 (critic 029eb81): fixed. The redundant CGNAT check is removed.

**Mutations** (320 targeted tests, all passing on the unmutated copy):

| Mutation                                               | Result                        |
| ------------------------------------------------------ | ----------------------------- |
| Proxy condition flipped                                | 4 failed                      |
| `ProxyHandler({})` in default mode too                 | 2 failed                      |
| `ProxyHandler` dropped in wildcard mode                | 1 failed                      |
| Default mode uses the round-3 proxy-free pinned opener | 2 failed                      |
| Unpinned connect                                       | 3 failed                      |
| Only the first resolved address vetted                 | 1 failed                      |
| `_is_public_ip` always true                            | 15 failed                     |
| Redirect not re-vetted                                 | 1 failed                      |
| Plain http allowed in wildcard mode                    | 2 failed                      |
| Port check off                                         | 2 failed                      |
| Userinfo allowed                                       | 5 failed                      |
| Allowlist off                                          | 5 failed                      |
| Scheme gate off                                        | 10 failed                     |
| `is_link_local` dropped                                | survives (equivalent, see I1) |

**New findings:**

- N1 nit, `CHANGELOG.md:180`: the `WIKI_HOST_ALLOW` row in the released 0.3.0 optional-flags table now says `*` allows any public host. 0.3.0 had no such mode, and that table has not been edited since 0.3.0 shipped. The `[Unreleased]` line already documents `*`.
- N2 nit, the round-5 Result: it pastes the full-suite line and a `procoder lint` line, but no `procoder check` gate line for the final tree.
- I1 info, `glossary_verify.py:925`: `is_link_local` is redundant with `is_global`, which is already False for 169.254.169.254 and fe80::1.
- I2 info, `tests/test_glossary_verify.py:952`: the default-mode proxy test uses a real 127.0.0.1 listener instead of a stub. It never leaves the host.

7677dab reviewer @ code-reviewer4: PASS, verdict file reviews/20261214-glossary-wiki-audit/reviewer-7677dab.json

Checked: HEAD is 7677dab4e3ab14a55b4ede494eccf59fdc7268fc (matches REVIEW_SHA), one squashed commit on origin/main ae2bd20; criteria hash matches `ddf56cefad89faaf5089c640a6b958af66a89c1508b8d051c9890c2de7f029a7`. K1/R1 is fixed: `_urlopen` builds `ProxyHandler({})` + `_GuardedRedirect` + `_WikiHTTPSHandler` only when `WIKI_HOST_ALLOW=*`; default and allowlist modes keep `build_opener(_GuardedRedirect)` with urllib's normal proxy handler. Tests cover both modes (`test_https_proxy_env_does_not_redirect_the_pinned_connection` and the parametrized default/allowlist local-proxy test); I ran `tests/test_glossary_verify.py` -> `91 passed`, including `5 passed` for proxy/pinning, and flipping the condition fails the proxy tests. SSRF guards still hold: allowlist/default, https-only outside the test switch, port 443, no userinfo/IP literals/internal hosts, wildcard DNS resolution vetting every address, pinned IP connection with SNI/Host/cert verification, and redirect re-vetting. The merge keeps main's Granite CHANGELOG line plus the one glossary_audit line under `[Unreleased]` › Added; diff lists only the 14 expected Owns/escalated files. History is one commit with noreply author/committer and only the SaxxyToo noreply Co-authored-by trailer; no personal data or local paths found in `git log -p` or the scrubbed task file.

- **N1 — CHANGELOG.md:180 (nit):** the released 0.3.0 optional-flags table's `WIKI_HOST_ALLOW` row was edited to document `*`, a mode 0.3.0 did not have; keep the historical row as shipped (the `[Unreleased]` line already documents `*`).
- **N2 — .procoder/todo/20261214-glossary-wiki-audit.md:133 (nit):** Round 5's Result has the full-suite and lint lines but no `procoder check` gate line for the final merged tree; the earlier gate line is from Round 4. Paste the final gate line before closing.

13c9de1 critic @ critic: PASS, verdict file reviews/20261214-glossary-wiki-audit/critic-13c9de1.json

**Checks:**

- HEAD is 13c9de1, matching REVIEW_SHA. It is a merge of 7677dab and a988174. The criteria hash is unchanged (ddf56cef…).
- The diff from a988174 to 13c9de1 equals the diff from ae2bd20 to 7677dab line for line, so none of our code changed.
- Every file main changed is byte-identical to a988174 except CHANGELOG.md. Its `[Unreleased]` › Added has three lines: env record, Granite, glossary_audit. The glossary_audit line appears once.
- The merge commit has no trailer. The only trailer on the branch is still the SaxxyToo noreply credit. The merge adds no local paths of ours.
- Full suite on a git-initialised 13c9de1 snapshot, `.venv/bin` first on PATH: `5696 passed in 309.57s (0:05:09)`.

**Prior findings (critic 7677dab):** N1 (the 0.3.0 table row, now `CHANGELOG.md:181`), N2, I1 and I2 all still stand, unchanged. None blocks.

**New finding:**

- I3 info: main's closed env-record task file, brought in by this merge, has absolute local verdict-file paths from the close trail (`.procoder/todo/20261215-bakeoff-env-record.md:41-42`). Those lines are already on main.

13c9de1 reviewer @ code-reviewer4: PASS, verdict file reviews/20261214-glossary-wiki-audit/reviewer-13c9de1.json

Narrow merge re-check: `git diff 7677dab..13c9de1` contains only main's env-record changes (`.procoder/todo/20261215-bakeoff-env-record.md`, CHANGELOG, asr-bakeoff README/tests/tool); our branch code, tests, settings, wiki_scope and reference docs are untouched. CHANGELOG `[Unreleased]` › Added has the env-record, Granite, and single glossary_audit line (line 15, no duplicate). The merge commit adds no trailer or local paths; the only branch trailer remains SaxxyToo's noreply Co-authored-by. Full suite on the merged tree with `.venv/bin` first on PATH: `5696 passed in 309.90s (0:05:09)`. Prior nits N1/N2 remain unchanged and non-blocking.

228d6f4 reviewer @ code-reviewer4: PASS, verdict file reviews/20261214-glossary-wiki-audit/reviewer-228d6f4.json

Narrow SSL-context re-check: `git diff 13c9de1..228d6f4` touches only `tests/test_glossary_verify.py` and this task file. The tests now give `FakeCtx` and `_FakeSSLContext` `verify_mode = ssl.CERT_REQUIRED` and `check_hostname = True`; no production code or security setting changed, and grep finds no `CERT_NONE` or `check_hostname = False` in `glossary_verify.py`, `wiki_scope.py` or `glossary_audit.py`. The three tests remain meaningful with their pinned-IP/SNI/Host assertions intact. Full suite with `.venv/bin` first on PATH: `5696 passed in 307.86s (0:05:07)`. Prior nits N1/N2 unchanged and non-blocking.
