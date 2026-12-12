# .gitignore 约定

这份文档说明哪些东西**永远不进仓库**，以及为什么。规则分散在三个位置：

| 位置 | 作用 |
|---|---|
| `files (1)/.gitignore` | 工作区根的兜底；如果哪天在根目录 `git init`，`_zmd/`、cookie 都会被挡住 |
| `endfield-kb-data/.gitignore` | 数据仓库自身的构建产物与抓取临时文件 |
| `astrbot_plugin_endfield_kb/.gitignore` | 插件仓库；主要防索引包和凭证 |

## 一、凭证

微博和 X 的 cookie 等于账号控制权，拿到就能以你的身份发内容。

```gitignore
*cookie*
*.token
*.secret
.env
.env.*
secrets/
.credentials*
```

实际文件：

```text
_zmd/weibo_cookie.txt
_zmd/x_cookie.txt
```

这两个文件**只放本机**，用完建议删除。`_zmd/.gitignore` 里是 `*`，整个目录都不会被跟踪。

## 二、抓取临时产物

爬虫的中间结果体积大、含原始正文，没必要入库。

```gitignore
_zmd/

x_*.json
weibo_*.json
partner_*.json
*_ckpt.json
*_hits.txt
*_raw.json
```

`*_ckpt.json` 是断点续爬的游标，重新跑一次会重建，不要提交。

## 三、数据仓库的既有规则

```gitignore
dist/
*.sqlite3
*.sqlite3.zip
*.zip
*.sha256
curated/raw/
```

- `dist/` 是 `build_curated.py` 的产物，重新构建即可
- `*.sqlite3` 包括 `curated/staging.sqlite3`，由 `fetch_announcements.py` 生成
- `curated/raw/` 是官方 CMS 的原始 JSON 快照，可重新抓
- JSON 源文件（`curated/data/*.json`）**要提交**，它们是唯一事实来源

## 四、Python 与编辑器

```gitignore
__pycache__/
*.py[cod]
.venv/
venv/

.DS_Store
Thumbs.db
.idea/
.vscode/
```

## 五、怎么验证

在仓库里执行：

```bash
git check-ignore -v _zmd/weibo_cookie.txt
git check-ignore -v x_cookie.txt
git status --porcelain
```

期望结果：前两条输出命中规则，`git status` 里看不到 cookie 或 `_zmd/`。

如果某个文件已经被跟踪，`.gitignore` 不会自动生效，需要：

```bash
git rm --cached <文件>
```

## 六、已经提交过怎么办

`.gitignore` 只影响未来的提交，**不会清理历史**。如果 cookie 曾经进过 commit：

1. 立刻在对应平台退出登录 / 改密码，让旧 cookie 失效
2. 再考虑用 `git filter-repo` 清理历史
3. 不要只删文件了事，历史里仍然能翻出来

## 七、不要做的事

- 不要用 `git add -f` 绕过这些规则
- 不要把 cookie 写进代码、配置示例、README
- 不要把 `_zmd/` 整个复制进任何一个仓库
