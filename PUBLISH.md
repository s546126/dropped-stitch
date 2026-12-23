# What is left, in order

Deadline: December 27, 2026, 11:59 PM PST. One entry per person; only the first counts. Entrants must be 18 or older and
eligible under the [official rules](https://dev.to/page/official-hackathon-rules).

1. **Sentry project.** Create a free Sentry account and a Python project, or sign in to one. In a terminal in this folder:
   `read -rs SENTRY_DSN && export SENTRY_DSN`, then paste the DSN. Do not write it to a file, and do not paste it in a chat.
2. **Record the runs.** `scripts/cloud_run.sh` repeats all 174 jobs. The local set took about 25 minutes and cost about
   $0.86 at list price. It stops if Sentry does not accept the data, and builds `article/article.md` at the end.
   If it says a sentence is no longer true, edit `article/template.md` and `claims()` to match the new runs.
3. **Four screenshots from Sentry**, saved in `media/sentry/`. The trace IDs are in `article/article.md`.
   - `trace-1.1.png`: the span waterfall of the 1.1 trace
   - `arguments-1.1.png`: the `knit_rows` span of that trace, arguments open at row 13
   - `trace-1.2.png`: the waterfall of the 1.2 trace, with the failed `knit_rows`
   - `agents-overview.png`: Explore > Agents, with models, tools and tokens

   Check them for your name, email address and organisation name before publishing.
4. **Final video.** `.venv/bin/python scripts/build_video.py runs/sentry media/demo.mp4`, then upload it to YouTube.
5. **Images and links.** Upload the images in the DEV editor. Put the addresses in `article/publish.json`:
   `{"video": "https://...", "repo": "https://github.com/...", "images": {"media/cover.png": "https://...", ...}}`
   and run `.venv/bin/python scripts/build_article.py runs/sentry`. It lists anything still missing. A public repository is
   optional; without one, delete the Code section and the sentence after it.
6. **Read it as the author.** Check that "How this was made" is true for you, then paste `article/article.md` into
   https://dev.to/new, keep the tags `devchallenge, sentrychallenge`, preview, set `published: true` and save.
