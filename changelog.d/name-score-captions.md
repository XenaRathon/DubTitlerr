### Fixed

- **Name accuracy scoring ignores caption labels and counts overlapping cards together (#229).** `tools/name_accuracy.py` strips speaker labels and sound cues from reference text, counts each spoken name once against the cards overlapping its reference line taken together, and does not count a name as invented when a neighbouring reference line has it. Reports carry a scoring version and `compare` refuses mixed versions. The reference-spelling mismatch check flags only plausible variants.
