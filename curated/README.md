# 联名资料库 · curated

这是插件自己的资料层，和 PRTS 剧情索引分开：

- `story`：PRTS 剧情/档案/整理，走 BM25/可选语义
- `curated`：联名、日历、兑换码、回复记录、版本专题等结构化资料

最终仍然**一个仓库、一个压缩包、三个数据库**（剧情索引、联名库、YunWiki）。

## 目录

```text
curated/
├─ schema.sql
├─ data/
│  ├─ servers.json
│  ├─ regions.json
│  ├─ sources.json
│  ├─ collabs.json
│  ├─ instances.json
│  └─ forward.json
└─ README.md
```

构建：

```bash
python tools/build_curated.py
# 或
python tools/build_curated.py --out dist/curated.sqlite3

# 按日期重算 status（可加 --dry-run 预览）
python tools/recompute_status.py
```

## 自动抓取（只在本机）

```bash
# 国服公告，只抓第一页做测试
python tools/fetch_announcements.py --source cn --lang zh-cn --max-pages 1

# 国际服，带候选详情
python tools/fetch_announcements.py --source global --lang en-us --details

# 需要代理时
python tools/fetch_announcements.py --source all --proxy http://127.0.0.1:12000

# 导出候选给人看
python tools/fetch_announcements.py --source all --export curated/candidates.csv
```

产物：

```text
curated/staging.sqlite3   公告暂存库（含候选标记）
curated/raw/              原始 JSON 快照
```

抓取只生成“候选”，不会直接写 `curated.sqlite3`。确认后的条目再手工进
`data/instances.json`，然后重新 build。


## 服务器与地区

游戏服只有 3 个：

| id | 名称 | 时区 |
|---|---|---|
| `cn` | 国服 | Asia/Shanghai |
| `global_asia` | 国际服 Asia | Asia/Shanghai |
| `global_americas_europe` | 国际服 Americas/Europe | Etc/GMT+5 |

日、韩、台、港、东南亚、美、欧是 `regions`，不是独立服务器。

## 联名与落地

- `collabs`：合作方本体，一个合作方一条
- `collab_instances`：某个服务器/地区的一次具体落地

同一个联名在不同服务器、不同地区可以有多条 instance，避免把全球活动硬压成一条。

字段重点：

| 字段 | 说明 |
|---|---|
| `form` | `game` / `web` / `offline` / `merch` / `platform` |
| `direction` | `two_way` / `one_way` |
| `start_at` / `end_at` | 原始本地时间；`day` 精度为 `YYYY-MM-DD` |
| `timezone` | 该条目的服务器/地区时区 |
| `date_precision` | `datetime` / `day` / `month` / `unknown` |
| `status` | `announced` / `upcoming` / `live` / `ended` / `unknown` |
| `confidence` | `confirmed` / `community` / `unverified` |
| `announcement_url` | 具体那条公告的链接（微博、X、官网） |
| `rewards` | 游戏内奖励，只写头像框、贴纸、皮肤等，**不写兑换码** |

日期规则：

- 只确认到日期，就写 `day`，不要补具体时刻
- 只确认到月份，就写 `month`
- 结束日期未知时，`end_at` 留空，`status` 用 `unknown` 或 `live`
- WebUI 主显示北京时间；详情再给服务器/地区本地时间

## 状态校准

`tools/recompute_status.py` 按日期重算 `status`：

- 起止都有：结束日已过 → `ended`，进行中 → `live`，未开始 → `announced` / `upcoming`（14 天内）
- 只有开始：未来 → `announced` / `upcoming`；开始 90 天内 → `live`；更早 → `unknown`
- 没有日期：保留原值

手动改过状态后重新跑一次会被覆盖，所以状态以日期为准。

## 前瞻

`data/forward.json` 放联名之外的展会、周年、演出等条目，构建时写入 `forward_events` 表，
WebUI 单独显示，不混进联名列表。

## 来源规则

- 每条 instance 尽量有 `source_id`
- 官方公告标 `confirmed`
- 社区整理标 `community`
- 没有来源的条目标 `unverified`，不进“已确认”视图
- 不复制整篇公告，只存结构化字段和链接

## 和嵌入模型的关系

`curated` 默认**不进嵌入模型**。

以后每加一个联名/专题，先确认一次：

```
这个内容要不要进语义索引？
```

只有明确需要的长文专题才进，且用独立向量目录，不混进 `story` 的 `semantic_docs.json`。
