"""Course-code normalisation: "comp-102", "COMP102" -> "COMP 102"."""
import re


def normalize_code(v) -> str | None:
    m = re.match(r"^\s*([A-Za-z]{2,5})\s*[-_ ]?\s*(\d{3}[A-Za-z]?)\s*$", str(v or ""))
    return f"{m.group(1).upper()} {m.group(2).upper()}" if m else None
