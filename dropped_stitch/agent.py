"""The agent loop: read a printed pattern, knit it row by row, say which rows are misprinted."""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field

import anthropic
import sentry_sdk
import sentry_sdk.ai
import sentry_sdk.traces
import sentry_sdk.ai
import sentry_sdk.traces

from . import patterns, tracing
from .needle import NotationError, count, tidy

MODEL = "claude-haiku-5-5"
MAX_TURNS = 40
MAX_TOKENS = 16000

SHORTHAND = """Shorthand for one repeat of a row (what comes after a * and before "repeat"):
k3 = knit 3; p3 = seam (purl) 3; sl1 = slip 1; yo = make 1 / thread forward; yo2 = thread twice round the pin;
k2tog, p2tog = two together; k2togtbl = two together at the back; k3tog = three together;
skp = slip 1, knit 1, pass slipped stitch over; sk2p = slip 1, knit 2 together, pass slipped stitch over;
sp2p = the same, seaming; pso = draw the preceding stitch over the one just made.
Repeat a group with (yo, k2tog)x3."""

SYSTEM = f"""You proof-read knitting patterns printed in the 1840s.

Open the pattern, then check it by knitting it. For every numbered row that is not plain "Seamed" or "Knit plain",
translate one repeat into modern shorthand and call knit_row. The needle starts with the number of stitches the
book gives for one repeat, and remembers its count from row to row.

{SHORTHAND}

When you have knitted every row, call submit_report. List a row as a misprint only if the instruction printed in
the book is wrong. An empty list means the pattern can be knitted exactly as printed."""

TOOLS_V1 = [
    {"name": "open_pattern", "description": "Read a pattern exactly as printed.",
     "input_schema": {"type": "object", "properties": {"pattern_id": {"type": "string"}},
                      "required": ["pattern_id"], "additionalProperties": False}},
    {"name": "knit_row", "description": "Knit one repeat of a row on the needle and count the stitches.",
     "input_schema": {"type": "object", "properties": {
         "row": {"type": "integer"}, "shorthand": {"type": "string"}},
         "required": ["row", "shorthand"], "additionalProperties": False}},
    {"name": "submit_report", "description": "Finish. List every misprinted row, or an empty list.",
     "input_schema": {"type": "object", "properties": {
         "misprints": {"type": "array", "items": {"type": "object", "properties": {
             "row": {"type": "integer"}, "problem": {"type": "string"}, "correction": {"type": "string"}},
             "required": ["row", "problem", "correction"], "additionalProperties": False}},
         "summary": {"type": "string"}},
         "required": ["misprints", "summary"], "additionalProperties": False}},
]


@dataclass
class Bench:
    """The state behind the tools: one pattern, one needle."""

    pattern_id: str
    control: bool = False
    needle: int = 0
    report: dict | None = None
    calls: list[dict] = field(default_factory=list)
    tool_names = ("open_pattern", "knit_row", "submit_report")

    def __post_init__(self) -> None:
        self.needle = patterns.REPEAT[self.pattern_id]

    def open_pattern(self, pattern_id: str) -> dict:
        return {"stitches_in_one_repeat": patterns.REPEAT[pattern_id], "text": patterns.text(pattern_id, self.control)}

    def knit_row(self, row: int, shorthand: str) -> dict:
        before = self.needle
        try:
            c = count(shorthand)
        except NotationError as exc:
            return {"row": row, "error": str(exc)}
        if c.used != before:
            return {"row": row, "fits": False, "stitches_on_needle": before, "row_uses": c.used}
        self.needle = c.made
        return {"row": row, "fits": True, "stitches_on_needle": before, "stitches_after": c.made}

    def submit_report(self, misprints: list[dict], summary: str) -> dict:
        self.report = {"misprints": misprints, "summary": summary}
        return {"received": True}

    def run(self, name: str, args: dict) -> dict:
        if name not in self.tool_names:
            return {"error": f"no tool {name!r}"}
        try:
            return getattr(self, name)(**args)
        except (TypeError, KeyError) as exc:
            return {"error": str(exc)}


SYSTEM_11 = f"""You proof-read knitting patterns printed in the 1840s.

Open the pattern, then check it by knitting it. Translate every numbered row that is not plain "Seamed" or "Knit
plain" into modern shorthand, exactly as printed, and knit them all with one call to knit_rows, in the printed order.
If a row has a *, put what comes before the * in before_star and only the repeated part in repeat.
"gaps" in the result lists every place where a row needs a different number of stitches than the row before left.

{SHORTHAND}

Then call submit_report. List a row as a misprint only if the instruction printed in the book is wrong. An empty
list means the pattern can be knitted exactly as printed."""

TOOLS_11 = [
    TOOLS_V1[0],
    {"name": "knit_rows", "description": "Knit one repeat of every row in order, from the book's own stitch count.",
     "input_schema": {"type": "object", "properties": {"rows": {"type": "array", "items": {
         "type": "object", "properties": {
             "row": {"type": "integer"}, "before_star": {"type": "string"}, "repeat": {"type": "string"}},
         "required": ["row", "repeat"], "additionalProperties": False}}},
         "required": ["rows"], "additionalProperties": False}},
    TOOLS_V1[2],
]


@dataclass
class LedgerBench(Bench):
    """1.1: one call knits the whole pattern, so no row is ever judged against a stale needle."""

    gaps: list[dict] | None = None
    tool_names = ("open_pattern", "knit_rows", "submit_report")

    def knit_rows(self, rows: list[dict]) -> dict:
        needle, previous = patterns.REPEAT[self.pattern_id], None
        ledger, gaps, unreadable = [], [], []
        for r in sorted(rows, key=lambda r: r["row"]):
            try:
                c = count(tidy(r["repeat"]))
            except NotationError as exc:
                unreadable.append({"row": r["row"], "problem": str(exc)})
                continue
            if c.used != needle:
                gaps.append({"after_row": previous, "at_row": r["row"], "stitches_left": needle, "stitches_needed": c.used})
            # A double wrap is dropped to one stitch by the row that comes back over it.
            needle, previous = c.made - c.stitches.count("yo2"), r["row"]
            ledger.append({"row": r["row"], "uses": c.used, "leaves": needle})
        if unreadable:
            return {"error": "some rows are not in the shorthand; send all rows again", "rows": unreadable}
        self.gaps = gaps
        return {"rows_knitted": len(ledger), "ledger": ledger, "gaps": gaps}


@dataclass
class EvidenceBench(LedgerBench):
    """1.2: the shorthand must agree with the page, and the report must agree with the needle."""

    def knit_rows(self, rows: list[dict]) -> dict:
        if problems := self.not_as_printed(rows):
            return {"error": "The shorthand must say what the page says, mistakes included. Send all rows again.",
                    "rows": problems}
        return super().knit_rows(rows)

    def not_as_printed(self, rows: list[dict]) -> list[dict]:
        page = patterns.rows(self.pattern_id, self.control)
        counted = {n for n, t in page.items() if not re.match(r"seamed|knit plain", t, re.I)}
        problems = [{"row": n, "problem": "missing"} for n in sorted(counted - {r["row"] for r in rows})]
        for r in rows:
            printed = page.get(r["row"])
            if printed is None:
                problems.append({"row": r["row"], "problem": "no such row"})
                continue
            if r.get("before_star", "").strip() and "*" not in printed:
                problems.append({"row": r["row"], "problem": "no * is printed: put the whole row in repeat"})
            if "*" in printed and not r.get("before_star", "").strip():
                problems.append({"row": r["row"], "printed": printed,
                                 "problem": "the page has a *: put what comes before it in before_star"})
            passes = len(re.findall(r"\b(?:skp|sk2p|sp2p)\b", tidy(r["repeat"])))
            on_page = len(re.findall(r"\bslipped\b", printed))
            if passes > on_page:
                problems.append({"row": r["row"], "printed": printed, "problem":
                                 f"your shorthand passes a slipped stitch over {passes} time(s), the page {on_page}"})
        return problems

    def submit_report(self, misprints: list[dict], summary: str) -> dict:
        if self.gaps is None:
            return {"accepted": False, "reason": "Knit the pattern first."}
        beside = {row for g in self.gaps for row in (g["after_row"], g["at_row"])}
        accused = {m["row"] for m in misprints}
        no_evidence = sorted(accused - beside)
        unexplained = [g for g in self.gaps if not accused & {g["after_row"], g["at_row"]}]
        if no_evidence or unexplained:
            return {"accepted": False, "rows_without_a_gap": no_evidence, "unexplained_gaps": unexplained,
                    "reason": "A row may grow or shrink the count on purpose. It is a miscount only where the next "
                              "row needs a different number, and every such gap needs an explanation."}
        super().submit_report(misprints, summary)
        return {"accepted": True}


@dataclass
class Result:
    pattern_id: str
    control: bool
    misprints: list[int]
    report: dict | None
    trace_id: str
    turns: int
    calls: list[dict]
    input_tokens: int
    output_tokens: int
    seconds: float


def proofread(pattern_id: str, client: anthropic.Anthropic, version: str = "1.0", control: bool = False,
              model: str = MODEL) -> Result:
    setup = VERSIONS[version]
    bench, system, tools = setup.bench(pattern_id, control), setup.system, setup.tools
    task = f"Proof-read the pattern {pattern_id!r}."
    messages: list[dict] = [{"role": "user", "content": task}]
    tin = tout = turns = 0
    describe = {t["name"]: t["description"] for t in tools}
    started = time.perf_counter()
    with tracing.agent_span(pattern_id, task, version, model, control) as span:
        while bench.report is None and turns < MAX_TURNS:
            turns += 1
            reply = client.messages.create(model=model, max_tokens=MAX_TOKENS, system=system, tools=tools, messages=messages)
            u = reply.usage
            # Sentry counts cached prompt tokens as input too, so count them the same way here.
            tin += u.input_tokens + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0)
            tout += u.output_tokens
            span.set_attribute("knit.last_stop_reason", reply.stop_reason or "")
            messages.append({"role": "assistant", "content": reply.content})
            uses = [b for b in reply.content if b.type == "tool_use"]
            if not uses:
                break
            results = []
            for use in uses:
                with tracing.tool_span(use.name, describe.get(use.name, ""), use.input) as ts:
                    out = bench.run(use.name, use.input)
                    ts.set_attribute("gen_ai.tool.call.result", json.dumps(out))
                    if "error" in out:
                        ts.status = "error"
                        ts.set_attribute("error.type", "tool_error")
                    for key in ("row", "fits", "stitches_on_needle", "stitches_after", "row_uses", "rows_knitted", "gaps", "accepted"):
                        if key in out:
                            ts.set_attribute(f"knit.{key}", len(out[key]) if isinstance(out[key], list) else out[key])
                bench.calls.append({"tool": use.name, "args": use.input, "result": out})
                results.append({"type": "tool_result", "tool_use_id": use.id, "content": json.dumps(out),
                                "is_error": "error" in out})
            messages.append({"role": "user", "content": results})
        rows = sorted({m["row"] for m in (bench.report or {}).get("misprints", [])})
        span.set_attribute("knit.misprints_reported", len(rows))
        span.set_attribute("knit.finished", bench.report is not None)
        span.set_attribute("gen_ai.output.messages", json.dumps(
            [{"role": "assistant", "parts": [{"type": "text", "content": json.dumps(bench.report)}]}]))
        trace_id = span.trace_id
    return Result(pattern_id, control, rows, bench.report, trace_id, turns, bench.calls, tin, tout,
                  round(time.perf_counter() - started, 2))


def lacks_credentials(exc: TypeError) -> bool:
    """The SDK looks for a key only when it sends the first request, and then raises a bare TypeError."""
    return "Could not resolve authentication method" in str(exc)


def start_job(job_id: str) -> None:
    """One trace and one Sentry conversation per proof-reading job."""
    sentry_sdk.traces.new_trace()
    sentry_sdk.ai.set_conversation_id(job_id)


@dataclass(frozen=True)
class Setup:
    bench: type[Bench]
    system: str
    tools: list[dict]


VERSIONS = {
    "1.0": Setup(Bench, SYSTEM, TOOLS_V1),
    "1.1": Setup(LedgerBench, SYSTEM_11, TOOLS_11),
    "1.2": Setup(EvidenceBench, SYSTEM_11, TOOLS_11),
}
