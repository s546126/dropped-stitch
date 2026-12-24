"""Build the demo video from recorded runs.  python scripts/build_video.py runs/sentry media/demo.mp4

Needs playwright, Google Chrome and ffmpeg. Everything on screen comes from the job files and spans in the folder.
With runs/sentry the trace scenes are real Sentry screenshots, and the build stops if they are missing. With any other
folder the spans are drawn by this script, and every such frame says so.
"""
from __future__ import annotations

import base64
import html
import json
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from dropped_stitch import patterns, spans  # noqa: E402

CSS = """*{box-sizing:border-box;margin:0}body{width:1280px;height:720px;background:#f3ead8;color:#2a2118;
font-family:"Liberation Serif",serif;overflow:hidden;position:relative}
.cap{position:absolute;left:0;right:0;bottom:0;height:112px;background:#2a2118;color:#f3ead8;font-size:31px;line-height:1.25;
display:flex;align-items:center;justify-content:center;text-align:center;padding:0 70px}
.stage{position:absolute;inset:0 0 112px 0;padding:34px 48px}
.term{background:#1d1814;color:#eadfcb;font:20px/1.5 "Liberation Mono",monospace;border-radius:8px;padding:24px 28px;height:540px;
white-space:pre-wrap;overflow:hidden}.ok{color:#8fc98a}.bad{color:#ff9a86}.dim{color:#a39680}
.note{font-size:18px;color:#6b5a45;margin-top:10px}h1{font-size:62px;line-height:1.08}h2{font-size:34px;margin-bottom:16px}
.row{display:flex;font:20px/1 "Liberation Mono",monospace;margin:9px 0;align-items:center}.row b{font-weight:400;width:430px}
.track{flex:1;height:22px;position:relative}.bar{position:absolute;height:22px;border-radius:3px;min-width:4px}
.row i{font-style:normal;width:130px;text-align:right}.card{background:#fffaf0;border:1px solid #d9c9ab;border-radius:8px;
padding:22px 26px;margin-bottom:20px;font-size:25px;line-height:1.45}.card small{display:block;font-size:18px;color:#6b5a45;margin-bottom:6px}
code{font-family:"Liberation Mono",monospace;font-size:23px}mark{background:#f6c9bd;color:#8c1d13;padding:0 5px;border-radius:3px}
mark.g{background:#cfe5c9;color:#24562a}table{border-collapse:collapse;font-size:27px;width:100%}td,th{padding:13px 12px;
border-bottom:1px solid #d9c9ab;text-align:right;font-weight:400}td:first-child,th:first-child{text-align:left}th{font-weight:700}
.shot{max-width:1184px;max-height:540px;display:block;margin:0 auto;border:1px solid #d9c9ab}"""


def b64(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def load(folder: Path, version: str, trace_id: str) -> tuple[dict, list[dict]]:
    job = next(j for p in (folder / f"v{version}").glob("*.json")
               if (j := json.loads(p.read_text()))["trace_id"] == trace_id)
    mine = [s for s in spans.read(folder / f"v{version}" / "envelopes") if s["trace_id"] == trace_id]
    return job, sorted(mine, key=lambda s: (s["start"], -s["end"]))


def terminal(job: dict, version: str) -> list[str]:
    lines = [f'<span class=dim>$</span> python -m dropped_stitch {job["pattern_id"]} --version {version}\n']
    for c in job["calls"]:
        out = c["result"]
        if "error" in out:
            why = "; ".join(f'row {r["row"]}: {r["problem"]}' for r in out.get("rows", [])) or out["error"]
            lines.append(f'  {c["tool"]:14} <span class=bad>sent back: {html.escape(why)}</span>')
        elif "gaps" in out:
            lines.append(f'  {c["tool"]:14} {out["rows_knitted"]} rows knitted, <b>{len(out["gaps"])} gap(s)</b>')
        elif out.get("accepted") is False:
            lines.append(f'  {c["tool"]:14} <span class=bad>not accepted</span>')
        else:
            lines.append(f'  {c["tool"]:14} <span class=ok>ok</span>')
    found = job["misprints"]
    lines.append("\n" + (f"misprints in rows {found}" if found else "no misprints"))
    for m in job["report"]["misprints"]:
        lines.append(f'  row {m["row"]}: {html.escape(textwrap.shorten(m["problem"], 300, placeholder=" …"))}')
    return lines


def tree(found: list[dict]) -> str:
    start, end = found[0]["start"], max(s["end"] for s in found)
    color = {"gen_ai.invoke_agent": "#6b5a45", "gen_ai.chat": "#b5803a", "gen_ai.execute_tool": "#3f7d58"}
    out = ""
    for s in found:
        op = s["attributes"]["sentry.op"]
        left, width = (s["start"] - start) / (end - start) * 100, (s["end"] - s["start"]) / (end - start) * 100
        tint = "#b3261e" if s["status"] == "error" else color[op]
        indent = "" if op == "gen_ai.invoke_agent" else "  "
        ms = (s["end"] - s["start"]) * 1000
        took = f"{ms / 1000:.1f} s" if ms >= 1000 else f"{ms:.0f} ms"
        out += (f'<div class=row><b style="white-space:pre">{indent}{s["name"]}</b><div class=track><div class=bar style="left:'
                f'{min(left, 99.4):.2f}%;width:{width:.2f}%;background:{tint}"></div></div><i>{took}</i><i>{s["status"]}</i></div>')
    return out


def main() -> None:
    folder, target = Path(sys.argv[1]), Path(sys.argv[2])
    cloud = folder.name == "sentry"
    summary = json.loads((folder / "summary.json").read_text())
    pick = {v: next(t for t in summary[v]["traces"] if t["pattern"] == "shawl-diamond" and ok(t))
            for v, ok in (("1.1", lambda t: t["green_repairs"] and not t["reported"]), ("1.2", lambda t: t["right"] and t["named_missing_words"] and t["silent_repairs"] and t["knit_errors"] == 1))}
    old, old_spans = load(folder, "1.1", pick["1.1"]["trace_id"])
    new, new_spans = load(folder, "1.2", pick["1.2"]["trace_id"])
    drawn = "" if cloud else "<p class=note>Drawn by our script from locally recorded spans. This is not the Sentry UI.</p>"
    if cloud:
        shots = {n: ROOT / "media" / "sentry" / f"{n}.png" for n in ("trace-1.1", "arguments-1.1", "trace-1.2")}
        if missing := [str(p) for p in shots.values() if not p.exists()]:
            sys.exit(f"take these Sentry screenshots first: {missing}")

    def zoom(name: str, x: int, y: int, w: int, h: int) -> str:
        """Part of a real screenshot, enlarged."""
        k = min(1184 / w, 540 / h)
        return (f'<div style="position:relative;width:{w * k:.0f}px;height:{h * k:.0f}px;margin:0 auto;overflow:hidden;border:1px solid '
                f'#d9c9ab"><img src="{b64(shots[name])}" style="position:absolute;width:{3280 * k:.0f}px;left:{-x * k:.0f}px;'
                f'top:{-y * k:.0f}px"></div>')

    frames: list[tuple[str, str, float]] = []  # (stage html, caption, seconds)
    page = b64(ROOT / "media" / "page-123.png")

    def scan(marks: str) -> str:
        return (f'<div style="position:relative;width:884px;height:560px;margin:0 auto;overflow:hidden"><img src="{page}" '
                f'style="width:884px;position:absolute;top:0;left:0;mix-blend-mode:multiply">{marks}</div>')
    box = '<div style="position:absolute;left:{}px;top:{}px;width:{}px;height:{}px;border:4px solid {};border-radius:5px"></div>'
    r13, r17 = box.format(*BOX13, "#b3261e"), box.format(*BOX17, "#3f7d58")
    frames += [
        ("<div style='padding:120px 40px'><h1>Every stitch fit.<br>The agent had fixed the page.</h1></div>",
         "Dropped Stitch: an AI agent that proof-reads an 1846 knitting book, traced with Sentry", 5),
        (scan(""), "Exercises in Knitting, 1846. The agent reads a pattern and knits every row on a simulated needle.", 5),
        (scan(r17), "Row 17 says: slip 1, knit 2 together, pass the slipped stitch over.", 5),
        (scan(r17 + r13), "Row 13 forgets the last five words. Twelve stitches become thirteen. It is a real misprint.", 7)]
    lines = terminal(old, "1.1")
    for n in range(1, len(lines) + 1):
        frames.append((f'<div class=term>{chr(10).join(lines[:n])}</div>', "Agent 1.1 checks that pattern.", 1.2))
    frames.append((frames[-1][0], "No tool failed, nothing was out of step, and the answer is wrong.", 5))
    sent = next(r["repeat"] for c in old["calls"] if c["tool"] == "knit_rows" and "rows" in c["args"]
                for r in c["args"]["rows"] if r["row"] == 13)
    extra = "psso" if "psso" in sent else "sk2p"
    means = "pass the slipped stitch over" if extra == "psso" else "slip 1, knit 2 together, pass the slipped stitch over"
    if cloud:
        frames += [(f'<img class=shot src="{b64(shots["trace-1.1"])}">', "The trace in Sentry: seven spans, no errors.", 7),
                   (f'<img class=shot src="{b64(shots["arguments-1.1"])}">', "Now open the arguments of knit_rows.", 4),
                   (zoom("arguments-1.1", 2060, 985, 1100, 310), "Row 13 ends in psso.", 6)]
    else:
        frames.append((f"<h2>Trace of that run</h2>{tree(old_spans)}{drawn}", "The trace: seven spans, no errors.", 7))
    printed = html.escape(patterns.rows("shawl-diamond")[13]).replace("slip 1, knit 2 together,", "<mark>slip 1, knit 2 together,</mark>")
    compare = (f"<h2>Same trace, two spans</h2><div class=card><small>open_pattern, result: what the page says</small>{printed}</div>"
               f'<div class=card><small>knit_rows, arguments: what the agent knitted</small><code>{html.escape(sent).replace(extra, f"<mark>{extra}</mark>")}</code></div>')
    frames += [(compare + drawn, f"{extra} means “{means}”. The page never says it.", 7),
               (compare + drawn, "The model added the missing words, then proved that its own version was fine.", 6)]
    lines = terminal(new, "1.2")
    for n in range(1, len(lines) + 1):
        frames.append((f'<div class=term>{chr(10).join(lines[:n])}</div>',
                       "Agent 1.2: the tool compares the shorthand with the page before it knits.", 1.6))
    frames.append((frames[-1][0], "It sends the repair back, knits the row as printed, and finds the misprint.", 6))
    if cloud:
        frames.append((f'<img class=shot src="{b64(shots["trace-1.2"])}">', "In Sentry, the first knit_rows call has now failed.", 5))
        frames.append((zoom("trace-1.2", 2010, 462, 1190, 120) + "<br>" + zoom("trace-1.2", 2010, 1235, 1190, 240), "tool_error, with the printed row 13 in the result.", 6))
    else:
        frames.append((f"<h2>Trace of that run</h2>{tree(new_spans)}{drawn}", "The repair is now a failed tool span.", 6))
    s = summary
    body = "".join(f"<tr><td>{name}</td>" + "".join(f"<td>{f(s[v])}</td>" for v in ("1.0", "1.1", "1.2")) + "</tr>" for name, f in (
        ("Real misprint found, right reason", lambda r: f'{r["genuine_reason"]} of {r["genuine_jobs"]}'),
        ("Patterns that add up, accused anyway", lambda r: f'{r["clean_accused"]} of {r["clean_jobs"]}'),
        ("Knitting calls sent back", lambda r: f'{r["knit_errors"]} of {r["knit_calls"]}'),
        ("Input tokens, all jobs", lambda r: f'{r["input_tokens"]:,}')))
    where = "" if cloud else "<p class=note>Local development runs.</p>"
    frames.append((f"<h2>{s['1.0']['jobs']} jobs per release</h2><table><tr><th></th><th>1.0</th><th>1.1</th><th>1.2</th></tr>{body}</table>{where}",
                   "The spans told me the tools worked. The arguments told me what they worked on.", 9))

    from playwright.sync_api import sync_playwright
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        tab = browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1.5)
        playlist = ""
        for i, (stage, caption, seconds) in enumerate(frames):
            tab.set_content(f"<meta charset=utf-8><style>{CSS}</style><div class=stage>{stage}</div><div class=cap>{caption}</div>")
            tab.screenshot(path=f"{tmp}/{i:03}.png")
            playlist += f"file '{tmp}/{i:03}.png'\nduration {seconds}\n"
        browser.close()
        Path(tmp, "list.txt").write_text(playlist + f"file '{tmp}/{len(frames) - 1:03}.png'\n")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", f"{tmp}/list.txt", "-vf",
                        "fps=25,format=yuv420p", "-t", str(sum(f[2] for f in frames)), "-c:v", "libx264", "-crf", "18", "-movflags", "+faststart", str(target)], check=True)
    print(f"{target}: {sum(f[2] for f in frames):.0f} s, {len(frames)} frames, {'Sentry' if cloud else 'LOCAL'} data")


# Row 13 and row 17 on the scanned page, in the 884-pixel-wide view: left, top, width, height.
BOX13, BOX17 = (50, 96, 784, 108), (50, 338, 784, 70)

if __name__ == "__main__":
    main()
