"""手动执行一次「每日更新」： python scripts/daily.py"""
from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.database import SessionLocal  # noqa: E402
from app.services.daily import run_daily  # noqa: E402


def main() -> None:
    with SessionLocal() as db:
        result = run_daily(db, "manual")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
