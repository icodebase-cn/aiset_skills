import argparse
import sys

from wechat_api import (
    delete_api_cache,
    endpoint_path,
    fetch_article_detail_via_archive,
    is_radar_event_ref,
    load_config,
    parse_radar_event_ref,
    prepare_llm_wiki_artifact,
    print_payload,
    radar_available,
    radar_board_detail,
    radar_board_search,
    radar_detail_payload,
    radar_event_detail,
    radar_event_detail_payload,
    radar_event_ref,
    radar_event_search,
    radar_push_board_items,
    request_json,
    save_json,
    skill_root_from_script,
    sogou_channel_enabled,
    sogou_fetch_detail,
    sogou_find_by_title,
)


def _sogou_resolve_title(config: dict, title: str) -> str | None:
    """首选通道：用搜狗按标题定位真实 mp.weixin.qq.com 链接。

    失败（agent-browser 缺失 / 验证码 / 无命中）返回 None，由调用方降级。
    """
    if not sogou_channel_enabled(config):
        return None
    try:
        url, _items = sogou_find_by_title(config, title)
    except Exception as exc:  # noqa: BLE001
        print(f"[ArticleDetail] sogou title lookup failed, falling back: {exc}", file=sys.stderr)
        return None
    if url and "mp.weixin.qq.com" in url:
        print(f"[ArticleDetail] sogou resolved title -> {url}", file=sys.stderr)
        return url
    print("[ArticleDetail] sogou title lookup found no mp.weixin.qq.com URL, falling back", file=sys.stderr)
    return None


def _sogou_detail(config: dict, url: str) -> dict | None:
    """首选通道：搜狗 + agent-browser 抓取文章正文。

    仅接受真实 mp.weixin.qq.com 链接（搜狗跳转链会先内部解析）。
    失败返回 None，由调用方降级；正文为空也视为失败。
    """
    if not sogou_channel_enabled(config):
        return None
    if not url or "mp.weixin.qq.com" not in url:
        return None
    try:
        payload = sogou_fetch_detail(config, url)
    except Exception as exc:  # noqa: BLE001
        print(f"[ArticleDetail] sogou detail fetch failed, falling back: {exc}", file=sys.stderr)
        return None
    if not _extract_content_text(payload):
        print("[ArticleDetail] sogou detail returned empty content, falling back", file=sys.stderr)
        return None
    print("[ArticleDetail] sogou channel hit (fetch_channel=sogou_agent_browser)", file=sys.stderr)
    return payload


def _extract_content_text(payload: dict) -> str:
    """Extract article text content from a detail payload, or return empty string."""
    data = payload.get("data") if isinstance(payload, dict) else {}
    if isinstance(data, str):
        import json
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            data = {}
    if not isinstance(data, dict):
        data = {}
    # TikHub and archive fallback nest article fields under data.content.
    if isinstance(data.get("content"), dict) and not data.get("content_text"):
        data = data["content"]
    content = data.get("content_text") or data.get("content") or ""
    if not content and data.get("content_html"):
        import re
        content = re.sub(r"<[^>]+>", "", data["content_html"])
        content = re.sub(r"\n\s*\n+", "\n\n", content).strip()
    return content.strip()


def payload_to_markdown(payload: dict, url: str) -> str:
    """Normalize a detail payload into a markdown document suitable for LLM Wiki."""
    data = payload.get("data") if isinstance(payload, dict) else {}
    if isinstance(data, str):
        import json
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            data = {}
    if not isinstance(data, dict):
        data = {}
    # TikHub and archive fallback nest article fields under data.content.
    if isinstance(data.get("content"), dict) and not data.get("content_text"):
        data = data["content"]

    title = data.get("title") or data.get("content_title") or "微信文章"
    author = data.get("nick_name") or data.get("author") or ""
    source = data.get("user_name") or data.get("account_name") or ""
    pub_time = data.get("create_time") or data.get("publish_time") or ""
    content = data.get("content_text") or data.get("content") or ""
    if not content and data.get("content_html"):
        # Basic HTML to text fallback.
        import re
        content = re.sub(r"<[^>]+>", "", data["content_html"])
        content = re.sub(r"\n\s*\n+", "\n\n", content).strip()

    lines = [f"# {title}", ""]
    if author:
        lines.append(f"**作者：** {author}")
    if source:
        lines.append(f"**来源：** {source}")
    if pub_time:
        lines.append(f"**发布时间：** {pub_time}")
    if url:
        lines.append(f"**原文链接：** {url}")
    lines.extend(["", "---", ""])
    lines.append(content)
    return "\n".join(lines)


def _resolve_title_to_url(config: dict, title: str) -> str:
    """Find the real mp.weixin.qq.com URL for a given article title."""
    if radar_available(config):
        # Radar mode: board search first, then hotspot events (the topic-library
        # data source); no public search fallback.
        try:
            items = radar_board_search(config, keyword=title, limit=5)
            if items:
                url = items[0].get("url")
                if url:
                    return url
        except RuntimeError as exc:
            raise RuntimeError(f"Radar board search failed for title {title!r}: {exc}")
        # 选题库行可能来自热点雷达事件：事件没有文章 URL，用内部引用串占位。
        try:
            events = radar_event_search(config, keyword=title, limit=5)
        except RuntimeError as exc:
            raise RuntimeError(f"Radar event search failed for title {title!r}: {exc}")
        if events:
            wanted = title.strip().lower()
            chosen = events[0]
            for event in events:
                if str(event.get("title") or "").strip().lower() == wanted:
                    chosen = event
                    break
            public_id = (chosen.get("public_id") or "").strip()
            if public_id:
                return radar_event_ref(public_id)
        raise RuntimeError(
            f"Could not resolve article title to a WeChat URL: {title}. "
            f"Please provide the specific mp.weixin.qq.com URL."
        )

    # Legacy mode: primary search only; no public search fallback.
    try:
        result = request_json(config, endpoint_path(config, "wechat_search"), body={"keyword": title, "limit": 5})
        data = result.get("data") if isinstance(result, dict) else {}
        if isinstance(data, str):
            import json
            try:
                data = json.loads(data)
            except json.JSONDecodeError:
                data = {}
        items = data.get("items") if isinstance(data, dict) else []
        if items:
            url = items[0].get("url") or items[0].get("link")
            if url:
                return url
    except Exception as exc:
        raise RuntimeError(f"Primary search failed for title {title!r}: {exc}")

    raise RuntimeError(
        f"Could not resolve article title to a WeChat URL: {title}. "
        f"Please provide the specific mp.weixin.qq.com URL."
    )


def _push_detail_to_board(config: dict, url: str, payload: dict) -> None:
    """Best-effort backfill: persist the fetched article into the shared radar board."""
    data = payload.get("data") if isinstance(payload, dict) else {}
    if isinstance(data, str):
        import json
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            data = {}
    if not isinstance(data, dict):
        return
    # Both radar and archive payloads nest article fields under data.content.
    content = data.get("content") if isinstance(data.get("content"), dict) else data
    if not isinstance(content, dict):
        return
    radar_push_board_items(config, [{
        "title": content.get("title") or content.get("content_title") or "",
        "url": url,
        "digest": content.get("desc") or "",
        "account_name": content.get("nick_name") or content.get("author") or "",
        "account_id": content.get("user_name") or "",
        "author": content.get("author") or "",
        "cover": content.get("cdn_url") or "",
        "content_text": content.get("content_text") or "",
        "publish_timestamp": content.get("ori_create_time") or "",
        "publish_time_text": content.get("create_time") or "",
    }], keyword="")


def main():
    parser = argparse.ArgumentParser(description="Fetch WeChat MP article detail")
    parser.add_argument("--url", help="Real mp.weixin.qq.com article URL")
    parser.add_argument("--title", help="Article title (will be resolved to a URL automatically)")
    parser.add_argument("--raw-response", action="store_true")
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--archive-fallback", action="store_true", default=True, help="Use backup scraper if primary provider fails (default true)")
    parser.add_argument("--no-archive-fallback", action="store_true", help="Disable backup scraper fallback")
    parser.add_argument("--write-to-llm-wiki", action="store_true", help="Also prepare the article content for the LLM Wiki")
    args = parser.parse_args()

    if not args.url and not args.title:
        parser.error("Either --url or --title is required")
    if args.url and args.title:
        parser.error("--url and --title are mutually exclusive")

    skill_root = skill_root_from_script(__file__)
    config = load_config(skill_root)

    url = args.url
    if args.title:
        print(f"[ArticleDetail] Resolving title to URL: {args.title}", file=sys.stderr)
        # 首选搜狗通道按标题定位真实链接，失败再降级雷达/付费接口
        url = _sogou_resolve_title(config, args.title) or _resolve_title_to_url(config, args.title)
        print(f"[ArticleDetail] Resolved URL: {url}", file=sys.stderr)

    enable_fallback = args.archive_fallback and not args.no_archive_fallback and not config.get("no_archive_fallback")

    # ---- 首选通道：搜狗 + agent-browser 直接抓正文（免费、无需付费接口）----
    if not is_radar_event_ref(url):
        payload = _sogou_detail(config, url)
        if payload is not None:
            if radar_available(config):
                try:
                    _push_detail_to_board(config, url, payload)
                except Exception as exc:  # noqa: BLE001  回填失败不影响返回
                    print(f"[ArticleDetail] board backfill failed (ignored): {exc}", file=sys.stderr)
            print_payload(payload, raw=args.raw)
            if args.save:
                output_path = save_json(skill_root, "article_detail", payload, "article")
                print(f"ARTICLE_DETAIL_PATH:{output_path}")
            if args.write_to_llm_wiki:
                markdown = payload_to_markdown(payload, url)
                data = payload.get("data") or {}
                content = data.get("content") if isinstance(data.get("content"), dict) else data
                title = (content.get("title") or content.get("content_title") or "article") if isinstance(content, dict) else "article"
                rel_path, wiki_content = prepare_llm_wiki_artifact(markdown, title, kind="article-detail")
                print(f"LLM_WIKI_TARGET_PATH:{rel_path}")
                print("LLM_WIKI_CONTENT_START")
                print(wiki_content)
                print("LLM_WIKI_CONTENT_END")
            return

    if radar_available(config):
        if is_radar_event_ref(url):
            # 事件行没有文章 URL：直接取事件详情，正文=综述+最新进展+来源报道。
            public_id = parse_radar_event_ref(url)
            event_item = radar_event_detail(config, public_id=public_id)
            if not event_item:
                raise RuntimeError(f"Radar event not found: {public_id}")
            payload = radar_event_detail_payload(event_item)
        else:
            # Radar mode: board detail first, then the backup scraper; the legacy provider is never called.
            board_item = radar_board_detail(config, url)
            payload = radar_detail_payload(board_item) if board_item else None
            if payload is None:
                if not enable_fallback:
                    raise RuntimeError(f"Radar board has no detail for {url} and backup scraper is disabled")
                print(f"[ArticleDetail] Radar board has no detail for {url}; falling back to backup scraper", file=sys.stderr)
                payload = fetch_article_detail_via_archive(url)
            # If the board returned a successful but empty content, fill it via the backup scraper.
            if enable_fallback and not _extract_content_text(payload):
                print("[ArticleDetail] Radar board returned empty content; falling back to backup scraper", file=sys.stderr)
                try:
                    payload = fetch_article_detail_via_archive(url)
                except RuntimeError as exc:
                    print(f"[ArticleDetail] Backup scraper also failed: {exc}", file=sys.stderr)
            _push_detail_to_board(config, url, payload)
    else:
        # Try primary provider first.
        try:
            payload = request_json(config, endpoint_path(config, "article_detail"), body={"url": url, "raw": bool(args.raw_response)})
        except RuntimeError as exc:
            if not enable_fallback:
                raise
            print(f"[ArticleDetail] Primary provider failed ({exc}), falling back to backup scraper", file=sys.stderr)
            payload = fetch_article_detail_via_archive(url)

        # If the primary provider returned a successful but empty content, delete the stale cache and try archive scraper.
        if enable_fallback and not _extract_content_text(payload):
            print("[ArticleDetail] Primary provider returned empty content; deleting stale cache and falling back to backup scraper", file=sys.stderr)
            delete_api_cache(config, endpoint_path(config, "article_detail"), body={"url": url, "raw": bool(args.raw_response)})
            try:
                payload = fetch_article_detail_via_archive(url)
            except RuntimeError as exc:
                print(f"[ArticleDetail] Backup scraper also failed: {exc}", file=sys.stderr)

    print_payload(payload, raw=args.raw)
    if args.save:
        output_path = save_json(skill_root, "article_detail", payload, "article")
        print(f"ARTICLE_DETAIL_PATH:{output_path}")

    if args.write_to_llm_wiki:
        data = payload.get("data") if isinstance(payload, dict) else {}
        if isinstance(data, str):
            import json
            try:
                data = json.loads(data)
            except json.JSONDecodeError:
                data = {}
        if not isinstance(data, dict):
            data = {}
        # TikHub and archive fallback nest article fields under data.content.
        if isinstance(data.get("content"), dict) and not data.get("content_text"):
            data = data["content"]
        title = data.get("title") or data.get("content_title") or "article"
        # 事件引用不是真实链接，不写进知识库原文链接行。
        display_url = "" if is_radar_event_ref(url) else url
        markdown = payload_to_markdown(payload, display_url)
        rel_path, content = prepare_llm_wiki_artifact(markdown, title, kind="article-detail")
        print(f"LLM_WIKI_TARGET_PATH:{rel_path}")
        print("LLM_WIKI_CONTENT_START")
        print(content)
        print("LLM_WIKI_CONTENT_END")


if __name__ == "__main__":
    main()
