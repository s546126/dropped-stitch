"""python -m dropped_stitch shawl-diamond --version 1.2"""
from __future__ import annotations

import argparse
import json
import sys

import anthropic

from . import agent, patterns, tracing, truth


def check_by_arithmetic(pattern_id: str, control: bool) -> None:
    """Knit the printed words literally and show every row. No model, no network."""
    gaps, previous = [], None
    for r in truth.ledger(pattern_id, control):
        print(f"  row {r['row']:2}  {r['on_needle']:2} on the needle, uses {r['used']:2}, leaves {r['made']:2}"
              + ("" if r["fits"] else "   <-- does not fit"))
        if not r["fits"]:
            gaps.append(f"row {r['row']} needs {r['used']} stitches, but " +
                        (f"row {previous} leaves {r['on_needle']}" if previous else f"the book starts with {r['on_needle']}"))
        previous = r["row"]
    print(f"\n{pattern_id} (arithmetic only, no model): " + ("; ".join(gaps) if gaps else "the stitches add up as printed"))


def main() -> None:
    ap = argparse.ArgumentParser(prog="dropped_stitch", description="Proof-read one pattern from 1846.")
    ap.add_argument("pattern", choices=patterns.REPEAT)
    ap.add_argument("--version", choices=agent.VERSIONS, default="1.2")
    ap.add_argument("--control", action="store_true", help="use our planted misprint instead of the book's text")
    ap.add_argument("--no-model", action="store_true", help="only add up the stitches as printed; needs no key")
    a = ap.parse_args()
    if a.control and a.pattern not in patterns.CONTROLS:
        ap.error(f"no planted misprint for {a.pattern}; have {', '.join(patterns.CONTROLS)}")
    if a.no_model:
        check_by_arithmetic(a.pattern, a.control)
        return
    tracing.init(f"dropped-stitch@{a.version}.0")
    agent.start_job(f"cli-{a.pattern}-v{a.version}")
    try:
        r = agent.proofread(a.pattern, anthropic.Anthropic(), a.version, a.control)
    except TypeError as exc:
        if not agent.lacks_credentials(exc):
            raise
        sys.exit("No Anthropic key found. Set ANTHROPIC_API_KEY, or add --no-model to check the arithmetic without one.")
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
