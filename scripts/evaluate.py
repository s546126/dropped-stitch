"""Run the agent over the pattern set.  python scripts/evaluate.py --version 1.0 --runs 3"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def job(version: str, pattern_id: str, control: bool, run: int, out: str) -> dict:
    import anthropic

    from dropped_stitch import agent, tracing
    folder = Path(out) / f"v{version}"
    tracing.init(f"dropped-stitch@{version}.0", record_to=folder / "envelopes")
    name = f"{pattern_id}{'-control' if control else ''}-{run}"
    agent.start_job(f"{name}-v{version}")
    result = asdict(agent.proofread(pattern_id, anthropic.Anthropic(), version, control))
    delivery = tracing.deliver()
    result |= {"version": version, "run": run, "delivery": delivery.split(" (")[0].split(":")[0]}
    (folder / f"{name}.json").write_text(json.dumps(result, indent=1))
    return result


def main() -> None:
    from dropped_stitch import agent, patterns
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", choices=("1.0", "1.1", "1.2"), required=True)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--first-run", type=int, default=1)
    ap.add_argument("--patterns", nargs="*", default=list(patterns.REPEAT))
    ap.add_argument("--out", default=str(ROOT / "runs" / "local"))
    a = ap.parse_args()
    with ProcessPoolExecutor(4) as pool:
        futures = [pool.submit(job, a.version, p, control, i, a.out) for i in range(a.first_run, a.first_run + a.runs)
                   for p in a.patterns for control in (False, True) if not control or p in patterns.CONTROLS]
        for f in futures:
            try:
                r = f.result()
            except TypeError as exc:
                if not agent.lacks_credentials(exc):
                    raise
                pool.shutdown(cancel_futures=True)
                sys.exit("No Anthropic key found. Set ANTHROPIC_API_KEY; every run calls the model.")
            print(f"{r['pattern_id']:14} {'control' if r['control'] else '':7} run {r['run']}  misprints {r['misprints']!s:10} {r['turns']:2} model calls "
                  f"{r['input_tokens']:7} in {r['output_tokens']:6} out {r['seconds']:6}s  {r['trace_id']}", flush=True)


if __name__ == "__main__":
    main()
