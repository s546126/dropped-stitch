# Dropped Stitch

An AI agent that proof-reads knitting patterns printed in 1846. It reads the page, translates each row into modern
shorthand, knits it on a simulated needle and reports the rows that are misprinted. Every model call, tool call and
token count goes to Sentry Agent Tracing.

![Row 13 of the pattern, with the five words the printer left out](https://raw.githubusercontent.com/s546126/dropped-stitch/main/media/cover.png)

Built for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02).

- **Article:** [Every stitch fit. My agent had quietly fixed the page.](https://dev.to/s546126/every-stitch-fit-my-agent-had-quietly-fixed-the-page-3h5f) ([source](https://github.com/s546126/dropped-stitch/blob/main/article/article.md))
- **Video:** [100-second demo](https://youtu.be/iKItXuDKem8) ([file](https://github.com/s546126/dropped-stitch/blob/main/media/demo.mp4))

## Run it

```sh
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m dropped_stitch shawl-diamond --no-model    # no key: only adds up the stitches as printed
```

To run the agent itself:

```sh
export ANTHROPIC_API_KEY=...                    # a job costs well under one US cent with Claude Haiku 5.5
read -rs SENTRY_DSN && export SENTRY_DSN        # optional; without it nothing is sent anywhere
.venv/bin/python -m dropped_stitch shawl-diamond --version 1.2
```

`--version` picks a release of the agent: `1.0`, `1.1` or `1.2`. `--control` swaps in a misprint we planted.
If `SENTRY_DSN` is set and Sentry does not accept the envelopes, the command fails instead of claiming success.

## Test it

```sh
.venv/bin/python -m pytest -q
```

No network or key is needed. The tests cover the ground truth, the needle, the tools of all three releases, and the
shape of the spans.

## Repeat the experiment

```sh
.venv/bin/python scripts/summarize.py runs/local                 # the recorded results, no key needed
.venv/bin/python scripts/evaluate.py --version 1.0 --runs 3 --out runs/mine   # 11 patterns + 6 controls, three times
.venv/bin/python scripts/summarize.py runs/mine
scripts/cloud_run.sh                                           # everything, sent to your Sentry project
```

`runs/sentry` holds the runs behind the article; Sentry accepted all 174 of them. `runs/local` holds earlier development runs. They were recorded by the Sentry SDK on this machine and never reached Sentry.

The raw spans of both are not in git. For them `summarize.py` prints the committed `summary.json`; for runs you make yourself
it works everything out from the spans. `evaluate.py` and `cloud_run.sh` need an `ANTHROPIC_API_KEY`. Without `--out`, `evaluate.py`
writes into the committed `runs/local`.

## The text and the ground truth

`patterns/` holds eleven verbatim excerpts from Cornelia Mee, *Exercises in Knitting* (London, 1846). The book is in the
public domain; the transcription is [Project Gutenberg's eBook 21032](https://www.gutenberg.org/ebooks/21032).

- `dropped_stitch/prose.py` reads the printed words literally, and `truth.py` adds up the stitches. No model is involved.
- In ten patterns the stitches add up as printed. In the open diamond shawl, row 13 prints "slip 1, knit 2 together" without "pass the
  slipped stitch over", so 12 stitches become 13. Rows 9 and 17 print the full phrase. The omission is on the scanned
  page (`media/page-123.png`) and in the [1847 copy at the Internet Archive](https://archive.org/details/krl00394019).
- Six controls in `patterns.py` are misprints we planted, one phrase each. They check that a careful agent still finds faults.

The checks see one repeat of a row. They do not check edge stitches, and they cannot see a misprint that leaves the
count unchanged.

## Privacy

Prompts and replies are recorded on the spans; they contain only the book's text. HTTP spans, `argv` and the host name
are switched off in `tracing.py`, and a test checks that the API address never reaches a span.

## Licence

Code: MIT. The 1846 text and page scans are in the public domain. Written with help from an AI coding assistant.
