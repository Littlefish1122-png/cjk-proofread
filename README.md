# cjk-proofread · 中文出版级校对

[![ci](https://github.com/Littlefish1122-png/cjk-proofread/actions/workflows/ci.yml/badge.svg)](https://github.com/Littlefish1122-png/cjk-proofread/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/)

**220 条规则，零依赖，先报告再修订。** 按 GB/T 15834-2011 标点、GB/T 15835-2011 数字用法、GF 1001-2001《第一批异形词整理表》与常见错别字/语病，对中文文稿做可解释校对：每处问题都有行列号、规则号、建议写法与规范依据，输出机器可读 JSON，并支持**确定性自动修订**。

## Before / After

```
原文：本书讲述中文出版校对的基本方法,包括标点、数字与词语用法.读者应掌握常见规则.
修订：本书讲述中文出版校对的基本方法，包括标点、数字与词语用法。读者应掌握常见规则。

原文：实验组有效率为15~30%,对照组为3-5%.全角字符ＡＢＣ１２３应改为半角.
修订：实验组有效率为15%~30%，对照组为3%~5%。全角字符ABC123应改为半角。

原文：他迫不急待地打开信封,结果走头无路.
修订：他迫不及待地打开信封，结果走投无路。
```

## 快速开始

```bash
# 1. 体检（只读，不改文件）
python scripts/proofread.py 文稿.txt --report report.json

# 2. 确定性自动修订（只修 fixable 项，异形词/直引号/语病只提示不代改）
python scripts/proofread.py 文稿.txt --fix 修订稿.txt --report report.json

# 3. 只查某类 / 只报 error / 接 CI
python scripts/proofread.py 文稿.md --category 标点,错别字
python scripts/proofread.py 文稿.txt --min-severity error --strict

# 4. 自证
python scripts/self_check.py    # 39/39
python bench_proofread.py       # 注入式评测
```

## 规则覆盖（220 条）

| 类别 | 条数 | 依据 | `--fix` |
|---|---|---|---|
| 标点 | 16 | GB/T 15834-2011 | 半角标点/括号/省略号/破折号/重复标点可修；直引号、行首标点只提示 |
| 数字 | 2 | GB/T 15835-2011 5.1.3 | 全角字母数字、百分数范围 `15~30%` → `15%~30%` |
| 错别字 | 66 | 成语规范写法 / 常见错字 | 可修（`迫不急待`→`迫不及待`、`做为`→`作为` …） |
| 异形词 | 126 | GF 1001-2001 第一批异形词整理表 | **不修**，仅给推荐词形（`成份`→`成分`、`案语`→`按语` …） |
| 语病 | 10 | 成分赘余 / 用词误用 | `截止目前`→`截至目前` 可修；`凯旋归来`、`约…左右` 只提示 |

**设计原则：宁可漏报，不可误报。** 半角标点只在横向邻接汉字时判定，`1.2`、`v1.0`、`1,000`、`http://`、英文句子不会误报；Markdown 自动跳过 frontmatter、代码块、行内代码、链接目标、URL 与 HTML 标签。

## 输出格式

`report.json`（schema `cjk-proofread/1`）：

```json
{
  "schema": "cjk-proofread/1",
  "chars": 248,
  "summary": {"total": 36, "error": 29, "warn": 5, "info": 2, "fixable": 30,
              "by_category": {"标点": 23, "数字": 3, "错别字": 5, "语病": 3, "异形词": 2}},
  "issues": [
    {"rule": "PUNCT_HALF_COMMA", "category": "标点", "severity": "error",
     "line": 2, "col": 16, "offset": 30, "match": ",",
     "message": "中文行文中使用了半角逗号", "suggestion": "，",
     "fixable": true, "ref": "GB/T 15834-2011"}
  ]
}
```

## 评测（Benchmark）

- **注入式评测**：干净基准文 218 字，在 14 处已知位置注入错误（标点/数字/异形词/错别字），**precision 100% / recall 100%**；干净基准文 **0 误报**。
- **真实文本观测**（本工作区 3 份 HTML 报告剥标签后，共 11,613 字）：9 处命中，人工核对均为真问题（直引号、中文公式里的半角括号、单点省略号、`60–90%`）。
- 可视化：<https://littlefish1122-png.github.io/cjk-proofread/>（`docs/benchmark.html`，由 `bench_proofread.py --html` 生成）。

## 自检与 CI

- `scripts/self_check.py`：**39 项**，覆盖每条规则的正反例、`--fix` 与手写预期逐字节比对、行列号、CRLF 保留、Markdown/URL/代码块屏蔽、“既使用”不误伤、乾字保护、CLI 端到端。
- CI：2 OS（Ubuntu / Windows）× 3 Python（3.10 / 3.12 / 3.13）自检 + benchmark + CLI 冒烟 + 打包结构校验。

## 边界

- 不做语法/事实/语义审查，不替代人工终审。
- 异形词推荐词形按 2001 年整理表，部分出版社有自家体例；这类只提示不自动改。
- 未收录的错别字（词典外生僻词、专名）不会报；宁漏不误。
- 纯标准库、不联网、Python 3.9+；Windows 控制台自动 UTF-8 输出。

## 目录结构

```
cjk-proofread/
├── SKILL.md               # 技能说明（工作流/不变量/资源索引）
├── scripts/
│   ├── rules.py           # 220 条规则表
│   ├── proofread.py       # 引擎 + CLI
│   └── self_check.py      # 39 项自检
├── tests/fixtures/        # fix_sample / expected_fixed / sample_bad / sample_clean / bench_base
├── bench_proofread.py     # 注入式评测 + HTML 报告生成
├── bench_result.json
└── docs/benchmark.html
```

## License

MIT
