#!/usr/bin/env bash
# Repeat the whole experiment against a real Sentry project.
#   read -rs SENTRY_DSN && export SENTRY_DSN     # keeps the DSN out of shell history
#   scripts/cloud_run.sh
set -euo pipefail
cd "$(dirname "$0")/.."
: "${SENTRY_DSN:?export SENTRY_DSN first; never put it in a file in this folder}"
case "$SENTRY_DSN" in *sentry.io/*) ;; *) echo "SENTRY_DSN does not point at sentry.io" >&2; exit 1;; esac
export SENTRY_AGENT_HINTS=0
out=runs/sentry
[ ! -e "$out" ] || { echo "$out exists; move it away first" >&2; exit 1; }
# One job first. evaluate.py stops with an error if Sentry does not accept the envelopes.
.venv/bin/python scripts/evaluate.py --version 1.2 --runs 1 --patterns fan --out /tmp/dropped-stitch-smoke
for v in 1.0 1.1 1.2; do
  .venv/bin/python scripts/evaluate.py --version "$v" --runs 3 --out "$out"
  .venv/bin/python scripts/evaluate.py --version "$v" --first-run 4 --runs 7 --patterns shawl-diamond --out "$out"
done
.venv/bin/python scripts/summarize.py "$out"
.venv/bin/python scripts/build_article.py "$out"
