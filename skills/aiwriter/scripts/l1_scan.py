#!/usr/bin/env python3
"""
L1 反AI检测扫描脚本 — 用于文章发布前的自动化检查。
用法: python3 l1_scan.py <文章文件.md>

扫描项:
  1. 禁用词（说白了/这意味着/本质上/等13个）
  2. 禁用标点（中文冒号/破折号/双引号）
  3. "不是X是Y"论证模式（≤1次合规）
  4. 三词/四词并列顿号（≤3次/≤1次）
  5. 也好并列
  6. 广告法绝对化用语（最/稀缺/独家/顶级/绝对/全面/首个/第一）
  7. 对称副标题检测
  8. 逗号句号比（2:1~6:1合规）
  9. 超短段占比（<40字段落 <25%合规）
  10. 中文字数统计（≥2300合规）

返回: 退出码0=通过, 1=有错误; stdout输出扫描结果
"""
import sys
import re

FORBIDDEN_WORDS = [
    "说白了", "意味着什么", "这意味着", "本质上", "换句话说",
    "不可否认", "综上所述", "值得注意的是", "不难发现",
    "让我们来看看", "接下来让我们", "在当今",
    "随着技术的不断进步", "某种意义上",
]

AD_LAW_WORDS = ["稀缺", "独家", "顶级", "绝对", "全面", "首个"]

# "最"的例外词（这些上下文中的"最"不是绝对化用语）
MOST_EXCEPTIONS = ["最后", "最近", "最容易"]

def scan(text: str) -> list:
    issues = []

    # 1. 禁用词
    for w in FORBIDDEN_WORDS:
        if w in text:
            issues.append(("ERROR", f"禁用词'{w}'"))

    # 2. 禁用标点
    if "：" in text:
        issues.append(("ERROR", f"冒号{text.count('：')}处"))
    if "——" in text:
        issues.append(("ERROR", f"破折号{text.count('——')}处"))
    dqs = text.count("\u201c") + text.count("\u201d")
    if dqs > 0:
        issues.append(("ERROR", f"双引号{dqs}处"))

    # 3. 不是X是Y
    not_xy = re.findall(r"不是[^，。！？\n]{3,30}[，。]是[^，。！？\n]{3,30}", text)
    if len(not_xy) > 1:
        issues.append(("ERROR", f"不是X是Y{len(not_xy)}次超限(≤1)"))
    elif len(not_xy) == 1:
        issues.append(("WARN", f"不是X是Y 1次（合规）"))

    # 4. 三词并列
    parallels3 = re.findall(r"[\u4e00-\u9fff]+、[\u4e00-\u9fff]+、[\u4e00-\u9fff]+", text)
    if len(parallels3) > 3:
        issues.append(("ERROR", f"三词并列{len(parallels3)}次超限(≤3): {parallels3}"))
    elif parallels3:
        issues.append(("WARN", f"三词并列{len(parallels3)}次（合规≤3）"))

    # 四词并列
    parallels4 = re.findall(r"[\u4e00-\u9fff]+、[\u4e00-\u9fff]+、[\u4e00-\u9fff]+、[\u4e00-\u9fff]+", text)
    if len(parallels4) > 1:
        issues.append(("ERROR", f"四词并列{len(parallels4)}次超限(≤1): {parallels4}"))
    elif parallels4:
        issues.append(("WARN", f"四词并列{len(parallels4)}次（合规≤1）"))

    # 5. 也好并列
    yehao = re.findall(r"[\u4e00-\u9fff]+也好[\u4e00-\u9fff]+也好", text)
    if yehao:
        issues.append(("WARN", f"也好并列{len(yehao)}处"))

    # 6. 广告法
    for w in AD_LAW_WORDS:
        if w in text:
            issues.append(("ERROR", f"广告法'{w}'"))
    # "最"需要上下文判断
    for m in re.finditer(r"最", text):
        after = text[m.start():m.start()+8]
        if not any(o in after for o in MOST_EXCEPTIONS):
            issues.append(("WARN", f"广告法'最' → {after[:6]}"))
    # "第一"检查（序数词除外）
    for m in re.finditer("第一", text):
        context = text[max(0,m.start()-5):m.start()+15]
        if re.search(r"第一[个月份件层步期名]", context):
            continue  # 序数词跳过
        issues.append(("ERROR", f"广告法'第一' → ...{context}..."))

    # 7. 对称副标题
    sections = re.findall(r"## [一二三四五六七八九十]+、(.+)", text)
    for s in sections:
        if "，" in s and len(s) > 10:
            parts = s.split("，")
            if len(parts) == 2 and abs(len(parts[0]) - len(parts[1])) <= 1:
                issues.append(("WARN", f"对称副标题: {s}"))

    # 8. 逗号句号比
    commas = text.count("，")
    periods = text.count("。")
    ratio = commas / periods if periods else 0
    if ratio < 2 or ratio > 6:
        issues.append(("WARN", f"逗号/句号比 {ratio:.1f}:1（合规2~6）"))
    else:
        issues.append(("OK", f"逗号/句号比 {ratio:.1f}:1"))

    # 9. 段落分布
    paragraphs = [p for p in text.split("\n\n") if p.strip() and not p.strip().startswith("#") and not p.strip().startswith("---")]
    short = sum(1 for p in paragraphs if len(re.findall(r"[\u4e00-\u9fff]", p)) < 40)
    total_par = len(paragraphs)
    total_chars = sum(len(re.findall(r"[\u4e00-\u9fff]", p)) for p in paragraphs)
    pct = short * 100 // total_par if total_par else 0
    if pct > 25:
        issues.append(("WARN", f"超短段{pct}%（{short}/{total_par}，合规≤25%）"))
    else:
        issues.append(("OK", f"超短段{pct}%（{short}/{total_par}）"))

    # 10. 字数
    if total_chars < 2300:
        issues.append(("WARN", f"中文字数{total_chars}（建议≥2300）"))
    else:
        issues.append(("OK", f"中文字数{total_chars}"))

    return issues


def main():
    if len(sys.argv) < 2:
        print("用法: python3 l1_scan.py <文章文件.md>")
        sys.exit(1)

    with open(sys.argv[1], "r", encoding="utf-8") as f:
        text = f.read()

    issues = scan(text)

    errors = [i for i in issues if i[0] == "ERROR"]
    warns = [i for i in issues if i[0] == "WARN"]
    oks = [i for i in issues if i[0] == "OK"]

    print(f"L1扫描结果: {len(errors)}错误, {len(warns)}警告, {len(oks)}通过")
    print("=" * 50)
    for i in issues:
        mark = "?" if i[0] == "ERROR" else "?" if i[0] == "WARN" else "?"
        print(f"  {mark} {i[1]}")

    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
