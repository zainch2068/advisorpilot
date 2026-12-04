Today, I completed AIRI Team PITB – AI Internship Task 2, where I built an end-to-end Agentic AI assistant using a local LLM through Ollama. 🎓🤖

For this task, I developed AdvisorPilot, an AI agent that plans a university student's next semester. You tell it your goal — "I want to go into AI and finish by 8th semester with 15 credits" — and it reads your transcript and degree audit, checks which required courses are offered, eligible and still have seats, and builds clash-free timetables with backups. It explains every choice and saves the plan as Markdown and JSON.

Under the hood:
🔹 Local LLM: Qwen3.5 2B on Ollama — nothing leaves the laptop
🔹 LangGraph workflow: understand goal → read transcript → search catalog → check eligibility → build timetable → review → save
🔹 7 tools: Transcript Reader, Goal Extractor, Catalog Search, Eligibility Checker, Timetable Builder, Plan Reviewer, File Saver
🔹 Memory in SQLite, every tool call logged
🔹 Tested on 10 student profiles — every timetable passed an independent rule check

This project helped me understand how agentic AI systems work beyond simple chatbot responses. The biggest lesson: let rules make the decisions that must be exact, and let the LLM do the talking — then check what it says.

Tools used: Python, Ollama, Qwen3.5 2B, LangGraph, SQLite, JSON/Markdown, and GitHub.

[GitHub link]

Team: Syed Daniyal Zaidi · Muhammad Uzair

#AgenticAI #Ollama #LocalLLM #LangGraph #Python #ArtificialIntelligence #AIRI #PITB #AIInternship #MachineLearning #GenerativeAI
