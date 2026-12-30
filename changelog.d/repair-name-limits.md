### Fixed

- **A name fix is no longer lost on a fast line.** A card already over the reading-speed limit now takes a repair that only corrects a glossary name, even if the name is a little longer. Line length and line count limits still apply, and a repair that changes anything else is refused as before (#452).
- **A large glossary now offers the repair model the names that matter.** When the name list is too long for the prompt, the names in or spelled like the line and its reference go first, then names seen elsewhere in the episode (#451).
