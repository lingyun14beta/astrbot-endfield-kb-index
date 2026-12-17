"""把 YunWiki 页面稿（wikitext）编译成 yunwiki.sqlite3。

与剧情索引分开：只给「YunWiki 页面」和「只查 YunWiki 的检索工具」用，
内容不进剧情库，也不参与向量嵌入。

用法：

    python tools/build_yunwiki.py --src E:/1/yunwikitemp/wiki_gen/out
    python tools/build_yunwiki.py --src ... --out dist/yunwiki.sqlite3
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import time
from pathlib import Path

CATEGORIES = {
    "任务": "task",
    "玩法": "gameplay",
    "系统": "system",
    "活动": "activity",
    "物品": "item",
    "剧情": "story",
    "图鉴": "gallery",
    "副本": "dungeon",
    "地区": "region",
}
SKIP_DIRS = {"图片", "模板", "旧稿"}
SKIP_FILES = {"旧.txt"}
SKIP_NAME_PARTS = ("图片资源名",)

WIKI_SCHEMA = """
CREATE TABLE pages (
    id INTEGER PRIMARY KEY,
    slug TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL,
    category_label TEXT NOT NULL,
    title TEXT NOT NULL,
    src_path TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    chars INTEGER NOT NULL DEFAULT 0,
    blocks TEXT NOT NULL,
    text TEXT NOT NULL
);
CREATE VIRTUAL TABLE fts USING fts5(
    title,
    tokens,
    slug UNINDEXED,
    category UNINDEXED,
    tokenize = 'unicode61'
);
CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);
"""

COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
FILE_LINK_RE = re.compile(r"\[\[(?:File|文件|Image):[^\]]*\]\]", re.I)
CATEGORY_LINK_RE = re.compile(r"\[\[(?:分类|Category):[^\]]*\]\]", re.I)
REF_RE = re.compile(r"<ref[^>]*>.*?</ref>|<ref[^>]*/>", re.S)
LINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
BOLD_RE = re.compile(r"'{2,5}")
TAG_RE = re.compile(r"<br\s*/?>", re.I)
OTHER_TAG_RE = re.compile(r"<[^>]+>")
TEMPLATE_RE = re.compile(r"\{\{([^{}]*)\}\}")
CELL_ATTR_RE = re.compile(r"^[^|]*=\s*[^|]*\|")


def clean_inline(text: str) -> str:
    """清洗一段行内 wikitext。"""
    text = COMMENT_RE.sub("", text)
    text = REF_RE.sub("", text)
    text = FILE_LINK_RE.sub("", text)
    text = CATEGORY_LINK_RE.sub("", text)
    # 相邻的物品标签之间补分隔符，否则展开后会粘在一起
    text = re.sub(
        r"(\{\{物品标签[^{}]*\}\})(?=\s*\{\{物品标签)",
        r"\1、",
        text,
    )
    # 嵌套模板逐层展开：先处理最内层
    for _ in range(5):
        new = TEMPLATE_RE.sub(lambda m: inline_template(m.group(1)), text)
        if new == text:
            break
        text = new
    # 保留 [[目标|显示]] 标记，前端据此渲染可点击的页内链接
    text = LINK_RE.sub(
        lambda m: "[[" + m.group(1).strip()
        + ("|" + m.group(2).strip() if m.group(2) else "")
        + "]]",
        text,
    )
    text = BOLD_RE.sub("", text)
    text = TAG_RE.sub("\n", text)
    text = OTHER_TAG_RE.sub("", text)
    text = text.replace("&nbsp;", " ")
    return text.strip()


def inline_template(body: str) -> str:
    """行内模板：只保留有信息量的一种。"""
    parts = [part.strip() for part in body.split("|")]
    name = parts[0] if parts else ""
    if name.startswith("版本号标签") and len(parts) > 1:
        return f"版本 {parts[1]}"
    if name in {"面包屑", "导航盒", "维护模板"} or name.startswith("导航盒"):
        return ""
    if name in {"color", "彩色文字"} and len(parts) > 2:
        return parts[2]
    # 物品标签/m|名|量、物品标签|名|量 → 名×量
    if name in {"物品标签", "物品标签/m", "物品标签/s"} and len(parts) > 2:
        return f"{parts[1]}×{parts[2]}"
    # 图标|中|名[|数量] → 名[×数量]
    if name == "图标" and len(parts) > 2:
        if len(parts) > 3 and parts[3].isdigit():
            return f"{parts[2]}×{parts[3]}"
        return parts[2]
    # 中英标题 / b / st 之类只留文字
    if name in {"b", "st", "颜色", "活动条件"} and len(parts) > 1:
        if name == "活动条件" and len(parts) > 2:
            return f"{parts[1]} {parts[2]}"
        return parts[1]
    if name.startswith("后勤技能一览"):
        return "后勤技能一览"
    return ""


def split_cells(line: str, marker: str) -> list[str]:
    """拆一行表格单元格。"""
    body = line[len(marker):]
    if not body.strip():
        return []
    if marker == "!":
        raw = re.split(r"\s*!!\s*", body)
    else:
        raw = re.split(r"\s*\|\|\s*", body)
    cells = []
    for cell in raw:
        cell = cell.strip()
        if not cell:
            continue
        if "|" in cell:
            head, _, tail = cell.partition("|")
            if "=" in head:
                cell = tail.strip()
        cells.append(clean_inline(cell))
    return cells


def parse_table(lines: list[str]) -> dict:
    """把 {| ... |} 的行解析成表格块。"""
    headers: list[str] = []
    rows: list[list[str]] = []
    caption = ""
    current: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped == "|-":
            if current:
                rows.append(current)
                current = []
            continue
        if stripped.startswith("|+"):
            caption = clean_inline(stripped[2:])
            continue
        if stripped.startswith("!"):
            cells = split_cells(stripped, "!")
            if not headers and not rows:
                headers = cells
            else:
                if current:
                    rows.append(current)
                    current = []
                rows.append(cells)
            continue
        if stripped.startswith("|"):
            cells = split_cells(stripped, "|")
            if cells:
                current.extend(cells)
            continue
    if current:
        rows.append(current)
    # 一列的表其实是「键 / 值」对，转成信息框
    if (
        len(headers) == 1
        and rows
        and all(len(row) == 1 for row in rows)
        and len(rows) % 2 == 1
    ):
        fields = [[headers[0], rows[0][0]]]
        for index in range(1, len(rows) - 1, 2):
            fields.append([rows[index][0], rows[index + 1][0]])
        fields = [pair for pair in fields if pair[0] and pair[1]]
        if fields:
            return {"type": "infobox", "name": caption, "fields": fields}
    # 单格且像是小节标题的行，标成 caption
    out_rows = []
    for row in rows:
        if len(row) == 1 and headers and row[0] and row[0] == row[0].strip():
            out_rows.append({"caption": row[0]})
        else:
            out_rows.append({str(i): value for i, value in enumerate(row)})
    return {"type": "table", "caption": caption, "headers": headers, "rows": out_rows}


def parse_infobox(text: str) -> dict | None:
    """页面开头的 {{模板|k=v}} 转成信息框。"""
    match = re.match(r"\s*\{\{([^{}|]+)\s*\|(.*?)\}\}\s*$", text, re.S)
    if not match:
        return None
    fields = []
    for part in re.split(r"\s*\|\s*(?=[^|=]+=)", match.group(2)):
        part = part.strip()
        if not part or "=" not in part:
            continue
        key, _, value = part.partition("=")
        key, value = key.strip(), clean_inline(value)
        if key and value:
            fields.append([key, value])
    if not fields:
        return None
    return {"type": "infobox", "name": match.group(1).strip(), "fields": fields}


def parse_wikitext(raw: str) -> list[dict]:
    """wikitext → 块列表。"""
    blocks: list[dict] = []
    lines = raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    index = 0
    paragraph: list[str] = []

    def flush_paragraph() -> None:
        if not paragraph:
            return
        text = "\n".join(paragraph).strip()
        paragraph.clear()
        if not text:
            return
        info = parse_infobox(text)
        if info:
            blocks.append(info)
            return
        blocks.append({"type": "para", "text": text})

    while index < len(lines):
        line = lines[index]
        stripped = line.strip()

        if stripped.startswith("{|"):
            flush_paragraph()
            table_lines = [stripped]
            index += 1
            while index < len(lines):
                table_lines.append(lines[index])
                if lines[index].strip().startswith("|}"):
                    break
                index += 1
            blocks.append(parse_table(table_lines[1:-1]))
            index += 1
            continue

        if stripped.startswith("==") and stripped.endswith("=="):
            flush_paragraph()
            level = len(stripped) - len(stripped.lstrip("="))
            text = clean_inline(stripped.strip("=").strip())
            if text:
                blocks.append({"type": "heading", "level": min(level, 4), "text": text})
            index += 1
            continue

        if stripped.startswith("*") or stripped.startswith("#"):
            flush_paragraph()
            items = []
            ordered = stripped.startswith("#")
            while index < len(lines) and lines[index].strip()[:1] in {"*", "#"}:
                item = clean_inline(lines[index].strip().lstrip("*#").strip())
                if item:
                    items.append(item)
                index += 1
            if items:
                blocks.append(
                    {"type": "list", "ordered": ordered, "items": items}
                )
            continue

        if not stripped:
            flush_paragraph()
            index += 1
            continue

        if stripped.startswith("{{") and stripped.endswith("}}") and len(lines) - index > 1:
            # 独立模板行：面包屑之类直接丢
            flush_paragraph()
            index += 1
            continue

        cleaned = clean_inline(stripped)
        if cleaned:
            paragraph.append(cleaned)
        index += 1

    flush_paragraph()
    return [block for block in blocks if block.get("text") or block.get("rows") or block.get("items") or block.get("fields")]


def blocks_to_text(blocks: list[dict]) -> str:
    """块 → 纯文本，供检索与工具返回。"""
    out: list[str] = []
    for block in blocks:
        kind = block["type"]
        if kind == "heading":
            out.append(f"\n== {block['text']} ==")
        elif kind == "para":
            out.append(block["text"])
        elif kind == "list":
            for item in block["items"]:
                out.append(f"- {item}")
        elif kind == "infobox":
            fields = "；".join(f"{key}：{value}" for key, value in block["fields"])
            out.append(f"{block['name']}：{fields}")
        elif kind == "table":
            headers = " | ".join(block["headers"])
            if headers:
                out.append(f"表：{headers}")
            for row in block["rows"]:
                if "caption" in row:
                    out.append(f"[{row['caption']}]")
                else:
                    cells = [row[key] for key in sorted(row, key=int)]
                    out.append(" | ".join(cells))
    text = "\n".join(out).strip()
    return LINK_RE.sub(lambda m: (m.group(2) or m.group(1)).strip(), text)


def tokenize(text: str) -> str:
    """jieba 切词，和剧情索引保持一致。"""
    import jieba

    words = []
    for word in jieba.cut(text or ""):
        word = word.strip().lower()
        if len(word) < 2:
            continue
        if not re.search(r"[\u4e00-\u9fffA-Za-z0-9]", word):
            continue
        words.append(word)
    return " ".join(words)


def page_title(stem: str) -> str:
    """文件名 → 页面标题。"""
    title = re.sub(r"_(?:新页|改|旧|sample)$", "", stem)
    title = title.replace("_", " · ")
    title = title.replace("·", " · ")
    title = re.sub(r"(?:\s·\s)+", " · ", title)
    return title.strip()


def iter_pages(root: Path):
    """遍历待编译页面。"""
    for path in sorted(root.rglob("*.txt")):
        rel = path.relative_to(root)
        parts = rel.parts
        if any(part in SKIP_DIRS or part.startswith("_") for part in parts[:-1]):
            continue
        category = parts[0]
        if category not in CATEGORIES:
            continue
        name = path.name
        if name in SKIP_FILES or name.startswith("_") or name.startswith("00_"):
            continue
        if any(part in name for part in SKIP_NAME_PARTS):
            continue
        yield path, category, path.stem


def build(src: Path, out: Path) -> dict:
    """编译全部页面并写出 sqlite。"""
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)

    started = time.time()
    con = sqlite3.connect(out)
    con.executescript(WIKI_SCHEMA)

    pages = 0
    chars = 0
    by_category: dict[str, int] = {}
    for path, category, stem in iter_pages(src):
        raw = path.read_text(encoding="utf-8", errors="replace")
        blocks = parse_wikitext(raw)
        text = blocks_to_text(blocks)
        if not text:
            continue
        title = page_title(stem)
        slug = f"{category}/{stem}"
        con.execute(
            "INSERT INTO pages (slug, category, category_label, title, src_path,"
            " updated_at, chars, blocks, text) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                slug,
                CATEGORIES[category],
                category,
                title,
                str(path.relative_to(src)),
                time.strftime(
                    "%Y-%m-%d", time.localtime(path.stat().st_mtime)
                ),
                len(text),
                json.dumps(blocks, ensure_ascii=False),
                text,
            ),
        )
        con.execute(
            "INSERT INTO fts (title, tokens, slug, category) VALUES (?,?,?,?)",
            (title, tokenize(title + "\n" + text), slug, CATEGORIES[category]),
        )
        pages += 1
        chars += len(text)
        by_category[category] = by_category.get(category, 0) + 1

    con.execute(
        "INSERT INTO meta (k, v) VALUES ('pages', ?)", (str(pages),)
    )
    con.execute(
        "INSERT INTO meta (k, v) VALUES ('characters', ?)", (str(chars),)
    )
    con.execute(
        "INSERT INTO meta (k, v) VALUES ('built_at', ?)",
        (time.strftime("%Y-%m-%d %H:%M:%S"),),
    )
    con.execute(
        "INSERT INTO meta (k, v) VALUES ('schema_version', '1')"
    )
    con.commit()
    con.close()
    return {
        "pages": pages,
        "characters": chars,
        "categories": by_category,
        "seconds": round(time.time() - started, 2),
        "size": out.stat().st_size,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="编译 YunWiki 页面库")
    parser.add_argument("--src", type=Path, required=True, help="wiki_gen/out 目录")
    parser.add_argument(
        "--out", type=Path, default=Path("dist/yunwiki.sqlite3"), help="输出 sqlite"
    )
    args = parser.parse_args()
    if not args.src.is_dir():
        raise SystemExit(f"找不到目录：{args.src}")
    stats = build(args.src, args.out)
    print(
        f"页面 {stats['pages']} 篇 / {stats['characters']} 字 / "
        f"{stats['size'] / 1e6:.2f} MB / {stats['seconds']}s"
    )
    print("分类：", ", ".join(f"{k} {v}" for k, v in stats["categories"].items()))
    print(f"输出：{args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
