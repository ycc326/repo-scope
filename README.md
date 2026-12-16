# repo-scope

`repo-scope` 是一个仅使用 Python 标准库的本地 Git 仓库分析 CLI。它通过一次流式
`git log --numstat -z` 采集当前 `HEAD` 可达的提交，输出作者排行、活跃日、文件类型和
每日平均提交数，支持文本、JSON 与 Markdown。

## 功能

- 统计提交数、作者数、活跃日、时间跨度和平均每日提交。
- 按提交数排列作者，并分别累计可文本比较的 insertions/deletions。
- 使用作者时间戳转换到运行机器的本地时区，生成 `YYYY-MM-DD` 活跃日。
- 按 numstat 变更记录计算文件扩展名占比；扩展名不区分大小写。
- 安全处理空格、制表符、换行、Unicode 等文件名，以及重命名和二进制记录。
- `--since` 过滤、`--top` 榜单截断、UTF-8 文件输出和稳定的 JSON schema。
- 接受仓库根目录或其中任意子目录；空仓库产生空报告。

## 环境与安装

需要 Python 3.11 或更高版本，以及命令行 `git`。运行时不依赖第三方 Python 包。

```bash
python3 -m pip install .
repo-scope --version
```

开发时可直接从源码运行，无需安装项目：

```bash
PYTHONPATH=src python3 -m repo_scope --help
```

Windows PowerShell 可设置 `$env:PYTHONPATH = "src"` 后运行同一模块命令。

## 命令

```text
repo-scope [PATH] [--format text|json|markdown] [--top N]
           [--since ISO_DATE] [--output FILE]
```

`PATH` 默认为当前目录。示例：

```bash
# 当前仓库的文本报告，每个榜单最多 10 项
repo-scope

# 指定仓库，2025 年以来的 JSON，作者/活跃日/文件类型各取前 5
repo-scope ~/work/project --since 2025-01-01 --format json --top 5

# 带时区的 ISO 时间，以及 Markdown 文件输出
repo-scope . --since 2025-01-01T00:00:00+08:00 --format markdown --output report.md

# 源码模块入口与 console script 等价
PYTHONPATH=src python3 -m repo_scope . --format text
```

不带时区的 `--since` 按本地时间解释；带时区的时间会转换到本地时区。过滤交给
`git log --since` 执行。退出码为 `0`（成功）、`1`（路径、Git、输出等运行错误）、
`2`（命令行参数错误）。运行错误写入标准错误，`--help` 和正常报告写入标准输出。

## 测量口径

- 提交范围是当前 `HEAD` 可达历史，不包含仅其他分支可达的提交，也不包含未跟踪文件。
- 作者由作者姓名和作者邮箱共同标识。插入/删除来自每个提交的 numstat 总和。
- 文件类型占比的分母是筛选后所有 numstat 文件记录数，不是当前文件数、文件大小或代码行数。
  同一文件在多个提交中出现会多次计数。
- 重命名使用新路径的扩展名并计一次变更；insertions/deletions 按 Git 对重命名记录的结果累计。
- 二进制 numstat 的 `-/-` 不计入行数，但计入文件变更和 `binary_changes`。
- 没有扩展名的文件使用 `[no extension]`；多后缀文件取最后一个，如 `a.tar.gz` 为 `.gz`。
- 平均每日提交 = 提交总数 / 本地作者日期首日与末日之间的日历天数（含首尾），不是只除以活跃日。
- 活跃日按提交数降序、日期升序；文件类型按变更数降序、扩展名升序；作者按提交数降序、
  插入数降序、姓名和邮箱升序。
- `--top` 只截断 `authors`、`active_days`、`file_types` 三个数组，不改变 `summary` 总量。

## JSON schema（版本 1）

顶层固定字段如下；`schema_version` 用于后续兼容性判断。百分比和平均值四舍五入到两位小数。

| JSON 路径 | 类型 | 含义 |
| --- | --- | --- |
| `schema_version` | integer | schema 版本，当前为 `1` |
| `generated_at` | string | 带本地时区偏移的 ISO 8601 生成时间 |
| `repository` | string | 仓库根目录名称 |
| `path` | string | 规范化后的仓库根目录绝对路径 |
| `filters.since` | string \| null | 规范化后的本地 ISO 筛选时间，未筛选为 `null` |
| `filters.top` | integer | 各榜单最大条目数，至少为 1 |
| `summary.total_commits` | integer | 筛选后的提交总数 |
| `summary.total_authors` | integer | 筛选后的作者身份数，不受 `--top` 影响 |
| `summary.active_days` | integer | 有提交的本地日期数 |
| `summary.span_days` | integer | 首末活跃日之间含首尾的日历天数；空历史为 0 |
| `summary.commits_per_day` | number | 每个日历日的平均提交数 |
| `summary.insertions` / `summary.deletions` | integer | 非二进制 numstat 行数总和 |
| `summary.file_changes` | integer | numstat 文件记录总数，是文件类型占比的分母 |
| `summary.binary_changes` | integer | 二进制 numstat 记录数 |
| `summary.renames` | integer | 重命名 numstat 记录数 |
| `authors[]` | array | 按上述规则排序、最多 `top` 项的作者榜单 |
| `authors[].name` / `authors[].email` | string | 作者姓名与邮箱 |
| `authors[].commits` | integer | 该作者提交数 |
| `authors[].insertions` / `authors[].deletions` | integer | 该作者非二进制行数 |
| `active_days[]` | array | 最多 `top` 项的活跃日榜单 |
| `active_days[].date` | string | 本地短日期 `YYYY-MM-DD` |
| `active_days[].commits` | integer | 当日提交数 |
| `file_types[]` | array | 最多 `top` 项的文件类型榜单 |
| `file_types[].extension` | string | 小写扩展名或 `[no extension]` |
| `file_types[].changes` | integer | 此扩展名的 numstat 记录数 |
| `file_types[].percentage` | number | 占全部 numstat 文件记录的百分比，范围 0–100 |

示例（路径和数值仅作 schema 演示）：

```json
{
  "schema_version": 1,
  "generated_at": "2025-02-01T10:00:00+08:00",
  "repository": "demo",
  "path": "/work/demo",
  "filters": {
    "since": "2025-01-01T00:00:00+08:00",
    "top": 2
  },
  "summary": {
    "total_commits": 3,
    "total_authors": 1,
    "active_days": 2,
    "span_days": 3,
    "commits_per_day": 1.0,
    "insertions": 12,
    "deletions": 4,
    "file_changes": 4,
    "binary_changes": 1,
    "renames": 1
  },
  "authors": [
    {
      "name": "Alice",
      "email": "alice@example.com",
      "commits": 3,
      "insertions": 12,
      "deletions": 4
    }
  ],
  "active_days": [
    {"date": "2025-01-01", "commits": 2},
    {"date": "2025-01-03", "commits": 1}
  ],
  "file_types": [
    {"extension": ".py", "changes": 2, "percentage": 50.0},
    {"extension": ".bin", "changes": 1, "percentage": 25.0}
  ]
}
```

## 局限

- 只分析当前 `HEAD`；未跟踪、未提交和其他分支独有提交不在范围内。裸仓库和没有工作树的
  `PATH` 不在支持范围内。
- Git 默认不为合并提交生成普通 numstat 差异；合并提交计入提交数，但其文件与行数可能为零。
- Git 的重命名检测是启发式的；重命名是否识别及相似度由本机 Git 算法决定。
- 行数来自 Git 的文本差异判断，不代表代码质量或完整工作量；二进制变更没有行数。
- 作者日期用于活跃日，`--since` 使用 Git 自身筛选语义；重写历史或非单调时间戳会影响时间统计。
- 每个文件类型百分比独立舍入，截断后的榜单百分比之和不要求为 100。

## 开发

项目采用 `src` layout，测试只用 `unittest`、`tempfile` 和局部 Git 配置。测试会创建独立临时
仓库和真实提交，不读取或修改开发者的全局 Git 身份，也不执行 push。

```bash
python3 -m unittest discover -s tests -v
```

源码结构：

```text
src/repo_scope/git.py      # Git 进程、NUL 流式解析、提交数据模型
src/repo_scope/report.py   # 聚合与 text/json/markdown 渲染
src/repo_scope/cli.py      # 参数、退出码和文件输出
tests/                    # 单元测试与真实临时 Git 仓库
```

可选安装 Ruff 后运行 `ruff check .`；Ruff 不是运行或测试依赖。CI 在 Python 3.11、3.12、
3.13 上运行同一 unittest 命令。

## License

本项目使用 [MIT License](LICENSE)。
