### Changed

- Developer tools: `model_bakeoff.py` skips unknown segment confidence in its statistics and reports the unknown segment count in its summary and JSON; `timing_compare.py` puts cards with missing or `None` `no_speech_prob`/`avg_logprob` into a separate `unknown` bucket; `glossary_asr_bakeoff.py` keeps a real `0.0` word probability, writes unknown confidence as `null`, and records each run's `confidence_source` in its words file.
