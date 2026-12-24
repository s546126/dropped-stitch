# What is left, in order

Deadline: December 27, 2026, 11:59 PM PST. One entry per person; only the first counts. Entrants must be 18 or older and
eligible under the [official rules](https://dev.to/page/official-hackathon-rules).

1. Done: Sentry project created (free plan).
2. Done: all 174 jobs recorded in Sentry; `article/article.md` built from them.
3. Done: Sentry screenshots in `media/sentry/`.
4. Done: final video, `media/demo.mp4`, built from the runs in Sentry and the screenshots.
5. **Upload the video** to YouTube (unlisted also embeds). Upload the images in the DEV editor.
6. **Fill in the links.** Create `article/publish.json`, then run `.venv/bin/python scripts/build_article.py runs/sentry`.
   It rewrites `article/article.md` and lists anything still missing.

   ```json
   {
     "video": "https://www.youtube.com/watch?v=...",
     "repo": "https://github.com/...",
     "images": {
       "media/cover.png": "https://...",
       "media/page-123.png": "https://...",
       "media/sentry/trace-1.1.png": "https://...",
       "media/sentry/arguments-1.1.png": "https://...",
       "media/sentry/trace-1.2.png": "https://...",
       "media/sentry/agents-overview.png": "https://...",
       "media/sentry/agents-conversations.png": "https://..."
     }
   }
   ```

   Until then the article holds two placeholders, `ADD-VIDEO-URL` and `ADD-REPO-URL`, and local image paths. A public
   repository is optional. Without one, delete the whole Code section from `article/article.md` after this step.
7. **Read it as the author.** Check that "How this was made" is true for you. Paste `article/article.md` into
   https://dev.to/new, keep the tags `devchallenge, sentrychallenge`, preview it, set `published: true` and save.
