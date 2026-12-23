"""The article may only be built from data that supports its sentences."""
import copy
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from build_article import claims  # noqa: E402

LOCAL = json.loads((ROOT / "runs" / "local" / "summary.json").read_text())


def test_every_claim_holds_for_the_local_runs():
    assert [name for name, true in claims(LOCAL).items() if not true] == []


def test_a_claim_that_stops_being_true_is_caught():
    changed = copy.deepcopy(LOCAL)
    changed["1.2"]["green_repairs"] = 1
    assert not all(claims(changed).values())


def test_local_runs_cannot_become_the_publishable_article(tmp_path):
    fake = tmp_path / "sentry"
    fake.mkdir()
    (fake / "summary.json").write_text(json.dumps(LOCAL))
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_article.py"), str(fake)], capture_output=True, text=True)
    assert run.returncode != 0 and "not accepted by sentry.io" in run.stderr
    assert not (ROOT / "article" / "article.md").exists() or "LOCAL" not in (ROOT / "article" / "article.md").read_text()
