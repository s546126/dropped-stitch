"""The commands from the README, run as a newcomer would: no key, no Sentry, a fresh clone."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def run(*args, home):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "SENTRY_"))}
    return subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, env=env | {"HOME": str(home)},
                          capture_output=True, text=True, timeout=60)


def test_no_model_points_at_the_misprint(tmp_path):
    r = run("-m", "dropped_stitch", "shawl-diamond", "--no-model", home=tmp_path)
    assert r.returncode == 0, r.stderr
    assert "row 15 needs 12 stitches, but row 13 leaves 13" in r.stdout


def test_no_model_accepts_a_sound_pattern_and_finds_a_planted_misprint(tmp_path):
    assert "add up as printed" in run("-m", "dropped_stitch", "fan", "--no-model", home=tmp_path).stdout
    planted = run("-m", "dropped_stitch", "fan", "--control", "--no-model", home=tmp_path).stdout
    assert "does not fit" in planted and "add up as printed" not in planted


@pytest.mark.parametrize("command", [
    ("-m", "dropped_stitch", "fan"),
    ("scripts/evaluate.py", "--version", "1.2", "--runs", "1", "--patterns", "fan", "--out", "OUT"),
])
def test_a_missing_key_is_explained(command, tmp_path):
    r = run(*(tmp_path / "out" if c == "OUT" else c for c in command), home=tmp_path)
    assert r.returncode == 1
    assert "ANTHROPIC_API_KEY" in r.stderr and "Traceback" not in r.stderr


def test_summarize_works_on_a_clone_without_the_spans(tmp_path):
    folder = tmp_path / "local"
    shutil.copytree(ROOT / "runs" / "local", folder, ignore=shutil.ignore_patterns("envelopes"))
    before = (folder / "summary.json").read_bytes()
    r = run("scripts/summarize.py", folder, home=tmp_path)
    assert r.returncode == 0, r.stderr
    jobs = next(line for line in r.stdout.splitlines() if line.startswith("jobs "))
    assert jobs.split()[1:] == [str(v["jobs"]) for v in json.loads(before).values()]
    assert (folder / "summary.json").read_bytes() == before
    (folder / "summary.json").unlink()
    r = run("scripts/summarize.py", folder, home=tmp_path)
    assert r.returncode == 1 and "no recorded spans" in r.stderr


def test_summarize_explains_new_runs_mixed_with_the_ones_in_git(tmp_path):
    folder = tmp_path / "local"
    shutil.copytree(ROOT / "runs" / "local", folder, ignore=shutil.ignore_patterns("envelopes"))
    for version in folder.glob("v*"):
        (version / "envelopes").mkdir()
        (version / "envelopes" / "1.envelope").write_text("{}\n")
    r = run("scripts/summarize.py", folder, home=tmp_path)
    assert r.returncode == 1
    assert "--out" in r.stderr and "Traceback" not in r.stderr
