"""AdvisorPilot workflow (LangGraph).

    load_memory -> understand_goal --(asks for a plan)--> read_transcript -> search_catalog -> check_eligibility
                                 |                                                   |  (behind schedule, no choice yet)
                                 |                                                   v
                                 |                                                 save_memory
                                 |                     build_timetable <-- review (problems: drop course, max 2 rebuilds)
                                 |                                            | ok
                                 |                                         explain -> save_plan -> save_memory -> END
                                 +--(anything else)--> chat -> save_memory -> END

The graph order is fixed (reliable on a small local model). The LLM is used for two things only: reading the
student's goal from the message (Goal Extractor) and writing explanations / chat replies, which the rules check.
"""
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

import advice
import compare
import db
import gemma
import planner
from agent import tools

MAX_REBUILDS = 2


class AgentState(TypedDict, total=False):
    user_id: int
    username: str
    message: str
    term: str
    department: str
    use_llm: bool
    # memory
    answers: dict
    audit: dict
    transcript: dict
    history: list
    last_plan: dict | None
    # working data
    goal: dict
    route: str
    reader: dict
    catalog: dict
    eligibility: Any
    plan: dict
    review: dict
    drop: list
    rebuilds: int
    needs_choice: bool
    fix: bool
    explanation: str
    files: dict
    plan_id: int
    reply: str
    error: str
    steps: list


def _step(state, name):
    print(f"[Agent] {name}", flush=True)
    return (state.get("steps") or []) + [name]


def _deps(config):
    return (config or {}).get("configurable", {})


# ================================================================ nodes
def load_memory(state: AgentState, config=None):
    """Student profile from SQLite: settings, transcript, confirmed catalog, chat history, last plan."""
    uid = state["user_id"]
    t, c = db.load_transcript(uid), db.student_catalog(uid)
    out = {"steps": _step(state, "load_memory"), "answers": db.load_answers(uid),
           "history": db.chat_history(uid), "last_plan": db.load_plan(uid)}
    if not t:
        return {**out, "error": "No transcript yet — paste your Unofficial Transcript page first."}
    if not c or not c["confirmed"]:
        return {**out, "error": "Choose and confirm your department's degree audit first."}
    maps = db.equivalencies(c["catalog_id"])
    return {**out, "audit": c["data"],
            "transcript": {**t, "courses": compare.apply_equivalencies(t.get("courses", []), maps)}}


def understand_goal(state: AgentState, config=None):
    """Interest & Goal Extractor, then update the saved settings with what the student said."""
    goal = tools.goal_extractor(message=state["message"], use_llm=state.get("use_llm", True))
    ans = dict(state.get("answers") or {})
    if goal["credits_per_semester"]:
        ans["credits"] = goal["credits_per_semester"]
    if goal["target_semesters"]:
        ans["target_semesters"] = goal["target_semesters"]
    if goal["interests"]:
        ans["interests"] = goal["interests"]
    if goal["use_summer"] is not None:
        ans["use_summer"] = "yes" if goal["use_summer"] else "no"
    if goal["career_goal"]:
        ans["career_goal"] = goal["career_goal"]
    ans.setdefault("credits", 15)
    ans.setdefault("target_semesters", 8)
    ans.setdefault("current_semester", planner.semesters_done(state["transcript"]) + 1)
    if state.get("term"):
        ans["term"] = state["term"]
    db.save_answers(state["user_id"], ans)
    route = "plan" if (goal["wants_plan"] or state.get("route") == "plan") and state.get("term") else "chat"
    return {"steps": _step(state, "understand_goal"), "goal": goal, "answers": ans, "route": route}


def read_transcript(state: AgentState, config=None):
    reader = tools.transcript_reader(saved=state["transcript"], audit=state["audit"])
    return {"steps": _step(state, "read_transcript"), "reader": {k: v for k, v in reader.items() if k != "transcript"}}


def search_catalog(state: AgentState, config=None):
    fetch = _deps(config).get("fetch")
    cat = tools.catalog_search(term=state["term"], department=state.get("department", ""), fetch=fetch)
    return {"steps": _step(state, "search_catalog"), "catalog": cat}


def check_eligibility(state: AgentState, config=None):
    ans = dict(state["answers"])
    prog = (state["audit"].get("program") or "").lower()
    ans["normal_max"] = 19 if "computer" in prog else 17
    st = tools.eligibility_checker(audit=state["audit"], transcript=state["transcript"], answers=ans,
                                   term=state["term"], sections=state["catalog"]["sections"],
                                   detail_fn=_deps(config).get("detail_fn"))
    f = st["feasibility"]
    out = {"steps": _step(state, "check_eligibility"), "eligibility": st, "rebuilds": 0, "drop": []}
    if f.get("danger") and not f.get("chosen"):
        opts = []
        if f.get("increase_to"):
            opts.append(f"take {f['increase_to']} credit hours per semester")
        if f.get("overload_needed"):
            opts.append(f"take an overload of {f['overload_needed']} credit hours (needs advisor approval)")
        opts.append(f"add {f['extra_semesters']} semester(s) and finish in semester {f['extra_target']}")
        out.update(needs_choice=True, reply=f"{f['message']} You can: " + "; or ".join(opts)
                   + ". Tell me which you prefer (or choose it in the app) and I'll build the plan.")
    return out


def build_timetable(state: AgentState, config=None):
    plan = tools.timetable_builder(state=state["eligibility"], exclude=state.get("drop") or [])
    return {"steps": _step(state, "build_timetable"), "plan": plan}


def review(state: AgentState, config=None):
    r = tools.plan_reviewer(plan=state["plan"], sections=state["catalog"]["sections"], goal=state.get("goal"))
    fix = not r["ok"] and bool(r["drop"]) and state.get("rebuilds", 0) < MAX_REBUILDS
    out = {"steps": _step(state, "review"), "review": r, "fix": fix}
    if fix:            # take the problem courses out and build again
        out.update(drop=sorted(set(state.get("drop") or []) | set(r["drop"])), rebuilds=state.get("rebuilds", 0) + 1)
    return out


def _rule_explanation(plan, answers):
    if not plan["options"]:
        return plan.get("message") or "No timetable fits right now."
    o = plan["options"][0]
    req = [c["code"] for c in o["courses"] if any("required" in r for r in c.get("reasons") or [])]
    likes = [c["code"] for c in o["courses"] if planner.interest_match(c.get("title"), answers.get("interests"))]
    text = (f"This {o['total_credits']:g}-credit plan for {plan['term_name']} has no time clashes and only courses "
            f"you are eligible for.")
    if req:
        text += f" {', '.join(req)} {'is' if len(req) == 1 else 'are'} required for graduation."
    if likes:
        text += f" {', '.join(likes)} match{'es' if len(likes) == 1 else ''} your interest in {', '.join(answers.get('interests'))}."
    msg = (plan.get("feasibility") or {}).get("message")
    return text + (f" {msg}" if msg else "")


def explain(state: AgentState, config=None):
    """The LLM explains the recommended plan; the rules check every course code it mentions."""
    plan, ans = state["plan"], state["answers"]
    text, source = "", "rules"
    fn = _deps(config).get("explain_fn") or gemma.explain_option
    if plan["options"] and state.get("use_llm", True):
        try:
            text, source = fn(plan["options"][0], plan, ans), "llm"
        except Exception as e:  # noqa: BLE001
            print(f"[Agent] explanation by the model failed ({type(e).__name__}); using the rule summary", flush=True)
    if not text:
        text = _rule_explanation(plan, ans)
    allowed = {c["code"] for o in plan["options"] for c in o["courses"]} | {e["code"] for e in plan["eligible"]}
    notes = advice.check_reply(text, {"allowed": allowed, "taken": set(plan["gap"]["passed"]), "elective_depts": set()})
    if notes:
        text += "\n\n[Checked by the rules] " + " ".join(notes)
    return {"steps": _step(state, "explain:" + source), "explanation": text}


def save_plan(state: AgentState, config=None):
    plan = state["plan"]
    pid = db.save_plan(state["user_id"], state["term"], plan)
    files = tools.file_saver(username=state["username"], plan=plan, answers=state["answers"], goal=state.get("goal"),
                             review=state.get("review"), explanation=state.get("explanation", ""),
                             tool_log=tools._CURRENT["log"].lines() if tools._CURRENT["log"] else [],
                             out_dir=_deps(config).get("out_dir"))
    if plan["options"]:
        o = plan["options"][0]
        reply = (f"Here's your plan for {plan['term_name']} ({o['total_credits']:g} credit hours, no clashes): "
                 + ", ".join(f"{c['code']} {c['title']} (sec {c['section']})" for c in o["courses"]) + ". "
                 + (f"I also made {len(plan['options']) - 1} backup plan(s). " if len(plan["options"]) > 1 else "")
                 + "\n\n" + state.get("explanation", ""))
    else:
        reply = state.get("explanation") or "I couldn't build a timetable for this term."
    r = state.get("review") or {}
    if r.get("problems"):
        reply += "\n\nStill to check: " + "; ".join(r["problems"])
    return {"steps": _step(state, "save_plan"), "files": files, "plan_id": pid, "reply": reply}


def chat(state: AgentState, config=None):
    """Advisor conversation grounded in the student's record; course codes in the reply are rule-checked."""
    last = (state.get("last_plan") or {}).get("plan")
    ctx = advice.build(state["audit"], state["transcript"], state["answers"], last)
    hist = (state.get("history") or []) + [{"role": "user", "content": state["message"]}]
    fn = _deps(config).get("chat_fn") or gemma.chat
    try:
        if not state.get("use_llm", True):
            raise RuntimeError("model switched off")
        reply = fn(hist, ctx["context"])
        notes = advice.check_reply(reply, ctx)
        if notes:
            reply += "\n\n[Checked by the rules]\n" + "\n".join("• " + n for n in notes)
    except Exception as e:  # noqa: BLE001
        reply = (f"(The AI model isn't answering: {type(e).__name__}.) "
                 + advice.opening(ctx, state.get("username", ""))
                 + " To get a timetable, choose a term and ask me for a plan.")
    return {"steps": _step(state, "chat"), "reply": reply}


def save_memory(state: AgentState, config=None):
    uid = state["user_id"]
    db.add_chat(uid, "user", state["message"])
    db.add_chat(uid, "assistant", state.get("reply") or state.get("error") or "")
    return {"steps": _step(state, "save_memory")}


# ================================================================ graph
def _after_memory(state):
    return "end" if state.get("error") else "goal"


def _after_goal(state):
    return state["route"]


def _after_eligibility(state):
    return "ask" if state.get("needs_choice") else "build"


def _after_review(state):
    return "rebuild" if state.get("fix") else "explain"


def build_graph():
    g = StateGraph(AgentState)
    for name, fn in [("load_memory", load_memory), ("understand_goal", understand_goal),
                     ("read_transcript", read_transcript), ("search_catalog", search_catalog),
                     ("check_eligibility", check_eligibility), ("build_timetable", build_timetable),
                     ("review", review), ("explain", explain), ("save_plan", save_plan), ("chat", chat),
                     ("save_memory", save_memory)]:
        g.add_node(name, fn)
    g.add_edge(START, "load_memory")
    g.add_conditional_edges("load_memory", _after_memory, {"goal": "understand_goal", "end": END})
    g.add_conditional_edges("understand_goal", _after_goal, {"plan": "read_transcript", "chat": "chat"})
    g.add_edge("read_transcript", "search_catalog")
    g.add_edge("search_catalog", "check_eligibility")
    g.add_conditional_edges("check_eligibility", _after_eligibility, {"build": "build_timetable", "ask": "save_memory"})
    g.add_edge("build_timetable", "review")
    g.add_conditional_edges("review", _after_review, {"rebuild": "build_timetable", "explain": "explain"})
    g.add_edge("explain", "save_plan")
    g.add_edge("save_plan", "save_memory")
    g.add_edge("chat", "save_memory")
    g.add_edge("save_memory", END)
    return g.compile()


GRAPH = None


def run_agent(user_id: int, username: str, message: str, term: str = "", department: str = "",
              use_llm: bool = True, plan: bool = False, **deps) -> dict:
    """One turn of the agent. Returns the final state plus the tool log lines.
    deps (for tests): fetch(term)->sections, detail_fn, explain_fn, chat_fn, out_dir."""
    global GRAPH
    GRAPH = GRAPH or build_graph()
    log = tools.use_log(tools.ToolLog())
    state = {"user_id": user_id, "username": username, "message": message, "term": term,
             "department": department, "use_llm": use_llm, "steps": []}
    if plan:
        state["route"] = "plan"
    final = GRAPH.invoke(state, config={"configurable": deps, "recursion_limit": 40})
    final["tool_log"] = log.lines()
    final["tool_calls"] = log.calls
    return final
