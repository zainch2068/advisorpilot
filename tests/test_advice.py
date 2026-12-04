"""Advisor chat: facts given to Gemma, rule check of its replies, and the chat API (Gemma mocked)."""
import advice
from test_api import api, login  # noqa: F401 — fixtures
from test_compare_eligibility import AUDIT, TR


def test_context_has_the_real_facts():
    ctx = advice.build(AUDIT, TR, {"interests": ["AI & Data Science"], "credits": 15}, None)
    text = ctx["context"]
    assert "CGPA" in text and "COMP 200" in text and "MATH 111 (F)" in text
    assert "AI & Data Science" in text
    assert ctx["allowed"] >= {"COMP 200", "MATH 111", "COMP 300", "ISLM 101", "CRST 152"}
    assert "COMP 102" not in ctx["allowed"]                       # already passed


def test_reply_check_flags_codes_the_student_cannot_take():
    ctx = advice.build(AUDIT, TR, {}, None)
    notes = advice.check_reply("Take COMP 200 and MATH 111. COMP 102 is fun. Try CSCS 360 or BIOL 999.", ctx)
    text = " ".join(notes)
    assert "COMP 200" not in text and "MATH 111" not in text      # allowed
    assert "COMP 102: you've already completed" in text
    assert "CSCS 360: could count as an elective" in text
    assert "BIOL 999: not in your remaining requirements" in text


def test_opening_mentions_cgpa_and_asks_about_plans():
    ctx = advice.build(AUDIT, TR, {}, None)
    msg = advice.opening(ctx, "Sara Khan")
    assert msg.startswith("Hi Sara") and "CGPA" in msg and "after graduation" in msg


def test_chat_api(api, monkeypatch):  # noqa: F811
    import gemma
    import server
    call, s = api
    login(call, s, "chatter")
    call("POST", "/api/transcript/confirm", {"data": TR})
    cid = server.db.save_catalog("CS", "CS test", "2023-24", "https://www.fccollege.edu.pk/t.pdf", None, AUDIT, False)
    server.db.link_catalog(1, cid, AUDIT)
    server.db.confirm_student_catalog(1, AUDIT)
    monkeypatch.setattr(gemma, "ollama_status", lambda: {"running": True, "has_model": True, "model": "gemma3:4b"})
    seen = {}

    def fake_chat(history, context):
        seen["history"], seen["context"] = history, context
        return "For AI, take COMP 200 next and repeat MATH 111. Also COMP 102."
    monkeypatch.setattr(gemma, "chat", fake_chat)
    st, d = call("GET", "/api/chat")
    assert st == 200 and d["messages"][0]["role"] == "assistant" and "after graduation" in d["messages"][0]["content"]
    st, r = call("POST", "/api/chat", {"message": "I want to work in AI."})
    assert st == 200 and "COMP 102: you've already completed" in r["reply"]
    assert seen["history"][-1] == {"role": "user", "content": "I want to work in AI.", "created_at": seen["history"][-1]["created_at"]}
    assert "Remaining required" in seen["context"]
    assert len(call("GET", "/api/chat")[1]["messages"]) == 3
    assert len(call("POST", "/api/chat/reset", {})[1]["messages"]) == 1


def test_reply_check_catches_lowercase_codes_but_not_plain_numbers():
    ctx = {"allowed": {"COMP 311"}, "taken": set(), "elective_depts": {"COMP"}}
    assert advice.check_reply("take comp 999 and Comp 455", ctx)[0].startswith("COMP 455")
    assert len(advice.check_reply("take comp 999 and Comp 455", ctx)) == 2
    assert advice.check_reply("You need 132 credits by 2027, class 0900 to 1050.", ctx) == []


def test_explanation_is_plain_text_whatever_the_model_wraps_it_in(monkeypatch):
    import gemma
    opt = {"total_credits": 6, "validation": {"warnings": []},
           "courses": [{"code": "COMP 311", "title": "Networks", "credits": 3, "section": "A", "reasons": ["required"]}]}
    for raw, want in [("Take these now.", "Take these now."), ('{"text": "Good plan."}', "Good plan."),
                      ('```json\n{"explanation": "Balanced load."}\n```', "Balanced load."),
                      ("<think>hmm</think>Fine choice.", "Fine choice.")]:
        class R:
            def raise_for_status(self): pass
            def json(self, raw=raw): return {"message": {"content": raw}}
        monkeypatch.setattr(gemma.requests, "post", lambda *a, **k: R())
        assert gemma.explain_option(opt, {"term_name": "Spring 2027"}, {}) == want
