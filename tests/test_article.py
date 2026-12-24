"""The article may only be built from data that supports its sentences."""
import copy
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from build_article import claims  # noqa: E402

SENTRY = json.loads((ROOT / "runs" / "sentry" / "summary.json").read_text())
LOCAL = json.loads((ROOT / "runs" / "local" / "summary.json").read_text())


def test_every_claim_holds_for_the_runs_in_sentry():
    assert [name for name, true in claims(SENTRY).items() if not true] == []


def test_a_claim_that_stops_being_true_is_caught():
    changed = copy.deepcopy(SENTRY)
    changed["1.2"]["green_repairs"] = 1
    assert not all(claims(changed).values())


def test_every_job_behind_the_article_was_accepted_by_sentry():
    assert {t["delivery"] for v in SENTRY.values() for t in v["traces"]} == {"accepted by ingest.us.sentry.io"}


def test_undelivered_runs_cannot_become_the_article(tmp_path):
    fake = tmp_path / "sentry"
    fake.mkdir()
    undelivered = copy.deepcopy(SENTRY)
    undelivered["1.0"]["traces"][0]["delivery"] = "not sent"
    (fake / "summary.json").write_text(json.dumps(undelivered))
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_article.py"), str(fake)], capture_output=True, text=True)
    assert run.returncode != 0 and "not accepted by sentry.io" in run.stderr
