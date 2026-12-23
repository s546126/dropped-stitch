"""Fill article/template.md from a run folder.  python scripts/build_article.py runs/sentry

runs/sentry -> article/article.md, the version to publish. Any other folder -> article/preview-local.md, marked as a
preview. Links and image addresses come from article/publish.json once they exist. The build stops if a sentence in the
template is no longer true of the data.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def claims(s: dict) -> dict[str, bool]:
    """Every statement in the template that a new run could falsify."""
    a, b, c = s["1.0"], s["1.1"], s["1.2"]
    jobs = [t for v in s.values() for t in v["traces"]]
    return {
        "all releases ran the same number of jobs": a["jobs"] == b["jobs"] == c["jobs"] == 58,
        "each release is better than the one before": a["right"] < b["right"] < c["right"],
        "1.1 has a run on the faulty page with green spans, a repair and no misprints": any(is_hook(t) for t in b["traces"]),
        "no job with a green repair gave the right diagnosis":
            not any(t["green_repairs"] and t["named_missing_words"] for t in jobs),
        "the repair happened in 1.0 and 1.1 with green spans": a["green_repairs"] > 0 and b["green_repairs"] > 0,
        "1.2 saw repairs and knitted none": c["genuine_repairs"] > 0 and c["green_repairs"] == 0,
        "1.1 accused correct patterns although its needle showed no gap": b["clean_accused"] > 0
            and all(t["last_gaps"] == 0 for t in b["traces"] if not t["expected"] and t["false_rows"]),
        "1.2 sent back accusations without evidence": c["accusations_blocked"] > 0,
        "1.1 cut tokens and failed calls": b["input_per_job"] < a["input_per_job"] and b["knit_errors"] < a["knit_errors"],
        "1.2 costs more input tokens than 1.1 and less than 1.0": b["input_per_job"] < c["input_per_job"] < a["input_per_job"],
        "1.2 wrongly accuses fewer correct patterns than 1.0": c["clean_accused"] < a["clean_accused"],
        "1.2 is not perfect": c["right"] < c["jobs"],
        "there is a corrected 1.2 run to show": any(is_fixed(t) for t in c["traces"]),
    }


def is_hook(t: dict) -> bool:
    return t["pattern"] == "shawl-diamond" and t["all_tools_ok"] and t["green_repairs"] > 0 and t["finished"] and not t["reported"]


def is_fixed(t: dict) -> bool:
    return t["pattern"] == "shawl-diamond" and t["right"] and t["named_missing_words"] and t["silent_repairs"] > 0


def residual(v: dict) -> str:
    """Plain account of each job release 1.2 got wrong."""
    parts = []
    for t in (t for t in v["traces"] if not t["right"]):
        what = f"the copy of `{t['pattern']}` with a planted misprint" if t["control"] else f"`{t['pattern']}`"
        if not t["finished"]:
            parts.append(f"On {what}, one run stopped without a report")
        else:
            rows = ", ".join(map(str, t["reported"])) or "nothing"
            parts.append(f"On {what}, one run named row {rows} instead of row {', '.join(map(str, t['expected'])) or 'nothing'}")
    n = len(parts)
    return f"{n} of {v['jobs']} jobs were wrong. " + ". ".join(parts) + "."


def main() -> None:
    folder = Path(sys.argv[1])
    cloud = folder.name == "sentry"
    s = json.loads((folder / "summary.json").read_text())
    broken = [name for name, true in claims(s).items() if not true]
    if broken:
        sys.exit("The template says things these runs do not show. Edit it, then update claims():\n- " + "\n- ".join(broken))
    if cloud and (lost := [t["trace_id"] for v in s.values() for t in v["traces"] if not t["delivery"].endswith("sentry.io")]):
        sys.exit(f"{len(lost)} job(s) were not accepted by sentry.io")
    path = ROOT / "article" / "publish.json"
    links = json.loads(path.read_text()) if path.exists() else {}
    waiting: list[str] = []

    def fill(m: re.Match) -> str:
        key = m[1]
        if key == "residual":
            return residual(s["1.2"])
        if key == "green_repair_jobs":
            return str(s["1.0"]["green_repair_jobs"] + s["1.1"]["green_repair_jobs"])
        if key == "saved_percent":
            return str(round(100 * (1 - s["1.2"]["input_per_job"] / s["1.0"]["input_per_job"])))
        if key == "trace:1.1":
            return next(t["trace_id"] for t in s["1.1"]["traces"] if is_hook(t))
        if key == "trace:1.2":
            return next(t["trace_id"] for t in s["1.2"]["traces"] if is_fixed(t))
        if key.startswith("image:"):
            url = links.get("images", {}).get(key[6:])
            if not url:
                waiting.append(key[6:])
            return url or f"../{key[6:]}"
        if key in ("video", "repo"):
            if not links.get(key):
                waiting.append(key)
            return f"{{% embed {links.get(key) or 'ADD-' + key.upper() + '-URL'} %}}"
        version, field = key[:3], key[4:]
        value = s[version][field]
        return f"{value:.4f}" if field == "cost_per_job" else f"{value:,}"

    text = re.sub(r"\{\{([^{}]+)\}\}", fill, (ROOT / "article" / "template.md").read_text())
    if not cloud:
        banner = ("> **LOCAL PREVIEW, NOT FOR PUBLISHING.** The numbers come from development runs that never reached Sentry, "
                  "and the Sentry screenshots do not exist yet.\n\n")
        text = text.replace("*This is a submission", banner + "*This is a submission", 1)
    target = ROOT / "article" / ("article.md" if cloud else "preview-local.md")
    target.write_text(text)
    print(f"{target.relative_to(ROOT)}: {len(text.split())} words. Still to add: {', '.join(dict.fromkeys(waiting)) or 'nothing'}")


if __name__ == "__main__":
    main()
