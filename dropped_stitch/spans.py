"""Read spans back out of recorded Sentry envelopes."""
from __future__ import annotations

import json
from pathlib import Path


def read(folder: Path) -> list[dict]:
    """Every span as {name, trace_id, span_id, parent, start, end, status, attributes}."""
    out = []
    for path in sorted(folder.glob("*.envelope")):
        lines = path.read_bytes().split(b"\n")
        i = 1
        while i < len(lines) and lines[i].strip():
            header, payload = json.loads(lines[i]), json.loads(lines[i + 1])
            i += 2
            if header.get("type") != "span":
                continue
            for s in payload["items"]:
                attrs = {k: v.get("value") if isinstance(v, dict) else v for k, v in s.get("attributes", {}).items()}
                out.append({"name": s["name"], "trace_id": s["trace_id"], "span_id": s["span_id"],
                            "parent": s.get("parent_span_id"), "start": s["start_timestamp"],
                            "end": s["end_timestamp"], "status": s.get("status"), "attributes": attrs})
    return out
