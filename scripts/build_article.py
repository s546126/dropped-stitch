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
    pages = [t for v in (a, b) for t in v["traces"] if t["pattern"] == "shawl-diamond"]
    shield = [t for t in a["traces"] if t["pattern"] == "shield" and not t["control"]]
    blamed = [t for t in b["traces"] if not t["expected"] and t["false_rows"]]
    wrong = [(t["pattern"], t["control"], t["reported"]) for t in c["traces"] if not t["right"]]
    return {
        "all releases ran the same 58 jobs, and every job finished": all(v["jobs"] == v["finished"] == 58 for v in s.values()),
        "each release is better than the one before": a["right"] < b["right"] < c["right"],
        "1.1 has a run on the faulty page with green spans, a repair and no misprints": any(is_hook(t) for t in b["traces"]),
        "there are 20 runs of 1.0 and 1.1 on the faulty page": len(pages) == 20,
        "every run that missed row 13 had a repaired row behind a green span":
            any(not t["found"] for t in pages) and all(t["green_repairs"] for t in pages if not t["found"]),
        "1.2 saw repairs and knitted none": c["genuine_repairs"] > 0 and c["green_repairs"] == 0,
        "row 17 was blamed in every 1.0 run and in no 1.2 run":
            a["row_17_accused"] == a["genuine_jobs"] and c["row_17_accused"] == 0,
        "all three 1.0 runs blamed row 11 of the shield although every row fitted":
            len(shield) == 3 and all(11 in t["reported"] and t["misfits"] == 0 for t in shield),
        "1.1 accused patterns although its needle showed no gap, three times for the rose-leaf's row 5":
            all(t["last_gaps"] == 0 for t in blamed)
            and sum(t["pattern"] == "rose-leaf" and t["reported"] == [5] for t in blamed) == 3,
        "accusations fell with each release": a["clean_accused"] > b["clean_accused"] > c["clean_accused"],
        "the evidence rule refused no accusation and one unexplained gap":
            c["accusations_blocked"] == 0 and c["gaps_sent_back"] == 1,
        "1.1 cut tokens and failed calls": b["input_per_job"] < a["input_per_job"] and b["knit_errors"] < a["knit_errors"],
        "1.2 costs more input tokens than 1.1 and less than 1.0": b["input_per_job"] < c["input_per_job"] < a["input_per_job"],
        "1.2's two wrong jobs are the ones described":
            sorted(wrong) == [("another-leaf", True, [7]), ("diamond", False, [1, 3])],
        # Sentry's Agents page, screenshot of December 24: 176 runs and 1,271 tool calls, smoke test included.
        "jobs and tool calls add up to the totals in the Sentry screenshot":
            sum(v["jobs"] for v in s.values()) + 2 == 176
            and sum(t["tool_calls"] for v in s.values() for t in v["traces"]) + 6 == 1271,
        "there is a corrected 1.2 run to show": any(is_fixed(t) for t in c["traces"]),
    }


def is_hook(t: dict) -> bool:
    return t["pattern"] == "shawl-diamond" and t["all_tools_ok"] and t["green_repairs"] > 0 and t["finished"] and not t["reported"]


def is_fixed(t: dict) -> bool:
    return t["pattern"] == "shawl-diamond" and t["right"] and t["named_missing_words"] and t["silent_repairs"] > 0 and t["knit_errors"] == 1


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
        pages = [t for v in ("1.0", "1.1") for t in s[v]["traces"] if t["pattern"] == "shawl-diamond"]
        if key == "green_genuine":
            return str(sum(t["green_repairs"] > 0 for t in pages))
        if key == "missed":
            return str(sum(not t["found"] for t in pages))
        if key == "total_jobs":
            return str(sum(v["jobs"] for v in s.values()))
        if key == "total_tools":
            return f'{sum(t["tool_calls"] for v in s.values() for t in v["traces"]):,}'
        if key == "total_cost":
            return f'{sum(t["cost"] for v in s.values() for t in v["traces"]):.2f}'
        if key == "wrong_12":
            return str(s["1.2"]["jobs"] - s["1.2"]["right"])
        if key == "args13":
            hook = next(t["trace_id"] for t in s["1.1"]["traces"] if is_hook(t))
            job = next(j for p in (folder / "v1.1").glob("*.json") if (j := json.loads(p.read_text()))["trace_id"] == hook)
            return next(json.dumps(r) for call in job["calls"] if call["tool"] == "knit_rows"
                        for r in call["args"]["rows"] if r["row"] == 13)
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
