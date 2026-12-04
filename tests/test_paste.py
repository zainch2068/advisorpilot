"""Transcript pasted from the portal page (Ctrl+A, Ctrl+C): rows, in-progress vs registered terms, totals."""
import pathlib

import pytest

from records import finalize
from records.paste import parse_paste

SAMPLES = pathlib.Path(__file__).parent / "samples"


@pytest.mark.parametrize("name", ["portal_paste_tabs.txt", "portal_paste_spaces.txt"])
def test_paste_reads_every_course(name):
    d = parse_paste((SAMPLES / name).read_text())
    rows = d["courses"]
    assert len(rows) == 38 and d["warnings"] == []
    assert d["totals_match"] is True and d["printed_totals"]["quality_points"] == 325.3
    by = {(r["code"], r["term"]): r for r in rows}
    assert by[("COMP 200", "Fall 2025")]["grade"] == "B+" and by[("COMP 200", "Fall 2025")]["quality_points"] == 13.2
    assert by[("COMP 113", "Spring 2025")]["grade"] == "A-" and by[("COMP 113", "Spring 2025")]["credits_attempted"] == 3
    assert by[("MATH 111", "Summer 2025")]["grade"] == "A"
    assert by[("CSCS 105", "Fall 2024")]["title"] == "Basic Electronics"


def test_two_ungraded_terms_oldest_in_progress_newer_registered():
    d = parse_paste((SAMPLES / "portal_paste_tabs.txt").read_text())
    assert d["in_progress_term"] == "Fall 2026" and d["registered_terms"] == ["Spring 2027"]
    grades = {r["term"]: r["grade"] for r in d["courses"] if r["start_date"]}
    assert grades == {"Fall 2026": "IP", "Spring 2027": "REG"}


def test_one_ungraded_term_is_in_progress():
    text = (SAMPLES / "portal_paste_tabs.txt").read_text()
    only_fall = text[text.index("Show/Hide 2026 Fall"):]                 # drop the Spring 2027 block
    d = parse_paste("Unofficial Transcript\n" + only_fall)
    assert d["in_progress_term"] == "Fall 2026" and d["registered_terms"] == []
    assert {r["grade"] for r in d["courses"] if r["start_date"]} == {"IP"}


def test_personal_details_are_not_read():
    d = parse_paste((SAMPLES / "portal_paste_spaces.txt").read_text())
    blob = str(d).lower()
    assert "test person" not in blob and "example.com" not in blob and "test street" not in blob


def test_missing_row_is_reported():
    text = (SAMPLES / "portal_paste_tabs.txt").read_text().replace("COMP\t206\tB\tHardware Logic and Design", "")
    d = parse_paste(text)
    assert any("Fall 2025" in w for w in d["warnings"]) and d["totals_match"] is False


def test_registered_rows_save_with_registered_status():
    d = parse_paste((SAMPLES / "portal_paste_tabs.txt").read_text())
    for r in d["courses"]:
        if r["credits_attempted"] is None:
            r["credits_attempted"] = 3                                      # filled from the portal / by the student
    recs, errors = finalize(d["courses"])
    assert not errors
    st = {r.status.value for r in recs}
    assert st == {"completed", "in_progress", "registered"}


def test_garbage_paste():
    d = parse_paste("hello world\nnothing here")
    assert d["courses"] == [] and d["warnings"]
