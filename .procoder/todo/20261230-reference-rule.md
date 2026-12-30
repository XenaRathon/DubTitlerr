# feat: send a line to repair when a glossary name is in its reference but not in the line

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: repair.py, tools/name_accuracy.py, tests/test_repair_reference_name.py, tests/test_name_accuracy.py, tests/test_merge_pass_runtime_env.py, docs/AGENT-GUIDE.md, docs/wiki/Reference.md, docs/wiki/Why-It-Works-This-Way.md, changelog.d/repair-reference-name.md
Review: full
Route: none

## Description

GitHub issue #459. Checkout /home/xena/work/dubtitlerr/DubTitlerr-refrule, branch feat/reference-name-rule. Add a second way to become a repair target: a glossary name is in the line's overlapping reference cues, is not in the line, and a token of the line is similar to a token of the name (difflib ratio >= 0.5). Build the variant that was measured. Production uses the reference as it is; the name measurement tool passes cues shifted by the stated reference offset. The tool must fail loudly when the word list is missing. No transcript text or library names in the repo.

## Acceptance criteria

- [ ] A line with high confidence whose reference has a glossary name, spelled similarly in the line, is sent to repair; a test fails without the change.
- [ ] Not selected: ratio under 0.5, name already or partly present, name made only of ordinary words, name only in a caption label, high no_speech_prob, bad source window, word list missing (logged).
- [ ] The name measurement tool selects with the production function, applies the reference offset to it, and stops when the word list is missing unless told otherwise.
- [ ] A replay of the five measured sources selects the same extra lines as the measurement, with no new model call.
- [ ] Docs and a changelog fragment describe the rule.

## Evidence
