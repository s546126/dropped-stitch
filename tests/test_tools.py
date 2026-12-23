import pytest

from dropped_stitch.agent import Bench, EvidenceBench, LedgerBench
from dropped_stitch.needle import NotationError, count, expand, tidy

SHAWL = [
    {"row": 1, "repeat": "yo, k2tog, k7, k2tog, yo, k1"},
    {"row": 3, "repeat": "k1, yo, k2tog, k5, k2tog, yo, k2"},
    {"row": 5, "repeat": "yo, k2tog, yo, k2tog, k3, k2tog, yo, k2tog, yo, k1"},
    {"row": 7, "repeat": "k1, yo, k2tog, yo, k2tog, k1, k2tog, yo, k2tog, yo, k2"},
    {"row": 9, "repeat": "yo, k2tog, yo, k2tog, yo, sk2p, yo, k2tog, yo, k2tog, yo, k1"},
    {"row": 11, "repeat": "k2tog, yo, k2tog, yo, k3, yo, k2tog, yo, k2tog, k1"},
    {"row": 13, "before_star": "k1", "repeat": "yo, k2tog, yo, k5, yo, k2tog, yo, sl1, k2tog"},
    {"row": 15, "before_star": "k1", "repeat": "k2tog, yo, k7, yo, k2tog, k1"},
    {"row": 17, "before_star": "k2tog", "repeat": "yo, k9, yo, sk2p"},
]
REPAIRED = [r | {"repeat": r["repeat"].replace("sl1, k2tog", "sk2p")} for r in SHAWL]
SHIELD_11 = {"row": 11, "problem": "15 in, 16 out", "correction": "?"}


def test_groups_expand():
    assert expand("k2, (yo, k2tog)x2") == ["k", "k", "yo", "k2tog", "yo", "k2tog"]


@pytest.mark.parametrize("bad", ["k2, wat3", "(k2", "k2)x2", ""])
def test_nonsense_is_rejected(bad):
    with pytest.raises(NotationError):
        count(bad)


@pytest.mark.parametrize("written, stitches", [
    ("*yo, k2tog, k1, repeat", ["yo", "k2tog", "k"]),
    ("* k1, m1 (repeat)", ["k", "yo"]),
    ("sl1, k2tog, psso", ["sk2p"]),
    ("k2tog-tbl, k 2", ["k2togtbl", "k", "k"]),
    ("sl1, k2tog", ["sl", "k2tog"]),
])
def test_tidy_reads_common_shorthand_without_adding_stitches(written, stitches):
    assert expand(tidy(written)) == stitches


def test_1_0_rejected_the_shorthand_the_model_writes():
    assert "error" in Bench("shawl-diamond").run("knit_row", {"row": 1, "shorthand": "*yo, k2tog, repeat"})


def test_1_0_judges_later_rows_against_a_stale_needle():
    bench = Bench("shield")
    bench.needle = 15
    assert "error" in bench.knit_row(11, "*k1, yo, k2tog, yo, k3, k2tog, k4, yo, k2tog, yo, k1")
    stale = bench.knit_row(13, "k1, yo, k2tog, yo, k3, k2tog, k2togtbl, k3, yo, k2tog, yo, k1")
    assert stale["fits"] is False  # row 13 is right; the needle never moved past row 11


def test_1_1_lets_a_silent_repair_through():
    out = LedgerBench("shawl-diamond").knit_rows(REPAIRED)
    assert out["gaps"] == []  # every row fits, because the misprint was corrected on the way in


def test_1_2_rejects_the_silent_repair():
    out = EvidenceBench("shawl-diamond").knit_rows(REPAIRED)
    assert [r["row"] for r in out["rows"]] == [13]


def test_1_2_finds_the_gap_when_knitted_as_printed():
    bench = EvidenceBench("shawl-diamond")
    assert bench.knit_rows(SHAWL)["gaps"] == [
        {"after_row": 13, "at_row": 15, "stitches_left": 13, "stitches_needed": 12}]
    assert bench.submit_report([], "fine")["accepted"] is False
    assert bench.report is None
    assert bench.submit_report([{"row": 13, "problem": "p", "correction": "c"}], "s")["accepted"] is True


def test_1_2_needs_the_star_and_every_row():
    bench = EvidenceBench("shawl-diamond")
    rows = [r for r in SHAWL if r["row"] != 3]
    rows[-1] = {"row": 17, "repeat": "k2tog, yo, k9, yo, sk2p"}
    assert {r["row"] for r in bench.knit_rows(rows)["rows"]} == {3, 17}


def test_1_2_rejects_an_accusation_without_a_gap():
    bench = EvidenceBench("shield")
    bench.gaps = []
    out = bench.submit_report([SHIELD_11], "row 11 grows")
    assert out["accepted"] is False and out["rows_without_a_gap"] == [11]


def test_1_2_will_not_take_a_report_before_knitting():
    assert EvidenceBench("shield").submit_report([], "fine")["accepted"] is False
