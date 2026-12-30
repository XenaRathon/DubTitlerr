# fix(repair): repair can write a wrong name form over an already wrong word

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer)
Owns: the repair code and its tests, changelog.d/, .procoder/todo/
Review: single
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-b482, branch fix/repair-name-form. Issue #482: repair replaced a misheard word with a different wrong spelling of a name, not the right one. Seen cases are in /home/xena/work/dubtitlerr/.team/notes/holdout-names/misses.md (private: put none of its episode text in code, tests or this file; use invented names). Find the root cause and fix it with a deterministic rule where one can decide. A fix must not block correct name repairs or ever overwrite a correct name. No model calls. Do not push.

## Acceptance criteria

- [ ] A test with invented names fails before the fix and passes after: a misheard word is never replaced by a spelling that is not a known name form.
- [ ] A test shows a correct name repair still applies.
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence
