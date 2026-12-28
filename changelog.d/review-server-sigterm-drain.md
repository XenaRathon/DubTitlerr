### Fixed

- **A review server stopped with SIGTERM exits cleanly instead of aborting (#340).** The shutdown drain now covers the in-flight write's response and access log, `serve()` stops and bounded-joins the background threads it starts, and the `__main__` entry flushes stdio and exits without interpreter finalization; previously a daemon thread printing while the interpreter finalized stdout aborted the process with status -6.
