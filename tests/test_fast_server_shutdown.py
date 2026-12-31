"""``shutdown()`` waits for serve_forever's next poll, so the stdlib default of 0.5s costs that much in every test that stops
a server. tests/conftest.py shortens the default for the in-process servers."""

import inspect
import socketserver


def test_in_process_test_servers_notice_a_shutdown_quickly():
    assert inspect.signature(socketserver.BaseServer.serve_forever).parameters["poll_interval"].default <= 0.02
