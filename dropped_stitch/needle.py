"""A deterministic knitting needle.

It works one repeat of one row written in modern shorthand and counts loops.
No model is involved: given the same shorthand it always returns the same count.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# stitch -> (loops used from the left needle, loops left on the right needle)
STITCHES: dict[str, tuple[int, int]] = {
    "k2tog": (2, 1),
    "k2togtbl": (2, 1),
    "p2tog": (2, 1),
    "k3tog": (3, 1),
    "skp": (2, 1),  # slip 1, knit 1, pass slipped stitch over
    "sk2p": (3, 1),  # slip 1, knit 2 together, pass slipped stitch over
    "sp2p": (3, 1),  # slip 1, purl 2 together, pass slipped stitch over
    "yo": (0, 1),
    "yo2": (0, 2),  # thread twice round the pin
    "pso": (0, -1),  # draw the preceding stitch over the one just made
}
_TOKEN = re.compile(r"\s*(?:(\()|(\))\s*x\s*(\d+)|([a-z]+\d*[a-z]*)|(,))", re.I)
_RUN = re.compile(r"^(k|p|sl)(\d+)$")


class NotationError(ValueError):
    """The shorthand contains something that is not a stitch."""


@dataclass(frozen=True)
class RowCount:
    used: int
    made: int
    stitches: tuple[str, ...]


def expand(notation: str) -> list[str]:
    """Flatten ``k2, (yo, k2tog)x3`` into a list of single stitches."""
    stack: list[list[str]] = [[]]
    pos, text = 0, notation.strip()
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m:
            raise NotationError(f"cannot read {text[pos:pos + 12]!r}")
        pos = m.end()
        if m[1]:
            stack.append([])
        elif m[2]:
            if len(stack) == 1:
                raise NotationError("unbalanced ')'")
            group = stack.pop()
            stack[-1].extend(group * int(m[3]))
        elif m[4]:
            word = m[4].lower()
            run = _RUN.match(word)
            if word in STITCHES:
                stack[-1].append(word)
            elif run:
                stack[-1].extend([run[1]] * int(run[2]))
            else:
                raise NotationError(f"unknown stitch {word!r}")
    if len(stack) != 1:
        raise NotationError("unbalanced '('")
    return stack[0]


def tidy(notation: str) -> str:
    """Accept the shorthand knitters (and models) actually write, not just ours."""
    t = notation.lower().replace("*", " ")
    t = re.sub(r"[;.]", ",", t)
    t = re.sub(r"\(?\brep(eat)?\b.*$", " ", t)
    t = re.sub(r"\bsl ?1,? k2tog,? psso\b", "sk2p", t)
    t = re.sub(r"\bsl ?1,? p2tog,? psso\b", "sp2p", t)
    t = re.sub(r"\bsl ?1,? k1,? psso\b", "skp", t)
    t = re.sub(r"\bk2tog[ -]?tbl\b", "k2togtbl", t)
    t = re.sub(r"\bm1\b", "yo", t)
    t = re.sub(r"\b(k|p|sl) (\d+)\b", r"\1\2", t)
    return re.sub(r"(\s*,)+\s*$|^\s*,", "", t)


def count(notation: str) -> RowCount:
    stitches = expand(notation)
    if not stitches:
        raise NotationError("no stitches")
    used = made = 0
    for s in stitches:
        u, m = STITCHES.get(s, (1, 1))
        used, made = used + u, made + m
    return RowCount(used, made, tuple(stitches))
