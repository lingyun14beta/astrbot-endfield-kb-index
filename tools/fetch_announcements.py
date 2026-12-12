"""Fetch official Endfield announcements into a local staging database.

只在本机运行。它只拉官方 CMS 的公开接口，保存原始快照并标记“可能是联动”的
候选；不会直接写入 curated.sqlite3，也不会分发给插件用户。

用法：

    python tools/fetch_announcements.py --source cn --lang zh-cn --max-pages 2
    python tools/fetch_announcements.py --source global --lang en-us --details
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STAGING_SCHEMA = ROOT / "curated" / "staging_schema.sql"

SOURCES = {
    "cn": {
        "host": "https://web-news.hypergryph.com",
        "code": "endfield_web",
        "langs": ["zh-cn"],
        "site": "https://endfield.hypergryph.com",
    },
    "global": {
        "host": "https://web-news.gryphline.com",
        "code": "arknights_endfield_official",
        "langs": ["en-us"],
        "site": "https://endfield.gryphline.com",
    },
}

CANDIDATE_RE = re.compile(
    r"联动|联名|合作|collab|collaboration|crossover|cross-over|"
    r"コラボ|콜라보|컬래버|제휴",
    re.I,
)
DATE_RE = re.compile(
    r"\d{4}\s*[-/年]\s*\d{1,2}\s*[-/月]\s*\d{1,2}\s*日?"
    r"|\d{4}\s*年\s*\d{1,2}\s*月"
    r"|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2}(?:,\s*\d{4})?",
    re.I,
)


def ssl_context() -> ssl.SSLContext:
    """优先使用 certifi 的 CA；没有就退回系统 CA。"""
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:  # noqa: BLE001
        return ssl.create_default_context()


def opener(proxy: str = ""):
    """构造 urllib opener，可选 HTTP(S) 代理。"""
    handlers = [urllib.request.HTTPSHandler(context=ssl_context())]
    if proxy:
        handlers.append(
            urllib.request.ProxyHandler({"http": proxy, "https": proxy})
        )
    return urllib.request.build_opener(*handlers)


def fetch_bytes(url: str, proxy: str = "", attempts: int = 3) -> bytes:
    """带重试地拉取一个 URL。"""
    last: Exception | None = None
    for index in range(attempts):
        try:
            request = urllib.request.Request(
                url, headers={"User-Agent": "endfield-curated/1.0"}
            )
            with opener(proxy).open(request, timeout=30) as response:
                return response.read()
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(1.0 * (index + 1))
    raise RuntimeError(f"请求失败 {url}: {last}")


def fetch_json(url: str, proxy: str = "") -> dict:
    """拉取并解析 JSON。"""
    return json.loads(fetch_bytes(url, proxy).decode("utf-8"))


def save_raw(root: Path, source: str, lang: str, name: str, data: bytes) -> None:
    """保存原始响应，方便以后核对或接口变动时回放。"""
    path = root / source / lang / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def public_url(source: str, lang: str, cid: str) -> str:
    """拼出人类可读的公告页地址。"""
    if source == "cn":
        return f"{SOURCES['cn']['site']}/news/{cid}"
    return f"{SOURCES['global']['site']}/{lang}/news/{cid}"


def candidate_reason(text: str) -> str:
    """返回候选原因；没有联动关键词时为空。"""
    reasons: list[str] = []
    keywords = sorted({match.group(0) for match in CANDIDATE_RE.finditer(text)})
    if keywords:
        reasons.append("keyword:" + "/".join(keywords))
    dates = sorted({match.group(0) for match in DATE_RE.finditer(text)})
    if dates:
        reasons.append("date:" + "/".join(dates[:3]))
    return "; ".join(reasons) if keywords else ""


def upsert_announcement(
    con: sqlite3.Connection,
    row: dict,
    source: str,
    lang: str,
    content_html: str,
    is_candidate: int,
    reason: str,
) -> None:
    """写入或更新一条公告。"""
    con.execute(
        "INSERT INTO announcements (source_id, lang, cid, tab, title,"
        " display_time, brief, cover, url, content_html, fetched_at,"
        " is_candidate, candidate_reason)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)"
        " ON CONFLICT(source_id, lang, cid) DO UPDATE SET"
        " tab=excluded.tab, title=excluded.title,"
        " display_time=excluded.display_time, brief=excluded.brief,"
        " cover=excluded.cover, url=excluded.url,"
        " content_html=CASE WHEN excluded.content_html <> ''"
        " THEN excluded.content_html ELSE announcements.content_html END,"
        " fetched_at=excluded.fetched_at, is_candidate=excluded.is_candidate,"
        " candidate_reason=excluded.candidate_reason",
        (
            source,
            lang,
            row.get("cid") or "",
            row.get("tab") or "",
            row.get("title") or "",
            int(row.get("displayTime") or 0),
            row.get("brief") or "",
            row.get("cover") or "",
            public_url(source, lang, str(row.get("cid") or "")),
            content_html,
            time.strftime("%Y-%m-%d %H:%M:%S"),
            is_candidate,
            reason,
        ),
    )


def fetch_language(
    con: sqlite3.Connection,
    source: str,
    lang: str,
    args: argparse.Namespace,
    raw_dir: Path,
) -> tuple[int, int, bool, str]:
    """抓取一个来源的一种语言，返回页数、总数、是否成功、错误。"""
    meta = SOURCES[source]
    total = 0
    pages = 0
    page_limit = args.max_pages or 10_000
    try:
        for page in range(1, page_limit + 1):
            query = urllib.parse.urlencode(
                {
                    "lang": lang,
                    "code": meta["code"],
                    "page": page,
                    "pageSize": 20,
                }
            )
            url = f"{meta['host']}/api/bulletin?{query}"
            raw = fetch_bytes(url, args.proxy)
            save_raw(raw_dir, source, lang, f"list-{page:04d}.json", raw)
            payload = json.loads(raw.decode("utf-8"))
            data = payload.get("data") or {}
            rows = data.get("list") or []
            total = int(data.get("total") or total)
            pages = page
            for row in rows:
                text = f"{row.get('title') or ''}\n{row.get('brief') or ''}"
                reason = candidate_reason(text)
                content = ""
                if args.details and reason:
                    cid = str(row.get("cid") or "")
                    detail_url = (
                        f"{meta['host']}/api/bulletin/{cid}?"
                        + urllib.parse.urlencode({"lang": lang, "code": meta["code"]})
                    )
                    try:
                        detail_raw = fetch_bytes(detail_url, args.proxy)
                        save_raw(
                            raw_dir, source, lang, f"detail-{cid}.json", detail_raw
                        )
                        detail = json.loads(detail_raw.decode("utf-8"))
                        content = str((detail.get("data") or {}).get("data") or "")
                        text = f"{text}\n{content}"
                        reason = candidate_reason(text)
                    except Exception as exc:  # noqa: BLE001
                        print(f"  详情失败 {source}/{lang}/{cid}: {exc}")
                upsert_announcement(
                    con, row, source, lang, content, 1 if reason else 0, reason
                )
                if args.delay:
                    time.sleep(args.delay)
            con.commit()
            if len(rows) < 20 or page * 20 >= total:
                break
    except Exception as exc:  # noqa: BLE001
        con.execute(
            "INSERT INTO fetch_runs (source_id, lang, fetched_at, pages, total,"
            " ok, error) VALUES (?,?,?,?,?,?,?)",
            (
                source,
                lang,
                time.strftime("%Y-%m-%d %H:%M:%S"),
                pages,
                total,
                0,
                str(exc),
            ),
        )
        con.commit()
        return pages, total, False, str(exc)

    con.execute(
        "INSERT INTO fetch_runs (source_id, lang, fetched_at, pages, total,"
        " ok, error) VALUES (?,?,?,?,?,?,?)",
        (
            source,
            lang,
            time.strftime("%Y-%m-%d %H:%M:%S"),
            pages,
            total,
            1,
            "",
        ),
    )
    con.commit()
    return pages, total, True, ""


def main() -> int:
    parser = argparse.ArgumentParser(description="抓取终末地官方公告到本地暂存库")
    parser.add_argument("--source", choices=["cn", "global", "all"], default="cn")
    parser.add_argument("--lang", action="append", default=[])
    parser.add_argument("--max-pages", type=int, default=0)
    parser.add_argument("--details", action="store_true", help="对候选抓取详情正文")
    parser.add_argument("--delay", type=float, default=0.3)
    parser.add_argument("--proxy", default="")
    parser.add_argument("--out", type=Path, default=ROOT / "curated" / "staging.sqlite3")
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "curated" / "raw")
    parser.add_argument("--export", type=Path, help="把候选导出为 CSV")
    args = parser.parse_args()

    con = sqlite3.connect(args.out)
    con.executescript(STAGING_SCHEMA.read_text(encoding="utf-8"))
    sources = ["cn", "global"] if args.source == "all" else [args.source]
    failed = 0
    for source in sources:
        langs = args.lang or SOURCES[source]["langs"]
        for lang in langs:
            print(f"抓取 {source}/{lang} …")
            pages, total, ok, error = fetch_language(
                con, source, lang, args, args.raw_dir
            )
            print(
                f"  {source}/{lang}: {pages} 页 / {total} 条 / "
                f"{'ok' if ok else '失败'}"
            )
            if not ok:
                print(f"  {error}")
                failed += 1
    candidates = con.execute(
        "SELECT count(*) FROM announcements WHERE is_candidate=1"
    ).fetchone()[0]
    print(f"候选：{candidates} 条")
    if args.export:
        rows = con.execute(
            "SELECT source_id, lang, cid, tab, title, display_time, url,"
            " candidate_reason, brief FROM announcements"
            " WHERE is_candidate=1 ORDER BY display_time DESC"
        ).fetchall()
        args.export.parent.mkdir(parents=True, exist_ok=True)
        with args.export.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(
                [
                    "source",
                    "lang",
                    "cid",
                    "tab",
                    "title",
                    "display_time",
                    "url",
                    "reason",
                    "brief",
                ]
            )
            writer.writerows(rows)
        print(f"候选 CSV：{args.export}")
    print(f"暂存库：{args.out}")
    con.close()
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
