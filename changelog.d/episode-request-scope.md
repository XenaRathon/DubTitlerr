### Fixed

- **A run request for some episodes no longer reads the whole show again.** The miner now keeps what each episode yielded in `GLOSSARY_DIR/.mined/`, and a request filtered by season or episode reads only videos that are new or changed. The other unsubtitled episodes are still counted, so the glossary comes out the same. A show is read in full once, until the first mine after this update has recorded it. The sweep and whole-show requests read every unsubtitled video, as before (#351).
