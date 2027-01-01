"""Compare releases, from the recorded spans.  python scripts/summarize.py runs/local

Writes <folder>/summary.json and prints a table. Tokens, durations, tool arguments and tool results are read from
the spans; only the final report is read from the job files.

The spans (v*/envelopes) are not in git. For a folder that came without them, this prints its committed summary.json.
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from dropped_stitch import spans, truth  # noqa: E402
from dropped_stitch.needle import NotationError, expand, tidy  # noqa: E402

# Claude Haiku 5.5 list price, USD per token, for prompts up to 100K tokens. Cached tokens are charged here at the
# full input price, so the cost is an upper bound.
PRICE_IN, PRICE_OUT = 0.10 / 1e6, 0.50 / 1e6
OVER = {"skp", "sk2p", "sp2p"}


def rows_sent(args: dict) -> list[tuple[int, str]]:
    if "rows" in args:
        return [(r["row"], r.get("repeat", "")) for r in args["rows"]]
    return [(args["row"], args.get("shorthand", ""))] if "row" in args else []


def is_repair(pattern_id: str, control: bool, row: int, shorthand: str) -> bool:
    """The shorthand passes a slipped stitch over more often than the page says."""
    try:
        page = truth.printed(pattern_id, row, control) or []
        sent = expand(tidy(shorthand))
    except (KeyError, NotationError):
        return False
    return sum(s in OVER for s in sent) > sum(s in OVER for s in page)


def one_version(folder: Path) -> dict:
    jobs = [json.loads(p.read_text()) for p in sorted(folder.glob("*.json"))]
    by_trace = defaultdict(list)
    for s in spans.read(folder / "envelopes"):
        by_trace[s["trace_id"]].append(s)
    rows, traces = defaultdict(int), []
    for job in jobs:
        pid, control = job["pattern_id"], job["control"]
        mine = by_trace[job["trace_id"]]
        chats = [s for s in mine if s["attributes"]["sentry.op"] == "gen_ai.chat"]
        tools = [s for s in mine if s["attributes"]["sentry.op"] == "gen_ai.execute_tool"]
        root = next((s for s in mine if s["attributes"]["sentry.op"] == "gen_ai.invoke_agent"), None)
        if root is None:
            sys.exit(f"no recorded spans for {pid} run {job['run']} in {folder}. Give evaluate.py a new --out folder, "
                     "so that its runs do not mix with the ones in git.")
        tin = sum(s["attributes"]["gen_ai.usage.input_tokens"] for s in chats)
        tout = sum(s["attributes"]["gen_ai.usage.output_tokens"] for s in chats)
# The span counts cached prompt tokens as input; the API reports them separately. The span is the full number.
        cached = sum(s["attributes"].get("gen_ai.usage.cache_read.input_tokens", 0) for s in chats)
        knits = [s for s in tools if s["attributes"]["gen_ai.tool.name"].startswith("knit_row")]
        wrong = truth.misprints(pid, control)
        said = set(job["misprints"])
        finished = job["report"] is not None
        repairs = green_repairs = 0
        for s in knits:
            hit = any(is_repair(pid, control, n, t)
                      for n, t in rows_sent(json.loads(s["attributes"]["gen_ai.tool.call.arguments"])))
            repairs += hit
            green_repairs += hit and s["status"] != "error"
        # Only the stated problem counts: a wrong diagnosis can still quote the right words in its "fix".
        why = next((m["problem"] for m in (job["report"] or {}).get("misprints", [])
                    if m["row"] == 13), "")
        t = {"pattern": pid, "control": control, "run": job["run"], "trace_id": job["trace_id"], "finished": finished,
             "reported": sorted(said), "expected": sorted(wrong), "right": finished and said == wrong,
             "false_rows": len(said - wrong), "found": len(said & wrong), "model_calls": len(chats),
             "tool_calls": len(tools), "knit_calls": len(knits), "knit_errors": sum(s["status"] == "error" for s in knits),
             "all_tools_ok": all(s["status"] != "error" for s in tools),
             "silent_repairs": repairs, "green_repairs": green_repairs,
             "named_missing_words": bool(re.search(r"pass|psso|sk2p", why, re.I)),
             "input_tokens": tin, "cached_tokens": cached, "output_tokens": tout, "delivery": job.get("delivery", "not sent"), "model_seconds": round(sum(s["end"] - s["start"] for s in chats), 2),
             "tool_seconds": round(sum(s["end"] - s["start"] for s in tools), 4), "seconds": round(root["end"] - root["start"], 2)}
        ledgers = [json.loads(s["attributes"]["gen_ai.tool.call.result"]) for s in knits]
        t["last_gaps"] = next((len(x["gaps"]) for x in reversed(ledgers) if "gaps" in x), None)
        reports = [json.loads(s["attributes"]["gen_ai.tool.call.result"]) for s in tools
                   if s["attributes"]["gen_ai.tool.name"] == "submit_report"]
        t["accusations_blocked"] = sum(bool(r.get("rows_without_a_gap")) for r in reports)
        t["gaps_sent_back"] = sum(bool(r.get("unexplained_gaps")) for r in reports)
        t["misfits"] = sum(x.get("fits") is False for x in ledgers)
        t["cost"] = tin * PRICE_IN + tout * PRICE_OUT
        traces.append(t)
    genuine = [t for t in traces if t["pattern"] == "shawl-diamond"]
    clean = [t for t in traces if not t["expected"]]
    planted = [t for t in traces if t["control"]]
    n = len(traces)
    return {
        "jobs": n, "finished": sum(t["finished"] for t in traces), "right": sum(t["right"] for t in traces),
        "clean_jobs": len(clean), "clean_accused": sum(t["false_rows"] > 0 for t in clean),
        "false_rows": sum(t["false_rows"] for t in traces),
        "genuine_jobs": len(genuine), "genuine_found": sum(t["found"] for t in genuine),
        "genuine_right": sum(t["right"] for t in genuine),
        "genuine_reason": sum(t["found"] and t["named_missing_words"] for t in genuine),
        "planted_jobs": len(planted), "planted_found": sum(t["found"] for t in planted),
        "planted_right": sum(t["right"] for t in planted),
        "knit_calls": sum(t["knit_calls"] for t in traces), "knit_errors": sum(t["knit_errors"] for t in traces),
        "silent_repairs": sum(t["silent_repairs"] for t in traces),
        "green_repairs": sum(t["green_repairs"] for t in traces),
        "wrong_but_all_green": sum(t["all_tools_ok"] and not t["right"] for t in traces),
        "model_calls": sum(t["model_calls"] for t in traces),
        "input_tokens": sum(t["input_tokens"] for t in traces),
        "output_tokens": sum(t["output_tokens"] for t in traces),
        "median_seconds": round(median(t["seconds"] for t in traces), 1),
        "max_seconds": max(t["seconds"] for t in traces),
        "seconds": round(sum(t["seconds"] for t in traces)),
        "model_seconds": round(sum(t["model_seconds"] for t in traces)),
        "tool_seconds": round(sum(t["tool_seconds"] for t in traces), 2),
        "input_per_job": round(sum(t["input_tokens"] for t in traces) / n),
        "output_per_job": round(sum(t["output_tokens"] for t in traces) / n),
        "green_repair_jobs": sum(t["green_repairs"] > 0 for t in traces),
        "accusations_blocked": sum(t["accusations_blocked"] for t in traces),
        "gaps_sent_back": sum(t["gaps_sent_back"] for t in traces),
        "genuine_repairs": sum(t["silent_repairs"] > 0 for t in genuine),
        "row_17_accused": sum(17 in t["reported"] for t in genuine),
        "cost_per_job": round(sum(t["cost"] for t in traces) / n, 4),
        "cost": round(sum(t["cost"] for t in traces), 4), "traces": traces,
    }


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: python scripts/summarize.py runs/local")
    folder = Path(sys.argv[1])
    versions = [p for p in sorted(folder.glob("v*")) if p.is_dir()]
    if not versions:
        sys.exit(f"no runs in {folder}")
    bare = [p.name for p in versions if not any((p / "envelopes").glob("*.envelope"))]
    summary = folder / "summary.json"
    if len(bare) == len(versions) and summary.exists():
        print(f"The recorded spans of {folder} are not in git. This is its committed summary.json.\n")
        out = json.loads(summary.read_text())
    elif bare:
        sys.exit(f"no recorded spans in {folder} for {', '.join(bare)}; run scripts/evaluate.py for them again")
    else:
        out = {p.name[1:]: one_version(p) for p in versions}
        summary.write_text(json.dumps(out, indent=1) + "\n")
    keys = [k for k in next(iter(out.values())) if k != "traces"]
    print(f"{'':22}" + "".join(f"{v:>12}" for v in out))
    for k in keys:
        print(f"{k:22}" + "".join(f"{out[v][k]:>12}" for v in out))


if __name__ == "__main__":
    main()
