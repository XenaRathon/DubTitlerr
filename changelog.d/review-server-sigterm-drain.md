### Fixed

- **A review server stopped with SIGTERM exits cleanly instead of aborting (#340).** The shutdown drain now covers the in-flight write's response and access log, and server log lines from background threads are closed before the process exits; previously a daemon thread printing while the interpreter finalized stdout aborted the process with status -6.
