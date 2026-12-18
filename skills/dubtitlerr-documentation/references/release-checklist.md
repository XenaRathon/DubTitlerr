# Release checklist — DubTitlerr documentation

Run top to bottom on every release. Steps marked **[maintainer]** wait for the
maintainer; the rest is agent work. The maintainer approves the tag; finishing
this list first makes that approval a formality.

1. **CHANGELOG.md and release metadata** — add the new section at the top,
   format `## X.Y.Z - YYYY-MM-DD` (this heading is what the site's whats-new
   page and the drift checker anchor to). Set `pyproject.toml`'s `version`
   (and `uv.lock`'s project version) to `X.Y.Z`, and keep
   `.github/ISSUE_TEMPLATE/*.yml` version examples generic or current.
2. **Update `references/canonical-facts.md` first** — bump the stamp
   (version + date), then edit every row the release changed, plus any
   new fact worth carrying. This file is the source the other surfaces are
   checked against.
3. **README.md** — set the quickstart pin `DUBTITLERR_TAG=vX.Y.Z`; rewrite
   "What's new in X.Y.Z" (three to four bullets: new opt-in switches, behavior
   changes, upgrade notes; link the changelog section); update the Status
   example tag if it names one. The README Quickstart is the source copied to
   the site.
4. **`docs/wiki/Home.md`** — update the "What's new" section, the Requirements
   tag example (`vX.Y.Z`), and any roadmap deltas. Then **sync to the live
   GitHub wiki**: the `docs/wiki/` copies are the working source, but the live
   wiki is what users read. Both must match (the drift checker can compare when
   given `--wiki`).
5. **AGENTS.md and its copies** — if `AGENTS.md` changed, regenerate every
   per-editor copy and `skills/procoder/SKILL.md` from it with `procoder agents`
   (the copies are `.agents/rules/procoder.md`, `.clinerules/procoder.md`,
   `.cursor/rules/procoder.mdc`, `.github/copilot-instructions.md`,
   `.kilo/rules/procoder.md`, `.kilocode/rules/procoder.md`,
   `.kiro/steering/procoder.md`, `.qoder/rules/procoder.md`,
   `.roo/rules/procoder.md`, `.windsurf/rules/procoder.md` and
   `skills/procoder/SKILL.md`); they are generated output.
6. **Site repo (`dubtitlerr.com`)** —
   - `src/content/docs/docs/getting-started.md`: new pin;
   - `src/content/docs/docs/whats-new.md`: expanded summary for the release,
     naming the release, with its changelog-section anchor;
   - `src/pages/index.astro`: the `install` const (must stay byte-identical to
     the README quickstart), the news cards, and the changelog/upgrade link
     constants;
   - site `AGENTS.md`: the "latest released tag (`vX.Y.Z` at the time of
     writing)" line.
7. **Run the drift checker and fix everything it finds.** Treat warnings as
   blockers even though the tool exits 0 without `--strict`, except notices
   the checker marks as sunset-dated:

   ```sh
   python3 scripts/check_docs_drift.py \
     --app /path/to/DubTitlerr --site /path/to/dubtitlerr.com \
     --version X.Y.Z \
     --subtitles /path/to/DubTitlerr-subtitles \
     --wiki /path/to/DubTitlerr.wiki   # optional clone of the live wiki
   ```

   Done when it exits 0 and prints "OK: no drift found."

8. **Audit Contract changes before tagging.** Read the folded
   `### Contract changes` section at the top of the new release section against
   `git diff <last tag>..HEAD` for `settings_registry.py`, `common.py` version
   constants and stamp names, webhook routes and Dockerfiles. Every item in
   that list that changed since the last tag is listed there; a release without
   the section is not tagged. Done when every changed item is covered (and
   `- None.` appears only when none changed).

9. **Verify anchors.** Every `#anchor` another surface points at
   (`Reference#publish-gate`, `CHANGELOG.md#XYZ---date`, in-page `#asr-backend`
   links) resolves in the changed files. Done when each one lands on a heading.
10. **[maintainer] Cut the tag and publish the release.** The release body is
    the new CHANGELOG section, pasted verbatim.
11. **Sunset review.** Walk the sunset-dated notices table in
    `references/canonical-facts.md`; keep or remove each notice per its rule.
    Remove a notice from every telling at once (README, site whats-new, site
    getting-started, wiki Home), then re-run the checker.

## Known-telling inventory (what must move together)

| Text                                              | Tellings                                                                                                                  | Rule                                                                |
| ------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------- |
| Quickstart block (4 lines incl. `# edit .env: …`) | README (source), site getting-started, homepage `install` const                                                           | byte-identical; README is the source (checker enforces)             |
| 0.3.0 upgrade caution                             | README (full), site whats-new (full), site getting-started (condensed), wiki Home (condensed)                             | facts identical; checker watches presence as a sunset-dated warning |
| Release summary                                   | CHANGELOG (full), README (3-4 bullets), wiki Home (2 lines), site whats-new (expanded), release body (verbatim CHANGELOG) | CHANGELOG is the source; shrink outward                             |
| Agent notes                                       | AGENTS.md and every per-editor copy, `skills/procoder/SKILL.md`                                                           | verbatim copies; regenerate with `procoder agents`                  |
| Wiki pages                                        | `docs/wiki/*.md`, live wiki                                                                                               | copies in both directions; sync after every edit                    |
