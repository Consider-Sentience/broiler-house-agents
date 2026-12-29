"""Looks for API keys in saved results, so nothing with a key in it is ever uploaded.

    python -m broiler_sim.key_check results

Names the files, never the key. Exits with an error if it finds one."""
import os
import re
import sys
from pathlib import Path

LOOKS_LIKE_A_KEY = re.compile(rb"sk-(?:or|proj|ant|svcacct)-[A-Za-z0-9_\-]{16,}|Bearer\s+[^\s\"']{16,}")


def files_with_keys(folder):
    own = os.environ.get("OPENROUTER_API_KEY", "").strip().encode()
    found = []
    for p in sorted(Path(folder).rglob("*")):
        if p.is_file():
            data = p.read_bytes()
            if LOOKS_LIKE_A_KEY.search(data) or (len(own) >= 8 and own in data):
                found.append(p)
    return found


if __name__ == "__main__":
    bad = files_with_keys(sys.argv[1] if len(sys.argv) > 1 else "results")
    for p in bad:
        print(f"Found what looks like an API key in {p}")
    sys.exit(1 if bad else 0)
