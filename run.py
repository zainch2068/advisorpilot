"""Start the FCCU Course Advisor:   python run.py   ->  http://localhost:8000/login.html"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))

import server  # noqa: E402

if __name__ == "__main__":
    server.main()
