#!/usr/bin/env python3
"""校对规则表：标点（GB/T 15834-2011）/ 数字（GB/T 15835-2011）/
错别字与成语 / 异形词（GF 1001-2001 第一批异形词整理表）/ 语病赘余。

规则字段：
  id          唯一规则号
  category    标点 | 数字 | 错别字 | 异形词 | 语病
  severity    error | warn | info
  pattern     re.Pattern；在屏蔽了代码 / URL / HTML 后的副本上匹配（字符偏移与原文字节一致）
  check       可选 callable(text, match) -> bool；返回 True 才报告
  message     问题说明
  suggestion  建议写法（字符串，或 callable(match) -> str）
  fix         可选 callable(match, original_slice) -> str；缺省表示只报告、不自动修复
  ref         规范依据

原则：宁可漏报，不可误报。确定性规则才允许自动修复；异形词与语病只提示不代改。
"""
from __future__ import annotations

import re

CJK_CLASS = "\u4e00-\u9fff\u3400-\u4dbf\u3005"
CJK_RE = re.compile("[" + CJK_CLASS + "]")
SEVERITIES = ("error", "warn", "info")

RULES: list[dict] = []


def _add(**kw) -> None:
    RULES.append(kw)


# ---------------------------------------------------------------------------
# 1. 标点：省略号 / 重复标点 / 破折号
# ---------------------------------------------------------------------------

_add(
    id="PUNCT_ELLIPSIS_FULLSTOP",
    category="标点",
    severity="error",
    pattern=re.compile(r"。[。]{2,}"),
    message="「。。。…」不是规范省略号",
    suggestion="……",
    fix=lambda m, o: "……",
    ref="GB/T 15834-2011",
)

_add(
    id="PUNCT_DUP_PERIOD",
    category="标点",
    severity="error",
    pattern=re.compile(r"。{2,}"),
    message="重复句号",
    suggestion="。",
    fix=lambda m, o: "。",
    ref="GB/T 15834-2011",
)

_add(
    id="PUNCT_ELLIPSIS_DOTS",
    category="标点",
    severity="error",
    pattern=re.compile(r"(?<=[" + CJK_CLASS + r"])\.{3,}"),
    message="中文省略号应写作六点「……」（占两个字位置）",
    suggestion="……",
    fix=lambda m, o: "……",
    ref="GB/T 15834-2011",
)

_add(
    id="PUNCT_SINGLE_ELLIPSIS",
    category="标点",
    severity="warn",
    pattern=re.compile(r"(?<!…)…(?!…)"),
    message="省略号应为六点「……」（单个「…」只有三点）",
    suggestion="……",
    fix=lambda m, o: "……",
    ref="GB/T 15834-2011",
)

_add(
    id="PUNCT_DUP_MARK",
    category="标点",
    severity="warn",
    pattern=re.compile(r"！{2,}|？{2,}"),
    message="正式出版物中问号 / 叹号不宜叠用（「？！」连用不在此列）",
    suggestion="保留一个",
    ref="GB/T 15834-2011",
)

_add(
    id="PUNCT_DUP_COMMA",
    category="标点",
    severity="error",
    pattern=re.compile(r"，{2,}"),
    message="重复逗号",
    suggestion="，",
    fix=lambda m, o: "，",
    ref="GB/T 15834-2011",
)

_add(
    id="PUNCT_DASH_HALF",
    category="标点",
    severity="error",
    pattern=re.compile(
        r"(?<=[" + CJK_CLASS + r"])-{2,}|-{2,}(?=[" + CJK_CLASS + r"])"
    ),
    message="中文破折号应写作「——」（两个一字线）",
    suggestion="——",
    fix=lambda m, o: "——",
    ref="GB/T 15834-2011",
)


# ---------------------------------------------------------------------------
# 2. 标点：半角标点（横向邻接 CJK 才判定，避免误伤英文与数字）
# ---------------------------------------------------------------------------

def _half_punct_check(char: str):
    def check(text: str, m: re.Match) -> bool:
        s, e = m.span()
        i = s - 1
        while i >= 0 and text[i] in " \t":
            i -= 1
        j = e
        while j < len(text) and text[j] in " \t":
            j += 1
        left = text[i] if i >= 0 else ""
        right = text[j] if j < len(text) else ""
        if char == ".":
            # 小数点 / 版本号 / 域名 / 省略号都不算句号
            if left == "." or right == ".":
                return False
            l_alnum = bool(left) and left.isascii() and left.isalnum()
            r_alnum = bool(right) and right.isascii() and right.isalnum()
            if l_alnum or r_alnum:
                return False
        return bool(CJK_RE.match(left) or CJK_RE.match(right))

    return check


_HALF_PUNCT = [
    (",", "，", "逗号", "PUNCT_HALF_COMMA"),
    (";", "；", "分号", "PUNCT_HALF_SEMI"),
    (":", "：", "冒号", "PUNCT_HALF_COLON"),
    ("?", "？", "问号", "PUNCT_HALF_QUESTION"),
    ("!", "！", "叹号", "PUNCT_HALF_EXCLAIM"),
    (".", "。", "句号", "PUNCT_HALF_PERIOD"),
]

for _ch, _full, _label, _rid in _HALF_PUNCT:
    _add(
        id=_rid,
        category="标点",
        severity="error",
        pattern=re.compile(r"[ \t]*" + re.escape(_ch) + r"[ \t]*"),
        check=_half_punct_check(_ch),
        message="中文行文中使用了半角" + _label,
        suggestion=_full,
        fix=(lambda m, o, f=_full: f),
        ref="GB/T 15834-2011",
    )


def _paren_check(text: str, m: re.Match) -> bool:
    inner = m.group(1)
    if not CJK_RE.search(inner):
        return False
    if "://" in inner or "/" in inner or "\\" in inner:
        return False
    return True


_add(
    id="PUNCT_HALF_PAREN",
    category="标点",
    severity="error",
    pattern=re.compile(r"(?<!\])\(([^()\n]{1,120})\)"),
    check=_paren_check,
    message="中文行文中的括号应使用全角「（）」",
    suggestion="（…）",
    fix=lambda m, o: "（" + o[1:-1] + "）",
    ref="GB/T 15834-2011",
)

_add(
    id="PUNCT_LINE_START",
    category="标点",
    severity="warn",
    pattern=re.compile(r"^[ \t]*([，。、；：？！）》」』”’])", re.M),
    message="行首不宜出现点号 / 后引号（避头尾规则）",
    suggestion="把标点移到上一行末尾或调整断行",
    ref="出版排版惯例（避头尾）",
)

_add(
    id="PUNCT_HALF_QUOTE",
    category="标点",
    severity="warn",
    pattern=re.compile(r"(?<=[" + CJK_CLASS + r"])\"|\"(?=[" + CJK_CLASS + r"])"),
    message="中文引语应使用弯引号「“”」，不要用直引号",
    suggestion="“…”",
    ref="GB/T 15834-2011",
)


# ---------------------------------------------------------------------------
# 3. 数字与字母
# ---------------------------------------------------------------------------

_FULL2HALF = str.maketrans(
    "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ"
    "ａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ",
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
)

_add(
    id="NUM_FULLWIDTH_ALNUM",
    category="数字",
    severity="warn",
    pattern=re.compile(r"[０-９Ａ-Ｚａ-ｚ]+"),
    message="全角数字 / 字母应改为半角",
    suggestion="半角数字 / 字母",
    fix=lambda m, o: o.translate(_FULL2HALF),
    ref="中文排版惯例",
)

_add(
    id="NUM_PERCENT_RANGE",
    category="数字",
    severity="error",
    pattern=re.compile(
        r"(?<![\d.%])(\d+(?:\.\d+)?)(?!%)(?:[ \t]*[~～—–][ \t]*|-(?=\d))(\d+(?:\.\d+)?)%"
    ),
    message="百分数范围应同时写出两个百分号（如 15%~30%）",
    suggestion=lambda m: m.group(1) + "%~" + m.group(2) + "%",
    fix=lambda m, o: m.group(1) + "%~" + m.group(2) + "%",
    ref="GB/T 15835-2011 5.1.3",
)


# ---------------------------------------------------------------------------
# 4. 错别字与成语（确定性，可自动修复）
# ---------------------------------------------------------------------------

_TYPOS = [
    ("做为", "作为"),
    ("既使(?!用)", "即使"),
    ("寒喧", "寒暄"),
    ("松驰", "松弛"),
    ("精萃", "精粹"),
    ("粗旷", "粗犷"),
    ("针贬", "针砭"),
    ("幅射", "辐射"),
    ("呕歌", "讴歌"),
    ("脉膊", "脉搏"),
    ("侯车", "候车"),
    ("帐号", "账号"),
    ("帐户", "账户"),
    ("帐目", "账目"),
    ("帐单", "账单"),
    ("竟争", "竞争"),
    ("震憾", "震撼"),
    ("震奋", "振奋"),
    ("安祥", "安详"),
    ("气慨", "气概"),
    ("作崇", "作祟"),
    ("渲泄", "宣泄"),
    ("喧泄", "宣泄"),
    ("愁怅", "惆怅"),
    ("编篡", "编纂"),
    ("亲睐", "青睐"),
    ("陷井", "陷阱"),
    ("萎糜", "萎靡"),
    ("流览", "浏览"),
    ("迫不急待", "迫不及待"),
    ("一如即往", "一如既往"),
    ("按步就班", "按部就班"),
    ("再接再励", "再接再厉"),
    ("穿流不息", "川流不息"),
    ("一愁莫展", "一筹莫展"),
    ("走头无路", "走投无路"),
    ("金榜提名", "金榜题名"),
    ("默守成规", "墨守成规"),
    ("世外桃园", "世外桃源"),
    ("趋之若骛", "趋之若鹜"),
    ("挺而走险", "铤而走险"),
    ("声名雀起", "声名鹊起"),
    ("病入膏盲", "病入膏肓"),
    ("甘败下风", "甘拜下风"),
    ("相形见拙", "相形见绌"),
    ("破斧沉舟", "破釜沉舟"),
    ("不落巢臼", "不落窠臼"),
    ("含辛如苦", "含辛茹苦"),
    ("变本加利", "变本加厉"),
    ("别出新裁", "别出心裁"),
    ("不加思索", "不假思索"),
    ("草管人命", "草菅人命"),
    ("不径而走", "不胫而走"),
    ("滥芋充数", "滥竽充数"),
    ("蛛丝蚂迹", "蛛丝马迹"),
    ("凭心而论", "平心而论"),
    ("相辅相承", "相辅相成"),
    ("一诺千斤", "一诺千金"),
    ("大有稗益", "大有裨益"),
    ("恍然大误", "恍然大悟"),
    ("悬梁刺骨", "悬梁刺股"),
    ("迫在眉捷", "迫在眉睫"),
    ("谈笑风声", "谈笑风生"),
    ("心心相映", "心心相印"),
    ("人情事故", "人情世故"),
    ("美仑美奂", "美轮美奂"),
]

for _i, (_wrong, _right) in enumerate(_TYPOS, 1):
    _is_special = _wrong.startswith("既使")
    _disp = "既使" if _is_special else _wrong
    _add(
        id="TYPO_%03d" % _i,
        category="错别字",
        severity="error",
        pattern=re.compile(_wrong if _is_special else re.escape(_wrong)),
        message="“%s”应为“%s”" % (_disp, _right),
        suggestion=_right,
        fix=(lambda m, o, r=_right: r),
        ref="常见错别字 / 成语规范写法",
    )


# ---------------------------------------------------------------------------
# 5. 异形词（GF 1001-2001；只提示不自动改）
# ---------------------------------------------------------------------------

# 每组 (推荐词形, 非推荐词形)，取自《第一批异形词整理表》破折号前为推荐词形。
_VARIANTS = [
    ("按捺", "按纳"), ("按语", "案语"), ("百废俱兴", "百废具兴"), ("百叶窗", "百页窗"),
    ("斑白", "班白"), ("斑驳", "班驳"), ("孢子", "胞子"), ("保镖", "保镳"), ("保姆", "保母"),
    ("辈分", "辈份"), ("本分", "本份"), ("笔画", "笔划"), ("毕恭毕敬", "必恭必敬"),
    ("编者按", "编者案"), ("鬓角", "鬓脚"), ("秉承", "禀承"), ("补丁", "补钉"),
    ("参与", "参预"), ("惨淡", "惨澹"), ("差池", "差迟"), ("掺杂", "搀杂"), ("徜徉", "倘佯"),
    ("车厢", "车箱"), ("彻底", "澈底"), ("称心", "趁心"), ("成分", "成份"), ("澄澈", "澄彻"),
    ("筹划", "筹画"), ("筹码", "筹马"), ("踌躇", "踌蹰"), ("出谋划策", "出谋画策"),
    ("赐予", "赐与"), ("粗鲁", "粗卤"), ("搭档", "搭当"), ("搭档", "搭挡"),
    ("答复", "答覆"), ("戴孝", "带孝"), ("担心", "耽心"), ("担忧", "耽忧"), ("耽搁", "担搁"),
    ("淡泊", "澹泊"), ("淡然", "澹然"), ("倒霉", "倒楣"), ("凋敝", "雕敝"), ("凋零", "雕零"),
    ("凋落", "雕落"), ("凋谢", "雕谢"), ("跌宕", "跌荡"), ("跌跤", "跌交"),
    ("订单", "定单"), ("订户", "定户"), ("订婚", "定婚"), ("订货", "定货"), ("订阅", "定阅"),
    ("逗留", "逗遛"), ("独角戏", "独脚戏"), ("端午", "端五"), ("二黄", "二簧"),
    ("发人深省", "发人深醒"), ("繁衍", "蕃衍"), ("分量", "份量"), ("分内", "份内"),
    ("分外", "份外"), ("愤愤", "忿忿"), ("丰富多彩", "丰富多采"), ("疯癫", "疯颠"),
    ("锋芒", "锋铓"), ("服侍", "伏侍"), ("服输", "伏输"), ("服罪", "伏罪"),
    ("负隅顽抗", "负嵎顽抗"), ("附会", "傅会"), ("干预", "干与"), ("告诫", "告戒"),
    ("耿直", "梗直"), ("恭维", "恭惟"), ("勾画", "勾划"), ("勾连", "勾联"),
    ("孤苦伶仃", "孤苦零丁"), ("辜负", "孤负"), ("古董", "骨董"), ("股份", "股分"),
    ("关联", "关连"), ("光彩", "光采"), ("归根结底", "归根结柢"), ("规诫", "规戒"),
    ("过分", "过份"), ("含糊", "含胡"), ("含蓄", "涵蓄"), ("喝彩", "喝采"),
    ("轰动", "哄动"), ("弘扬", "宏扬"), ("宏图", "弘图"), ("宏愿", "弘愿"),
    ("宏旨", "弘旨"), ("洪福", "鸿福"), ("蝴蝶", "胡蝶"), ("糊涂", "胡涂"),
    ("恍惚", "恍忽"), ("辉映", "晖映"), ("浑水摸鱼", "混水摸鱼"), ("伙伴", "火伴"),
    ("机灵", "机伶"), ("激愤", "激忿"), ("计划", "计画"), ("纪念", "记念"),
    ("寄予", "寄与"), ("夹克", "茄克"), ("嘉宾", "佳宾"), ("驾驭", "驾御"),
    ("嫁妆", "嫁装"), ("简练", "简炼"), ("骄奢淫逸", "骄奢淫佚"), ("狡猾", "狡滑"),
    ("脚跟", "脚根"), ("叫花子", "叫化子"), ("精彩", "精采"), ("纠集", "鸠集"),
    ("就座", "就坐"), ("角色", "脚色"), ("克期", "刻期"), ("克日", "刻日"),
    ("刻画", "刻划"), ("阔佬", "阔老"), ("褴褛", "蓝缕"), ("烂漫", "烂缦"),
]

for _i, (_right, _wrong) in enumerate(_VARIANTS, 1):
    _add(
        id="VARIANT_%03d" % _i,
        category="异形词",
        severity="info",
        pattern=re.compile(re.escape(_wrong)),
        message="“%s”为异形词，推荐词形为“%s”（第一批异形词整理表）" % (_wrong, _right),
        suggestion=_right,
        ref="GF 1001-2001 第一批异形词整理表",
    )


# ---------------------------------------------------------------------------
# 6. 语病：成分赘余 / 用词误用
# ---------------------------------------------------------------------------

_REDUNDANT = [
    ("亲自目睹", "目睹", "“目睹”已含“亲眼”义"),
    ("亲眼目睹", "目睹", "“目睹”已含“亲眼”义"),
    ("凯旋归来", "凯旋", "“凯旋”已含“归来”义"),
    ("免费赠送", "赠送", "“赠送”已含“免费”义"),
    ("非常罕见", "罕见（或：极为罕见）", "“罕见”已含“非常”义"),
    ("悬殊很大", "悬殊", "“悬殊”已含“差别大”义"),
    ("大致上", "大致", "“大致”后不必加“上”"),
    ("心里由衷", "由衷", "“由衷”已含“发自内心”义"),
]

for _i, (_wrong, _right, _why) in enumerate(_REDUNDANT, 1):
    _add(
        id="REDUNDANT_%03d" % _i,
        category="语病",
        severity="warn",
        pattern=re.compile(re.escape(_wrong)),
        message="成分赘余：%s，%s" % (_wrong, _why),
        suggestion=_right,
        ref="出版校对常见语病",
    )

_add(
    id="MISUSE_JIEZHI",
    category="语病",
    severity="error",
    pattern=re.compile(r"截止(?:到)?(目前|现在|今日|今年|本月|本周)"),
    message="「截止」不能带宾语，表示“到某时为止”应用「截至」",
    suggestion=lambda m: "截至" + m.group(1),
    fix=lambda m, o: "截至" + m.group(1),
    ref="现代汉语规范",
)

_add(
    id="REDUNDANT_YUE",
    category="语病",
    severity="warn",
    pattern=re.compile(r"约[^，。；！？\n]{1,12}?左右"),
    message="「约……左右」语义重复，保留其一",
    suggestion="约……（或：……左右）",
    ref="出版校对常见语病",
)


def rule_ids() -> list[str]:
    return [r["id"] for r in RULES]


if __name__ == "__main__":
    cats: dict[str, int] = {}
    for r in RULES:
        cats[r["category"]] = cats.get(r["category"], 0) + 1
    print("rules:", len(RULES), cats)
