"""python -m dropped_stitch shawl-diamond --version 1.2"""
from __future__ import annotations

import argparse
import json

import anthropic

from . import agent, patterns, tracing


def main() -> None:
    ap = argparse.ArgumentParser(prog="dropped_stitch", description="Proof-read one pattern from 1846.")
    ap.add_argument("pattern", choices=patterns.REPEAT)
    ap.add_argument("--version", choices=agent.VERSIONS, default="1.2")
    ap.add_argument("--control", action="store_true", help="use our planted misprint instead of the book's text")
    a = ap.parse_args()
    if a.control and a.pattern not in patterns.CONTROLS:
        ap.error(f"no planted misprint for {a.pattern}; have {', '.join(patterns.CONTROLS)}")
    tracing.init(f"dropped-stitch@{a.version}.0")
    agent.start_job(f"cli-{a.pattern}-v{a.version}")
    r = agent.proofread(a.pattern, anthropic.Anthropic(), a.version, a.control)
    delivery = tracing.deliver()
    for call in r.calls:
        out = call["result"]
        if "error" in out:
            detail = "sent back: " + json.dumps(out.get("rows", out["error"]))[:300]
        elif "gaps" in out:
            detail = f"{out['rows_knitted']} rows knitted, {len(out['gaps'])} gap(s)"
        elif "fits" in out:
            detail = f"row {out['row']} fits: {out['fits']}"
        else:
            detail = "accepted" if out.get("accepted", True) else out["reason"]
        print(f"  {call['tool']:14} {detail}")
    print(f"\n{a.pattern} (agent {a.version}): " + (f"misprints in rows {r.misprints}" if r.misprints else
          "no misprints" if r.report else "NO REPORT"))
    for m in (r.report or {}).get("misprints", []):
        print(f"  row {m['row']}: {m['problem']}\n    fix: {m['correction']}")
    print(f"{r.turns} model calls, {r.input_tokens} tokens in, {r.output_tokens} out, {r.seconds}s")
    print(f"trace {r.trace_id} {delivery}")


if __name__ == "__main__":
    main()
