### Fixed

- **Malformed or out-of-range ports in a configured URL are refused instead of crashing (#164).** The repair and glossary HTTP posts refuse an unparseable port before connecting, and the effective-env report redacts that URL as `[unparseable url]`.
