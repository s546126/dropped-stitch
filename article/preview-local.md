---
title: Every stitch fit. My agent had quietly fixed the page.
published: false
description: An agent proof-reads an 1846 knitting book. Its tools never failed, and it still missed a real misprint. Sentry's tool arguments showed why.
tags: devchallenge, sentrychallenge, ai, python
cover_image: ../media/cover.png
---

> **LOCAL PREVIEW, NOT FOR PUBLISHING.** The numbers come from development runs that never reached Sentry, and the Sentry screenshots do not exist yet.

*This is a submission for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02)*

In 1846 a printer in Bath left five words out of a knitting book. My agent's only job was to notice.

In one run it knitted the whole pattern on a simulated needle. No tool failed. Every row fit the row before it. The report said "no misprints".

The trace showed what happened: the agent had put the five words back, then checked its own version.

## What I Built

**Dropped Stitch** proof-reads knitting patterns from Cornelia Mee's *Exercises in Knitting*. It is for anyone who wants to knit from an old book and would rather not find the mistake forty rows in.

The agent opens a pattern, translates each row into modern shorthand, and "knits" it. The needle is plain Python: it takes shorthand such as `k2, yo, k2tog` and counts how many stitches the row uses and leaves. If a row leaves 13 stitches and the next one needs 12, something is wrong.

- **Model:** Claude Haiku 5.5
- **Harness:** a small Python loop on the Anthropic SDK, with three tools: `open_pattern`, a knitting tool, and `submit_report`
- **Test set:** 11 patterns from the book, plus 6 copies in which I planted one misprint each

I worked out the right answers without a model, by reading the printed words literally and adding up the stitches. Ten of the eleven patterns are correct as printed. One is not:

![Page 123 of Exercises in Knitting, with rows 13, 15 and 17 of the open diamond pattern](../media/page-123.png)

*Row 17 says "slip 1, knit 2 together, pass the slipped stitch over". Row 13 stops at "knit 2 together". Without the last step, 12 stitches become 13 and row 15 no longer fits. The [1847 copy at the Internet Archive](https://archive.org/details/krl00394019) has the same gap.*

## Demo

{% embed ADD-VIDEO-URL %}

The video replays recorded runs of releases 1.1 and 1.2 on that page.

## Code

{% embed ADD-REPO-URL %}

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

I ran every release on the same 58 jobs: 17 texts three times, and the faulty page seven more times.

| | 1.0 | 1.1 | 1.2 |
| --- | ---: | ---: | ---: |
| Jobs with exactly the right answer | 40 of 58 | 53 of 58 | 56 of 58 |
| Faulty page: right row, nothing else accused | 0 of 10 | 7 of 10 | 9 of 10 |
| Correct patterns wrongly accused | 5 of 30 | 2 of 30 | 0 of 30 |
| Planted misprints found | 16 of 18 | 18 of 18 | 17 of 18 |
| Knitting calls that failed | 293 of 808 | 1 of 59 | 11 of 69 |
| Model calls | 314 | 175 | 189 |
| Input tokens per job | 26,917 | 10,845 | 13,202 |
| Output tokens per job | 6,880 | 6,213 | 6,299 |
| Median time per job | 31.5 s | 26.7 s | 28.4 s |
| Cost per job at list price | $0.0061 | $0.0042 | $0.0045 |

Almost all of the time is the model. In release 1.0 the tools took 0.13 seconds in total, against 1,854 seconds of model calls. Making the needle faster would have gained nothing.

### Problem 1: my tool refused the way knitters write

In release 1.0, 293 of 808 `knit_row` spans were red. The arguments were perfectly good shorthand: `*yo, k2tog, k7, k2tog, yo, k1, repeat`, or `sl1, k2tog, psso`. My parser didn't know `*`, `psso` or `m1`. The model rewrote each row until the tool gave in.

Two quieter faults were hiding behind those errors:

- **A stale needle.** The model sends many rows at once. When one was refused, the needle stayed where it was, and the next row was measured against the wrong count.
- **A false accusation.** Row 17 starts with two stitches before the `*`, which are worked once. My tool had no field for them, so it counted 14 stitches instead of 12. The agent blamed row 17 in 10 of 10 runs. The book was right.

**The fix, 1.1:** read the common shorthand, add a `before_star` field, and knit the whole pattern in one call, in order. Input tokens per job fell from 26,917 to 10,845, and failed knitting calls from 293 to 1.

### Problem 2: the green trace that was wrong

Release 1.1 looked finished. Then I opened a run on the faulty page that reported no misprints. Every span was fine, and the tool result said `"gaps": []`.

So I compared two spans in that trace. The result of `open_pattern`, row 13:

> …make 1, slip 1, knit 2 together, and repeat from \*…

The arguments of `knit_rows`, row 13:

```json
{"row": 13, "before_star": "k1", "repeat": "yo, k2tog, yo, k5, yo, k2tog, yo, sk2p"}
```

`sk2p` means "slip 1, knit 2 together, **pass the slipped stitch over**". Those last words aren't on the page. The model knows how this decrease normally goes, and it wrote the normal version. My tool then proved, correctly, that the normal version works.

It doesn't happen every time, which makes it worse. A repaired row passed with a green span in 5 jobs with release 1.0 and 2 jobs with 1.1. **None of those 7 jobs gave the right diagnosis.** Error counts and latency couldn't show it. Only the arguments did.

**The fix, 1.2:** the tool now holds the arguments against the page before it knits.

```python
passes = len(re.findall(r"\b(?:skp|sk2p|sp2p)\b", tidy(r["repeat"])))
on_page = len(re.findall(r"\bslipped\b", printed))
if passes > on_page:
    problems.append({"row": r["row"], "printed": printed, "problem":
                     f"your shorthand passes a slipped stitch over {passes} time(s), the page {on_page}"})
```

With 1.2 the model still added the missing words in 3 of 10 runs on the faulty page. Each time the tool span turned red, with the printed row in the result, and the repaired row was never knitted.

### Problem 3: the agent overruled its own tool

Release 1.1 still accused 2 correct patterns. The needle had found no gap in any of them. The agent expected every row to keep the same number of stitches, but some patterns grow and shrink on purpose: the shield pattern goes from 15 stitches to 16 and back.

**The fix, also in 1.2:** `submit_report` compares each accusation with the last needle count. If the count doesn't break next to that row, the report goes back. It also goes back if there is a gap and no explanation. This stopped 2 unsupported accusations, and 0 of 30 correct patterns were accused in the end.

### What 1.2 costs, and what it still gets wrong

Checking against the page isn't free. Release 1.2 uses 13,202 input tokens per job, against 10,845 for 1.1, because a refused call has to be sent again. I'll take that trade.

It isn't perfect either. 2 of 58 jobs were wrong. On the copy of `another-leaf` with a planted misprint, one run named row 7 instead of row 6. On `shawl-diamond`, one run stopped without a report.

The check is narrow by design. It catches added pass-overs, the repair I saw in the traces. It doesn't compare every word, and no stitch count can reveal a misprint that leaves the count unchanged.

## Traces and Screenshots

![Sentry trace of release 1.1 on the faulty page: agent, model and tool spans, none failed](../media/sentry/trace-1.1.png)

*Release 1.1, "no misprints". Trace `c4171e03ead249ab9b61be7383ca3504`. Nothing here looks wrong.*

![The knit_rows span in Sentry with its arguments open at row 13](../media/sentry/arguments-1.1.png)

*The same trace, with the `knit_rows` arguments open. Row 13 ends in `sk2p`. The page doesn't.*

![Sentry trace of release 1.2 on the same page, with one failed knit_rows span](../media/sentry/trace-1.2.png)

*Release 1.2. Trace `84d7ad265acf41b289597f4d0cc59c32`. The repair is now a failed span, and the next call knits the row as printed.*

![Sentry's view of the agent's models, tools and token usage](../media/sentry/agents-overview.png)

*Model calls, tool calls and token usage across all three releases.*

## Bonus

- **Broken tool calls:** 293 refused calls in release 1.0, down to 1 in 1.1. The 11 in 1.2 come from the new checks, mostly for a misplaced `before_star`.
- **Wasted tokens:** 51% fewer input tokens per job from 1.0 to 1.2.
- **Conversations:** each job has its own conversation ID, such as `shawl-diamond-8-v1.1`, so the page, the agent's shorthand and the report read as one exchange.

If your agent turns a document into tool arguments, compare the two. A green span tells you the tool worked. It doesn't tell you what it worked on.

---

**How this was made.** I built this entry with an AI coding assistant, Claude Code. It proposed the idea, wrote the code and tests, ran the experiments, and drafted this article and the video. The figures are generated from the recorded spans. The knitting text and page scan come from [Project Gutenberg's eBook 21032](https://www.gutenberg.org/ebooks/21032) and are in the public domain. No other existing code was reused beyond the listed libraries.
