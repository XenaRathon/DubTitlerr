### Fixed

- **Possessive and hyphenated forms of a known name no longer trip the invented-name guard (#228).** `repair.invents_name` checks the bare name parts of a gained token, stripping possessives and splitting hyphenated words, so a known name in either form is accepted while an unknown name or an unknown part of a hyphenated word is still rejected. No other repair guard changes.
