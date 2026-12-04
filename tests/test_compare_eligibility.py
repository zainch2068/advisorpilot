"""Catalog comparison (normalised codes, equivalencies, buckets) and the next-semester eligibility engine."""
import planner
from compare import apply_equivalencies, compare
from records import finalize

AUDIT = {"program": "Computer Science", "total_credits": 30, "min_cgpa": 2.0, "min_upper_level_courses": 1,
         "requirements": [
             {"group": "Core", "type": "all_of", "courses": ["COMP 102", "COMP 111", "COMP 200", "MATH 111", "COMP 300"]},
             {"group": "Religion", "type": "one_of", "courses": ["ISLM 101", "CRST 152"]},
             {"group": "Electives", "type": "credits_from", "credits": 6, "depts": ["CSCS"]}]}


def transcript(rows):
    recs, errors = finalize(rows)
    assert not errors, errors
    return {"courses": [r.model_dump(mode="json") for r in recs]}


TR = transcript([
    {"term": "Fall 2025", "code": "comp-102", "grade": "A", "credits_attempted": 4},
    {"term": "Fall 2025", "code": "MATH 111", "grade": "F", "credits_attempted": 3},
    {"term": "Fall 2025", "code": "HIST 101", "grade": "B", "credits_attempted": 3},
    {"term": "Spring 2026", "code": "CSCS 105", "grade": "A", "credits_attempted": 3},
    {"term": "Spring 2026", "code": "PHYS 101", "grade": "B", "credits_attempted": 3},
    {"term": "Fall 2026", "code": "COMP 111", "grade": "IP", "credits_attempted": 4},
])


def test_buckets():
    c = compare(AUDIT, TR)
    assert {x["code"] for x in c["completed"]} == {"COMP 102", "CSCS 105"}
    assert [x["code"] for x in c["in_progress"]] == ["COMP 111"]
    assert set(c["remaining_mandatory"]) == {"COMP 200", "MATH 111", "COMP 300"}
    assert c["remaining_choices"][0]["options"] == ["ISLM 101", "CRST 152"]
    assert c["remaining_electives"][0]["credits_left"] == 3
    assert c["failed_to_repeat"] == [{"code": "MATH 111", "title": "", "grade": "F", "term": "Fall 2025", "required": True}]
    assert {x["code"] for x in c["unmatched"]} == {"HIST 101", "PHYS 101"}


def test_equivalency_only_when_approved():
    maps = [{"from_code": "PHYS 101", "to_code": "MATH 111", "approved": 1}]
    c = compare(AUDIT, TR, maps)
    assert "MATH 111" not in c["remaining_mandatory"]
    assert {"from": "PHYS 101", "to": "MATH 111"} in c["equivalencies_used"]
    assert apply_equivalencies([{"code": "PHYS 101"}], [{"from_code": "PHYS 101", "to_code": "MATH 111", "approved": 0}])[0]["code"] == "PHYS 101"


def test_titles_never_make_courses_equivalent():
    tr = transcript([{"term": "Fall 2025", "code": "CSCS 102", "title": "Programming I", "grade": "A", "credits_attempted": 4}])
    assert "COMP 102" in compare(AUDIT, tr)["remaining_mandatory"]


def _sec(code, sec, days, start, end, credits=3, seats=10, title=""):
    return {"code": code, "section": sec, "title": title or code, "credits": credits, "available": seats, "offer": 30,
            "meetings": [{"days": days, "start": start, "end": end, "room": "S1"}], "detail": {"cid": code}}


PREREQ = {"COMP 200": "COMP 111", "COMP 300": "COMP 200", "MATH 111": "None", "CRST 152": "None", "ISLM 101": "None"}


def make(sections, answers=None):
    ans = {"credits": 12, "current_semester": 3, "target_semesters": 8, "use_summer": "no", **(answers or {})}
    return planner.make_options(AUDIT, TR, ans, "2027SP", sections, lambda d: {"prerequisite": PREREQ.get(d["cid"], "None")})


def test_prerequisites_and_repeats():
    secs = [_sec("COMP 200", "A", "MW", "09:00", "10:15"), _sec("COMP 300", "A", "TR", "09:00", "10:15"),
            _sec("MATH 111", "A", "MW", "11:00", "12:15"), _sec("ISLM 101", "A", "F", "09:00", "11:50")]
    p = make(secs)
    elig = {e["code"]: e for e in p["eligible"]}
    assert "COMP 200" in elig                     # prerequisite COMP 111 is in progress -> counts for next term
    assert "COMP 300" not in elig                 # needs COMP 200, not passed
    assert any("COMP 300" == b["code"] and "prerequisite" in b["why"] for b in p["blocked"])
    assert elig["MATH 111"]["reasons"][0].startswith("repeat")
    for o in p["options"]:
        assert o["validation"]["ok"], o["validation"]
        assert o["total_credits"] <= p["credit_target"]
        assert "COMP 300" not in {c["code"] for c in o["courses"]}


def test_full_sections_and_clashes_excluded():
    secs = [_sec("COMP 200", "A", "MW", "09:00", "10:15", seats=0), _sec("COMP 200", "B", "MW", "11:00", "12:15"),
            _sec("MATH 111", "A", "MW", "11:00", "12:15"), _sec("ISLM 101", "A", "TR", "11:00", "12:15")]
    p = make(secs, {"credits": 6})
    for o in p["options"]:
        used = [(c["code"], c["section"]) for c in o["courses"]]
        assert ("COMP 200", "A") not in used
        assert not ({("COMP 200", "B"), ("MATH 111", "A")} <= set(used))      # same time slot


def test_medical_student_adds_math_101_102_but_total_stays_the_same():
    audit = {**AUDIT, "deficiency": {"courses": ["MATH 101", "MATH 102"], "total_credits": 36}}
    med, ds = planner.effective_audit(audit, TR, {"background": "medical"})
    assert ds["applies"] and med["total_credits"] == AUDIT["total_credits"]
    assert {"MATH 101", "MATH 102"} <= set(planner.gap(med, TR)["must_take"])
    cs, _ = planner.effective_audit(audit, TR, {"background": "computer"})
    assert "MATH 101" not in planner.gap(cs, TR)["must_take"] and cs["total_credits"] == AUDIT["total_credits"]


def test_urdu_exempt_swaps_in_replacement():
    from planner import effective_audit, urdu_codes
    audit = {"total_credits": 132, "requirements": [
        {"group": "General Education", "type": "all_of", "courses": ["UNIV 100", "URDU 101"]}]}
    assert urdu_codes(audit) == ["URDU 101"]
    eff, _ = effective_audit(audit, {"courses": []}, {"urdu_included": "no", "urdu_replacement": "PHIL 101"})
    codes = [c for r in eff["requirements"] for c in r["courses"]]
    assert "URDU 101" not in codes and "PHIL 101" in codes and eff["total_credits"] == 132


def test_elective_options_skip_required_and_taken():
    from planner import elective_options
    audit = {"requirements": [{"group": "Core", "type": "all_of", "courses": ["COMP 300"]},
                              {"group": "Major Electives", "type": "credits_from", "credits": 21, "depts": ["COMP"]}]}
    tr = {"courses": [{"code": "COMP 351", "status": "completed"}]}
    info = {"COMP 300": {"title": "A"}, "COMP 351": {"title": "B"}, "COMP 410": {"title": "C"}, "MATH 301": {"title": "D"}}
    out = elective_options(audit, tr, info)
    assert [c["code"] for c in out["courses"]] == ["COMP 410"] and out["credits"] == 21
