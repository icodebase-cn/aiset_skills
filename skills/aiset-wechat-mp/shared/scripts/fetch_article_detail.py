import argparse
import sys

from wechat_api import (
    delete_api_cache,
    endpoint_path,
    fallback_search_wechat_articles,
    fetch_article_detail_via_archive,
    load_config,
    prepare_llm_wiki_artifact,
    print_payload,
    request_json,
    save_json,
    skill_root_from_script,
)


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
    lines.append(f"**原文链接：** {url}")
    lines.extend(["", "---", ""])
    lines.append(content)
    return "\n".join(lines)


def _resolve_title_to_url(config: dict, title: str) -> str:
    """Find the real mp.weixin.qq.com URL for a given article title."""
    # Prefer the primary search provider if available.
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
        print(f"[TitleResolver] primary search failed: {exc}", file=sys.stderr)

    # Fall back to public search engines.
    results = fallback_search_wechat_articles(title, limit=5)
    if results:
        url = results[0].get("url")
        if url:
            return url

    raise RuntimeError(f"Could not resolve article title to a WeChat URL: {title}")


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
        url = _resolve_title_to_url(config, args.title)
        print(f"[ArticleDetail] Resolved URL: {url}", file=sys.stderr)

    enable_fallback = args.archive_fallback and not args.no_archive_fallback and not config.get("no_archive_fallback")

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
        markdown = payload_to_markdown(payload, url)
        rel_path, content = prepare_llm_wiki_artifact(markdown, title, kind="article-detail")
        print(f"LLM_WIKI_TARGET_PATH:{rel_path}")
        print("LLM_WIKI_CONTENT_START")
        print(content)
        print("LLM_WIKI_CONTENT_END")


if __name__ == "__main__":
    main()
