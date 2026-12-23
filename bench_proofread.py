#!/usr/bin/env python3
"""bench_proofread.py — 注入式准确率评测 + 干净基准文误报测试。

做法：
1. 取干净基准文 tests/fixtures/bench_base.txt（应为 0 命中）；
2. 在已知位置注入 14 处错误（标点/数字/异形词/错别字），逐处标注期望规则；
3. 跑校对引擎，按「位置区间 + 规则」匹配，算 precision / recall；
4. 可选 --corpus：对真实文本（HTML 会先剥标签）统计命中密度，供人工复核误报。

用法：
    python bench_proofread.py
    python bench_proofread.py --out bench_result.json --html docs/benchmark.html
    python bench_proofread.py --corpus 报告1.html 报告2.html
"""
from __future__ import annotations

import argparse
import html as htmlmod
import importlib.util
import json
import re
import sys
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent
SCRIPTS = ROOT / "scripts"
FIX = ROOT / "tests" / "fixtures"

# (原文片段, 注入后片段, 期望规则号；规则号可用前缀，如 VARIANT / TYPO)
MUTATIONS = [
    ("常见问题。编辑", "常见问题,编辑", "PUNCT_HALF_COMMA"),
    ("词语的用法，例如", "词语的用法,例如", "PUNCT_HALF_COMMA"),
    ("15%~30%", "15~30%", "NUM_PERCENT_RANGE"),
    ("提升出版质量。", "提升出版质量.", "PUNCT_HALF_PERIOD"),
    ("A123", "Ａ１２３", "NUM_FULLWIDTH_ALNUM"),
    ("计划于年底", "计画于年底", "VARIANT"),
    ("订单系统", "定单系统", "VARIANT"),
    ("参与意见征集", "参预意见征集", "VARIANT"),
    ("答复各位作者，具体安排", "答覆各位作者，具体安排", "VARIANT"),
    ("答覆各位作者，具体安排", "答覆各位作者;具体安排", "PUNCT_HALF_SEMI"),
    ("（见第3章）", "(见第3章)", "PUNCT_HALF_PAREN"),
    ("迫不及待地打开", "迫不急待地打开", "TYPO"),
    ("详见附录……", "详见附录...", "PUNCT_ELLIPSIS_DOTS"),
    ("——作者名", "--作者名", "PUNCT_DASH_HALF"),
]


def load_proofread():
    path = SCRIPTS / "proofread.py"
    spec = importlib.util.spec_from_file_location("bench_proofread_mod", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


def mutate(base: str):
    text = base
    expected = []
    for old, new, rule in MUTATIONS:
        idx = text.find(old)
        if idx < 0 or text.find(old, idx + 1) >= 0:
            raise SystemExit("mutation needle not unique/found: %r" % old)
        text = text[:idx] + new + text[idx + len(old):]
        expected.append({"rule": rule, "offset": idx, "end": idx + len(new),
                         "old": old, "new": new})
    return text, expected


def strip_html(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    raw = htmlmod.unescape(raw)
    return re.sub(r"[ \t]+", " ", raw).strip()


def bench_corpus(pr, paths):
    rows = []
    for p in paths:
        path = Path(p)
        raw = path.read_text(encoding="utf-8")
        text = strip_html(raw) if path.suffix.lower() in (".html", ".htm") else raw
        rep = pr.proofread(text, fmt="txt")
        s = rep["summary"]
        rows.append({
            "file": path.name,
            "chars": len(text),
            "issues": s["total"],
            "error": s["error"],
            "warn": s["warn"],
            "info": s["info"],
            "per_10k": round(s["total"] / max(len(text), 1) * 10000, 1),
            "by_category": s["by_category"],
            "samples": [
                {"line": i["line"], "col": i["col"], "rule": i["rule"],
                 "match": i["match"][:20], "suggestion": i["suggestion"]}
                for i in rep["issues"][:8]
            ],
        })
    return rows


def render_html(result: dict) -> str:
    m = result["mutated"]
    rows = []
    for e in m["details"]:
        rows.append(
            "<tr><td><code>%s</code></td><td><code>%s</code></td><td><code>%s</code></td><td>%s</td></tr>"
            % (htmlmod.escape(e["old"]), htmlmod.escape(e["new"]),
               htmlmod.escape(e["rule"]), "命中" if e["hit"] else "漏报")
        )
    corpus_html = ""
    if result.get("corpus"):
        crow = []
        for c in result["corpus"]:
            crow.append(
                "<tr><td>%s</td><td>%d</td><td>%d</td><td>%.1f</td><td>%s</td></tr>"
                % (htmlmod.escape(c["file"]), c["chars"], c["issues"], c["per_10k"],
                   htmlmod.escape(json.dumps(c["by_category"], ensure_ascii=False)))
            )
        corpus_html = (
            "<h2>真实文本误报观测</h2><p class='note'>HTML 报告先剥标签再校对；命中含真问题与可能的误报，需人工复核。</p>"
            "<table><thead><tr><th>文件</th><th>字数</th><th>命中</th><th>每万字</th><th>分类</th></tr></thead>"
            "<tbody>%s</tbody></table>" % "".join(crow)
        )
    return """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>cjk-proofread benchmark</title>
<style>
body{font-family:"Noto Sans SC","PingFang SC","Microsoft YaHei",sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:32px;line-height:1.6}
main{max-width:980px;margin:0 auto}
h1{font-size:26px;margin:0 0 6px}
h2{font-size:18px;margin:32px 0 10px;border-left:3px solid #38bdf8;padding-left:10px}
.note{color:#94a3b8;font-size:13px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin:20px 0}
.card{background:#1e293b;border:1px solid #334155;border-radius:10px;padding:14px}
.card b{display:block;font-size:24px;color:#38bdf8}
.card span{color:#94a3b8;font-size:12px}
table{width:100%%;border-collapse:collapse;font-size:13px;margin-top:8px}
th,td{border:1px solid #334155;padding:6px 8px;text-align:left;vertical-align:top}
th{background:#1e293b}
code{background:#1e293b;border-radius:4px;padding:1px 5px;color:#7dd3fc}
</style></head><body><main>
<h1>cjk-proofread · 注入式准确率评测</h1>
<p class="note">规则表 %d 条 · 基准文 %d 字 · 注入 %d 处已知错误 · 干净基准文误报 %d 处</p>
<div class="cards">
<div class="card"><b>%d / %d</b><span>召回 recall</span></div>
<div class="card"><b>%.2f%%</b><span>精确 precision</span></div>
<div class="card"><b>%d</b><span>干净基准文误报</span></div>
<div class="card"><b>%d</b><span>规则总数</span></div>
</div>
<h2>逐条注入结果</h2>
<table><thead><tr><th>原文</th><th>注入后</th><th>期望规则</th><th>结果</th></tr></thead><tbody>%s</tbody></table>
%s
<p class="note" style="margin-top:28px">由 bench_proofread.py 自动生成。注入式评测衡量“已知错误能否检出”，不代表真实文本上的召回上限。</p>
</main></body></html>""" % (
        result["rules"], result["base_chars"], m["expected"], result["clean_issues"],
        m["detected"], m["expected"], m["precision"] * 100, result["clean_issues"],
        result["rules"], "".join(rows), corpus_html,
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="cjk-proofread 注入式评测")
    ap.add_argument("--out", default="", help="写出 JSON 结果")
    ap.add_argument("--html", default="", help="写出 HTML 报告")
    ap.add_argument("--corpus", nargs="*", default=[], help="真实文本（HTML 会先剥标签）")
    args = ap.parse_args()

    pr = load_proofread()
    base = (FIX / "bench_base.txt").read_text(encoding="utf-8")

    clean_rep = pr.proofread(base, fmt="txt")
    mutated, expected = mutate(base)
    rep = pr.proofread(mutated, fmt="txt")
    issues = rep["issues"]

    used = set()
    details = []
    for e in expected:
        hit = None
        for i, it in enumerate(issues):
            if i in used:
                continue
            if e["offset"] <= it["offset"] < e["end"] and (
                it["rule"] == e["rule"] or it["rule"].startswith(e["rule"] + "_")
            ):
                hit = i
                break
        if hit is not None:
            used.add(hit)
        details.append({**e, "hit": hit is not None})

    detected = len(used)
    spurious = [
        {"rule": it["rule"], "line": it["line"], "col": it["col"], "match": it["match"][:20]}
        for i, it in enumerate(issues) if i not in used
    ]
    precision = detected / len(issues) if issues else 1.0
    recall = detected / len(expected)

    result = {
        "schema": "cjk-proofread-bench/1",
        "rules": len(pr._filter_rules(None, "info")),
        "base_chars": len(base),
        "clean_issues": clean_rep["summary"]["total"],
        "mutated": {
            "expected": len(expected),
            "detected": detected,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "spurious": spurious,
            "details": details,
        },
        "corpus": bench_corpus(pr, args.corpus) if args.corpus else [],
    }

    print("rules", result["rules"], "| base_chars", result["base_chars"],
          "| clean_false_positives", result["clean_issues"])
    print("injected %d / detected %d | precision %.2f%% | recall %.2f%%"
          % (len(expected), detected, precision * 100, recall * 100))
    for e in details:
        if not e["hit"]:
            print("  MISS", e["rule"], repr(e["old"]), "->", repr(e["new"]))
    for s in spurious:
        print("  SPURIOUS", s)
    for c in result["corpus"]:
        print("corpus", c["file"], c["chars"], "chars", c["issues"], "issues",
              c["per_10k"], "per 10k", c["by_category"])

    if args.out:
        Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("wrote", args.out)
    if args.html:
        Path(args.html).write_text(render_html(result), encoding="utf-8")
        print("wrote", args.html)

    return 0 if precision == 1.0 and recall == 1.0 and result["clean_issues"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
