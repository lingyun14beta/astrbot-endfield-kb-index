"""Build curated.sqlite3 from the JSON files in curated/data.

用法：

    python tools/build_curated.py
    python tools/build_curated.py --out dist/curated.sqlite3
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "curated" / "data"
SCHEMA = ROOT / "curated" / "schema.sql"

FORMS = {"game", "web", "offline", "merch", "platform"}
DIRECTIONS = {"two_way", "one_way"}
PRECISIONS = {"datetime", "day", "month", "unknown"}
STATUSES = {"announced", "upcoming", "live", "ended", "unknown"}
CONFIDENCES = {"confirmed", "community", "unverified"}


def load(name: str) -> list[dict]:
    """读取一个 JSON 数据文件，必须是对象数组。"""
    path = DATA / name
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{name} 必须是数组")
    return data


def check_date(
    value: str | None, precision: str, label: str, required: bool = True
) -> None:
    """按精度检查日期字符串；结束日期允许为空。"""
    if value in (None, ""):
        if required and precision != "unknown":
            raise ValueError(f"{label} 缺少日期")
        return
    try:
        if precision == "datetime":
            datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        elif precision == "day":
            datetime.strptime(str(value), "%Y-%m-%d")
        elif precision == "month":
            datetime.strptime(str(value), "%Y-%m")
        else:
            return
    except ValueError as exc:
        raise ValueError(f"{label} 日期格式错误：{value}") from exc


def validate(data: dict[str, list[dict]]) -> None:
    """检查引用、枚举与日期；任何错误都阻止构建。"""
    servers = {row["id"]: row for row in data["servers"]}
    regions = {row["id"]: row for row in data["regions"]}
    sources = {row["id"]: row for row in data["sources"]}
    collabs = {row["id"]: row for row in data["collabs"]}
    if len(servers) != len(data["servers"]):
        raise ValueError("servers.json 有重复 id")
    if len(regions) != len(data["regions"]):
        raise ValueError("regions.json 有重复 id")
    if len(sources) != len(data["sources"]):
        raise ValueError("sources.json 有重复 id")
    if len(collabs) != len(data["collabs"]):
        raise ValueError("collabs.json 有重复 id")

    for region in data["regions"]:
        if region["server_id"] not in servers:
            raise ValueError(f"region {region['id']} 的 server 不存在")
    for collab in data["collabs"]:
        if not str(collab.get("canonical_name") or "").strip():
            raise ValueError(f"collab {collab['id']} 缺少 canonical_name")
        if not isinstance(collab.get("aliases"), list):
            raise ValueError(f"collab {collab['id']} 的 aliases 必须是数组")

    seen: set[str] = set()
    for row in data["instances"]:
        if row["id"] in seen:
            raise ValueError(f"instance {row['id']} 重复")
        seen.add(row["id"])
        if row["collab_id"] not in collabs:
            raise ValueError(f"instance {row['id']} 的 collab 不存在")
        if row["server_id"] not in servers:
            raise ValueError(f"instance {row['id']} 的 server 不存在")
        if row.get("region_id"):
            region = regions.get(row["region_id"])
            if region is None:
                raise ValueError(f"instance {row['id']} 的 region 不存在")
            if region["server_id"] != row["server_id"]:
                raise ValueError(
                    f"instance {row['id']} 的 region 不属于该 server"
                )
        if row.get("source_id") and row["source_id"] not in sources:
            raise ValueError(f"instance {row['id']} 的 source 不存在")
        if row["form"] not in FORMS:
            raise ValueError(f"instance {row['id']} 的 form 非法")
        if row["direction"] not in DIRECTIONS:
            raise ValueError(f"instance {row['id']} 的 direction 非法")
        if row["date_precision"] not in PRECISIONS:
            raise ValueError(f"instance {row['id']} 的 date_precision 非法")
        if row["status"] not in STATUSES:
            raise ValueError(f"instance {row['id']} 的 status 非法")
        if row["confidence"] not in CONFIDENCES:
            raise ValueError(f"instance {row['id']} 的 confidence 非法")
        if not str(row.get("title") or "").strip():
            raise ValueError(f"instance {row['id']} 缺少 title")
        check_date(row.get("start_at"), row["date_precision"], f"{row['id']} start_at")
        check_date(
            row.get("end_at"),
            row["date_precision"],
            f"{row['id']} end_at",
            required=False,
        )
        if not row.get("start_at") and row.get("end_at"):
            raise ValueError(f"instance {row['id']} 有结束日期但没有开始日期")
        if row.get("start_at") and row.get("end_at"):
            if str(row["start_at"]) > str(row["end_at"]):
                raise ValueError(f"instance {row['id']} 的 start 晚于 end")


def build(out: Path) -> None:
    """校验 JSON 并生成 SQLite。"""
    data = {
        name: load(f"{name}.json")
        for name in ("servers", "regions", "sources", "collabs", "instances")
    }
    forward_path = DATA / "forward.json"
    data["forward"] = (
        json.loads(forward_path.read_text(encoding="utf-8"))
        if forward_path.is_file()
        else []
    )
    validate(data)

    out.parent.mkdir(parents=True, exist_ok=True)
    building = out.with_name(out.name + ".building")
    building.unlink(missing_ok=True)
    con = sqlite3.connect(building)
    try:
        con.execute("PRAGMA foreign_keys = ON")
        con.executescript(SCHEMA.read_text(encoding="utf-8"))
        for row in data["servers"]:
            con.execute(
                "INSERT INTO servers (id, name, timezone, launch_at, sort_order)"
                " VALUES (?,?,?,?,?)",
                (
                    row["id"],
                    row["name"],
                    row["timezone"],
                    row.get("launch_at"),
                    int(row.get("sort_order", 0)),
                ),
            )
        for row in data["regions"]:
            con.execute(
                "INSERT INTO regions (id, server_id, name, sort_order)"
                " VALUES (?,?,?,?)",
                (
                    row["id"],
                    row["server_id"],
                    row["name"],
                    int(row.get("sort_order", 0)),
                ),
            )
        for row in data["sources"]:
            con.execute(
                "INSERT INTO sources (id, name, url, source_type, server_id,"
                " region_id, last_checked, status) VALUES (?,?,?,?,?,?,?,?)",
                (
                    row["id"],
                    row["name"],
                    row.get("url") or "",
                    row["source_type"],
                    row.get("server_id"),
                    row.get("region_id"),
                    row.get("last_checked"),
                    row.get("status") or "active",
                ),
            )
        for row in data["collabs"]:
            con.execute(
                "INSERT INTO collabs (id, partner, franchise, partner_type,"
                " canonical_name, aliases, description)"
                " VALUES (?,?,?,?,?,?,?)",
                (
                    row["id"],
                    row["partner"],
                    row.get("franchise") or "",
                    row.get("partner_type") or "brand",
                    row["canonical_name"],
                    json.dumps(row.get("aliases") or [], ensure_ascii=False),
                    row.get("description") or "",
                ),
            )
        for row in data["instances"]:
            con.execute(
                "INSERT INTO collab_instances (id, collab_id, server_id,"
                " region_id, form, direction, title, start_at, end_at, timezone,"
                " all_day, date_precision, status, source_id, announcement_url,"
                " rewards, confidence, notes)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    row["id"],
                    row["collab_id"],
                    row["server_id"],
                    row.get("region_id"),
                    row["form"],
                    row["direction"],
                    row["title"],
                    row.get("start_at"),
                    row.get("end_at"),
                    row["timezone"],
                    1 if row.get("all_day") else 0,
                    row["date_precision"],
                    row["status"],
                    row.get("source_id"),
                    row.get("announcement_url") or "",
                    row.get("rewards") or "",
                    row["confidence"],
                    row.get("notes") or "",
                ),
            )
        con.execute(
            "INSERT INTO meta (k, v) VALUES ('schema_version', '2')"
        )
        for row in data["forward"]:
            con.execute(
                "INSERT INTO forward_events (id, title, kind, start_at, end_at,"
                " timezone, region, url, note, sort_order)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    row["id"],
                    row["title"],
                    row.get("kind") or "event",
                    row.get("start_at"),
                    row.get("end_at"),
                    row.get("timezone") or "Asia/Shanghai",
                    row.get("region") or "",
                    row.get("url") or "",
                    row.get("note") or "",
                    int(row.get("sort_order", 0)),
                ),
            )
        con.execute(
            "INSERT INTO meta (k, v) VALUES ('built_at', ?)",
            (time.strftime("%Y-%m-%d %H:%M:%S"),),
        )
        con.execute(
            "INSERT INTO meta (k, v) VALUES ('collabs', ?)",
            (str(len(data["collabs"])),),
        )
        con.execute(
            "INSERT INTO meta (k, v) VALUES ('instances', ?)",
            (str(len(data["instances"])),),
        )
        con.execute(
            "INSERT INTO meta (k, v) VALUES ('forward', ?)",
            (str(len(data["forward"])),),
        )
        con.commit()
        con.execute("VACUUM")
    finally:
        con.close()
    out.unlink(missing_ok=True)
    building.replace(out)
    print(
        f"完成：{len(data['collabs'])} 个联名，"
        f"{len(data['instances'])} 条落地，{out}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="构建联名资料库")
    parser.add_argument(
        "--out", type=Path, default=ROOT / "dist" / "curated.sqlite3"
    )
    args = parser.parse_args()
    build(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
