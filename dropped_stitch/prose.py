"""Reads the book's own prose, literally, without any idea of what was meant.

"Make 1, knit 2 together, and repeat" -> ["yo", "k2tog"]
It covers only the phrases used in patterns/. Anything else raises.
"""
from __future__ import annotations

import re

_N = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8}
_TIMES = r"(?:(\d+) times|twice)"
_THREAD = r"(?:thread|wool)"
_OVER = r",? (?:and )?(?:pass|bring) the slipped (?:stitch|one) over"
_RULES: list[tuple[str, object]] = [
    # "make 1 and knit 2 together twice": the count belongs to the pair joined by "and".
    (rf"make 1 and knit 2 together {_TIMES}", ("yo", "k2tog")),
    (rf"bring the wool forward and knit 1 {_TIMES}", ("yo", "k")),
    (rf"slip 1, knit 2 together{_OVER}", "sk2p"),
    (rf"slip 1, seam 2 together{_OVER}", "sp2p"),
    (rf"slip 1, knit 1{_OVER}", "skp"),
    (r"knit 2 together at the back", "k2togtbl"),
    (r"knit 2 together, taking the back of the stitches", "k2togtbl"),
    (r"and draw the preceding stitch on the right-hand needle over the stitch formed "
     r"by knitting the last 2 together", "pso"),
    (r"knit 2 together", "k2tog"),
    (r"seam 2 together", "p2tog"),
    (rf"pass the {_THREAD} twice over the pin", "yo2"),
    (rf"make 1|(?:bring the )?{_THREAD} forward|(?:pass the )?{_THREAD} round the needle", "yo"),
    (r"knit (\d+)(?: plain)?", "k"),
    (r"seam (\d+)", "p"),
    (r"slip (\d+)", "sl"),
]
_COMPILED = [(re.compile(p), s) for p, s in _RULES]
_SKIP = re.compile(r"[\s,;.]+|and repeat|repeat|and\b")
_GROUP_END = re.compile(rf",? (?:for )?{_TIMES},?\)|\)")
_INLINE_TIMES = re.compile(rf",? {_TIMES}")


class ProseError(ValueError):
    pass


def normalise(text: str) -> str:
    text = re.sub(r"\s+", " ", text.lower()).strip()
    return re.sub(r"\b(" + "|".join(_N) + r")(?= times)", lambda m: str(_N[m[1]]), text)


def _times(m: re.Match) -> int:
    return int(m[1]) if m[1] else 2


def read_row(text: str) -> list[str] | None:
    """Stitches of one printed repeat, or None for a plain 'Seamed.' row."""
    t = normalise(text)
    if re.match(r"(seamed|knit plain)\b", t):
        return None
    if "*" in t:  # what comes before the star is worked once, not in every repeat
        t = t.split("*", 1)[1]
    t = re.sub(r"(,? and)?,? repeat from .*$|,? at the end of the row.*$|, and repeat.*$", "", t)
    out: list[str] = []
    group: list[str] | None = None
    pos = 0
    while pos < len(t):
        if t[pos] == "(":
            group, pos = [], pos + 1
            continue
        if group is not None and (m := _GROUP_END.match(t, pos)):
            if m[0] == ")":
                raise ProseError("group without a count")
            out += group * _times(m)
            group, pos = None, m.end()
            continue
        for rx, stitch in _COMPILED:
            if isinstance(stitch, tuple) and group is not None:
                continue  # inside brackets the count belongs to the brackets
            if m := rx.match(t, pos):
                pos = m.end()
                if isinstance(stitch, tuple):
                    out += list(stitch) * _times(m)
                    break
                made = [stitch] * int(m[1]) if stitch in ("k", "p", "sl") else [stitch]
                if group is None and (r := _INLINE_TIMES.match(t, pos)):
                    made, pos = made * _times(r), r.end()
                (out if group is None else group).extend(made)
                break
        else:
            if not (m := _SKIP.match(t, pos)):
                raise ProseError(f"cannot read {t[pos:pos + 40]!r}")
            pos = m.end()
    return out
