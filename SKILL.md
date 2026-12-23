---
name: 中文出版级校对
description: 中文文稿出版级校对（cjk-proofread）：按 GB/T 15834-2011 标点、GB/T 15835-2011 数字用法、GF 1001-2001 第一批异形词整理表及常见错别字/语病，输出可解释的机器可读 JSON 报告并可确定性自动修订。当用户要求「校对文稿」「检查标点/错别字/异形词」「出版前体检」「论文/公众号/书稿用词规范」时使用。
agent_created: true
---

# 中文出版级校对（cjk-proofread）

220 条规则、零依赖的离线校对器：**先报告，再按需自动修订**，每一项都带行号/列号、规则号与规范依据。

## 核心工作流

1. **体检（只读不改）**
   ```bash
   python scripts/proofread.py 文稿.txt --report report.json
   ```
   终端打印摘要；`report.json` 是机器可读产物（schema `cjk-proofread/1`）。Markdown 文件自动跳过 frontmatter / 代码块 / 行内代码 / 链接目标 / URL / HTML 标签。

2. **看分级**
   - `error`：确定性错误（半角标点、全角字母数字、错别字成语、百分数范围、截止目前）→ 建议修
   - `warn`：直引号、行首标点、全角字母数字、重复问叹号、语病赘余 → 人工确认
   - `info`：异形词（第一批异形词整理表推荐词形）→ 只提示，不代改

3. **确定性自动修订**
   ```bash
   python scripts/proofread.py 文稿.txt --fix 修订稿.txt --report report.json
   ```
   只改 `fixable: true` 的项；异形词、直引号、行首标点、语病一律不动。编辑后请再看一遍 diff。

4. **按需过滤**
   ```bash
   python scripts/proofread.py 文稿.txt --category 标点,错别字
   python scripts/proofread.py 文稿.txt --min-severity error --strict
   ```
   `--strict`：存在 `error` 时退出码 1，适合接 CI / pre-commit。

5. **自证**
   ```bash
   python scripts/self_check.py     # 39 项
   python bench_proofread.py        # 注入式评测：14/14 命中、0 误报
   ```

## 规则覆盖

| 类别 | 条数 | 依据 | `--fix` |
|---|---|---|---|
| 标点 | 16 | GB/T 15834-2011 | 半角标点、括号、省略号、破折号、重复标点可修；直引号/行首标点只提示 |
| 数字 | 2 | GB/T 15835-2011 5.1.3 | 全角字母数字、百分数范围（`15~30%`→`15%~30%`） |
| 错别字 | 66 | 成语规范写法 / 常见错字 | 可修 |
| 异形词 | 126 | GF 1001-2001 | **不修**，仅给推荐词形 |
| 语病 | 10 | 成分赘余 / 用词误用 | `截止目前`→`截至目前` 可修，其余只提示 |

## 关键不变量（违反即返工）

- **宁可漏报，不可误报**：半角标点只在横向邻接汉字时判定；`1.2`、`v1.0`、`1,000`、`http://`、英文句子不误报。
- **异形词不代改**：推荐词形取自 2001 年《第一批异形词整理表》，部分出版社会有自家体例，只提示。
- **自动修订只做确定性映射**：`--fix` 后必须复核 diff；改前提醒用户不可自动修的类别。
- **不替代人工终审**：检查的是用字/标点规范，不做语法、事实与语义审查。
- **换行保持**：读入 CRLF 输出仍是 CRLF；代码块与 URL 内的标点不改。
- **不联网、零依赖**：纯标准库，Python 3.9+。

## 交互约定

- 用户给文稿时先跑体检并报「共 N 处：error x / warn y / info z」与分项，不要一上来就改写原文件。
- 用户只要「改错别字」时用 `--category 错别字`，不要把标点也一起动。
- 引规范时直接给规则里的 `ref`（如 GB/T 15834-2011 / GB/T 15835-2011 5.1.3 / GF 1001-2001）。

## 资源索引

| 类型 | 文件 | 何时读 |
|---|---|---|
| 规则表 | `scripts/rules.py` | 增删规则、查规则依据 |
| 引擎/CLI | `scripts/proofread.py` | 调用、改造输出格式 |
| 自检 | `scripts/self_check.py` | 改动后回归（39 项） |
| 评测 | `bench_proofread.py` | 注入式 precision/recall 与真实文本观测 |
| 基准页 | `docs/benchmark.html` | 可视化评测结果 |
| fixtures | `tests/fixtures/` | 手写 expected、干净基准文、样本 |
