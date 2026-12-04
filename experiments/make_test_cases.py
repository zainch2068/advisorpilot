"""Writes tests/test_cases.md and tests/error_analysis.md (AIRI Task 2 format) from the 10-profile runs.

    python experiments/agent_profiles.py --llm      # first (or without --llm for rules only)
    python experiments/make_test_cases.py

Uses the run with the local model if it exists (experiments/results/agent_runs_llm), otherwise the rules-only run.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "experiments" / "results"

# Weak or failed responses found while building and testing, with the fix that was applied (all real).
FIXED = [
    ("Any AI answer (first model, Gemma 3 4B)", "Laptop froze while the model ran",
     "4B model plus browser filled an 8 GB laptop; all CPU threads used",
     "Switched to Qwen3.5 2B, half the CPU threads, model unloaded after 5 min, model preloaded when the page opens"),
    ("“Explain this option”", "Explanation box stayed empty",
     "Small model returned JSON with a different key ({\"explanation\": …}) or was cut off at 220 tokens",
     "Ask for plain sentences, strip any JSON / code-fence / think wrapper, 300 tokens, show an error instead of a blank"),
    ("Explanation of a 2-course plan", "Model invented a warning (“unscheduled final exam… grade C”)",
     "Prompt said “mention any warning” even when there was none",
     "Prompt now: use only the facts given; never mention warnings, exams or grade rules unless listed"),
    ("Advisor reply naming “comp 455”", "Rule check missed course codes written in lower case",
     "Code pattern only matched upper case",
     "Lower case accepted for real FCCU department prefixes; recall 0.80 → 1.00 with no false alarms"),
    ("P01 “machine learning engineer”", "Goal Extractor added Software Engineering as an interest",
     "“engineer” was a Software Engineering keyword",
     "Removed bare “engineer”; interests now need a field word (software, programming, backend…)"),
    ("P04 “I like cybersecurity”", "Interest not recognised",
     "Keywords “cyber” / “security” only matched as whole words, not inside “cybersecurity”",
     "Word-start patterns (\\bcyber…, \\bnetwork…); regression test added"),
    ("First question after opening the page", "Answer took ~53 s; 26 s of it was loading the model",
     "Model loaded only on the first request", "Pages call /api/warm on open so the model loads in the background"),
]
IMPROVEMENTS = [
    "Use a stronger local model (e.g. Gemma 4 E4B) on machines with 16 GB RAM for richer explanations.",
    "Let the LLM choose tools itself (tool calling) once a model is reliable enough; today the graph order is fixed.",
    "Better interest matching for electives: course descriptions instead of title keywords (e.g. “Database Systems” is not AI).",
    "User feedback loop: “swap COMP 451 for an elective” edits the plan instead of rebuilding from scratch.",
    "Export the plan to the calendar and alert when a chosen section fills up during registration.",
]


def rel(p):
    p = str(p or "")
    return p[p.index("experiments"):] if "experiments" in p else p


def useful(r):
    if not r["errors"]:
        return "Yes"
    if r["checks"].get("plan_valid") or r["checks"].get("route"):
        return "Partly"
    return "No"


def main():
    run = RES / "agent_runs_llm" if (RES / "agent_runs_llm" / "results.json").exists() else RES / "agent_runs"
    data = json.loads((run / "results.json").read_text())
    model = data.get("model") or "none — rules only (run with --llm for the local model)"
    rows = data["profiles"]
    out = ["# Test cases — AdvisorPilot (AIRI Task 2)", "",
           f"Run: `{rel(run)}` · local model: **{model}** · 10 fictional students on a fixed Spring 2027 sample catalog.",
           "Re-create: `python experiments/agent_profiles.py --llm` then `python experiments/make_test_cases.py`.", "",
           "| # | Input prompt | Tools used | Final output | Saved file | Useful? |", "|---|---|---|---|---|---|"]
    for i, r in enumerate(rows, 1):
        if r.get("option1"):
            final = f"Plan {r['credits']:g}/{r['target']} cr, {r['options']} option(s): " + ", ".join(r["option1"])
        else:
            final = re.sub(r"\s+", " ", r.get("reply", ""))[:160] + ("…" if len(r.get("reply", "")) > 160 else "")
        f = rel((r.get("files") or {}).get("markdown")) or "— (no plan: asked a question / needed a choice)"
        out.append(f"| {i} | {r['message']} | {', '.join(r.get('tools', [])) or '—'} | {final} | `{f}` | {useful(r)} |")
    out += ["", "**Useful?** Yes = every check passed · Partly = plan valid but something in the goal was misread · "
                "No = wrong or missing result. Review these by hand and change the column if you judge differently.", "",
            "## Details", ""]
    for i, r in enumerate(rows, 1):
        out += [f"### {i}. {r['id']}", f"- **Input:** {r['message']}",
                f"- **Goal read:** {r['goal']}", f"- **Agent steps:** {' → '.join(r['steps'])}",
                f"- **Checks:** " + ", ".join(f"{k} {'✅' if v else '❌'}" for k, v in r["checks"].items()),
                f"- **Time:** {r['seconds']} s"]
        if r["errors"]:
            out.append("- **Problems:** " + "; ".join(r["errors"]))
        if r.get("explanation"):
            out.append(f"- **Explanation:** {re.sub(chr(10) + '+', ' ', r['explanation'])[:500]}")
        out.append("")
    (ROOT / "tests" / "test_cases.md").write_text("\n".join(out), encoding="utf-8")

    ea = ["# Error analysis — AdvisorPilot (AIRI Task 2)", "",
          "Weak or failed responses found while building and testing, why they happened, and the fix applied.", "",
          "| # | Test case | Problem found | Possible reason | Fix applied |", "|---|---|---|---|---|"]
    n = 0
    for case, prob, why, fix in FIXED:
        n += 1
        ea.append(f"| {n} | {case} | {prob} | {why} | {fix} |")
    for r in rows:
        for e in r["errors"]:
            n += 1
            ea.append(f"| {n} | {r['id']} ({rel(run).split('/')[-1]}) | {e} | see test_cases.md | open — to fix next |")
    ea += ["", "## Suggested improvements", ""] + [f"{i}. {x}" for i, x in enumerate(IMPROVEMENTS, 1)]
    (ROOT / "tests" / "error_analysis.md").write_text("\n".join(ea) + "\n", encoding="utf-8")
    print("wrote tests/test_cases.md and tests/error_analysis.md from", rel(run))


if __name__ == "__main__":
    main()
