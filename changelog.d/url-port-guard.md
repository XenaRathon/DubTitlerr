### Fixed

- **The effective-env report redacts URLs it cannot parse or rebuild instead of crashing or echoing credentials (#164).** A malformed or out-of-range port, a bracketed bad host, an empty host, or a URL-shaped value carrying user info without `scheme://` now yields `[unparseable url]`; plain non-URL values stay readable and no user name or password is reported.
