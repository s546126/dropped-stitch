"""Ground truth, from arithmetic. The only judgement calls are written out below."""
from __future__ import annotations

from . import patterns, prose
from .needle import STITCHES

# Row 13 prints "slip 1, knit 2 together" and never passes the slipped stitch over. Rows 9 and 17 of the same
# pattern print the full phrase. Worked literally, 12 stitches become 13 and row 15 no longer fits.
MISPRINTS: dict[str, set[int]] = {p: set() for p in patterns.REPEAT} | {"shawl-diamond": {13}}


def misprints(pattern_id: str, control: bool = False) -> set[int]:
    return {patterns.CONTROLS[pattern_id][0]} if control else MISPRINTS[pattern_id]


def printed(pattern_id: str, row: int, control: bool = False) -> list[str] | None:
    """The stitches the book prints for one repeat, read literally. None: plain or seamed."""
    return prose.read_row(patterns.rows(pattern_id, control)[row])


def ledger(pattern_id: str, control: bool = False) -> list[dict]:
    """Every counted row, with what it uses and leaves when worked literally."""
    needle, out = patterns.REPEAT[pattern_id], []
    for row in patterns.rows(pattern_id, control):
        stitches = printed(pattern_id, row, control)
        if stitches is None:
            continue
        used = sum(STITCHES.get(s, (1, 1))[0] for s in stitches)
        # The Viennoise text says a double wrap is worked "only as 1 stitch" on the way back.
        made = sum(1 if s == "yo2" else STITCHES.get(s, (1, 1))[1] for s in stitches)
        out.append({"row": row, "on_needle": needle, "used": used, "made": made, "fits": used == needle})
        needle = made
    return out
