#!/usr/bin/env python3
"""cjk-proofread 自检：对 fixtures 跑规则引擎与 CLI，验证不变量。

用法：
    python scripts/self_check.py            # 从技能根目录运行
    python scripts/self_check.py --json     # 机器可读
退出码：0=全绿，1=有失败项
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import py_compile
import subprocess
import sys
import tempfile
from pathlib import Path

# Windows 控制台默认 charmap，中文检查项会触发 UnicodeEncodeError
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
FIX = ROOT / "tests" / "fixtures"
PY = sys.executable


def read(p) -> str:
    with open(p, "r", encoding="utf-8", newline="") as f:
        return f.read()


def load(name: str):
    path = SCRIPTS / (name + ".py")
    spec = importlib.util.spec_from_file_location("sc_" + name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


def run() -> list[dict]:
    checks: list[dict] = []

    def record(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "status": "PASS" if ok else "FAIL", "detail": detail})

    # 1. 编译
    for fname in ("rules.py", "proofread.py", "self_check.py"):
        try:
            py_compile.compile(str(SCRIPTS / fname), doraise=True)
            record("编译 " + fname, True)
        except Exception as exc:  # noqa: BLE001
            record("编译 " + fname, False, str(exc))

    pr = load("proofread")
    rules_mod = load("rules")

    def ids(text: str, fmt: str = "txt") -> set:
        return {i["rule"] for i in pr.proofread(text, fmt=fmt)["issues"]}

    def fix(text: str, fmt: str = "txt") -> str:
        return pr.proofread(text, fmt=fmt, fix=True)["fixed_text"]

    # 2-3. 半角逗号 / 句号
    r = pr.proofread("你好,世界", fix=True)
    record("半角逗号检出", any(i["rule"] == "PUNCT_HALF_COMMA" for i in r["issues"]))
    record("半角逗号修复", r["fixed_text"] == "你好，世界", r["fixed_text"])

    r = pr.proofread("你好.世界", fix=True)
    record("半角句号检出", any(i["rule"] == "PUNCT_HALF_PERIOD" for i in r["issues"]))
    record("半角句号修复", r["fixed_text"] == "你好。世界", r["fixed_text"])

    # 4. 小数 / 版本号不误报
    r = pr.proofread("版本1.2，比例3.5。")
    record("小数/版本号不误报", r["summary"]["total"] == 0, str(r["issues"]))

    # 5. 半角括号
    r = pr.proofread("引言(见第3章)与正文", fix=True)
    record("半角括号检出", any(i["rule"] == "PUNCT_HALF_PAREN" for i in r["issues"]))
    record("半角括号修复", r["fixed_text"] == "引言（见第3章）与正文", r["fixed_text"])

    # 6. 省略号
    r = pr.proofread("等等...", fix=True)
    record("省略号 ... 检出", any(i["rule"] == "PUNCT_ELLIPSIS_DOTS" for i in r["issues"]))
    record("省略号修复", r["fixed_text"] == "等等……", r["fixed_text"])

    # 7. 破折号
    r = pr.proofread("他说--好吧", fix=True)
    record("破折号 -- 检出", any(i["rule"] == "PUNCT_DASH_HALF" for i in r["issues"]))
    record("破折号修复", r["fixed_text"] == "他说——好吧", r["fixed_text"])

    # 8. 重复句号
    r = pr.proofread("好。。", fix=True)
    record("重复句号检出", any(i["rule"] == "PUNCT_DUP_PERIOD" for i in r["issues"]))
    record("重复句号修复", r["fixed_text"] == "好。", r["fixed_text"])

    # 9. 直引号（只提示不自动修）
    r = pr.proofread('他说"你好"。')
    q = [i for i in r["issues"] if i["rule"] == "PUNCT_HALF_QUOTE"]
    record("直引号检出", len(q) == 2 and all(not i["fixable"] for i in q), str(len(q)))

    # 10. 全角字母数字 -> 半角
    r = pr.proofread("字符ＡＢＣ１２３", fix=True)
    record("全角字母数字检出", any(i["rule"] == "NUM_FULLWIDTH_ALNUM" for i in r["issues"]))
    record("全角字母数字修复", r["fixed_text"] == "字符ABC123", r["fixed_text"])

    # 11. 百分数范围
    r = pr.proofread("增长15~30%", fix=True)
    record("百分数范围检出", any(i["rule"] == "NUM_PERCENT_RANGE" for i in r["issues"]))
    record("百分数范围修复", r["fixed_text"] == "增长15%~30%", r["fixed_text"])

    # 12. 行首标点
    record("行首标点检出", "PUNCT_LINE_START" in ids("上一行\n，下一行"))

    # 13-15. 错别字 / 成语 / 截止
    r = pr.proofread("他迫不急待地走了", fix=True)
    record("成语错写检出", any(i["suggestion"] == "迫不及待" for i in r["issues"]))
    record("成语错写修复", r["fixed_text"] == "他迫不及待地走了", r["fixed_text"])
    record("常见错字检出", {"做为", "寒喧"} <= {i["match"] for i in pr.proofread("做为编辑，寒喧过后")["issues"]})
    r = pr.proofread("截止目前", fix=True)
    record("截止目前检出", any(i["rule"] == "MISUSE_JIEZHI" for i in r["issues"]))
    record("截止目前修复", r["fixed_text"] == "截至目前", r["fixed_text"])

    # 16. 异形词只提示不自动修
    r = pr.proofread("成份分析", fix=True)
    v = [i for i in r["issues"] if i["category"] == "异形词"]
    record("异形词建议（info、不自动改）",
           len(v) == 1 and v[0]["suggestion"] == "成分" and v[0]["severity"] == "info"
           and not v[0]["fixable"] and r["fixed_text"] == "成份分析",
           str(v))

    # 17. 语病赘余
    record("语病赘余检出", any(i["category"] == "语病" and i["severity"] == "warn"
                              for i in pr.proofread("凯旋归来")["issues"]))

    # 18. "既使用" 不误伤（既…又… 结构）
    record("既使用不误报", pr.proofread("既使用方便又便宜")["summary"]["total"] == 0)

    # 19. 干净文本 0 误报
    clean = read(FIX / "sample_clean.txt")
    r = pr.proofread(clean)
    record("干净文本 0 误报", r["summary"]["total"] == 0, str(r["issues"])[:200])

    # 20. 代码块 / 行内代码 / URL / 链接 不误报
    md = (
        "运行`a,b`即可，访问 https://example.com/a,b 查看。\n\n"
        "```python\nprint(\"你好,世界.\")\n```\n\n"
        "详见[文档](https://example.com/中文,测试)。\n"
    )
    r = pr.proofread(md, fmt="md")
    record("代码/URL/链接不误报", r["summary"]["total"] == 0, str(r["issues"])[:200])

    # 21. 修复稿逐字节等于手写预期
    sample = read(FIX / "fix_sample.txt")
    expected = read(FIX / "expected_fixed.txt")
    record("修复稿 = 手写预期", fix(sample) == expected)

    # 22. 报告 schema 与行列号
    bad = read(FIX / "sample_bad.txt")
    rep = pr.proofread(bad)
    z = [i for i in rep["issues"] if i["match"] == "做为"]
    ok = (rep["schema"] == "cjk-proofread/1" and rep["summary"]["total"] == len(rep["issues"])
          and len(z) == 1 and z[0]["line"] == 10 and z[0]["col"] == 1
          and z[0]["offset"] == bad.index("做为"))
    record("报告 schema + 行列号", ok, str(z))

    # 23. CRLF 保留
    crlf = "你好,世界.\r\n第二行,测试.\r\n"
    fixed = fix(crlf)
    record("CRLF 保留", fixed.count("\r\n") == 2 and "\n" not in fixed.replace("\r\n", ""), repr(fixed))

    # 24. 乾字不动
    r = pr.proofread("乾坤 乾隆", fix=True)
    record("乾字保护", r["summary"]["total"] == 0 and r["fixed_text"] == "乾坤 乾隆")

    # 25. 规则规模与类别覆盖
    cats = {x["category"] for x in rules_mod.RULES}
    record("规则表 >= 200 条且五类齐全",
           len(rules_mod.RULES) >= 200 and {"标点", "数字", "错别字", "异形词", "语病"} <= cats,
           "rules=%d cats=%s" % (len(rules_mod.RULES), sorted(cats)))

    # 26. CLI 端到端（--report / --fix / --json / --strict）
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        rep_path = tmp / "report.json"
        out_path = tmp / "fixed.txt"
        p = subprocess.run(
            [PY, str(SCRIPTS / "proofread.py"), str(FIX / "fix_sample.txt"),
             "--report", str(rep_path), "--fix", str(out_path)],
            capture_output=True, text=True, encoding="utf-8",
        )
        ok = p.returncode == 0 and rep_path.is_file() and out_path.is_file()
        if ok:
            d = json.loads(rep_path.read_text(encoding="utf-8"))
            ok = d["schema"] == "cjk-proofread/1" and read(out_path) == expected
        record("CLI --report/--fix 端到端", ok, p.stderr[:200])

        p2 = subprocess.run(
            [PY, str(SCRIPTS / "proofread.py"), str(FIX / "sample_bad.txt"), "--json", "--strict"],
            capture_output=True, text=True, encoding="utf-8",
        )
        ok2 = p2.returncode == 1
        try:
            d2 = json.loads(p2.stdout)
            ok2 = ok2 and d2["summary"]["error"] > 0
        except Exception:
            ok2 = False
        record("CLI --json/--strict", ok2, "rc=%s" % p2.returncode)

    return checks


def main() -> int:
    ap = argparse.ArgumentParser(description="cjk-proofread 自检")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    checks = run()
    npass = sum(c["status"] == "PASS" for c in checks)
    payload = {
        "skill": "cjk-proofread",
        "checks": checks,
        "summary": {"total": len(checks), "pass": npass, "fail": len(checks) - npass},
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for c in checks:
            print(f"[{c['status']}] {c['name']}" + (f" — {c['detail']}" if c["detail"] else ""))
        print(f"\n{npass}/{len(checks)} PASS")
    return 0 if payload["summary"]["fail"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
