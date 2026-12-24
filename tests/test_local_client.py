"""Web pages must not be able to drive the daemon through 127.0.0.1."""
import http.client
import json
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "core"), str(ROOT / "daemon")]
import speakd  # noqa: E402


@pytest.fixture
def call(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_SPEAK_HOME", str(tmp_path))
    monkeypatch.setattr(speakd.Handler, "speaker",
                        SimpleNamespace(engine_lock=threading.Lock(), engine=None), raising=False)
    server = ThreadingHTTPServer(("127.0.0.1", 0), speakd.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def send(headers):
        c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        c.request("POST", "/config", json.dumps({"enabled": True}), headers)
        return c.getresponse().status

    yield send
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("headers", [
    {"Origin": "https://evil.example", "Content-Type": "text/plain"},
    {"Origin": "null"},
    {"Sec-Fetch-Site": "cross-site"},
    {"Host": "evil.example"},
])
def test_browser_requests_change_nothing(call, headers):
    assert call(headers) == 403
    assert speakd.state.load_config()["enabled"] is False


def test_own_client_still_works(call):
    assert call({"Content-Type": "application/json"}) == 200
    assert speakd.state.load_config()["enabled"] is True
