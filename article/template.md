---
title: Every stitch fit. My agent had quietly fixed the page.
published: false
description: An agent proof-reads an 1846 knitting book. Its tools never failed, and it still missed a real misprint. Sentry's tool arguments showed why.
tags: devchallenge, sentrychallenge, ai, python
cover_image: {{image:media/cover.png}}
---

*This is a submission for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02)*

In 1846 a printer in Bath left five words out of a knitting book. My agent's only job was to notice.

In one run it knitted the whole pattern on a simulated needle. No tool failed. Every row fitted the row before it. The report said "no misprints".

The trace showed what happened: the agent had put the five words back, then checked its own version.

## What I Built

**Dropped Stitch** proof-reads knitting patterns from Cornelia Mee's *Exercises in Knitting*. It is for anyone who wants to knit from an old book and would rather not find the mistake forty rows in.

The agent opens a pattern, translates each row into modern shorthand, and "knits" it. The needle is plain Python: it takes shorthand such as `k2, yo, k2tog` and counts how many stitches the row uses and leaves. If a row leaves 13 stitches and the next one needs 12, something is wrong.

- **Model:** Claude Haiku 5.5
- **Harness:** a small Python loop on the Anthropic SDK, with three tools: `open_pattern`, a knitting tool, and `submit_report`
- **Test set:** 11 patterns from the book, plus 6 copies in which I planted one misprint each

I worked out the right answers without a model, by reading the printed words literally and adding up the stitches. In ten of the eleven patterns the stitches add up. In one they don't:

![Page 123 of Exercises in Knitting, with rows 13, 15 and 17 of the open diamond pattern]({{image:media/page-123.png}})

*Row 17 says "slip 1, knit 2 together, pass the slipped stitch over". Row 13 stops at "knit 2 together". Without the last step, 12 stitches become 13 and row 15 no longer fits. The [1847 copy at the Internet Archive](https://archive.org/details/krl00394019) has the same gap.*

## Demo

{{video}}

The video replays two recorded runs on that page, releases 1.1 and 1.2, next to their traces in Sentry.

## Code

{{repo}}

The repository has the agent, the 1846 text, the tests, and the script that computes every number below from the recorded spans.

## How I Traced My Agent with Sentry

I used the Sentry Python SDK 3.1. Three span types make up a trace, one trace per proof-reading job:

| Span | Created by | What I read from it |
| --- | --- | --- |
| `gen_ai.invoke_agent` | my code | pattern, agent release, rows reported, whether it finished |
| `gen_ai.chat` | Sentry's Anthropic integration | model, tokens, latency |
| `gen_ai.execute_tool` | my code | **arguments**, result, status, stitch counts |

Model calls and tokens needed no code beyond `AnthropicIntegration()`. The tool span is the one that solved this case:

```python
with sentry_sdk.start_span(
    name=f"execute_tool {name}",
    attributes={
        "sentry.op": "gen_ai.execute_tool",
        "gen_ai.operation.name": "execute_tool",
        "gen_ai.agent.name": "Dropped Stitch",
        "gen_ai.tool.name": name,
        "gen_ai.tool.call.arguments": json.dumps(arguments),
    },
) as span:
    result = bench.run(name, arguments)
    span.set_attribute("gen_ai.tool.call.result", json.dumps(result))
    if "error" in result:
        span.status = "error"
```

Each release of the agent is a Sentry release, and each job sets a conversation ID, so I could compare the same page across versions.

## What the Traces Showed

I ran every release on the same {{1.0.jobs}} jobs: 17 texts three times, and the faulty page seven more times.

| | 1.0 | 1.1 | 1.2 |
| --- | ---: | ---: | ---: |
| Jobs with exactly the right answer | {{1.0.right}} of {{1.0.jobs}} | {{1.1.right}} of {{1.1.jobs}} | {{1.2.right}} of {{1.2.jobs}} |
| Faulty page: right row, nothing else accused | {{1.0.genuine_right}} of {{1.0.genuine_jobs}} | {{1.1.genuine_right}} of {{1.1.genuine_jobs}} | {{1.2.genuine_right}} of {{1.2.genuine_jobs}} |
| Patterns that add up, accused anyway | {{1.0.clean_accused}} of {{1.0.clean_jobs}} | {{1.1.clean_accused}} of {{1.1.clean_jobs}} | {{1.2.clean_accused}} of {{1.2.clean_jobs}} |
| Planted misprints found | {{1.0.planted_found}} of {{1.0.planted_jobs}} | {{1.1.planted_found}} of {{1.1.planted_jobs}} | {{1.2.planted_found}} of {{1.2.planted_jobs}} |
| Knitting calls that failed | {{1.0.knit_errors}} of {{1.0.knit_calls}} | {{1.1.knit_errors}} of {{1.1.knit_calls}} | {{1.2.knit_errors}} of {{1.2.knit_calls}} |
| Model calls | {{1.0.model_calls}} | {{1.1.model_calls}} | {{1.2.model_calls}} |
| Input tokens per job | {{1.0.input_per_job}} | {{1.1.input_per_job}} | {{1.2.input_per_job}} |
| Output tokens per job | {{1.0.output_per_job}} | {{1.1.output_per_job}} | {{1.2.output_per_job}} |
| Median time per job | {{1.0.median_seconds}} s | {{1.1.median_seconds}} s | {{1.2.median_seconds}} s |
| Cost per job at list price | ${{1.0.cost_per_job}} | ${{1.1.cost_per_job}} | ${{1.2.cost_per_job}} |

Almost all of the time is the model. In release 1.0 the tools took {{1.0.tool_seconds}} seconds in total, against {{1.0.model_seconds}} seconds of model calls. Making the needle faster would have gained nothing.

The costs in the table are mine: recorded tokens times the list price, ${{total_cost}} for all {{total_jobs}} jobs. Sentry's own estimate, in the Agents page screenshot below, is lower: $0.405, two smoke-test jobs included. I haven't found out why the two differ.

### Problem 1: my tool refused the way knitters write

In release 1.0, {{1.0.knit_errors}} of {{1.0.knit_calls}} `knit_row` spans ended with an error. The arguments were perfectly good shorthand: `*yo, k2tog, k7, k2tog, yo, k1, repeat`, or `sl1, k2tog, psso`. My parser didn't know `*`, `psso` or `m1`. The model rewrote each row until the tool gave in.

Two quieter faults were hiding behind those errors:

- **A stale needle.** The model sends many rows at once. When one was refused, the needle stayed where it was, and the next row was measured against the wrong count.
- **A false accusation.** Row 17 starts with two stitches before the `*`, which are worked once. My tool had no field for them, so it counted 14 stitches instead of 12. The agent blamed row 17 in {{1.0.row_17_accused}} of {{1.0.genuine_jobs}} runs. The book was right.

**The fix, 1.1:** read the common shorthand, add a `before_star` field, and knit the whole pattern in one call, in order. Input tokens per job fell from {{1.0.input_per_job}} to {{1.1.input_per_job}}, and failed knitting calls from {{1.0.knit_errors}} to {{1.1.knit_errors}}. The agent still blamed row 17 in {{1.1.row_17_accused}} of {{1.1.genuine_jobs}} runs, and in none with 1.2.

### Problem 2: the trace with no errors and a wrong answer

Release 1.1 looked finished. Then I opened a run on the faulty page that reported no misprints. Every span was fine, and the tool result said `"gaps": []`.

So I compared two spans in that trace. The result of `open_pattern`, row 13:

> …make 1, slip 1, knit 2 together, and repeat from \*…

The arguments of `knit_rows`, row 13:

```json
{{args13}}
```

`psso` means "**pass the slipped stitch over**". Those words aren't on the page. The model knows how this decrease normally goes, and it wrote the normal version. My tool then proved, correctly, that the normal version works.

It doesn't happen every time, which makes it worse. In {{green_genuine}} of 20 runs of 1.0 and 1.1 on this page, a repaired row went through in a span with no error. {{missed}} runs failed to report row 13, and **all {{missed}} were among those {{green_genuine}}**. No run that knitted only the printed words missed it. Error counts and latency couldn't show me that. The arguments did.

**The fix, 1.2:** the tool now holds the arguments against the page before it knits.

```python
passes = len(re.findall(r"\b(?:skp|sk2p|sp2p)\b", tidy(r["repeat"])))
on_page = len(re.findall(r"\bslipped\b", printed))
if passes > on_page:
    problems.append({"row": r["row"], "printed": printed, "problem":
                     f"your shorthand passes a slipped stitch over {passes} time(s), the page {on_page}"})
```

With 1.2 the model still added the missing words in {{1.2.genuine_repairs}} of {{1.2.genuine_jobs}} runs on the faulty page. Each time the tool span ended with an error, with the printed row in the result, and the repaired row was never knitted.

### Problem 3: the agent overruled its own tool

The shield pattern grows from 15 stitches to 16 in row 11 and shrinks back in row 25. The book means it: every row fits the one before. In all three runs of release 1.0 the needle said so, row by row. The agent blamed row 11 all the same, because "the stitch count should stay at 15".

**The fix, also in 1.2:** `submit_report` compares the report with the last needle count. An accusation needs a gap next to that row, and a gap needs an explanation. Otherwise the report goes back.

I can't give this rule much credit yet. Accused patterns fell from {{1.0.clean_accused}} to {{1.1.clean_accused}} to {{1.2.clean_accused}}, but in these runs the rule never had to refuse an accusation. It did send back one report that ignored a gap. The agent had copied a row wrongly, knitted again, and got it right.

Three of the {{1.1.clean_accused}} accusations in 1.1 are also fairer than my scoring. They say that row 5 of the rose-leaf pattern lacks the words "and repeat". That's true. My answer key only counts stitches, so I left them in as wrong.

### What 1.2 costs, and what it still gets wrong

Checking against the page isn't free. Release 1.2 uses {{1.2.input_per_job}} input tokens per job, against {{1.1.input_per_job}} for 1.1, because a refused call has to be sent again. I'll take that trade.

It isn't perfect either. {{wrong_12}} of {{1.2.jobs}} jobs were wrong. In one, the agent misread "make 1 and knit 2 together twice", and its own mistake opened a gap that it blamed on the book. In the other, it named the row after the planted misprint instead of the row itself.

The check is narrow by design. It catches added pass-overs, the repair I saw in the traces. It doesn't compare every word, and no stitch count can reveal a misprint that leaves the count unchanged.

## Traces and Screenshots

![Sentry trace of release 1.1 on the faulty page: agent, model and tool spans, none failed]({{image:media/sentry/trace-1.1.png}})

*Release 1.1, "no misprints". Trace `{{trace:1.1}}`: seven spans, no errors.*

![The knit_rows span in Sentry with its arguments open at row 13]({{image:media/sentry/arguments-1.1.png}})

*The same trace, with the `knit_rows` arguments open. Row 13 ends in `psso`. The page doesn't.*

![Sentry trace of release 1.2 on the same page, with one failed knit_rows span]({{image:media/sentry/trace-1.2.png}})

*Release 1.2. Trace `{{trace:1.2}}`. The waterfall colours every bar the same, so open the first `knit_rows`: Sentry shows `tool_error`, and the result quotes the printed row 13. (It also returned rows 3 and 7, for a misplaced `before_star`.) The second `knit_rows` knits the page as printed.*

![Sentry's Agents page with cost, agent runs, tool calls and a list of recent traces]({{image:media/sentry/agents-overview.png}})

*Sentry's Agents page. The totals cover all three releases plus a two-job smoke test: {{total_jobs}} + 2 agent runs and {{total_tools}} + 6 tool calls. The list shows the newest traces with their model calls, tool calls and tokens.*

## Bonus

- **Broken tool calls:** {{1.0.knit_errors}} refused calls in release 1.0, down to {{1.1.knit_errors}} in 1.1. Nearly all of the {{1.2.knit_errors}} in 1.2 come from the new checks, mostly for a misplaced `before_star`.
- **Wasted tokens:** {{saved_percent}}% fewer input tokens per job from 1.0 to 1.2.
- **Conversations:** each job has its own conversation ID, such as `shawl-diamond-2-v1.2`, so I can find one page and one release by name.

![Sentry's Conversations list, one conversation per proof-reading job]({{image:media/sentry/agents-conversations.png}})

*The newest conversations. Each error is a `knit_rows` call that release 1.2 sent back.*

If your agent turns a document into tool arguments, compare the two. A span without an error tells you the tool worked. It doesn't tell you what it worked on.

---

**How this was made.** I built this entry with an AI coding assistant, Claude Code. It proposed the idea, wrote the code and tests, ran the experiments, and drafted this article and the video. The figures are generated from the recorded spans. The knitting text and page scan come from [Project Gutenberg's eBook 21032](https://www.gutenberg.org/ebooks/21032) and are in the public domain. No other existing code was reused beyond the listed libraries.
