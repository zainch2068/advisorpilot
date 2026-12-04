"""Run the AdvisorPilot agent from the terminal (the account must be set up in the app first).

    python agent_cli.py --user daniyal --term 2027SP --message "I want to go into AI and finish by 8th semester"
    python agent_cli.py --user daniyal --term 2027SP --plan --message "15 credits please"
    python agent_cli.py --user daniyal --message "Is my CGPA good for a master's?"      (chat only)
Options: --dept COMP   --choice increase|overload|extra   --no-llm   --password (asked if not given)
"""
import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))
import db  # noqa: E402
from agent.graph import run_agent  # noqa: E402


def main():
    p = argparse.ArgumentParser(description="AdvisorPilot — local AI course advisor agent")
    p.add_argument("--user", required=True)
    p.add_argument("--password")
    p.add_argument("--message", required=True)
    p.add_argument("--term", default="", help="e.g. 2027SP, 2027FA")
    p.add_argument("--dept", default="", help="department code to list, e.g. COMP")
    p.add_argument("--plan", action="store_true", help="always build a plan, whatever the message says")
    p.add_argument("--choice", choices=["increase", "overload", "extra"], help="answer to 'behind schedule'")
    p.add_argument("--no-llm", action="store_true", help="rules only (no Ollama)")
    a = p.parse_args()

    try:
        token = db.login(a.user, a.password or getpass.getpass("Password: "))
    except ValueError as e:
        sys.exit(str(e))
    user = db.user_for(token)
    if a.choice:
        db.save_answers(user["user_id"], {**db.load_answers(user["user_id"]), "danger_choice": a.choice})
    out = run_agent(user["user_id"], user["username"], a.message, term=a.term, department=a.dept,
                    use_llm=not a.no_llm, plan=a.plan)
    print("\n" + "=" * 70)
    print("Steps:", " -> ".join(out.get("steps", [])))
    print("\n".join(out.get("tool_log", [])))
    print("=" * 70)
    print(out.get("error") or out.get("reply", ""))
    if out.get("files"):
        print(f"\nSaved: {out['files']['markdown']}\n       {out['files']['json']}")


if __name__ == "__main__":
    main()
