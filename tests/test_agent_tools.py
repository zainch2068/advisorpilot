"""Agent tools: each one on its own, plus the reviewer catching a section that filled up after planning."""
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments"))

from agent import tools  # noqa: E402
import run_experiments as X  # noqa: E402  (random semester generator used in the experiments)

SAMPLE = (ROOT / "tests" / "samples" / "portal_paste_tabs.txt").read_text()


def scenario(seed=4):
    audit, tr, sections, prereq, passed = X.scenario(random.Random(seed))
    detail = lambda d: {"prerequisite": prereq.get(d["cid"], "None")}
    ans = {"credits": 15, "current_semester": 5, "target_semesters": 8, "use_summer": "no"}
    return audit, tr, sections, detail, ans


def test_transcript_reader_from_paste():
    log = tools.use_log(tools.ToolLog())
    out = tools.transcript_reader(pasted_text=SAMPLE)
    assert len(out["completed"]) == 26 and len(out["in_progress"]) and len(out["registered"])
    assert out["cgpa"] and log.lines()[0].startswith("[Tool Called]: Transcript Reader")


def test_goal_extractor_rules_and_llm_cleanup(monkeypatch):
    msg = "I want to go into AI and finish by 8th semester with 15 credits. Suggest courses for next semester."
    g = tools.goal_extractor(message=msg, use_llm=False)
    assert g["interests"] == ["AI & Data Science"] and g["target_semesters"] == 8
    assert g["credits_per_semester"] == 15 and g["wants_plan"] is True
    # the model's answer is cleaned: unknown interests and impossible numbers are dropped
    monkeypatch.setattr(tools.gemma, "_ask", lambda *a, **k: {"interests": ["Rocket Science", "Web & Mobile"],
                                                              "credits_per_semester": 40, "target_semesters": 8,
                                                              "wants_plan": False})
    g = tools.goal_extractor(message="I like building web apps")
    assert g["interests"] == ["Web & Mobile"] and g["credits_per_semester"] is None and g["source"] == "llm"


def test_catalog_search_filters_department():
    audit, tr, sections, detail, ans = scenario()
    out = tools.catalog_search(term="2027SP", department="CSCS", fetch=lambda t: sections)
    assert out["sections"] == sections and all(s["code"].startswith("CSCS") for s in out["department_sections"])


def test_eligibility_timetable_reviewer_and_fix():
    audit, tr, sections, detail, ans = scenario()
    st = tools.eligibility_checker(audit=audit, transcript=tr, answers=ans, term="2027SP", sections=sections,
                                   detail_fn=detail)
    plan = tools.timetable_builder(state=st)
    assert plan["options"]
    assert tools.plan_reviewer(plan=plan, sections=sections)["ok"]
    # a section fills up after planning: the reviewer must catch it and the rebuild must avoid it
    first = plan["options"][0]["courses"][0]
    for s in sections:
        if s["code"] == first["code"]:
            s["available"] = 0
    rev = tools.plan_reviewer(plan=plan, sections=sections)
    assert not rev["ok"] and first["code"] in rev["drop"]
    fixed = tools.timetable_builder(state=st, exclude=rev["drop"])
    assert first["code"] not in {c["code"] for o in fixed["options"] for c in o["courses"]}
    assert tools.plan_reviewer(plan=fixed, sections=sections)["ok"]


def test_file_saver_writes_markdown_and_json(tmp_path):
    audit, tr, sections, detail, ans = scenario()
    log = tools.use_log(tools.ToolLog())
    st = tools.eligibility_checker(audit=audit, transcript=tr, answers=ans, term="2027SP", sections=sections,
                                   detail_fn=detail)
    plan = tools.timetable_builder(state=st)
    out = tools.file_saver(username="test user", plan=plan, answers=ans, goal={"interests": []},
                           review={"ok": True, "problems": [], "notes": []}, explanation="Because.",
                           tool_log=log.lines(), out_dir=tmp_path)
    md = Path(out["markdown"]).read_text()
    assert "Recommended plan" in md and "[Tool Called]: Timetable Builder" in md
    assert Path(out["json"]).exists() and "test_user" in out["json"]


def test_goal_keywords_v2_fixes():
    """Errors found in the 10-profile evaluation (v1): 'engineer' over-read, 'cybersecurity' missed."""
    g = lambda m: tools._rules_goal(m)["interests"]
    assert g("I want to become a machine learning engineer") == ["AI & Data Science"]
    assert g("I like cybersecurity and networking") == ["Cybersecurity & Networks"]
    assert g("Is a CGPA of 3.2 good enough for a master's abroad?") == []
