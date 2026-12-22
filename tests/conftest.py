"""Ensure project root and SDK directory are on sys.path for all tests."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SDK_ROOT = PROJECT_ROOT / "src" / "sdk"

for p in (PROJECT_ROOT, SDK_ROOT):
    s = str(p)
    if s not in sys.path:
        sys.path.insert(0, s)
