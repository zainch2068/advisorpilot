"""A student's academic record: validation (Pydantic), grading rules, repeated courses.

    records, errors = finalize(rows)        # rows typed / picked by the student

Add another university by adding a GradingProfile in grading.py.
"""
from .codes import normalize_code
from .grading import get_profile
from .models import CourseRecord, Status

__all__ = ["finalize", "normalize_code", "CourseRecord", "Status", "get_profile"]


def _mark_repeats(rows, prof):
    """Keep every attempt. The best passing attempt counts; earlier/failed attempts are kept as history."""
    by_code = {}
    for r in rows:
        by_code.setdefault(r.code, []).append(r)
    for code, attempts in by_code.items():
        if len(attempts) < 2:
            continue
        for a in attempts:
            a.repeated = True
        passed = [a for a in attempts if a.status == Status.COMPLETED]
        best = max(passed, key=lambda a: a.grade_points or 0) if passed else None
        for a in attempts:
            if best is not None and a is not best and a.status in (Status.COMPLETED, Status.FAILED):
                a.counts = False
                a.flags.append("repeated — the better attempt counts")


def finalize(rows: list[dict], profile: str = "fccu") -> tuple[list[CourseRecord], list[str]]:
    """Student-confirmed rows -> validated records. Status, earned credits and quality points are recomputed
    from the grading rules, so a corrected grade always gives consistent numbers. Returns (records, errors)."""
    prof = get_profile(profile)
    out, errors = [], []
    for i, r in enumerate(rows, 1):
        code = normalize_code(r.get("code"))
        grade = str(r.get("grade") or "").strip().upper()
        try:
            att = float(r["credits_attempted"]) if r.get("credits_attempted") not in (None, "") else None
        except (TypeError, ValueError):
            att = None
        if not code:
            errors.append(f"Row {i}: '{r.get('code') or ''}' is not a course code like COMP 102.")
            continue
        if not grade or grade not in prof.all_grades:
            errors.append(f"{code}: choose a grade (IP = taking it now, REG = registered for next term).")
            continue
        if att is None or not 0 <= att <= 12:
            errors.append(f"{code}: enter the credit hours.")
            continue
        gp = prof.points.get(grade)
        status = (Status.COMPLETED if grade in prof.passing else Status.FAILED if grade in prof.failing else
                  Status.WITHDRAWN if grade in prof.withdrawn else Status.REGISTERED if grade in prof.registered
                  else Status.IN_PROGRESS)
        earned = att if status in (Status.COMPLETED, Status.IN_PROGRESS, Status.REGISTERED) else 0.0
        out.append(CourseRecord(term=str(r.get("term") or ""), code=code, title=str(r.get("title") or "").strip(),
                                grade=grade, credits_attempted=att, credits_earned=earned,
                                quality_points=round(gp * att, 2) if gp is not None else None, grade_points=gp,
                                status=status, source="manual"))
    _mark_repeats(out, prof)
    for rec in out:
        rec.flags = [f for f in rec.flags if f.startswith("repeated")]
    return out, errors
