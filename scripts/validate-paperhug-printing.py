#!/usr/bin/env python3
"""Check documented v0.1 printables runtime assumptions without deploying."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
readme = (ROOT / "README.md").read_text(encoding="utf-8")
doc = (ROOT / "docs/printables.md").read_text(encoding="utf-8")
workflow = (ROOT / ".github/workflows/validate.yml").read_text(encoding="utf-8")

supported = (
    "Apple M4, 24 GB unified memory",
    "Ubuntu 24.04, Ryzen 9 8945HS, Radeon 780M, 64 GB RAM",
)
for platform in supported:
    if platform not in readme:
        raise SystemExit(f"README is missing verified platform row: {platform}")
if not re.search(r"Windows, NVIDIA, Intel accelerators\s*\|\s*—\s*\|[^\n]*\|\s*Not supported in v0\.1", readme):
    raise SystemExit("README must keep Windows/NVIDIA/Intel explicitly unsupported")
if "Linux only" not in doc or "paperhug/compose.printing.yml" not in doc:
    raise SystemExit("printables documentation must identify the optional Linux printing override")
if "python3 scripts/validate-paperhug-printing.py" not in workflow:
    raise SystemExit("GitHub validation workflow must run the platform/runtime contract check")

# This is an offline documentation/CI contract check; it deliberately makes no
# claim that GitHub's Ubuntu runner validates hardware or a live CUPS service.
print("printables compatibility contract passed (documented platforms only)")
