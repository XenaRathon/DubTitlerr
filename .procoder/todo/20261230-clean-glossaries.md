# feat(glossary): clean ordinary words out of shared glossaries

Status: closed 2026-12-30
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer)
Owns: glossary share/clean code and tools, the shipped glossary directory, tests/, changelog.d/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-b230, branch feat/clean-shared-glossaries. GitHub issue #230: apply the share-copy rules to every shipped/published glossary and to contributions; list removed entries in the Result; keep verified and curated names; include sound effects in initial_prompt (for example Bang, Fwoosh, Blam) if the rules cover them, else report it. Note any change to initial_prompt's effect on stored words. Do not edit repair.py, generate.py, merge_pass.sh or tools/export_subtitles.py.

## Acceptance criteria

- [x] Every shipped glossary is cleaned and the removed entries are listed; verified and curated names are kept (tested).
- [x] Contributions are cleaned by the same rule before publishing; `procoder check` has no blocking finding.

## Evidence

<!-- close-gate:begin sha256=a4fcdad61970d497181e68d1b8c5a2c60345c3affd6301d817db0d3592123f94 -->

Head: 5fd0f025898c510d9d7a9ae5abe03a7ded33f36a
Criteria sha256: 02121b91232e4a7dec5d2011cf9c45b8baaebce5bee6e81be8c779f09f76ece3

- reviewer: dubtitlerr-reviewer; review_sha 5fd0f025898c510d9d7a9ae5abe03a7ded33f36a; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-clean-glossaries/reviewer-5fd0f02.json; findings: 0 blocker, 0 should-fix, 0 nit, 2 info
- critic: dubtitlerr-critic; review_sha 5fd0f025898c510d9d7a9ae5abe03a7ded33f36a; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-clean-glossaries/critic-5fd0f02.json; findings: 0 blocker, 0 should-fix, 2 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52784891645/job/163382974028 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52784891645/job/163382973490 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52784891645/job/163382974181 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/163383226826                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52784896619/job/163382979242 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52784896619/job/163382979255 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52784896619/job/163382978541 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52784896619/job/163382979131 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52784896619/job/163382979227 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52784896619/job/163382978885 |

<!-- close-gate:end -->

## Result

The cleaner is built and committed. The 15 shipped glossaries need no removals under the share-copy rules. The published `DubTitlerr-glossaries` repo (outside `Owns:`) has 356 entries to remove in 5 files; nothing there was changed. Not pushed.

### What changed

- `community_glossary.py`: one rule (`_split_ordinary`) now serves `share_copy` and the new `clean_glossary`, which removes names and their `exact_only` marks and keeps every other key.
- `tools/clean_glossaries.py`: lists removals by default, `--write` applies them, `--share-to DIR` writes a contribution's share copy; exits 2 without a word list.
- `tests/test_clean_glossaries.py`: tests for the rule, the tool, and the shipped files.
- `changelog.d/clean-shared-glossaries.md`: the changelog entry.

Commits: `6835f680`, `2b0c696e`.

### Evidence

This host has no `/usr/share/dict`; the runs below used Debian's `wamerican` list through `WORDLIST_PATH`. On the 228-word fallback the share copy finds nothing, which is why the tool refuses it.

- **Criterion 1, shipped files (verified):** `python -m tools.clean_glossaries glossaries` gave `15 file(s), 0 name(s) to remove, 0 failed`. 14 files are `_curated`; every ordinary word in `One Pace.json` is `verified`. The removed list for shipped glossaries is therefore empty.
- **Criterion 1, kept names (verified):** `test_shipped_verified_and_curated_names_survive_even_if_every_word_were_ordinary` failed when the `_curated` exemption was removed by hand, and passes with it.
- **Criterion 2 (verified, with the limit in escalation 3):** `share_copy` and the cleaner share one rule (`test_clean_removes_the_same_names_the_share_copy_drops`, `test_share_to_writes_the_cleaned_contribution_and_keeps_the_local_file`).
- **TDD:** the new tests failed first with `cannot import name 'clean_glossaries'`.
- **Tests:** `pytest -n auto` with `.venv/bin` on `PATH`: `8730 passed, 2 skipped`.
- **Gate:** `procoder check` on the staged change of `6835f680`: `0 blocking`, 27 hygiene findings. The later run said `no changed files`, so it did not check the test-only commit `2b0c696e`; that one is covered by the full suite above and `ruff check`.
- **Environment:** the gate needs `.venv/bin` on `PATH`. Under the system Python 3.14 pytest, `test_deeply_nested_json_raises_value_error_not_recursion_error` fails; it passes in the 3.13 project venv. This change does not touch the code it tests (`_load_shared_json`).

### Sound effects and `initial_prompt`

- The share-copy rules do not touch `initial_prompt`; it is copied as is, and no prompt was changed.
- `Fwoosh` and `Blam` are in neither glossary directory (word grep). `Bang` is only in the published Digimon `names`, where the rule removes it (verified by the run below).
- **Sound effects in prompts (verified by reading):** I read the `initial_prompt` of all 15 shipped and all 5 other published glossaries; none holds a sound effect. A deployment's live glossary can differ from both repos, and it was not inspected, so the examples Bang, Fwoosh and Blam may come from one.
- **Stored words, names:** removing names never changes the prompt: `prompt_for` (`glossary.py:331-345`) uses only `initial_prompt` or the show name.
- **Stored words, `initial_prompt` edits (verified by reading, not run):** an edit does not by itself queue any episode, because `common.stale_tiers` (`common.py:1057`) does not look at the prompt. Words recorded under the old prompt then count as unusable (`read_words`, `common.py:529`, against `decoder_identity`, `generate.py:241-259`). So the next time such an episode is stale for another reason (a `TEXT_VERSION` bump, a mode switch), it is transcribed again instead of replayed (`_tier_for_file`, `generate.py:1515`); a held, unstamped sidecar stays held. `tools/reapply_glossary.py:204` reports it as `transcribe`. Words with no stored prompt are still replayed (`read_words` treats the field as unknown), while `reapply_glossary` reports them as `transcribe` (`glossary.py:364`).

### Ordinary words kept in shipped glossaries because the file is curated (not `verified`)

- Cyberpunk Edgerunners: Kiwi, Trauma
- Frieren: Fern, Stark, Aura, demon
- My Hero Academia Vigilantes: Quirk, vigilante
- Serial Experiments Lain: Lain, Wired, Knights, protocol
- Trigun Stampede: Stampede, Knives, Plant
- Trigun: Stampede, Knives, Legato, Plant

### Escalations

1. **Apply to the published repo.** `WORDLIST_PATH=<list> python -m tools.clean_glossaries --write <DubTitlerr-glossaries checkout>`, then `python3 scripts/build_index.py` there. Review point 2 first.
2. **The rule would remove real names there.** For example `Matt` (a main Digimon character), `Server`, `Sunny` and `Obelisk`. Several removed words also appear in their file's `initial_prompt`. Recommendation: add the real names to each file's `verified` before applying.
3. **Contributions are not enforced automatically.** `share_copy` has no caller in the app, and pull requests to `DubTitlerr-glossaries` do not run this rule. Run the cleaner on the contributor's full local file: a share copy has no `verified` or `_curated`, so cleaning it again would remove protected names.
4. **Published repo checker (by reading `scripts/check_glossaries.py`):** `exact_only` is not in its `KNOWN_KEYS`, so a share copy that carries marks would be rejected there.
5. **Docs outside `Owns:`:** `docs/AGENT-GUIDE.md` has no row for `tools/clean_glossaries.py`.

### Published removals (dry run, 356 names)

- Chainsmoker Cat (2026) {tvdb-473423}.json: 10 removed: Angel, Boss, Chief, Demon, Dragon, Easygoing, Fairy, Fortune, Major, Toilet
- Digimon Digital Monsters (1999) {tvdb-72241}.json: 239 removed: Server, Matt, Chosen, Evolution, Mode, Ones, Tower, Adult, Adventure, Allergy, Analyzer, Angel, Aqua, Armor, Arranger, Arrow, August, Baby, Bandage, Bang, Beast, Beginnings, Bind, Blade, Blast, Blaster, Blaze, Bloody, Bomb, Bomber, Bone, Boomerang, Borscht, Breath, Brothers, Bullet, Buster, Cannon, Center, Children, Chrome, Clash, Claw, Cola, Composer, Continent, Coral, Cosmic, Counterattack, Courage, Crack, Crest, Crests, Curse, Dark, Darts, Deadly, Demon, Desperado, Destroyer, Devil, Digital, Dragon, Drill, Dual, Dust, East, Electric, Evil, Extreme, Fairy, Faithfulness, Fate, Fighter, File, Finish, Fire, Fishes, Fist, Flame, Flower, Force, Formation, French, Friendship, Gaze, Glide, Gold, Grandfather, Grandma, Grandpa, Hammer, Harmonious, Holy, Homing, Hone, Horn, Humanoid, Impulse, Infinity, Insect, Internet, Island, Japan, Javelin, Jewelry, Jihad, Jump, Justice, Kick, Killer, Kindness, Knowledge, Knuckle, Laser, Levels, Lightning, Lovely, Machine, Mama, Mammon, Marching, Masters, Megaton, Merry, Metal, Meteor, Milk, Miracles, Miss, Mist, Mountain, Mutant, Nail, Nightmare, Noel, North, Oxygen, Palace, Papa, Perfect, Plug, Points, Poison, Positron, Press, Professor, Pump, Punch, Purity, Raid, Rain, Rainbow, Reef, Ring, Rings, Rocket, Ruling, Rush, Sacred, Samurai, Savers, Scissor, Scream, Seed, Seeds, Serenade, Shadow, Shell, Shock, Shot, Shower, Sickle, Sight, Silence, Silver, Sincerity, Slash, Smash, Smiles, Smiley, Soldiers, Sonic, Spark, Spider, Spiking, Spin, Spiral, Spirals, Spirit, Spirits, Squall, Star, Steel, Stinger, Stone, Stones, Stream, Style, Supreme, Sword, Syndrome, Synthetic, Tags, Thread, Thunder, Tone, Tornado, Towers, Town, Travels, Ultimate, Universe, Vaccine, Virus, Wave, Welcome, West, Wild, Wing, Wings, World, Zero, Army, Beam, Earth, Elementary, Empire, Fishing, Freezing, Genocide, Ghosts, Hyper, Level, Loneliness, Region, Sector, Strike, Twinkle
- MARRIAGETOXIN (2026) {tvdb-468734}.json: 70 removed: Agency, Animal, Anyway, Avian, Beast, Bird, Blood, Burst, Clan, Club, Constrictor, Control, Corporal, Critters, Dark, Date, Detective, Devil, Dose, Else, Explosion, Families, Flame, Garden, Giant, Grandma, Hamster, Heart, Human, Hunt, Hunter, Increment, Iron, Kingdom, Knight, Major, Masters, Mind, Mission, Modified, Muscle, Needle, Offering, Operation, Poison, Quality, Ropes, Roulette, Servant, Silent, Soul, Sound, Spear, Step, Strike, Tiger, Together, Toxin, Triple, Ultra, Unleashed, Vision, Water, Weasel, Wedding, White, Wolf, Charm, Like, School
- One Piece (1999) {tvdb-81797}.json: 3 removed: Checkup, Sovereignty, Sunny
- Yu-Gi-Oh! Duel Monsters (2000) {tvdb-76894}.json: 34 removed: Armor, Blast, Cannon, Cards, Clown, Dark, Dome, Dragon, Grandpa, Guidance, Knight, Light, Lightning, Magic, Magician, Millennium, Neutron, Nova, Obelisk, Pharaoh, Puzzle, Pyramid, Reborn, Return, Reverse, Shadow, Shining, Sorcerer, Sphinx, Tormentor, Trap, Ultimate, Virus, White
