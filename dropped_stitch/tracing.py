"""Sentry setup. Model spans come from Sentry's Anthropic integration; agent and tool spans are ours."""
from __future__ import annotations

import io
import json
import os
import time
from contextlib import contextmanager
from pathlib import Path

import sentry_sdk
from sentry_sdk.integrations.anthropic import AnthropicIntegration
from sentry_sdk.integrations.argv import ArgvIntegration
from sentry_sdk.integrations.httpx2 import Httpx2Integration
from sentry_sdk.integrations.modules import ModulesIntegration
from sentry_sdk.integrations.stdlib import StdlibIntegration
from sentry_sdk.transport import HttpTransport

AGENT = "Dropped Stitch"
# Only used when SENTRY_DSN is unset. ".invalid" never resolves, and nothing is posted to it.
_OFFLINE_DSN = "https://offline@o0.ingest.invalid/0"


def _without_dsn(envelope: bytes) -> bytes:
    """The envelope header carries the DSN's key and organisation. Keep them out of the local copy."""
    header, rest = envelope.split(b"\n", 1)
    fields = json.loads(header)
    fields.pop("dsn", None)
    for name in ("public_key", "org_id"):
        fields.get("trace", {}).pop(name, None)
    return json.dumps(fields).encode() + b"\n" + rest


class RecordingTransport(HttpTransport):
    """Keeps a local copy of every envelope, and sends it to Sentry only if SENTRY_DSN is set.

    The copy is for auditing with scripts/audit.py. It is never a substitute for the trace in Sentry.
    """

    directory: Path | None = None
    online = False
    accepted = 0  # envelopes Sentry answered with 2xx
    lost = 0  # everything else; the SDK itself only logs these in debug mode

    def capture_envelope(self, envelope) -> None:
        if self.directory is not None:
            body = io.BytesIO()
            envelope.serialize_into(body)
            (self.directory / f"{time.time_ns()}-{os.getpid()}.envelope").write_bytes(_without_dsn(body.getvalue()))
        if self.online:
            super().capture_envelope(envelope)

    def _handle_response(self, response, envelope) -> None:
        if 200 <= response.status < 300:
            RecordingTransport.accepted += 1
        super()._handle_response(response=response, envelope=envelope)

    def _handle_request_error(self, *args, **kwargs) -> None:
        RecordingTransport.lost += 1
        super()._handle_request_error(*args, **kwargs)


def deliver() -> str:
    """Flush, and say what really happened to the envelopes."""
    sentry_sdk.flush(timeout=20)
    t = RecordingTransport
    if not t.online:
        return "not sent: SENTRY_DSN is unset"
    if t.lost or not t.accepted:
        raise RuntimeError(f"Sentry accepted {t.accepted} envelope(s) and {t.lost} were lost")
    host = sentry_sdk.get_client().parsed_dsn.host.split(".", 1)
    # Never print the key. "sentry.io" is the real service; "localhost" is the CLI's development server.
    return f"accepted by {host[-1]} ({t.accepted} envelopes)"


def init(release: str, record_to: Path | None = None) -> None:
    dsn = os.environ.get("SENTRY_DSN")
    if record_to is not None:
        record_to.mkdir(parents=True, exist_ok=True)
    RecordingTransport.directory, RecordingTransport.online = record_to, bool(dsn)
    sentry_sdk.init(
        dsn=dsn or _OFFLINE_DSN,
        transport=RecordingTransport,
        release=release,
        environment="workbench",
        server_name="workbench",
        traces_sample_rate=1.0,
        send_client_reports=False,
        data_collection={"gen_ai": {"inputs": True, "outputs": True}},
        integrations=[AnthropicIntegration()],
        # The raw HTTP spans repeat the model span and would publish the private API gateway's address.
        disabled_integrations=[Httpx2Integration(), StdlibIntegration(), ArgvIntegration(), ModulesIntegration()],
    )


@contextmanager
def agent_span(pattern_id: str, task: str, version: str, model: str, control: bool):
    with sentry_sdk.start_span(
        name=f"invoke_agent {AGENT}",
        attributes={
            "sentry.op": "gen_ai.invoke_agent",
            "gen_ai.operation.name": "invoke_agent",
            "gen_ai.agent.name": AGENT,
            "gen_ai.request.model": model,
            "gen_ai.input.messages": json.dumps([{"role": "user", "parts": [{"type": "text", "content": task}]}]),
            "knit.pattern": pattern_id,
            "knit.agent_version": version,
            "knit.planted_misprint": control,
        },
    ) as span:
        yield span


@contextmanager
def tool_span(name: str, description: str, arguments: dict):
    with sentry_sdk.start_span(
        name=f"execute_tool {name}",
        attributes={
            "sentry.op": "gen_ai.execute_tool",
            "gen_ai.operation.name": "execute_tool",
            "gen_ai.agent.name": AGENT,
            "gen_ai.tool.name": name,
            "gen_ai.tool.description": description,
            "gen_ai.tool.call.arguments": json.dumps(arguments),
        },
    ) as span:
        yield span
