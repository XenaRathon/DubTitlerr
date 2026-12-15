# fix(tests): mux tests stop reading the host's real free disk space (#125)

Status: open
Created: 2026-12-15
Type: code
Assigned: coder (code-coder2)
Reason: tests/test_mux.py::test_process_remuxes_a_file_that_already_has_a_dubtitles_track returned 'skip-no-room' when the host's /tmp tmpfs was briefly full, and that blocked a close. The free-space floor (MUX_BACKUP_MIN_FREE_PCT, default 10) reads the real filesystem under tmp_path.
Issue: XenaRathon/DubTitlerr#125
Owns: tests/test_mux.py, tests/conftest.py (only if a shared fixture is the cleanest fit), any other tests/ file that exercises the free-space floor (list each one in the Result), .procoder/todo/20261215-mux-tests-real-disk.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-mux-disk, branch `fix/mux-tests-real-disk`, from origin/main 6b0efef

## Description

1. Find every test that reaches mux's free-space check (grep for the floor function and `disk_usage`/`statvfs`), and cite each one by file:line.
2. Tests that aren't about the floor get a stubbed free-space reading that is always ample, through an autouse fixture or the narrowest seam. No production change, unless the seam doesn't exist; if so, stop and escalate.
3. Tests that are about the floor set the free space explicitly, both above and below the limit, so they never depend on the host.
4. **Proof:** the fix must fail without it. Simulate a near-full disk by patching the real `shutil.disk_usage`, or whatever the code calls, to report 5% free. On origin/main the named test fails; with the fix, the whole mux suite passes.
5. Run the full suite with .venv/bin first on PATH (paste the summary line exactly) and procoder check. Commit on the branch, and don't push.

## Acceptance criteria

- [ ] No mux test outside the floor's own tests depends on the host's free space; floor tests set it explicitly (file:line list).
- [ ] With the real disk reported at 5% free, origin/main fails the named test and the branch passes the mux suite (both outputs pasted).
- [ ] Full-suite summary line and gate pasted exactly; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
