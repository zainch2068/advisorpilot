# Screenshots for the AIRI report

Put these three PNG files here (exact names), then run `python report/build_report.py` to rebuild the report.

| File | How to take it |
|---|---|
| `ollama_running.png` | PowerShell: `ollama run qwen3.5:2b`, type *Give me 5 viral LinkedIn post ideas about AI internships.* — screenshot the answer (Win+Shift+S). |
| `demo_output.png` | `python run.py` → Advisor chat → pick a term → ask for a plan → open “Agent steps and tool calls” → screenshot the plan and the tool log. |
| `saved_file_output.png` | Open the saved plan in `outputs\plans\<your username>\…md` (VS Code preview or Notepad) → screenshot. |

Optional extras (also picked up by the report if present): `terminal_demo.png` (`python demo.py`), `setup.png`.
