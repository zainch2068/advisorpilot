"""The LangGraph workflow end to end, with a fake catalog and a fake model (no portal, no Ollama)."""
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments"))
import run_experiments as X  # noqa: E402

TOOLS = ["Interest & Goal Extractor", "Transcript Reader", "Course Catalog Search", "Eligibility Checker",
         "Timetable Builder", "Plan Reviewer", "File Saver"]


@pytest.fixture
def student(tmp_db, monkeypatch):
    from agent import tools
    monkeypatch.setattr(tools.gemma, "_ask", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no model")))
    audit, tr, sections, prereq, passed = X.scenario(random.Random(11))
    audit["total_credits"] = 51                      # 14 core + 9 elective credits: finishable by semester 8
    db = tmp_db
    uid = db.create_user("ayesha", "pass-1234", "Test Student")
    db.save_transcript(uid, tr)
    cid = db.save_catalog("Computer Science", "BS CS (test)", "2023/24", "https://x/test.pdf", b"", audit, 1)
    db.link_catalog(uid, cid, audit)
    db.confirm_student_catalog(uid, audit)
    db.save_answers(uid, {"credits": 15, "current_semester": 5, "target_semesters": 8, "use_summer": "no"})
    deps = {"fetch": lambda t: sections, "detail_fn": lambda d: {"prerequisite": prereq.get(d["cid"], "None")},
            "explain_fn": lambda o, p, a: "These courses keep you on track. Also try MATH 999.",
            "chat_fn": lambda h, c: "Take ECON 999 next term."}
    return db, uid, deps


def test_plan_path_calls_all_tools_and_saves(student, tmp_path):
    from agent.graph import run_agent
    db, uid, deps = student
    out = run_agent(uid, "ayesha", "I want to go into AI and finish by 8th semester with 15 credits. Suggest courses.",
                    term="2027SP", department="COMP", out_dir=tmp_path, **deps)
    assert out["steps"] == ["load_memory", "understand_goal", "read_transcript", "search_catalog", "check_eligibility",
                            "build_timetable", "review", "explain:llm", "save_plan", "save_memory"]
    called = [c["tool"] for c in out["tool_calls"]]
    assert all(t in called for t in TOOLS)
    assert all(line.startswith("[Tool Called]: ") for line in out["tool_log"])
    assert out["review"]["ok"] and Path(out["files"]["markdown"]).exists() and Path(out["files"]["json"]).exists()
    assert "MATH 999" in out["explanation"] and "[Checked by the rules]" in out["explanation"]   # invented code flagged
    assert db.load_plan(uid)["plan_id"] == out["plan_id"]
    assert db.load_answers(uid)["interests"] == ["AI & Data Science"]                              # goal remembered
    assert [m["role"] for m in db.chat_history(uid)][-2:] == ["user", "assistant"]


def test_chat_path_is_rule_checked(student):
    from agent.graph import run_agent
    db, uid, deps = student
    out = run_agent(uid, "ayesha", "Is my CGPA good enough for a master's?", term="2027SP", **deps)
    assert out["steps"][-2:] == ["chat", "save_memory"] and "Timetable Builder" not in str(out["tool_log"])
    assert "ECON 999" in out["reply"] and "[Checked by the rules]" in out["reply"]


def test_reviewer_problem_triggers_rebuild(student, tmp_path, monkeypatch):
    from agent import graph, tools
    db, uid, deps = student
    real = tools.timetable_builder
    calls = {"n": 0}

    def flaky(state, exclude=()):          # first build returns a plan with a duplicated course
        plan = real(state=state, exclude=exclude)
        calls["n"] += 1
        if calls["n"] == 1 and plan["options"]:
            plan["options"][0]["courses"].append(dict(plan["options"][0]["courses"][0]))
        return plan
    monkeypatch.setattr(tools, "timetable_builder", flaky)
    out = graph.run_agent(uid, "ayesha", "Make me a plan for next semester", term="2027SP", out_dir=tmp_path, **deps)
    assert out["steps"].count("build_timetable") == 2 and out["rebuilds"] == 1 and out["review"]["ok"]


def test_behind_schedule_asks_before_planning(student, tmp_path):
    from agent.graph import run_agent
    db, uid, deps = student
    db.save_answers(uid, {"credits": 9, "current_semester": 8, "target_semesters": 8, "use_summer": "no"})
    out = run_agent(uid, "ayesha", "Plan my next semester please", term="2027SP", out_dir=tmp_path, **deps)
    assert out["needs_choice"] and "build_timetable" not in out["steps"] and "Tell me which" in out["reply"]
    assert db.load_plan(uid) is None


def test_missing_setup_stops_early(tmp_db):
    from agent.graph import run_agent
    uid = tmp_db.create_user("newbie", "pass-1234", "")
    out = run_agent(uid, "newbie", "plan please", term="2027SP", fetch=lambda t: [])
    assert out["steps"] == ["load_memory"] and "transcript" in out["error"].lower()
