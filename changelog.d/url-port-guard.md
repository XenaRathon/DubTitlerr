### Fixed

- **The effective-env report redacts URLs it cannot parse instead of crashing or echoing credentials (#164).** A malformed or out-of-range port, a bracketed bad host, or an empty host now yields `[unparseable url]` in the report, with no user name or password.
