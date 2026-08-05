import argparse
import csv
import html
import json
import re
import time
from datetime import datetime
from pathlib import Path

from wechat_api import (
    article_from_account_item,
    endpoint_path,
    load_config,
    merge_detail,
    merge_stats,
    normalize_scores,
    request_json,
    safe_slug,
    save_json,
    skill_root_from_script,
    unwrap_data,
)


DEFAULT_TOPIC_DIR = Path(r"D:\your-vault\50-公众号选题")
DEFAULT_COPY_DIR = Path(r"D:\your-vault\公众号文案")


def clean_filename(value: str, fallback: str = "untitled", max_len: int = 80) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", str(value or ""))
    value = " ".join(value.split()).strip(" .")
    return (value[:max_len].strip() or fallback)


def format_time(value) -> str:
    if value in ("", None):
        return ""
    try:
        return datetime.fromtimestamp(int(value)).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return str(value)


def markdown_escape(value: str) -> str:
    return str(value or "").replace("|", "\\|").replace("\n", " ")


def resolve_account(config: dict, account_name: str, username: str = "") -> dict:
    if username:
        return {"nick_name": account_name or username, "user_name": username, "signature": ""}
    payload = request_json(
        config,
        endpoint_path(config, "wechat_search"),
        body={"keyword": account_name, "business_type": "account", "sort": "default", "publish_time": "all", "offset": 0, "cursor": None, "raw": False},
    )
    data = unwrap_data(payload)
    items = data.get("items", []) if isinstance(data, dict) else []
    best = None
    for item in items:
        jump = item.get("jumpInfo") if isinstance(item, dict) else {}
        if not isinstance(jump, dict):
            continue
        nick = re.sub(r"</?em[^>]*>", "", str(jump.get("nickName") or item.get("title") or ""))
        if nick == account_name:
            best = item
            break
        if best is None:
            best = item
    if not best:
        raise RuntimeError(f"未找到账号：{account_name}")
    jump = best.get("jumpInfo") or {}
    return {
        "nick_name": re.sub(r"</?em[^>]*>", "", str(jump.get("nickName") or account_name)),
        "user_name": jump.get("userName") or "",
        "signature": jump.get("signature") or best.get("desc") or "",
        "alias": jump.get("aliasName") or "",
        "verify": best.get("source", {}).get("title", "") if isinstance(best.get("source"), dict) else "",
    }


def fetch_account_articles(config: dict, username: str, max_articles: int) -> list[dict]:
    rows = []
    offset = ""
    seen = set()
    while len(rows) < max_articles:
        payload = request_json(
            config,
            endpoint_path(config, "account_articles"),
            body={"username": username, "page_size": 20, "offset": offset, "item_show_type": 0, "raw": False},
        )
        data = unwrap_data(payload)
        articles = data.get("articles", []) if isinstance(data, dict) else []
        for item in articles:
            if not isinstance(item, dict):
                continue
            row = article_from_account_item(item, username)
            key = row.get("url") or row.get("app_msg_id")
            if key and key not in seen:
                rows.append(row)
                seen.add(key)
            if len(rows) >= max_articles:
                break
        if not isinstance(data, dict) or data.get("is_end") or not data.get("next_offset"):
            break
        offset = data.get("next_offset")
        time.sleep(0.2)
    return rows[:max_articles]


def full_content_from_detail(payload: dict) -> str:
    data = unwrap_data(payload)
    content = data.get("content") if isinstance(data, dict) else {}
    if not isinstance(content, dict):
        return ""
    text = content.get("content_text") or ""
    return "\n\n".join(line.strip() for line in str(text).splitlines() if line.strip())


def extract_image_urls(payload: dict) -> list[str]:
    data = unwrap_data(payload)
    content = data.get("content") if isinstance(data, dict) else {}
    if not isinstance(content, dict):
        return []
    urls = []

    def add(url: str):
        url = html.unescape(str(url or "")).strip()
        if url and url not in urls:
            urls.append(url)

    for key in ("cdn_url", "cdn_url_1_1", "cdn_url_3_4", "cdn_url_16_9", "cdn_url_235_1"):
        add(content.get(key))

    for key in ("picture_page_info_list", "picture_list_in_pictext", "aigc_pictures"):
        value = content.get(key)
        if not isinstance(value, list):
            continue
        for item in value:
            if isinstance(item, dict):
                add(item.get("cdn_url") or item.get("url"))

    html_body = content.get("content_noencode") or ""
    for match in re.findall(r'(?:data-src|src)="([^"]+)"', str(html_body)):
        if "mmbiz.qpic.cn" in match:
            add(match)
    return urls


def classify_topic(title: str, text: str) -> str:
    value = title + " " + text[:800]
    if any(k in value for k in ("父母", "孩子", "家庭", "妻子", "老公", "女人", "男人")):
        return "家庭关系"
    if any(k in value for k in ("工作", "职场", "领导", "同事")):
        return "职场心法"
    if any(k in value for k in ("富人", "穷人", "圈子", "命好", "风水", "玄学")):
        return "命运玄学"
    if any(k in value for k in ("缺爱", "被爱", "尊重", "成熟", "安静")):
        return "情绪成长"
    if any(k in value for k in ("小人", "缺德", "道德", "闭嘴")):
        return "人性避坑"
    return "人生洞察"


def infer_structure(title: str, text: str) -> str:
    length = len(text)
    if "：" in title or ":" in title:
        lead = "人物/概念背书开场"
    elif title.startswith("一个") or "标志" in title or "真相" in title:
        lead = "判断题式开场"
    elif "为什么" in title:
        lead = "提问解释式开场"
    else:
        lead = "金句观点式开场"
    if length > 1800:
        return f"{lead} -> 生活场景举例 -> 价值判断 -> 反向提醒 -> 金句收束"
    return f"{lead} -> 痛点解释 -> 立场强化 -> 行动提醒"


def title_pattern(title: str) -> str:
    if "：" in title or ":" in title:
        return "权威/人物 + 金句判断"
    if title.startswith("一个") and "：" in title:
        return "一个X的标志/真相：具体结论"
    if "为什么" in title:
        return "反常识提问：为什么X"
    if "最" in title:
        return "最高级/最好/最贵 + 价值定义"
    if "，" in title:
        return "前后对照：现象 + 结论"
    return "短句断言：强观点"


def build_rows(config: dict, articles: list[dict], with_stats: bool) -> list[dict]:
    rows = []
    for index, row in enumerate(articles, 1):
        print(f"[{index}/{len(articles)}] detail {row.get('title')}", flush=True)
        detail_payload = request_json(config, endpoint_path(config, "article_detail"), body={"url": row.get("url"), "raw": False})
        merged = merge_detail(row, detail_payload)
        merged["content_text_full"] = full_content_from_detail(detail_payload)
        merged["image_urls"] = extract_image_urls(detail_payload)
        merged["topic_type"] = classify_topic(merged.get("title", ""), merged.get("content_text_full", ""))
        merged["structure"] = infer_structure(merged.get("title", ""), merged.get("content_text_full", ""))
        merged["title_pattern"] = title_pattern(merged.get("title", ""))
        if with_stats:
            try:
                stats_payload = request_json(config, endpoint_path(config, "article_stats"), body={"url": row.get("url"), "raw": False})
                merged = merge_stats(merged, stats_payload)
            except Exception as exc:
                merged["stats_error"] = str(exc)[:200]
        rows.append(merged)
        time.sleep(0.2)
    if with_stats:
        rows = normalize_scores(rows)
    return rows


def write_copies(rows: list[dict], copy_dir: Path, account_name: str) -> list[Path]:
    account_dir = copy_dir / clean_filename(account_name)
    account_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for index, row in enumerate(rows, 1):
        date = format_time(row.get("publish_timestamp") or row.get("create_time"))[:10] or "unknown-date"
        title = row.get("detail_title") or row.get("title") or f"article-{index}"
        path = account_dir / f"{date} - {clean_filename(title)}.md"
        text = row.get("content_text_full") or row.get("content_text") or ""
        body = [
            "---",
            f"title: {title}",
            f"account: {account_name}",
            f"created: {date}",
            f"source_url: {row.get('url') or ''}",
            f"topic_type: {row.get('topic_type') or ''}",
            f"title_pattern: {row.get('title_pattern') or ''}",
            "---",
            "",
            f"# {title}",
            "",
            f"- 账号：{account_name}",
            f"- 发布时间：{format_time(row.get('publish_timestamp') or row.get('create_time'))}",
            f"- 链接：{row.get('url') or ''}",
            "",
            "## 原文案",
            "",
            text,
            "",
        ]
        images = row.get("image_urls") or []
        if images:
            body.extend(["## 配图素材", ""])
            for image_index, image_url in enumerate(images, 1):
                body.append(f"![配图 {image_index}]({image_url})")
                body.append("")
        path.write_text("\n".join(body), encoding="utf-8", newline="\n")
        paths.append(path)
    return paths


def summarize_patterns(rows: list[dict]) -> dict:
    counts = {}
    topics = {}
    for row in rows:
        counts[row["title_pattern"]] = counts.get(row["title_pattern"], 0) + 1
        topics[row["topic_type"]] = topics.get(row["topic_type"], 0) + 1
    return {
        "patterns": sorted(counts.items(), key=lambda x: (-x[1], x[0])),
        "topics": sorted(topics.items(), key=lambda x: (-x[1], x[0])),
    }


def make_topic_ideas(rows: list[dict]) -> list[dict]:
    seeds = [
        ("情绪成长", "长期缺爱的人，最怕的不是没人爱，而是有人靠近", "缺爱/被看见/敢麻烦别人"),
        ("人性避坑", "小人动手前，先让你看起来不值得被帮", "道德抹黑/闭嘴避祸/缺德还债"),
        ("家庭关系", "一个家最好的运气，是有人愿意好好说话", "夫妻沟通/家庭风水/孩子陪伴"),
        ("命运玄学", "真正命好的人，都懂得给旧事关门", "避谶/圈子/和气/命运安排"),
        ("职场心法", "工作到最后，拼的不是硬扛，是回血速度", "中年职场/安静/自我修复"),
        ("人生洞察", "一个人成熟的开始：不急着证明自己是对的", "尊重/对抗性表达/关系边界"),
    ]
    return [
        {"topic": topic, "title": title, "reuse_angle": angle, "format": "观点金句 + 生活故事 + 反向提醒 + 行动收束"}
        for topic, title, angle in seeds
    ]


def write_report(rows: list[dict], account: dict, topic_dir: Path, copy_paths: list[Path]) -> tuple[Path, Path]:
    topic_dir.mkdir(parents=True, exist_ok=True)
    today = datetime.now().strftime("%Y-%m-%d")
    account_name = account.get("nick_name") or "对标账号"
    md_path = topic_dir / f"{clean_filename(account_name)} 对标账号内容拆解 {today}.md"
    html_path = topic_dir / f"{clean_filename(account_name)} 对标账号内容拆解 {today}.html"
    summary = summarize_patterns(rows)
    ideas = make_topic_ideas(rows)
    avg_len = round(sum(len(r.get("content_text_full") or "") for r in rows) / max(len(rows), 1))

    md_lines = [
        "---",
        f"title: {account_name} 对标账号内容拆解",
        f"created: {today}",
        "tags:",
        "  - 公众号/对标账号",
        "  - AI千集/AISet",
        f"account: {account_name}",
        f"gh_username: {account.get('user_name') or ''}",
        f"sample_count: {len(rows)}",
        "---",
        "",
        f"# {account_name} 对标账号内容拆解",
        "",
        f"> [!success] 样本状态\n> 已完成最近 {len(rows)} 篇公众号文章正文归档，并生成选题库、标题套路、内容结构与可复用模板。原文案已单独沉淀到 `{copy_paths[0].parent if copy_paths else DEFAULT_COPY_DIR}`。",
        "",
        "## 账号判断",
        "",
        f"- 定位：{account.get('signature') or '原创生活漫画/人生感悟内容'}",
        f"- 样本平均正文长度：约 {avg_len} 字",
        "- 核心打法：把生活关系、人性判断、命运玄学和家庭议题包装成强观点金句，标题先给结论，正文再用日常场景降低理解门槛。",
        "",
        "## 最近 20 篇样本",
        "",
        "| # | 标题 | 主题 | 标题套路 | 结构 | 发布时间 | 链接 |",
        "|---:|---|---|---|---|---|---|",
    ]
    for i, row in enumerate(rows, 1):
        md_lines.append(
            f"| {i} | {markdown_escape(row.get('title'))} | {row.get('topic_type')} | {row.get('title_pattern')} | {markdown_escape(row.get('structure'))} | {format_time(row.get('publish_timestamp') or row.get('create_time'))} | [打开]({row.get('url')}) |"
        )
    md_lines.extend(["", "## 选题分布", ""])
    for topic, count in summary["topics"]:
        md_lines.append(f"- {topic}：{count} 篇")
    md_lines.extend(["", "## 标题套路", ""])
    for pattern, count in summary["patterns"]:
        md_lines.append(f"- {pattern}：{count} 篇")
    md_lines.extend(
        [
            "",
            "## 可复用爆款模板",
            "",
            "1. **强结论标题**：`一个/真正/最高级/最好的 + 人群或场景 + 具体判断`。适合把普通议题包装成可转发的人生提醒。",
            "2. **关系焦虑切口**：从缺爱、家庭、夫妻、孩子、圈子、人品这些高共鸣词进入，正文避免太学术，用生活细节承接。",
            "3. **反向警示结构**：先说错误行为的代价，再给读者一个简单动作，比如闭嘴、换圈子、少对抗、敢求助。",
            "4. **玄学词包装现实经验**：风水、命好、避祸、还债等词负责点击，正文落到沟通、边界、修复能力等现实建议。",
            "5. **金句密度优先**：每一屏都要有一句可截图/可转发的话，结尾给一句“替读者说出口”的价值判断。",
            "",
            "## 选题库",
            "",
            "| 方向 | 可用标题 | 复用角度 | 内容形态 |",
            "|---|---|---|---|",
        ]
    )
    for idea in ideas:
        md_lines.append(f"| {idea['topic']} | {idea['title']} | {idea['reuse_angle']} | {idea['format']} |")
    md_lines.extend(
        [
            "",
            "## AI千集改写建议",
            "",
            "- 保留它的强观点标题和金句节奏，但把“审判感”降一点，换成更聪明、更有分寸的洞察口吻。",
            "- 漫画号可把每篇拆成 4 格：误区场景、关系冲突、反转洞察、最后一格金句。",
            "- 不建议直接复刻过猛或擦边的表达，最好提炼结构，用更干净的生活观察承接。",
        ]
    )
    md_path.write_text("\n".join(md_lines), encoding="utf-8", newline="\n")

    rows_html = "\n".join(
        f"<tr><td>{i}</td><td>{html.escape(row.get('title') or '')}</td><td><span class='pill'>{html.escape(row.get('topic_type') or '')}</span></td><td>{html.escape(row.get('title_pattern') or '')}</td><td>{html.escape(row.get('structure') or '')}</td><td>{html.escape(format_time(row.get('publish_timestamp') or row.get('create_time')))}</td><td><a href='{html.escape(row.get('url') or '')}'>打开</a></td></tr>"
        for i, row in enumerate(rows, 1)
    )
    topics_html = "".join(f"<div class='metric'><strong>{count}</strong><span>{html.escape(topic)}</span></div>" for topic, count in summary["topics"])
    ideas_html = "".join(
        f"<div class='idea'><h3>{html.escape(idea['title'])}</h3><p>{html.escape(idea['reuse_angle'])}</p><span>{html.escape(idea['format'])}</span></div>"
        for idea in ideas
    )
    html_text = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(account_name)} 对标账号内容拆解</title>
<style>
:root{{--ink:#fff2fb;--muted:#bda7c7;--line:#35213f;--bg:#05030a;--panel:#0d0714;--accent:#ff2fb3;--accent2:#39d5ff;--warn:#ffb84d}}
*{{box-sizing:border-box}}body{{margin:0;background:linear-gradient(180deg,#05030a 0%,#090512 50%,#05030a 100%);color:var(--ink);font-family:'Microsoft YaHei',Arial,sans-serif}}body:before{{content:"";position:fixed;inset:0;pointer-events:none;background:linear-gradient(rgba(255,47,179,.08) 1px,transparent 1px),linear-gradient(90deg,rgba(57,213,255,.07) 1px,transparent 1px);background-size:34px 34px;mask-image:linear-gradient(180deg,rgba(0,0,0,.95),rgba(0,0,0,.18))}}header{{background:linear-gradient(135deg,#09040f 0%,#16051c 56%,#06020a 100%);border-bottom:1px solid rgba(255,47,179,.42);box-shadow:0 0 34px rgba(255,47,179,.18);padding:34px 42px}}h1{{margin:0 0 8px;font-size:30px;letter-spacing:0;color:#fff;text-shadow:0 0 18px rgba(255,47,179,.68)}}.sub{{color:var(--muted);line-height:1.7;max-width:980px}}main{{position:relative;max-width:1220px;margin:0 auto;padding:24px}}section{{background:linear-gradient(180deg,rgba(20,9,31,.92),rgba(10,6,17,.96));border:1px solid rgba(255,47,179,.28);border-radius:8px;padding:20px;margin:18px 0;box-shadow:0 18px 48px rgba(0,0,0,.34)}}h2{{font-size:20px;margin:0 0 14px;color:#fff}}h3{{margin:0 0 8px;font-size:16px;color:#fff}}.ok{{border-left:5px solid var(--accent);background:rgba(255,47,179,.1);padding:14px 16px;line-height:1.7;box-shadow:inset 0 0 22px rgba(255,47,179,.08)}}.grid{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin:18px 0}}.metric{{background:linear-gradient(180deg,rgba(255,47,179,.08),rgba(57,213,255,.04));border:1px solid rgba(255,47,179,.3);border-radius:8px;padding:16px}}.metric strong{{display:block;font-size:26px;color:#fff}}table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{border-bottom:1px solid rgba(255,255,255,.08);padding:10px 8px;text-align:left;vertical-align:top}}th{{background:#13081d;color:#ffd8f2;position:sticky;top:0}}tr:hover td{{background:rgba(255,47,179,.06)}}a{{color:#ff67cb;text-decoration:none}}a:hover{{color:#39d5ff}}.pill{{display:inline-block;border:1px solid rgba(255,47,179,.38);border-radius:999px;padding:3px 8px;color:#ffd8f2;background:rgba(255,47,179,.08)}}.idea{{border-left:4px solid var(--accent);padding-left:14px;margin:14px 0}}.idea p{{margin:0 0 6px;color:var(--muted)}}.idea span{{color:#ffd8f2}}li{{margin:8px 0;line-height:1.7}}@media(max-width:760px){{header{{padding:24px 18px}}main{{padding:14px}}.grid{{grid-template-columns:repeat(2,minmax(0,1fr))}}table{{font-size:12px}}}}
</style>
</head>
<body>
<header>
  <h1>{html.escape(account_name)} 对标账号内容拆解</h1>
  <div class="sub">AI千集 / AISet 公众号内容情报。样本：最近 {len(rows)} 篇文章；方向：选题库、标题套路、内容结构、可复用模板。</div>
</header>
<main>
<section><div class="ok"><strong>样本完成：</strong>已完成最近 {len(rows)} 篇公众号文章正文归档，并生成对标账号内容分析。</div></section>
<section><h2>账号判断</h2><p>定位：{html.escape(account.get('signature') or '原创生活漫画/人生感悟内容')}</p><p>核心打法：把生活关系、人性判断、命运玄学和家庭议题包装成强观点金句，标题先给结论，正文再用日常场景降低理解门槛。</p></section>
<section><h2>选题分布</h2><div class="grid">{topics_html}</div></section>
<section><h2>最近 20 篇样本</h2><table><thead><tr><th>#</th><th>标题</th><th>主题</th><th>标题套路</th><th>结构</th><th>发布时间</th><th>链接</th></tr></thead><tbody>{rows_html}</tbody></table></section>
<section><h2>可复用爆款模板</h2><ul><li>强结论标题：一个/真正/最高级/最好的 + 人群或场景 + 具体判断。</li><li>关系焦虑切口：从缺爱、家庭、夫妻、孩子、圈子、人品这些高共鸣词进入。</li><li>反向警示结构：先说错误行为的代价，再给读者一个简单动作。</li><li>玄学词包装现实经验：点击靠风水、命好、避祸，正文落到沟通、边界、修复能力。</li><li>金句密度优先：每一屏都要有一句可截图、可转发的话。</li></ul></section>
<section><h2>选题库</h2>{ideas_html}</section>
</main>
</body>
</html>
"""
    html_path.write_text(html_text, encoding="utf-8", newline="\n")
    return md_path, html_path


def write_csv(path: Path, rows: list[dict]) -> None:
    fieldnames = [
        "title",
        "topic_type",
        "title_pattern",
        "structure",
        "publish_timestamp",
        "read_num",
        "like_count",
        "old_like_count",
        "share_count",
        "collect_count",
        "comment_count",
        "topic_value_score",
        "propagation_score",
        "url",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description="Build a AI千集/AISet WeChat MP competitor account library")
    parser.add_argument("--account-name", default="")
    parser.add_argument("--username", default="")
    parser.add_argument("--max-articles", type=int, default=20)
    parser.add_argument("--with-stats", action="store_true")
    parser.add_argument("--topic-dir", default=str(DEFAULT_TOPIC_DIR))
    parser.add_argument("--copy-dir", default=str(DEFAULT_COPY_DIR))
    args = parser.parse_args()

    skill_root = skill_root_from_script(__file__)
    config = load_config(skill_root)
    account = resolve_account(config, args.account_name, args.username)
    if not account.get("user_name"):
        raise RuntimeError("账号缺少 gh_username，无法抓取历史文章。")
    print(f"ACCOUNT:{account.get('nick_name')} {account.get('user_name')}", flush=True)
    articles = fetch_account_articles(config, account["user_name"], args.max_articles)
    print(f"ARTICLES:{len(articles)}", flush=True)
    rows = build_rows(config, articles, with_stats=args.with_stats)
    copy_paths = write_copies(rows, Path(args.copy_dir), account.get("nick_name") or args.account_name or account["user_name"])
    md_path, html_path = write_report(rows, account, Path(args.topic_dir), copy_paths)

    output = {
        "account": account,
        "article_count": len(rows),
        "topic_report_md": str(md_path),
        "topic_report_html": str(html_path),
        "copy_dir": str(copy_paths[0].parent if copy_paths else Path(args.copy_dir)),
        "articles": rows,
    }
    json_path = save_json(skill_root, "account_library", output, account.get("nick_name") or account["user_name"])
    csv_path = skill_root / "output" / f"account_library_{safe_slug(account.get('nick_name') or account['user_name'])}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    write_csv(csv_path, rows)
    print(f"ACCOUNT_LIBRARY_JSON:{json_path}")
    print(f"ACCOUNT_LIBRARY_CSV:{csv_path}")
    print(f"TOPIC_REPORT_MD:{md_path}")
    print(f"TOPIC_REPORT_HTML:{html_path}")
    print(f"COPY_DIR:{copy_paths[0].parent if copy_paths else Path(args.copy_dir)}")


if __name__ == "__main__":
    main()

