"""Academic record validation: course codes, grading rules, repeated courses."""
import pytest

from records import Status, finalize, normalize_code


def test_code_normalisation():
    assert normalize_code("comp-102") == "COMP 102"
    assert normalize_code("COMP497a") == "COMP 497A"
    assert normalize_code("Calculus") is None


def test_grading_rules_and_errors():
    recs, errors = finalize([
        {"term": "Fall 2025", "code": "comp102", "grade": "a-", "credits_attempted": 4},
        {"term": "Fall 2025", "code": "MATH 111", "grade": "F", "credits_attempted": 3},
        {"term": "Spring 2026", "code": "MATH 111", "grade": "B", "credits_attempted": 3},
        {"term": "Spring 2026", "code": "STAT 115", "grade": "W", "credits_attempted": 3},
        {"term": "Spring 2027", "code": "COMP 311", "grade": "IP", "credits_attempted": 3},
        {"code": "Calc", "grade": "A", "credits_attempted": 3},
        {"code": "COMP 999", "grade": "", "credits_attempted": 3},
        {"code": "COMP 998", "grade": "A", "credits_attempted": None},
    ])
    assert len(errors) == 3
    r = {(x.code, x.grade): x for x in recs}
    assert r[("COMP 102", "A-")].quality_points == pytest.approx(14.8) and r[("COMP 102", "A-")].status == Status.COMPLETED
    assert r[("MATH 111", "F")].credits_earned == 0 and r[("MATH 111", "F")].status == Status.FAILED
    assert r[("STAT 115", "W")].status == Status.WITHDRAWN
    assert r[("COMP 311", "IP")].status == Status.IN_PROGRESS


def test_repeated_course_keeps_every_attempt():
    recs, _ = finalize([
        {"term": "Fall 2025", "code": "MATH 111", "grade": "F", "credits_attempted": 3},
        {"term": "Spring 2026", "code": "MATH 111", "grade": "B", "credits_attempted": 3},
    ])
    failed, passed = sorted(recs, key=lambda x: x.grade == "B")
    assert failed.repeated and passed.repeated
    assert passed.counts and not failed.counts
