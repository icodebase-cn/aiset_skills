import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

from wechat_api import (
    article_from_account_item,
    article_from_search_item,
    clean_text,
    endpoint_path,
    extract_comments,
    extract_urls,
    fetch_article_detail_via_archive,
    load_config,
    merge_detail,
    merge_stats,
    normalize_scores,
    prepare_llm_wiki_artifact,
    radar_available,
    radar_board_detail,
    radar_board_row,
    radar_board_search,
    radar_detail_payload,
    radar_event_search,
    radar_push_board_items,
    request_json,
    save_json,
    skill_root_from_script,
    timestamp,
    write_csv,
    sogou_channel_enabled,
    sogou_resolve_urls,
    sogou_search_items,
)


CSV_FIELDS = [
    "rank",
    "topic_value_score",
    "propagation_score",
    "title",
    "account_name",
    "gh_username",
    "publish_time_text",
    "read_num",
    "like_count",
    "old_like_count",
    "share_count",
    "collect_count",
    "comment_count",
    "url",
    "digest",
    "title_pattern",
    "topic_angle",
    "comment_need_samples",
]


def dedupe_articles(rows: list[dict]) -> list[dict]:
    seen = set()
    output = []
    for row in rows:
        url = row.get("url") or ""
        title = row.get("title") or ""
        key = url or title
        if not key or key in seen:
            continue
        seen.add(key)
        output.append(row)
    return output


def collect_by_keyword_sogou(config: dict, keyword: str, pages: int, sort: str, publish_time: str):
    """首选通道：搜狗微信搜索采集选题行。

    成功返回 (rows, raw_paths, limited_mode)；不可用/失败返回 None，由调用方降级。
    搜狗跳转链会先解析成真实 mp 链接再交给 article_from_search_item 归一化
    （extract_urls() 只认 mp.weixin.qq.com/s 域，不解析会导致 url 落空）。
    """
    if not sogou_channel_enabled(config):
        return None
    skill_root = skill_root_from_script(__file__)
    try:
        items = sogou_search_items(
            config, keyword, pages=max(int(pages or 1), 1),
            sort=sort, publish_time=publish_time,
        )
    except Exception as exc:  # noqa: BLE001  SogouUnavailable / SogouCaptchaRequired
        print(f"[TopicLibrary] sogou channel unavailable, falling back: {exc}", file=sys.stderr)
        return None
    if not items:
        print("[TopicLibrary] sogou channel returned 0 items, falling back", file=sys.stderr)
        return None
    # 选题库要长期保存，搜狗跳转链 token 几十分钟即过期，必须先换真实链接
    try:
        items = sogou_resolve_urls(config, items, limit=int(config.get("sogou_resolve_limit") or 20))
    except Exception as exc:  # noqa: BLE001  解析失败不致命，仍可用跳转链
        print(f"[TopicLibrary] sogou url resolve failed (ignored): {exc}", file=sys.stderr)

    rows = []
    for item in items:
        if not isinstance(item, dict):
            continue
        row = article_from_search_item(item, keyword)
        if not row.get("account_name") and item.get("account_name"):
            row["account_name"] = clean_text(item.get("account_name"))
        if item.get("publish_time_text"):
            row.setdefault("publish_time_text", item.get("publish_time_text"))
        rows.append(row)

    raw_paths = [save_json(
        skill_root, "topic_search_sogou",
        {"source": "sogou_wechat", "keyword": keyword, "items": items}, keyword,
    )]
    print(f"[TopicLibrary] sogou channel hit: {len(rows)} rows", file=sys.stderr)
    return dedupe_articles(rows), raw_paths, False


def collect_by_keyword(config: dict, keyword: str, pages: int, sort: str, publish_time: str) -> tuple[list[dict], list[Path], bool]:
    """Returns (rows, raw_paths, limited_mode).

    limited_mode is always False now. Radar miss raises RuntimeError directly.
    """
    # ---- 首选通道：搜狗微信搜索（失败自动降级到雷达 / 付费接口）----
    sogou_result = collect_by_keyword_sogou(config, keyword, pages, sort, publish_time)
    if sogou_result is not None:
        return sogou_result

    skill_root = skill_root_from_script(__file__)
    rows = []
    raw_paths = []
    limited_mode = False

    if radar_available(config):
        radar_sort = "time" if sort == "latest" else "score"
        items = []
        try:
            # 优先用热点雷达事件（Story）作为榜单数据源
            items = radar_event_search(config, keyword=keyword, sort=radar_sort, limit=max(pages, 1) * 10)
        except RuntimeError as exc:
            raise RuntimeError(f"Radar event search failed for keyword {keyword!r}: {exc}")
        if not items:
            raise RuntimeError(
                f"Radar has no events for keyword {keyword!r}. "
                f"Please provide specific mp.weixin.qq.com article URLs."
            )
        # 将事件转换为技能所需的行格式
        for item in items:
            if not isinstance(item, dict):
                continue
            rows.append({
                "title": item.get("title", ""),
                "url": item.get("url", ""),  # 事件详情页链接（aiqianji.cn）
                "digest": item.get("digest", ""),
                "source": "radar_event",
                "keyword": keyword,
                "public_id": item.get("public_id", ""),
                "first_report_at": item.get("first_report_at", ""),
                "latest_at": item.get("latest_at", ""),
                # 热度指标（来自热点雷达）
                "heat": item.get("heat", 0),
                "heat_prev": item.get("heat_prev", 0),
                "is_declining": item.get("is_declining", False),
                "participants": item.get("participants", 0),
                "reports": item.get("reports", 0),
                # 兼容旧字段（用热度指标填充）
                "topic_value_score_raw": item.get("heat", 0),
                "reading_count": 0,  # 事件无阅读量
                "like_count": 0,  # 事件无点赞数
                "wow_count": 0,  # 事件无在看数
                "share_count": 0,  # 事件无转发数
            })
        raw_paths.append(
            save_json(skill_root, "topic_search_radar", {"source": "radar_events", "keyword": keyword, "items": items}, keyword)
        )
        return dedupe_articles(rows), raw_paths, limited_mode

    cursor = ""
    for _ in range(max(pages, 1)):
        try:
            payload = request_json(
                config,
                endpoint_path(config, "wechat_search"),
                body={
                    "keyword": keyword,
                    "business_type": "article",
                    "sort": sort,
                    "publish_time": publish_time,
                    "offset": 0,
                    "cursor": cursor or None,
                    "raw": False,
                },
            )
        except RuntimeError as exc:
            # Primary provider unavailable (e.g., HTTP 402 balance exhausted).
            raise RuntimeError(f"Primary search failed for keyword {keyword!r}: {exc}")

        raw_paths.append(save_json(skill_root, "topic_search", payload, keyword))
        data = payload.get("data") if isinstance(payload, dict) else {}
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except json.JSONDecodeError:
                data = {}
        items = data.get("items") if isinstance(data, dict) else []
        if isinstance(items, list):
            rows.extend(article_from_search_item(item, keyword) for item in items if isinstance(item, dict))
        if not isinstance(data, dict) or not data.get("continue_flag") or not data.get("cursor"):
            break
        cursor = data.get("cursor")
    return dedupe_articles(rows), raw_paths, limited_mode


def collect_by_account(config: dict, username: str, pages: int, page_size: int) -> tuple[list[dict], list[Path]]:
    skill_root = skill_root_from_script(__file__)
    rows = []
    raw_paths = []

    if radar_available(config):
        items = []
        try:
            items = radar_board_search(config, account=username, sort="time", limit=max(pages, 1) * page_size)
        except RuntimeError as exc:
            print(f"[TopicLibrary] Radar board account search failed ({exc}); falling back to account API", file=sys.stderr)
        if items:
            rows.extend(radar_board_row(item, "") for item in items if isinstance(item, dict))
            raw_paths.append(
                save_json(skill_root, "topic_account_radar", {"source": "radar_board", "account": username, "items": items}, username)
            )
            return dedupe_articles(rows), raw_paths
        print(f"[TopicLibrary] Radar board has no items for account {username!r}; falling back to account API", file=sys.stderr)

    offset = ""
    for _ in range(max(pages, 1)):
        payload = request_json(
            config,
            endpoint_path(config, "account_articles"),
            body={"username": username, "page_size": page_size, "offset": offset or "", "item_show_type": 0, "raw": False},
        )
        raw_paths.append(save_json(skill_root, "topic_account_articles", payload, username))
        data = payload.get("data") if isinstance(payload, dict) else {}
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except json.JSONDecodeError:
                data = {}
        articles = data.get("articles") if isinstance(data, dict) else []
        if isinstance(articles, list):
            rows.extend(article_from_account_item(item, username) for item in articles if isinstance(item, dict))
        if not isinstance(data, dict) or data.get("is_end") or not data.get("next_offset"):
            break
        offset = data.get("next_offset")
    return dedupe_articles(rows), raw_paths


def collect_by_urls(urls: list[str]) -> list[dict]:
    rows = []
    for url in urls:
        if url:
            rows.append({"source": "url", "url": url, "title": "", "digest": ""})
    return dedupe_articles(rows)


def load_urls_from_file(path: str) -> list[str]:
    if not path:
        return []
    text = Path(path).read_text(encoding="utf-8")
    return extract_urls(text)


def infer_title_pattern(title: str) -> str:
    title = clean_text(title)
    if not title:
        return "unknown"
    if "为什么" in title or "为何" in title:
        return "curiosity"
    if "不是" in title and "而是" in title:
        return "contrast"
    if title.startswith("别再") or "避坑" in title or "误区" in title:
        return "risk-correction"
    if any(ch.isdigit() for ch in title) or "一篇" in title or "手把手" in title:
        return "value-howto"
    if "所有" in title or "普通人" in title or "中年" in title:
        return "resonance"
    if "刚刚" in title or "最新" in title or "上线" in title:
        return "news-hotspot"
    return "general"


def infer_topic_angle(row: dict) -> str:
    text = f"{row.get('title') or ''} {row.get('digest') or ''} {row.get('content_desc') or ''}"
    if any(word in text for word in ("教程", "手把手", "流程", "方法", "工具", "搭建")):
        return "how-to"
    if any(word in text for word in ("避坑", "误区", "别再", "失败", "问题")):
        return "pain-point"
    if any(word in text for word in ("复盘", "案例", "实测", "亲测")):
        return "case-study"
    if any(word in text for word in ("趋势", "刚刚", "发布", "更新", "热点")):
        return "trend"
    return "insight"


def summarize_comment_needs(comments: list[dict]) -> str:
    texts = []
    for item in sorted(comments, key=lambda row: row.get("like_num", 0), reverse=True):
        content = item.get("content") or ""
        if content:
            texts.append(content[:80])
        if len(texts) >= 3:
            break
    return " / ".join(texts)


def enrich_rows(config: dict, rows: list[dict], max_articles: int, detail_top: int, comment_top: int, sleep: float, limited_mode: bool = False) -> tuple[list[dict], list[Path]]:
    skill_root = skill_root_from_script(__file__)
    use_radar = radar_available(config)
    raw_paths = []
    enriched = []
    candidates = dedupe_articles(rows)[:max_articles]

    # Stats come from the legacy provider only. Radar board rows already carry
    # metrics (or a board-score fallback), and limited_mode rows have nothing.
    if not limited_mode and not use_radar:
        for index, row in enumerate(candidates, 1):
            url = row.get("url") or ""
            if not url:
                continue
            current = dict(row)
            try:
                stats = request_json(config, endpoint_path(config, "article_stats"), body={"url": url, "raw": False})
            except RuntimeError as exc:
                if not config.get("no_archive_fallback"):
                    print(f"[TopicLibrary] Primary stats failed for {url}: {exc}; skipping stats", file=sys.stderr)
                    stats = {"data": {}}
                else:
                    raise
            raw_paths.append(save_json(skill_root, "topic_article_stats", stats, str(index)))
            current = merge_stats(current, stats)
            enriched.append(current)
            if sleep:
                time.sleep(sleep)
    else:
        enriched = [dict(row) for row in candidates]

    enriched = sorted(enriched, key=lambda row: row.get("topic_value_score_raw", 0), reverse=True)

    for index, row in enumerate(enriched[:detail_top], 1):
        detail = None
        if use_radar:
            # 事件类型跳过详情抓取（事件没有公众号文章详情）
            if row.get("source") == "radar_event":
                # 用 digest 作为详情摘要
                detail = {
                    "data": {
                        "title": row.get("title", ""),
                        "digest": row.get("digest", ""),
                        "content": row.get("digest", ""),
                        "url": row.get("url", ""),
                    }
                }
            else:
                # Radar mode never calls the legacy provider: board detail first, then the backup scraper.
                board_item = radar_board_detail(config, row["url"])
                if board_item:
                    detail = radar_detail_payload(board_item)
                if detail is None:
                    if config.get("no_archive_fallback"):
                        raise RuntimeError(f"Radar board has no detail for {row['url']} and backup scraper is disabled")
                    print(f"[TopicLibrary] Radar board has no detail for {row['url']}; trying backup scraper", file=sys.stderr)
                    detail = fetch_article_detail_via_archive(row["url"])
        else:
            try:
                detail = request_json(config, endpoint_path(config, "article_detail"), body={"url": row["url"], "raw": False})
            except RuntimeError as exc:
                if config.get("no_archive_fallback"):
                    raise
                print(f"[TopicLibrary] Primary detail failed for {row['url']}: {exc}; trying backup scraper", file=sys.stderr)
                detail = fetch_article_detail_via_archive(row["url"])
        raw_paths.append(save_json(skill_root, "topic_article_detail", detail, str(index)))
        enriched[index - 1] = merge_detail(row, detail)
        if sleep:
            time.sleep(sleep)

    # Backfill the shared radar board with whatever this run fetched (best-effort,
    # never fatal): rows keep their own keyword, board entries merge by url.
    if use_radar:
        radar_push_board_items(config, enriched, keyword="")

    enriched = sorted(enriched, key=lambda row: row.get("topic_value_score_raw", 0), reverse=True)

    # Comments come from the legacy provider only; radar mode and limited_mode skip them.
    if not limited_mode and not use_radar:
        for index, row in enumerate(enriched[:comment_top], 1):
            try:
                comments_payload = request_json(config, endpoint_path(config, "article_comments"), body={"url": row["url"], "buffer": "", "raw": False})
            except RuntimeError as exc:
                if not config.get("no_archive_fallback"):
                    print(f"[TopicLibrary] Primary comments failed for {row['url']}: {exc}; skipping comments", file=sys.stderr)
                    comments_payload = {"data": {}}
                else:
                    raise
            raw_paths.append(save_json(skill_root, "topic_article_comments", comments_payload, str(index)))
            comments = extract_comments(comments_payload, limit=30)
            row["comments"] = comments
            row["comment_need_samples"] = summarize_comment_needs(comments)
            if sleep:
                time.sleep(sleep)
    else:
        for row in enriched:
            row.setdefault("comments", [])
            row.setdefault("comment_need_samples", "")

    for row in enriched:
        title = row.get("title") or row.get("detail_title") or ""
        row["title_pattern"] = infer_title_pattern(title)
        row["topic_angle"] = infer_topic_angle(row)
        row.setdefault("comment_need_samples", "")

    return normalize_scores(enriched), raw_paths


def build_markdown(title: str, rows: list[dict], raw_paths: list[Path], limited_mode: bool = False) -> str:
    now = datetime.now()
    lines = [
        "---",
        f"title: {title} AISet 公众号选题库",
        f"created: {timestamp()}",
        f"generated_at: {now.isoformat()}",
        "source: aiset-wechat-mp-skills",
        "brand: AI千集 / AISet",
        "type: research",
        "tags:",
        "  - 公众号",
        "  - 选题库",
        "---",
        "",
        f"# {title} AISet 公众号选题库",
        "",
    ]
    if limited_mode:
        lines.extend([
            "> ⚠️ 本次部分文章来自备用检索渠道，数据源未收录其互动数据。",
            "> 阅读数、点赞数、评论数等缺失时显示为 0，传播指数和选题价值指数仅供参考。",
            "",
        ])
    if not rows:
        lines.extend(
            [
                "> ⚠️ 本次未获取到有效文章样本。",
                "> ",
                "> 可能原因：",
                "> - 当前关键词在该时间范围内无搜索结果；",
                "> - 数据源临时返回空数据，或榜单库尚未收录该关键词（首次检索后会随抓取逐步沉淀）；",
                "> - 数据源配置、额度或访问密钥状态异常。",
                "> ",
                "> 用户如需继续，可手动尝试：更换关键词、调整 `--publish-time` 或 `--sort`，以及检查数据源配置与访问密钥状态。助理不需要自动重试。",
                "",
                "## 原始数据",
                "",
            ]
        )
        lines.extend(f"- `{path.name}`" for path in raw_paths)
        return "\n".join(lines) + "\n"

    lines.extend(
        [
            "> 指数说明：传播指数偏阅读、在看、点赞、分享；选题价值指数额外纳入收藏和评论，适合找可复用选题，不等同于任何官方榜单。",
            "",
            "## 高价值样本",
            "",
            "| 排名 | 标题 | 账号 | 选题价值 | 传播 | 阅读 | 点赞 | 在看 | 收藏 | 评论 | 链接 |",
            "|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---|",
        ]
    )
    for index, row in enumerate(rows[:30], 1):
        title_text = (row.get("title") or row.get("detail_title") or "").replace("|", "\\|")[:80]
        account = (row.get("account_name") or row.get("gh_username") or row.get("account") or "").replace("|", "\\|")
        lines.append(
            f"| {index} | {title_text} | {account} | {row.get('topic_value_score', 0)} | {row.get('propagation_score', 0)} | "
            f"{row.get('read_num', 0)} | {row.get('like_count', 0)} | {row.get('old_like_count', 0)} | "
            f"{row.get('collect_count', 0)} | {row.get('comment_count', 0)} | [打开]({row.get('url')}) |"
        )

    pattern_counts = {}
    angle_counts = {}
    for row in rows:
        pattern_counts[row.get("title_pattern", "unknown")] = pattern_counts.get(row.get("title_pattern", "unknown"), 0) + 1
        angle_counts[row.get("topic_angle", "insight")] = angle_counts.get(row.get("topic_angle", "insight"), 0) + 1

    lines.extend(["", "## 标题结构", ""])
    for key, value in sorted(pattern_counts.items(), key=lambda item: item[1], reverse=True):
        lines.append(f"- {key}: {value}")

    lines.extend(["", "## 选题角度", ""])
    for key, value in sorted(angle_counts.items(), key=lambda item: item[1], reverse=True):
        lines.append(f"- {key}: {value}")

    lines.extend(["", "## 评论需求样本", ""])
    added = False
    for row in rows[:10]:
        if row.get("comment_need_samples"):
            added = True
            lines.append(f"- {row.get('title') or row.get('detail_title')}: {row['comment_need_samples']}")
    if not added:
        lines.append("- 本次未抓取到评论样本，或评论接口未覆盖到高价值文章。")

    lines.extend(["", "## 可复用选题", ""])
    for row in rows[:10]:
        title_text = row.get("title") or row.get("detail_title") or ""
        angle = row.get("topic_angle", "insight")
        pattern = row.get("title_pattern", "general")
        lines.append(f"- 用 `{pattern}` 标题结构重写 `{angle}` 角度：{title_text}")

    lines.extend(["", "## 原始数据", ""])
    # Only expose filenames, never the full server filesystem path.
    lines.extend(f"- `{path.name}`" for path in raw_paths)
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Build a AI千集/AISet WeChat MP topic library from keywords, accounts, or article URLs")
    parser.add_argument("--keyword", action="append", default=[])
    parser.add_argument("--account", action="append", default=[], help="Official account gh_username")
    parser.add_argument("--url", action="append", default=[])
    parser.add_argument("--url-file", default="")
    parser.add_argument("--search-pages", type=int, default=1)
    parser.add_argument("--account-pages", type=int, default=1)
    parser.add_argument("--page-size", type=int, default=20)
    parser.add_argument("--sort", default="hot")
    parser.add_argument("--publish-time", default="half_year")
    # 保守默认值：降低付费接口调用量。单次选题库约 1 search + 10 stats + 5 detail + 2 comments = 18 次调用。
    parser.add_argument("--max-articles", type=int, default=10)
    parser.add_argument("--detail-top", type=int, default=5)
    parser.add_argument("--comment-top", type=int, default=2)
    parser.add_argument("--sleep", type=float, default=0.2)
    parser.add_argument("--title", default="")
    parser.add_argument("--write-to-llm-wiki", action="store_true", help="Also copy the generated Markdown report to $WIKI_PATH/raw/articles/")
    args = parser.parse_args()

    if not args.keyword and not args.account and not args.url and not args.url_file:
        raise SystemExit("Provide --keyword, --account, --url, or --url-file")

    skill_root = skill_root_from_script(__file__)
    config = load_config(skill_root)
    rows = []
    raw_paths: list[Path] = []
    limited_mode = False

    for keyword in args.keyword:
        found, paths, keyword_failed = collect_by_keyword(config, keyword, args.search_pages, args.sort, args.publish_time)
        rows.extend(found)
        raw_paths.extend(paths)
        limited_mode = limited_mode or keyword_failed
    for username in args.account:
        found, paths = collect_by_account(config, username, args.account_pages, args.page_size)
        rows.extend(found)
        raw_paths.extend(paths)
    rows.extend(collect_by_urls(args.url + load_urls_from_file(args.url_file)))

    enriched, paths = enrich_rows(config, rows, args.max_articles, args.detail_top, args.comment_top, args.sleep, limited_mode=limited_mode)
    raw_paths.extend(paths)
    enriched = sorted(enriched, key=lambda row: row.get("topic_value_score", 0), reverse=True)
    for index, row in enumerate(enriched, 1):
        row["rank"] = index

    title = args.title or (args.keyword[0] if args.keyword else args.account[0] if args.account else "article_urls")
    json_path = save_json(skill_root, "topic_library", enriched, title)
    csv_path = skill_root / "output" / f"topic_library_{timestamp()}.csv"
    write_csv(csv_path, enriched, CSV_FIELDS)
    md_path = skill_root / "output" / f"topic_library_{timestamp()}.md"
    md_path.write_text(build_markdown(title, enriched, raw_paths + [json_path, csv_path], limited_mode=limited_mode), encoding="utf-8")

    print(f"TOPIC_LIBRARY_JSON_PATH:{json_path}")
    print(f"TOPIC_LIBRARY_CSV_PATH:{csv_path}")
    print(f"TOPIC_LIBRARY_MD_PATH:{md_path}")

    if args.write_to_llm_wiki:
        body = md_path.read_text(encoding="utf-8")
        llm_wiki_rel_path, llm_wiki_content = prepare_llm_wiki_artifact(body, title, kind="topic-library")
        print(f"LLM_WIKI_TARGET_PATH:{llm_wiki_rel_path}")
        print("LLM_WIKI_CONTENT_START")
        print(llm_wiki_content)
        print("LLM_WIKI_CONTENT_END")

    print(md_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()

