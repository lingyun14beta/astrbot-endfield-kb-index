"""把构建好的 sqlite 打包成可发布的 zip，并生成 manifest。

产物（--out 目录）：

    endfield_kb-<version>.sqlite3.zip
    endfield_kb-latest.sqlite3.zip
    *.sha256
    manifest.json

zip 使用固定时间戳与固定成员名，同样的 sqlite 会得到同样的 sha256。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sqlite3
import tempfile
import zipfile
from pathlib import Path

MEMBER = "endfield_kb.sqlite3"
CURATED_MEMBER = "z_curated.sqlite3"
YUNWIKI_MEMBER = "z_yunwiki.sqlite3"
FIXED_TIME = (1980, 1, 1, 0, 0, 0)


def read_meta(db_path: Path) -> dict[str, str]:
    """读取索引 meta 表。"""
    con = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        return dict(con.execute("SELECT k, v FROM meta"))
    finally:
        con.close()


def write_zip(db_path: Path, target: Path, extras: dict[str, bytes] | None = None) -> str:
    """生成确定性 zip，返回 sha256。

    Args:
        db_path: 剧情索引 sqlite。
        target: 输出压缩包。
        extras: 额外成员，例如 ``{"z_curated.sqlite3": b"..."}``。
    """
    with zipfile.ZipFile(target, "w") as zf:
        for name, data in [
            (MEMBER, db_path.read_bytes()),
            *((extras or {}).items()),
        ]:
            info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, data, compresslevel=9)
    return hashlib.sha256(target.read_bytes()).hexdigest()


def stamp_story_meta(
    db_path: Path, target: Path, values: dict[str, str]
) -> None:
    """复制剧情库并写入发布级元数据，不修改原始构建产物。"""
    shutil.copyfile(db_path, target)
    con = sqlite3.connect(target)
    try:
        con.executemany(
            "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
            values.items(),
        )
        con.commit()
    finally:
        con.close()


def read_yunwiki(path: Path) -> dict:
    """读取 YunWiki 库的 meta 与计数。"""
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        meta = dict(con.execute("SELECT k, v FROM meta"))
        pages = con.execute("SELECT count(*) FROM pages").fetchone()[0]
        return {"meta": meta, "pages": int(pages)}
    finally:
        con.close()


def read_curated(path: Path) -> dict:
    """读取联名库的 meta 与计数。"""
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        meta = dict(con.execute("SELECT k, v FROM meta"))
        instances = con.execute("SELECT count(*) FROM collab_instances").fetchone()[0]
        return {"meta": meta, "instances": int(instances)}
    finally:
        con.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="打包索引并生成 manifest")
    parser.add_argument("--input", type=Path, required=True, help="构建出的 sqlite")
    parser.add_argument("--version", required=True, help="索引版本，如 1.6.3-r1")
    parser.add_argument("--out", type=Path, default=Path("dist"), help="输出目录")
    parser.add_argument(
        "--github", default="lingyun14beta/astrbot-endfield-kb-index", help="owner/repo"
    )
    parser.add_argument(
        "--modelscope", default="lingyun14/astrbot-endfield-kb-index", help="owner/name"
    )
    parser.add_argument("--min-plugin", default="1.1.1", help="插件最低版本")
    parser.add_argument(
        "--curated",
        type=Path,
        default=None,
        help="联名库 sqlite，一起打进压缩包并写进清单",
    )
    parser.add_argument(
        "--yunwiki",
        type=Path,
        default=None,
        help="YunWiki 页面库 sqlite，一起打进压缩包并写进清单",
    )
    parser.add_argument(
        "--db-sequence", type=int, default=0, help="数据库序号，如 4；留空从 -rN 推断"
    )
    parser.add_argument(
        "--compatible-since",
        type=int,
        default=0,
        help="兼容的最旧数据库序号；留空按最近 3 个计算",
    )
    args = parser.parse_args()

    meta = read_meta(args.input)
    args.out.mkdir(parents=True, exist_ok=True)

    sequence = args.db_sequence or int(meta.get("db_sequence") or 0)
    if not sequence:
        match = re.search(r"-r(\d+)$", args.version)
        sequence = int(match.group(1)) if match else 0
    compatible_since = args.compatible_since or (
        max(1, sequence - 2) if sequence else 0
    )

    curated_bytes = None
    curated_info = None
    if args.curated:
        curated_info = read_curated(args.curated)
        curated_bytes = args.curated.read_bytes()
        (args.out / "curated.sqlite3").write_bytes(curated_bytes)
        curated_sha = hashlib.sha256(curated_bytes).hexdigest()
        (args.out / "curated.sqlite3.sha256").write_text(
            f"{curated_sha}  curated.sqlite3\n", encoding="utf-8"
        )

    yunwiki_bytes = None
    yunwiki_info = None
    if args.yunwiki:
        yunwiki_info = read_yunwiki(args.yunwiki)
        yunwiki_bytes = args.yunwiki.read_bytes()

    extras = {}
    if curated_bytes:
        extras[CURATED_MEMBER] = curated_bytes
    if yunwiki_bytes:
        extras[YUNWIKI_MEMBER] = yunwiki_bytes
    extras = extras or None
    versioned = args.out / f"endfield_kb-{args.version}.sqlite3.zip"
    story_meta = {
        "package_release": f"endfield-{args.version}",
    }
    if sequence:
        story_meta["db_sequence"] = str(sequence)
    with tempfile.TemporaryDirectory() as temp_dir:
        stamped = Path(temp_dir) / MEMBER
        stamp_story_meta(args.input, stamped, story_meta)
        sha = write_zip(stamped, versioned, extras)

    latest = args.out / "endfield_kb-latest.sqlite3.zip"
    shutil.copy2(versioned, latest)

    for asset in (versioned, latest):
        (asset.parent / f"{asset.name}.sha256").write_text(
            f"{sha}  {asset.name}\n", encoding="utf-8"
        )

    manifest = {
        "release_id": f"endfield-{args.version}",
        "manifest_version": 1,
        "db_sequence": sequence,
        "compatible_since": compatible_since,
        "schema_version": int(meta.get("schema_version", 0) or 0),
        "min_plugin_version": args.min_plugin,
        "plugin_min_version": args.min_plugin,
        "documents": int(meta.get("documents", 0) or 0),
        "characters": int(meta.get("characters", 0) or 0),
        "refs": int(meta.get("refs", 0) or 0),
        "built_at": meta.get("built_at", ""),
        "sha256": sha,
        "size": latest.stat().st_size,
        "urls": [
            f"https://github.com/{args.github}/releases/latest/download/{latest.name}",
            "https://www.modelscope.cn/api/v1/datasets/"
            f"{args.modelscope}/repo?Revision=master&FilePath={latest.name}",
        ],
    }
    if yunwiki_info:
        manifest["yunwiki"] = {
            "member": YUNWIKI_MEMBER,
            "sha256": hashlib.sha256(yunwiki_bytes).hexdigest(),
            "size": len(yunwiki_bytes),
            "schema_version": int(yunwiki_info["meta"].get("schema_version", 0) or 0),
            "pages": yunwiki_info["pages"],
            "characters": int(yunwiki_info["meta"].get("characters", 0) or 0),
            "built_at": yunwiki_info["meta"].get("built_at", ""),
        }

    if curated_info:
        manifest["curated"] = {
            "member": CURATED_MEMBER,
            "sha256": hashlib.sha256(curated_bytes).hexdigest(),
            "size": len(curated_bytes),
            "schema_version": int(curated_info["meta"].get("schema_version", 0) or 0),
            "collabs": int(curated_info["meta"].get("collabs", 0) or 0),
            "instances": curated_info["instances"],
            "built_at": curated_info["meta"].get("built_at", ""),
        }

    (args.out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"zip：{versioned}（{versioned.stat().st_size / 1e6:.2f} MB）")
    if curated_info:
        print(
            f"联名库：{curated_info['meta'].get('collabs')} 个联名 / "
            f"{curated_info['instances']} 条落地（{len(curated_bytes) / 1e3:.0f} KB）"
        )
    if yunwiki_info:
        print(f"YunWiki：{yunwiki_info['pages']} 页（{len(yunwiki_bytes) / 1e6:.2f} MB）")
    print(f"sha256：{sha}")
    print(f"manifest：{args.out / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
