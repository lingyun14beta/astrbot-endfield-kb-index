"""Recompute collab instance status from dates.

用法：
    python tools/recompute_status.py --dry-run
    python tools/recompute_status.py
"""

from __future__ import annotations

import argparse
import json
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "curated" / "data" / "instances.json"

ANNOUNCE_WINDOW_DAYS = 14
OPEN_ENDED_LIVE_DAYS = 90


def parse(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def compute(row: dict, today: date) -> str:
    start = parse(row.get("start_at"))
    end = parse(row.get("end_at"))
    if start and end:
        if today > end:
            return "ended"
        if today >= start:
            return "live"
        return "upcoming" if (start - today).days <= ANNOUNCE_WINDOW_DAYS else "announced"
    if start:
        if today < start:
            return "upcoming" if (start - today).days <= ANNOUNCE_WINDOW_DAYS else "announced"
        if (today - start).days <= OPEN_ENDED_LIVE_DAYS:
            return "live"
        return "unknown"
    return row.get("status") or "announced"


def main() -> int:
    parser = argparse.ArgumentParser(description="按日期重算联名状态")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--date", help="以指定日期计算，默认今天")
    args = parser.parse_args()

    today = date.fromisoformat(args.date) if args.date else date.today()
    rows = json.loads(DATA.read_text(encoding="utf-8"))
    changed = []
    for row in rows:
        new = compute(row, today)
        if new != row.get("status"):
            changed.append((row["id"], row.get("status"), new))
            if not args.dry_run:
                row["status"] = new

    for item_id, old, new in changed:
        print(f"{item_id}: {old} -> {new}")
    if not args.dry_run and changed:
        DATA.write_text(
            json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(f"today={today} changed={len(changed)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
