"""One whole job with a scripted model: checks the spans, not the model."""
import json

import anthropic
import httpx2
import pytest
import sentry_sdk

from dropped_stitch import agent, spans, tracing
from tests.test_tools import REPAIRED, SHAWL


def scripted(*turns):
    queue = list(turns)

    def handler(_request):
        name, args = queue.pop(0)
        return httpx2.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-haiku-5-5",
            "stop_reason": "tool_use", "stop_sequence": None, "usage": {"input_tokens": 100, "output_tokens": 10},
            "content": [{"type": "tool_use", "id": f"toolu_{len(queue)}", "name": name, "input": args}]})
    return anthropic.Anthropic(api_key="test", base_url="https://private-gateway.example",
                               http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))


@pytest.fixture
def recorded(tmp_path, monkeypatch):
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    tracing.init("test", record_to=tmp_path)
    client = scripted(("open_pattern", {"pattern_id": "shawl-diamond"}), ("knit_rows", {"rows": REPAIRED}),
                      ("knit_rows", {"rows": SHAWL}),
                      ("submit_report", {"misprints": [{"row": 13, "problem": "p", "correction": "c"}], "summary": "s"}))
    agent.start_job("proof-test")
    result = agent.proofread("shawl-diamond", client, "1.2")
    sentry_sdk.flush()
    return result, spans.read(tmp_path), b"".join(p.read_bytes() for p in tmp_path.iterdir())


def test_span_tree(recorded):
    result, found, _ = recorded
    assert result.misprints == [13] and result.turns == 4
    root = [s for s in found if s["name"] == "invoke_agent Dropped Stitch"]
    assert len(root) == 1
    children = [s for s in found if s["parent"] == root[0]["span_id"]]
    assert sorted(s["attributes"]["sentry.op"] for s in children) == ["gen_ai.chat"] * 4 + ["gen_ai.execute_tool"] * 4
    assert {s["trace_id"] for s in found} == {result.trace_id}


def test_tokens_and_tool_arguments_are_on_the_spans(recorded):
    _, found, _ = recorded
    chats = [s["attributes"] for s in found if s["attributes"]["sentry.op"] == "gen_ai.chat"]
    assert sum(a["gen_ai.usage.input_tokens"] for a in chats) == 400
    assert all(a["gen_ai.conversation.id"] == "proof-test" for a in chats)
    first = next(s for s in sorted(found, key=lambda s: s["start"]) if s["name"] == "execute_tool knit_rows")
    assert first["status"] == "error"
    assert "sk2p" in json.dumps(json.loads(first["attributes"]["gen_ai.tool.call.arguments"])["rows"][6])


def test_the_private_gateway_never_reaches_a_span(recorded):
    assert b"private-gateway" not in recorded[2]


def test_a_lost_envelope_is_an_error_not_a_success(monkeypatch):
    monkeypatch.setenv("SENTRY_DSN", "http://key@127.0.0.1:9/1")  # nothing listens on port 9
    monkeypatch.setattr(tracing.RecordingTransport, "accepted", 0)
    monkeypatch.setattr(tracing.RecordingTransport, "lost", 0)
    tracing.init("test")
    with tracing.tool_span("knit_rows", "", {}):
        pass
    with pytest.raises(RuntimeError, match="0 envelope"):
        tracing.deliver()
    monkeypatch.delenv("SENTRY_DSN")
    tracing.init("test")


def test_the_dsn_never_reaches_disk_or_output(tmp_path, monkeypatch, capfd):
    import http.server
    import threading

    class Ok(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *_):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Ok)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("SENTRY_DSN", f"http://5ec4e7k3y@127.0.0.1:{server.server_port}/424242")
    monkeypatch.setattr(tracing.RecordingTransport, "accepted", 0)
    monkeypatch.setattr(tracing.RecordingTransport, "lost", 0)
    tracing.init("test", record_to=tmp_path)
    with tracing.tool_span("knit_rows", "", {}):
        pass
    print(tracing.deliver())
    server.shutdown()
    recorded = b"".join(p.read_bytes() for p in tmp_path.iterdir())
    out = "".join(capfd.readouterr())
    assert recorded and "accepted by" in out
    for secret in ("5ec4e7k3y", "424242"):
        assert secret.encode() not in recorded and secret not in out
    monkeypatch.delenv("SENTRY_DSN")
    tracing.init("test")
