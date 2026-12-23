"""Verbatim excerpts from Cornelia Mee, *Exercises in Knitting* (1846), public domain."""
from __future__ import annotations

import re
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "patterns"
REPEAT = {"nuns-pattern": 8, "viennoise": 9, "diamond": 24, "rose-leaf": 19, "spider-net": 35,
          "shield": 15, "leaf": 12, "another-leaf": 14, "scarf-centre": 16,
          "shawl-diamond": 12, "fan": 9}
_ORD = ("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth "
        "fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth").split()
ORDINALS = _ORD + [f"twenty-{o}" for o in _ORD[:9]]
_ROW = re.compile(r"^(" + "|".join(sorted(ORDINALS, key=len, reverse=True)) + r") row:--(.*?)(?=\n\n|\Z)",
                  re.I | re.S | re.M)


# Controls. We planted these one-phrase misprints ourselves, to check the agent still finds real faults.
# pattern -> (row, printed, planted)
CONTROLS = {
    "fan": (5, "Knit 2 together, knit 7, knit 2 together.", "Knit 2 together, knit 6, knit 2 together."),
    "leaf": (13, "knit 2 together, knit 2, make 1, knit 3,", "knit 2 together, knit 2, knit 3,"),
    "another-leaf": (6, "Seam 7, knit 2, seam 1, knit 2 together, seam 1,", "Seam 7, knit 2, seam 1, knit 2, seam 1,"),
    "scarf-centre": (9, "make 1, knit 3, make 1, knit 2 together, knit 3,", "make 1, knit 2, make 1, knit 2 together, knit 3,"),
    "nuns-pattern": (3, "pass the slipped stitch over, knit 1, and repeat.", "pass the slipped stitch over, and repeat."),
    "shield": (19, "Knit 2, make 1, knit 2 together, make 1,", "Knit 3, make 1, knit 2 together, make 1,"),
}


@cache
def text(pattern_id: str, control: bool = False) -> str:
    """The pattern as printed, or with our planted misprint."""
    if pattern_id not in REPEAT:
        raise KeyError(f"no pattern {pattern_id!r}; have {sorted(REPEAT)}")
    book = (ROOT / f"{pattern_id}.txt").read_text()
    if not control:
        return book
    row, printed, planted = CONTROLS[pattern_id]
    head = f"{ORDINALS[row - 1].capitalize()} row:--"
    start = book.index(head)
    # Line breaks in the book fall anywhere, so match the phrase across them.
    found = re.compile(r"\s+".join(map(re.escape, printed.split()))).search(book, start)
    end = book.find("\n\n", start)
    if not found or found.end() > (end if end > 0 else len(book)):
        raise ValueError(f"control phrase not in {pattern_id} row {row}")
    return book[:found.start()] + planted + book[found.end():]


@cache
def rows(pattern_id: str, control: bool = False) -> dict[int, str]:
    """Row number -> the printed instruction, exactly as in the book."""
    found = {ORDINALS.index(m[1].lower()) + 1: " ".join(m[2].split()) for m in _ROW.finditer(text(pattern_id, control))}
    for n, printed in found.items():  # "Same as the 13th row."
        if same := re.match(r"same as (?:the )?(\d+)(?:st|nd|rd|th)", printed, re.I):
            found[n] = found[int(same[1])]
    return found
