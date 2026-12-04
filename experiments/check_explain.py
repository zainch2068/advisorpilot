"""Diagnose 'Explain this option'.   Run:  python experiments/check_explain.py"""
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import gemma  # noqa: E402

print("1) Model the app uses:", gemma.MODEL)
try:
    tags = [m["name"] for m in requests.get(f"{gemma.OLLAMA}/api/tags", timeout=5).json().get("models", [])]
    print("2) Ollama is running. Installed models:", tags or "NONE")
except Exception as e:  # noqa: BLE001
    sys.exit(f"2) Ollama is NOT reachable: {e}\n   -> open the Ollama app and run this again.")
if not any(t.startswith(gemma.MODEL) for t in tags):
    print(f"   !! '{gemma.MODEL}' is not installed -> this is the problem. Run: ollama pull {gemma.MODEL}")

opt = {"total_credits": 6, "validation": {"warnings": []},
       "courses": [{"code": "COMP 311", "title": "Computer Networks", "credits": 3, "section": "A", "reasons": ["required"]},
                   {"code": "COMP 451", "title": "Compiler Construction", "credits": 3, "section": "B", "reasons": ["required"]}]}
print("3) Asking the model for an explanation (can take a minute)...")
t0 = time.time()
r = requests.post(f"{gemma.OLLAMA}/api/chat", timeout=900, json={
    "model": gemma.MODEL, "stream": False, "think": False,
    "messages": [{"role": "system", "content": gemma.EXPLAIN_PROMPT}, {"role": "user", "content": "Courses: COMP 311, COMP 451"}],
    "options": {"num_predict": 300, "num_thread": gemma.THREADS}})
print(f"   HTTP {r.status_code} in {time.time() - t0:.1f}s")
print("   RAW:", r.text[:1500])
try:
    print("4) App result:", repr(gemma.explain_option(opt, {"term_name": "Spring 2027"}, {})))
except Exception as e:  # noqa: BLE001
    print("4) App ERROR:", type(e).__name__, e)
