# feat: one-time feedback prompt after updating to 0.6.0+ (#146)

Status: closed 2026-12-30
Created: 2026-12-29
Type: code
Review: single
Route: none
Assigned: coder (dubtitlerr-coder4)
reviewer: (dubtitlerr-reviewer)
Reason: #146 is scheduled for 0.6.0.
Owns: feedback_prompt.py, mux.py, review_server.py, settings_registry.py, Dockerfile.builder, web/src/lib/FeedbackCard.svelte, web/src/App.svelte, web/tests/, tests/, .github/ISSUE_TEMPLATE/feedback.yml, changelog.d/, docs/wiki/, this file

## Description

GitHub issue #146. After an update to 0.6.0 or later, the review page asks once per minor version what works, what does not and what is wanted. The answer is a prefilled GitHub issue link the user opens and files under their own account. The app holds no GitHub token and makes no external request. Only an install that has processed an episode on that minor version sees the card. "Not now" asks again at the next minor version, "Don't ask again" is permanent, and `FEEDBACK_PROMPT` turns the prompt off.

The unmerged branch feat/split-editor-page also edits web/src/App.svelte, so the change there stays small.

## Acceptance criteria

- [x] The card is hidden below 0.6.0, on an install with no episode processed on the running minor version, and when `FEEDBACK_PROMPT` is off.
- [x] "Not now" and opening the feedback link hide the card until the next minor version; "Don't ask again" hides it for good.
- [x] The link opens the feedback issue form with only the version prefilled, and nothing leaves the app before the user clicks.
- [x] The issue form `feedback.yml` has the fields from #146 and the `feedback` label.
- [x] `procoder check`, the Python tests and the web checks pass.

## Evidence

<!-- close-gate:begin sha256=7c51492d4083d9c87a272ec2619df0c2ca22cc03939d668a514b540cade58760 -->

Head: 50ce13bfc9d35bd3db99f92402e40e270b429dce
Criteria sha256: c41d61e6ba3f7a5fb9114d1b17cde648d3a6d904bdcc7d2345fbf857c25a56ff

- reviewer: dubtitlerr-reviewer; review_sha 50ce13bfc9d35bd3db99f92402e40e270b429dce; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-feedback-prompt/reviewer-50ce13b.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52669057491/job/162995602059 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52669057491/job/162995602503 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52669057491/job/162995602507 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/162995868727                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52669060315/job/162995604494 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52669060393/job/162995604928 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52669060393/job/162995605215 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52669060393/job/162995605262 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52669060393/job/162995605222 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52669060393/job/162995605421 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52669060393/job/162995605406 |

<!-- close-gate:end -->

## Result

#146 is built on `feat/feedback-prompt`: all five criteria hold in the tests below, the gate passes, nothing is pushed. One thing is needed before release: the `feedback` label does not exist in the repo (first escalation).

### What changed

- `feedback_prompt.py` (new): who sees the card, "later"/"never", the version-only issue link; an unrecognised `FEEDBACK_PROMPT` value is logged and treated as on.
- `mux.py`: records the processed minor version after a sidecar or mux delivery.
- `review_server.py`: admin-only `GET`/`POST /api/feedback`.
- `settings_registry.py`: `FEEDBACK_PROMPT` (bool, default on, restart).
- `Dockerfile.builder`: ships `feedback_prompt.py` and `pyproject.toml` (the version source).
- `web/src/lib/FeedbackCard.svelte` (new), `web/src/App.svelte` (two lines): the card on the inbox, admins only.
- `.github/ISSUE_TEMPLATE/feedback.yml` (new): the form.
- `tests/test_feedback_prompt.py`, `web/tests/browser/feedback.spec.ts` (new), `tests/test_settings_registry.py`: tests.
- `docs/wiki/Reference.md`, `changelog.d/feedback-prompt.md`: setting, routes, contract changes.

### Evidence

Per criterion (verified, tests in `tests/test_feedback_prompt.py` unless named):

1. Hidden below 0.6.0, with nothing processed, or switched off: `test_the_card_starts_at_0_6_0`, `test_an_install_with_nothing_processed_does_not_see_the_card`, `test_an_episode_processed_by_an_earlier_minor_does_not_count`, `test_the_setting_turns_the_prompt_off`. A value saved in Settings reaches the server as `1`/`0` through `container_run.sh:33` (`settings_registry.to_env`).
2. "Not now", opening the link, "Don't ask again": `test_not_now_hides_the_card_until_the_next_minor`, `test_dont_ask_again_outlives_later_versions_and_a_later_not_now`, and `feedback.spec.ts`.
3. Version-only link, no outside request before the click: `test_the_link_prefills_the_version_and_nothing_else`, and `feedback.spec.ts`.
4. Form fields and label in the file: `test_the_issue_form_has_the_field_the_link_prefills_and_the_label`.
5. Checks, with `.venv` active and `PYTEST_XDIST_AUTO_NUM_WORKERS=8`:
   - `python -m pytest`: 8473 passed, 1 skipped.
   - `ruff check .`: all checks passed.
   - `web/`: `npm run format:check`, `check` (0 errors, 0 warnings), `test` (132 passed), `build`, `test:browser` (326 passed).
   - `procoder check`: exit 0, 11 clean, 0 unformatted, 0 blocking.

A first pytest run without the venv active had 3 `test_publish_backfill_*` failures: the publish script's `python3` had no `pysubs2`. They passed in the activated run.

The new test for the logged bad value was seen failing before its fix. Whether the other tests were seen failing before the work was parked is unverified. The image build is unverified (not run).

### Escalations

- **Label:** `gh label list` shows no `feedback` label. GitHub drops a form label that does not exist, so someone needs to create it: `gh label create feedback`.
- **Outside `Owns:`:** the file map in `docs/AGENT-GUIDE.md` has no `feedback_prompt.py` entry.
- **UI copy** (#146 asks for a review): "How is DubTitlerr working for you?" / "The form opens on GitHub with only your version filled in. Nothing is sent until you submit it there." / "Open the feedback form", "Not now", "Don’t ask again".
- **Not built:** #146's optional headless log line (an open question there, not a criterion).
- **Differs from #146's proposal:** state is two JSON files in the config volume (`feedback_processed.json` from the builder, `feedback_prompt.json` from the review server), not a record in the settings store, so each file has one writing process.
