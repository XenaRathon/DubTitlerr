"""Shared setup for the suite's in-process test servers. Everything else lives in the root conftest.py."""

import socketserver

# serve_forever() polls for shutdown() every 0.5s by default, so each test server cost up to that long to stop. A server
# under test still blocks in select() between requests; only how soon it notices shutdown() changes.
TEST_SERVER_POLL_S = 0.01
socketserver.BaseServer.serve_forever.__defaults__ = (TEST_SERVER_POLL_S,)
