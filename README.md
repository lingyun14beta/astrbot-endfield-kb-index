# 终末地知识库 · 索引数据

《明日方舟：终末地》中文知识库的**构建脚本、版本清单与发布资产**。本仓库不包含、也不重新分发原始语料。

- 插件仓库：<https://github.com/lingyun14beta/astrbot_plugin_endfield_kb>
- 本仓库：<https://github.com/lingyun14beta/astrbot-endfield-kb-index>
- ModelScope 镜像：<https://modelscope.cn/datasets/lingyun14/astrbot-endfield-kb-index>

当前索引：`1.7.2-r9`，17,056 篇 / 3,812,015 字 / 出处 9,762 处，schema 2；剧情正文沿用 r3，包内含联名库与 YunWiki 页面库（567 页 / 739,344 字）；最低插件版本 1.6.1。已清理噪声、标题去重、引用解析，并用 `doc_kind` 区分图鉴、短文、邮件、任务等形式。

## 目录

| 路径 | 作用 |
|---|---|
| `tools/build_index.py` | 从 PRTS 语料构建 sqlite（复用插件的清洗与索引逻辑，不复制实现） |
| `tools/build_curated.py` | 从 `curated/data` 构建联名库 |
| `tools/build_yunwiki.py` | 从 `wiki_gen/out` 构建 YunWiki 页面库 |
| `scripts/package.py` | 打包 zip、算 sha256、生成 manifest |
| `scripts/publish.py` | 发布 GitHub Release，可选同步 ModelScope |
| `manifest.example.json` | 清单格式示例 |
| `LICENSE-INDEX.txt` | 索引数据许可与来源声明（索引不适用插件代码的 AGPL） |

构建产物（`dist/`）与 Release 资产不进 git：

```
dist/
├─ endfield_kb-1.7.2-r9.sqlite3.zip
├─ endfield_kb-latest.sqlite3.zip
├─ *.sha256
└─ manifest.json
```

## 版本约定

版本号 = 语料版本 + 本仓库修订号：

| 写法 | 含义 |
|---|---|
| `1.7.2` | 语料版本，跟着 PRTS 走 |
| `1.7.2-r9` | **当前索引**：一个压缩包装三个库：剧情索引（正文与统计沿用 r3）、联名库、YunWiki（567 页 / 739,344 字）；最低插件 1.6.1；兼容 r3–r9；剧情库 meta 附带 `db_sequence` 与 `package_release` |
| `1.7.2-r8` | 上一版：三个库，YunWiki（567 页 / 739,344 字）；插件 1.5.0 起安装三个库 |
| `1.7.2-r5` | 历史版本：三个库，YunWiki（531 页 / 667,553 字）；插件 1.5.0 起安装三个库 |
| `1.7.2-r4` | 历史版本：两个库，包内增加联名库；插件 1.4.33 起识别 |
| `1.7.2-r3` | 历史版本：清理噪声、标题去重、引用解析、空集合回填；`doc_kind` 保留，schema 仍为 2 |
| `1.7.2-r2` | 历史版本：增加 `doc_kind`，区分图鉴、短文、邮件、任务、提示、语音与互动 |
| `1.7.2-r1` | 历史版本：语料升到终末地 1.7.2，新增武陵城、应龙关、景玉谷等区域剧情与档案 |
| `1.6.3-r3` | 历史版本：同一份 1.6.3 语料，增加内容形式 / 角色 / 活动元数据 |
| `1.6.3-r2` | 历史修订：清理游戏模板占位符（`#__time__#`、`__ltItems__#` 等） |
| `1.6.3-r1` | 历史修订：清洗、分词、结构、许可文案等我们这边的优化 |

修订号只解决「语料没变、我们的产物变了」。语料一变，前面的版本号跟着变，修订号从 `r1` 重新开始。

- Tag：`data-v1.7.2-r9`，一版一 tag，资产只读
- 版本化资产：`endfield_kb-1.7.2-r9.sqlite3.zip`
- 别名资产：`endfield_kb-latest.sqlite3.zip`，覆盖更新
- 清单里的 `release_id` / `db_sequence` 由插件写入 `current.json`；剧情库 `meta.index_version` 只表示剧情正文修订，r9 中仍是 `1.7.2-r3`
- zip 使用固定成员名（`endfield_kb.sqlite3` / `z_curated.sqlite3` / `z_yunwiki.sqlite3`）与固定时间戳，**同一份 sqlite 与同一发布参数（版本、序号）每次打包得到同样的 sha256**

## 构建

前置：本机有 PRTS 语料发布包（`~/.dsh/prts-corpus/releases/`），以及插件仓库。

```bash
# 生成 sqlite（约 40–80 秒）
python tools/build_index.py --index-version 1.7.2-r3 --out dist/endfield_kb.sqlite3

# 语料目录不是最新时手动指定
python tools/build_index.py --corpus ~/.dsh/prts-corpus/releases/<release> \
    --index-version 1.7.2-r3 --out dist/endfield_kb.sqlite3

# 插件仓库不在同级目录时
python tools/build_index.py --plugin-dir ../astrbot_plugin_endfield_kb \
    --out dist/endfield_kb.sqlite3
```

剧情索引本身没有重编，r9 包里的主库 `meta.index_version` 仍是 `1.7.2-r3`；发布清单的版本由 `package.py --version` 决定。

## 打包

```bash
# 只打剧情索引（版本号示例）
python scripts/package.py --input dist/endfield_kb.sqlite3 --version <索引版本> --out dist

# 生成联名库与 YunWiki，再和剧情索引一起打（一个压缩包，三个数据库）
python tools/build_curated.py --out dist/curated.sqlite3
python tools/build_yunwiki.py --src <wiki_gen/out> --out dist/yunwiki.sqlite3
python scripts/package.py --input dist/endfield_kb-1.7.2-r3.sqlite3 --version 1.7.2-r9 \
    --curated dist/curated.sqlite3 --yunwiki dist/yunwiki.sqlite3 \
    --min-plugin 1.6.1 --db-sequence 9 --compatible-since 3 --out dist
```

打包时会复制剧情库，并在副本的 `meta` 表写入 `package_release`（如 `endfield-1.7.2-r9`）与 `db_sequence`；原始 `--input` 文件不会被修改。

压缩包内成员：

| 成员 | 用途 |
|---|---|
| `endfield_kb.sqlite3` | 剧情索引（插件按第一个 `.sqlite3` 安装，旧版本只认这个） |
| `z_curated.sqlite3` | 联名库；名字刻意排在后面，旧插件解压时不会先拿到它 |
| `z_yunwiki.sqlite3` | YunWiki 页面库；同样排在后面，由插件 1.5.0 起识别 |

产出 zip、`.sha256`、`curated.sqlite3`（单独一份）与 `manifest.json`。`manifest.json` 的字段：

| 字段 | 用途 |
|---|---|
| `release_id` | 与索引内 `meta.release` 对应；联名库变了也要换一个新版本号 |
| `db_sequence` | 数据库序号，插件的兼容窗口按它判断 |
| `compatible_since` | 兼容的最旧序号；默认最近 3 个，r9 显式设为 3 |
| `schema_version` | 必须与插件一致，否则拒绝加载 |
| `min_plugin_version` | 低于该版本不提示升级；带联名库的包写 1.4.33 起，带 YunWiki 的包写 1.5.0 起，r9 起为 1.6.1 |
| `sha256` / `size` | 下载后校验（整包） |
| `urls` | 按顺序尝试；GitHub 优先，ModelScope 兜底 |
| `curated` | 联名库的 `member` / `sha256` / `size` / `collabs` / `instances`，供页面显示与排查 |
| `yunwiki` | YunWiki 的 `member` / `sha256` / `size` / `pages` / `characters`，供页面显示与排查 |

## 发布

```bash
# 只发 GitHub
python scripts/publish.py --version 1.7.2-r9

# 同时上传 ModelScope（需要 ms CLI）
python scripts/publish.py --version 1.7.2-r9 --mirror
```

依赖：`gh`（已登录）与 `ms`（`pip install modelscope` 后登录）。
没有 `gh` 时也可以网页建 Release，把 `dist/` 里的文件拖上去。

### ModelScope 镜像

数据集：<https://modelscope.cn/datasets/lingyun14/astrbot-endfield-kb-index>

没有 `ms` CLI 时用 SDK 脚本上传（白名单：zip、sha256、manifest、README、LICENSE-INDEX；
构建用的原始 sqlite 不在白名单里）：

```powershell
$env:MODELSCOPE_API_TOKEN = "你的令牌"   # Linux/macOS: export MODELSCOPE_API_TOKEN=...
python scripts/upload_modelscope.py
```

令牌在 <https://modelscope.cn/my/myaccesstoken> 生成。也可以先
`python -c "from modelscope.hub.api import HubApi; HubApi().login('令牌')"` 存下登录态，
之后脚本不需要再传。

上传后确认两个直链都可下载：

```
https://github.com/lingyun14beta/astrbot-endfield-kb-index/releases/latest/download/endfield_kb-latest.sqlite3.zip

https://www.modelscope.cn/api/v1/datasets/lingyun14/astrbot-endfield-kb-index/repo?Revision=master&FilePath=endfield_kb-latest.sqlite3.zip
```

> `releases/latest/download/...` 只有在发布过非 draft、非 prerelease 的 Release 之后才有效。
> ModelScope 那边数据集许可证字段保持 `other`，README.md 会作为数据集卡片展示。

## 插件如何消费

1. 请求 manifest（多源、3–5 秒超时），拿到 `urls` 与 `sha256`
2. manifest 全部失败时，直接尝试 `endfield_kb-latest.sqlite3.zip`
3. 下载 → 校验 sha256 → SQLite 完整性 → `schema_version`
4. 通过后原子替换，保留最近两个版本

## 更新节奏

跟随游戏版本：PRTS 发布新语料 → 重建 → 打包 → 发布新 tag。
全量重建 30–60 秒，不做增量构建——语料规模在百万字级，全量更简单可靠。

## 许可

本仓库有意采用与上游 PRTS.chat 相同的分层写法：代码与数据分开授权，数据不挂
一个自造的 SPDX 标识。

- **索引数据**：保留权利，仅授予下载与本地检索使用；条款见 [LICENSE-INDEX.txt](LICENSE-INDEX.txt)。
  不使用 SPDX 许可标识，也不适用插件代码的 AGPL
- **构建脚本**：复用插件仓库的实现，随插件采用 AGPL-3.0-or-later
- **原始语料**：不随本仓库分发，需求方自行从 PRTS.chat 资料集下载（该数据集标注为 `other`）
- **游戏内容**：名称、文本及相关内容的权利归上海鹰角开拓者网络科技有限公司及相关权利人
- **整理内容**：剧情总结、角色 Wiki、世界实体资料的权利归 PRTS.chat
- **未纳入**：PRTS Wiki《泰拉年表》（CC BY-NC-SA 4.0）与《明日方舟》语料

数据来源：PRTS.chat 终末地资料集（release 1.7.2）
<https://modelscope.cn/datasets/HTiantian/prts-agent-corpus-endfield>

YunWiki 来源：由 GitHub [@lingyun14beta](https://github.com/lingyun14beta) 整理。
原本打算贡献给 BWiki，因无法找到审核人员，改为单独成 wiki 页（YunWiki）维护。

本项目为非官方社区项目，与游戏开发商、发行商无隶属或背书关系。
