"""The ground truth: what the 1846 text says, and that it adds up."""
import pytest

from dropped_stitch import patterns, truth


@pytest.mark.parametrize("pattern_id", [p for p in patterns.REPEAT if p != "shawl-diamond"])
def test_ten_patterns_add_up_as_printed(pattern_id):
    assert all(r["fits"] for r in truth.ledger(pattern_id))


def test_the_genuine_misprint_is_row_13():
    ledger = {r["row"]: r for r in truth.ledger("shawl-diamond")}
    assert ledger[13]["made"] == 13
    assert [n for n, r in ledger.items() if not r["fits"]] == [15]
    rows = patterns.rows("shawl-diamond")
    assert "pass the slipped stitch over" not in rows[13]
    assert all("slip 1, knit 2 together, pass the slipped stitch over" in rows[n] for n in (9, 17))


def test_adding_the_missing_words_repairs_it():
    from dropped_stitch.needle import count
    assert count("yo, k2tog, yo, k5, yo, k2tog, yo, sl1, k2tog").made == 13
    assert count("yo, k2tog, yo, k5, yo, k2tog, yo, sk2p").made == 12


def test_rows_that_change_the_count_on_purpose():
    assert [r["made"] for r in truth.ledger("fan")] == [15, 15, 13, 11, 9, 15]
    shield = {r["row"]: (r["used"], r["made"]) for r in truth.ledger("shield")}
    assert shield[11] == (15, 16) and shield[25] == (16, 15)


@pytest.mark.parametrize("pattern_id", patterns.CONTROLS)
def test_each_planted_misprint_changes_one_row_and_breaks_the_count(pattern_id):
    row = patterns.CONTROLS[pattern_id][0]
    before, after = patterns.rows(pattern_id), patterns.rows(pattern_id, control=True)
    changed = {n for n in before if before[n] != after[n]}
    # The shield's rows 15 and 17 are "same as the 13th"; no control touches a row others refer to.
    assert changed == {row}
    assert not all(r["fits"] for r in truth.ledger(pattern_id, control=True))
