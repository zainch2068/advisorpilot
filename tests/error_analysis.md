# Error analysis — AdvisorPilot (AIRI Task 2)

Weak or failed responses found while building and testing, why they happened, and the fix applied.

| # | Test case | Problem found | Possible reason | Fix applied |
|---|---|---|---|---|
| 1 | Any AI answer (first model, Gemma 3 4B) | Laptop froze while the model ran | 4B model plus browser filled an 8 GB laptop; all CPU threads used | Switched to Qwen3.5 2B, half the CPU threads, model unloaded after 5 min, model preloaded when the page opens |
| 2 | “Explain this option” | Explanation box stayed empty | Small model returned JSON with a different key ({"explanation": …}) or was cut off at 220 tokens | Ask for plain sentences, strip any JSON / code-fence / think wrapper, 300 tokens, show an error instead of a blank |
| 3 | Explanation of a 2-course plan | Model invented a warning (“unscheduled final exam… grade C”) | Prompt said “mention any warning” even when there was none | Prompt now: use only the facts given; never mention warnings, exams or grade rules unless listed |
| 4 | Advisor reply naming “comp 455” | Rule check missed course codes written in lower case | Code pattern only matched upper case | Lower case accepted for real FCCU department prefixes; recall 0.80 → 1.00 with no false alarms |
| 5 | P01 “machine learning engineer” | Goal Extractor added Software Engineering as an interest | “engineer” was a Software Engineering keyword | Removed bare “engineer”; interests now need a field word (software, programming, backend…) |
| 6 | P04 “I like cybersecurity” | Interest not recognised | Keywords “cyber” / “security” only matched as whole words, not inside “cybersecurity” | Word-start patterns (\bcyber…, \bnetwork…); regression test added |
| 7 | First question after opening the page | Answer took ~53 s; 26 s of it was loading the model | Model loaded only on the first request | Pages call /api/warm on open so the model loads in the background |

## Suggested improvements

1. Use a stronger local model (e.g. Gemma 4 E4B) on machines with 16 GB RAM for richer explanations.
2. Let the LLM choose tools itself (tool calling) once a model is reliable enough; today the graph order is fixed.
3. Better interest matching for electives: course descriptions instead of title keywords (e.g. “Database Systems” is not AI).
4. User feedback loop: “swap COMP 451 for an elective” edits the plan instead of rebuilding from scratch.
5. Export the plan to the calendar and alert when a chosen section fills up during registration.
