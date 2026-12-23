#!/usr/bin/env python3
"""中文出版级校对：规则引擎 + CLI。

用法：
    python scripts/proofread.py 文稿.txt
    python scripts/proofread.py 文稿.md --report report.json
    python scripts/proofread.py 文稿.txt --fix 修订稿.txt
    python scripts/proofread.py 文稿.txt --json --strict

设计：
- 只读不写（除非 --fix）；输出机器可读 JSON 报告（schema cjk-proofread/1）。
- Markdown 会跳过 frontmatter / 代码块 / 行内代码 / 链接目标 / URL / HTML 标签。
- 空依赖、Python 3.9+ 兼容；--fix 只修确定性规则（标点/全半角/错别字/百分数范围），
  异形词与语病只提示不代改。
"""
from __future__ import annotations

import argparse
import bisect
import json
import re
import sys
from pathlib import Path

# Windows 控制台默认 charmap，中文输出会 UnicodeEncodeError
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rules import CJK_RE, RULES, SEVERITIES  # noqa: E402

SCHEMA = "cjk-proofread/1"

_RE_FRONT = re.compile(r"\A---\r?\n.*?\r?\n---\r?\n", re.S)
_RE_FENCE = re.compile(
    r"(?ms)^[ \t]*(?:`{3,}|~{3,})[^\n]*\n.*?^[ \t]*(?:`{3,}|~{3,})[^\n]*$"
)
_RE_FENCE_OPEN = re.compile(r"(?m)^[ \t]*(?:`{3,}|~{3,})[^\n]*$")
_RE_INLINE = re.compile(r"`[^`\n]*`")
_RE_MDLINK = re.compile(r"\]\([^)\n]*\)")
_RE_URL = re.compile(r"https?://[^\s<>)\]】）]+")
_RE_HTML = re.compile(r"</?[A-Za-z][^<>\n]{0,200}>")


def _blank(m: re.Match) -> str:
    """等长替换为 NUL，保持字符偏移与原文字节一致。"""
    return "\x00" * len(m.group(0))


def mask_ignored(text: str, fmt: str = "txt") -> str:
    """把不应参与校对的区域（代码/链接/URL/HTML/frontmatter）等长屏蔽为 NUL。"""
    out = text
    if fmt == "md":
        out = _RE_FRONT.sub(_blank, out)
        out = _RE_FENCE.sub(_blank, out)
        m = _RE_FENCE_OPEN.search(out)
        if m:  # 未闭合的代码围栏：屏蔽到文末
            out = out[: m.start()] + "\x00" * (len(out) - m.start())
        out = _RE_INLINE.sub(_blank, out)
        out = _RE_MDLINK.sub(_blank, out)
    else:
        out = _RE_INLINE.sub(_blank, out)
    out = _RE_URL.sub(_blank, out)
    out = _RE_HTML.sub(_blank, out)
    return out


def _line_starts(text: str) -> list[int]:
    return [0] + [m.end() for m in re.finditer("\n", text)]


def _apply_fixes(text: str, fixes: list[tuple[int, int, str]]) -> str:
    out = text
    for start, end, rep in sorted(fixes, key=lambda x: x[0], reverse=True):
        out = out[:start] + rep + out[end:]
    return out


def analyze(text: str, fmt: str = "txt", rules: list[dict] | None = None):
    """返回 (issues, fixes)。issues 已按位置排序并去除重叠命中。"""
    rules = RULES if rules is None else rules
    masked = mask_ignored(text, fmt)
    starts = _line_starts(text)

    hits = []
    for order, rule in enumerate(rules):
        for m in rule["pattern"].finditer(masked):
            chk = rule.get("check")
            if chk and not chk(masked, m):
                continue
            hits.append((m.start(), m.end(), order, rule, m))
    hits.sort(key=lambda x: (x[0], x[2]))

    issues: list[dict] = []
    fixes: list[tuple[int, int, str]] = []
    last_end = -1
    for start, end, order, rule, m in hits:
        if start < last_end:
            continue  # 重叠命中只保留先出现的规则（如 。。。 归省略号而非重复句号）
        last_end = end

        seg = text[start:end]
        line_idx = bisect.bisect_right(starts, start) - 1
        line = line_idx + 1
        col = start - starts[line_idx] + 1

        sug = rule["suggestion"]
        if callable(sug):
            sug = sug(m)
        issue = {
            "rule": rule["id"],
            "category": rule["category"],
            "severity": rule["severity"],
            "line": line,
            "col": col,
            "offset": start,
            "match": seg,
            "message": rule["message"],
            "suggestion": sug,
            "fixable": bool(rule.get("fix")),
            "ref": rule.get("ref", ""),
        }
        issues.append(issue)
        if rule.get("fix"):
            fixes.append((start, end, rule["fix"](m, seg)))

    return issues, fixes


def _filter_rules(categories: list[str] | None, min_severity: str) -> list[dict]:
    allowed = set(categories) if categories else None
    min_idx = SEVERITIES.index(min_severity) if min_severity in SEVERITIES else 0
    return [
        r
        for r in RULES
        if (allowed is None or r["category"] in allowed)
        and SEVERITIES.index(r["severity"]) <= min_idx
    ]


def proofread(
    text: str,
    fmt: str = "txt",
    fix: bool = False,
    categories: list[str] | None = None,
    min_severity: str = "info",
) -> dict:
    rules = _filter_rules(categories, min_severity)
    issues, fixes = analyze(text, fmt, rules)
    summary: dict = {
        "total": len(issues),
        "error": 0,
        "warn": 0,
        "info": 0,
        "fixable": 0,
        "by_category": {},
    }
    for it in issues:
        summary[it["severity"]] += 1
        if it["fixable"]:
            summary["fixable"] += 1
        cat = it["category"]
        summary["by_category"][cat] = summary["by_category"].get(cat, 0) + 1

    report = {
        "schema": SCHEMA,
        "chars": len(text),
        "format": fmt,
        "summary": summary,
        "issues": issues,
    }
    if fix:
        report["fixed_text"] = _apply_fixes(text, fixes)
    return report


def format_human(report: dict) -> str:
    s = report["summary"]
    name = report.get("file") or "<stdin>"
    out = [
        "cjk-proofread  %s  (%d 字)" % (name, report["chars"]),
        "  共 %d 处：error %d / warn %d / info %d，可自动修复 %d 处"
        % (s["total"], s["error"], s["warn"], s["info"], s["fixable"]),
    ]
    for it in report["issues"]:
        m = it["match"].replace("\n", "\\n").replace("\t", "\\t")
        if len(m) > 24:
            m = m[:20] + "…"
        out.append(
            "  L%d:C%d  [%-5s] %-22s %s → %s   «%s»"
            % (
                it["line"],
                it["col"],
                it["severity"],
                it["rule"],
                it["message"],
                it["suggestion"],
                m,
            )
        )
    return "\n".join(out)


def _read(path: str, encoding: str) -> str:
    with open(path, "r", encoding=encoding, newline="") as f:
        return f.read()


def _write(path: str, text: str, encoding: str) -> None:
    with open(path, "w", encoding=encoding, newline="") as f:
        f.write(text)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="中文出版级校对（标点/数字/错别字/异形词/语病）")
    ap.add_argument("input", help="输入文件（UTF-8），用 - 从 stdin 读取")
    ap.add_argument("--report", help="输出机器可读 JSON 报告")
    ap.add_argument("--fix", metavar="OUT", help="把可自动修复项修好后写到 OUT")
    ap.add_argument("--json", action="store_true", help="stdout 输出 JSON 报告")
    ap.add_argument("--category", help="只检查这些类别，逗号分隔：标点,数字,错别字,异形词,语病")
    ap.add_argument("--min-severity", choices=list(SEVERITIES), default="info")
    ap.add_argument("--format", choices=["auto", "md", "txt"], default="auto")
    ap.add_argument("--strict", action="store_true", help="存在 error 级问题时退出码 1")
    ap.add_argument("--encoding", default="utf-8")
    args = ap.parse_args(argv)

    if args.input == "-":
        text = sys.stdin.read()
        fmt = "md" if args.format == "md" else "txt"
        name = "<stdin>"
    else:
        text = _read(args.input, args.encoding)
        if args.format == "auto":
            fmt = "md" if Path(args.input).suffix.lower() in (".md", ".markdown") else "txt"
        else:
            fmt = args.format
        name = args.input

    cats = [c.strip() for c in args.category.split(",") if c.strip()] if args.category else None
    report = proofread(
        text,
        fmt=fmt,
        fix=bool(args.fix),
        categories=cats,
        min_severity=args.min_severity,
    )
    report["file"] = name

    fixed_text = report.pop("fixed_text", None)

    if args.report:
        with open(args.report, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")

    if args.fix and fixed_text is not None:
        _write(args.fix, fixed_text, args.encoding)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_human(report))

    if args.strict and report["summary"]["error"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
