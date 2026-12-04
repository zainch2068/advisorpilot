"""End-to-end through the HTTP API: sign up, save courses, students kept apart."""
import functools
import http.server
import threading

import pytest
import requests
from conftest import ROOT


@pytest.fixture
def api(tmp_db, monkeypatch):
    import server
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(server.Handler, directory=str(ROOT / "frontend")))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    s = requests.Session()

    def call(method, path, body=None):
        r = s.request(method, base + path, json=body)
        return r.status_code, r.json()
    yield call, s
    srv.shutdown()


def login(call, s, name):
    _, j = call("POST", "/api/signup", {"username": name, "password": "secret12"})
    s.headers["Authorization"] = "Bearer " + j["token"]


def test_save_courses(api):
    call, s = api
    assert call("GET", "/api/me")[0] == 401
    login(call, s, "student1")
    st, bad = call("POST", "/api/transcript/confirm", {"data": {"courses": [{"code": "XX", "grade": "A", "credits_attempted": 3}]}})
    assert st == 400
    rows = [{"term": "Fall 2025", "code": "COMP 102", "grade": "A", "credits_attempted": 4},
            {"term": "Fall 2025", "code": "MATH 111", "grade": "F", "credits_attempted": 3},
            {"term": "Spring 2027", "code": "COMP 311", "grade": "IP", "credits_attempted": 3}]
    st, ok = call("POST", "/api/transcript/confirm", {"data": {"courses": rows}})
    assert st == 200 and ok["courses"] == 3
    saved = call("GET", "/api/transcript")[1]["transcript"]
    assert {c["status"] for c in saved["courses"]} == {"completed", "failed", "in_progress"}


def test_users_are_isolated(api):
    call, s = api
    login(call, s, "aaa")
    call("POST", "/api/transcript/confirm", {"data": {"courses": [{"code": "COMP 102", "grade": "A", "credits_attempted": 4}]}})
    login(call, s, "bbb")
    assert call("GET", "/api/transcript")[1]["transcript"] is None


def test_agent_in_advisor_chat(api, monkeypatch, tmp_path):
    """The web app's advisor chat runs the LangGraph agent: plan, tool log, saved files only for their owner."""
    import random
    import sys
    sys.path.insert(0, str(ROOT / "experiments"))
    import db
    import run_experiments as X
    from agent import tools
    audit, tr, sections, prereq, passed = X.scenario(random.Random(11))
    audit["total_credits"] = 51
    monkeypatch.setattr(tools.PORTAL, "sections", lambda t, *a: sections)
    monkeypatch.setattr(tools, "cached_detail", lambda d: {"prerequisite": prereq.get(d["cid"], "None")})
    monkeypatch.setattr(tools.gemma, "_ask", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no model")))
    monkeypatch.setattr(tools.gemma, "explain_option", lambda *a: (_ for _ in ()).throw(RuntimeError("no model")))
    monkeypatch.setattr(tools, "PLANS_DIR", tmp_path)
    call, s = api
    login(call, s, "agentuser")
    uid = db.user_for(s.headers["Authorization"].split()[1])["user_id"]
    db.save_transcript(uid, tr)
    cid = db.save_catalog("CS", "BS CS (test)", "2023/24", "https://x/t.pdf", b"", audit, 1)
    db.link_catalog(uid, cid, audit); db.confirm_student_catalog(uid, audit)
    db.save_answers(uid, {"credits": 15, "current_semester": 5, "target_semesters": 8, "use_summer": "no"})
    st, d = call("POST", "/api/agent", {"message": "I want AI, suggest my courses for next semester", "term": "2027SP"})
    assert st == 200 and d["plan"]["options"] and len(d["tool_log"]) == 7 and d["files"]["markdown"].endswith(".md")
    st, f = call("GET", "/api/agent/file?name=" + d["files"]["markdown"])
    assert st == 200 and "Recommended plan" in f["content"]
    assert call("GET", "/api/agent/file?name=../../secret.md")[0] == 400
    st, h = call("GET", "/api/chat")
    assert h["messages"][-1]["role"] == "assistant" and "plan for" in h["messages"][-1]["content"]
    login(call, s, "otheruser")                          # another student can't read this student's plan file
    assert call("GET", "/api/agent/file?name=" + d["files"]["markdown"])[0] == 400
