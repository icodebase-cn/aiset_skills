import base64
import csv
import hashlib
import html
import http.client
import json
import logging
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stderr,
)
from pathlib import Path
from urllib.parse import urlparse, quote_plus


DEFAULT_PATHS = {
    "wechat_search": "/api/v1/wechat_search/v2/fetch_search",
    "account_articles": "/api/v1/wechat_mp/v2/fetch_account_articles",
    "article_detail": "/api/v1/wechat_mp/v2/fetch_article_detail",
    "article_stats": "/api/v1/wechat_mp/v2/fetch_article_stats",
    "article_comments": "/api/v1/wechat_mp/v2/fetch_article_comments",
    "comment_replies": "/api/v1/wechat_mp/v2/fetch_comment_replies",
}

METRIC_KEYS = (
    "read_num",
    "like_count",
    "old_like_count",
    "share_count",
    "collect_count",
    "comment_count",
    "star_num",
)


def skill_root_from_script(script_file: str) -> Path:
    return Path(script_file).resolve().parent.parent


def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def prepare_llm_wiki_artifact(body: str, title: str, kind: str = "topic-library") -> tuple[str, str]:
    """Prepare content for the Lite client's LLM Wiki.

    Returns (relative_target_path, full_content) where relative_target_path is
    relative to the client's WIKI root (e.g. wiki/原始资料/文章/...).
    """
    sha = hashlib.sha256(body.encode("utf-8")).hexdigest()
    today = datetime.now().strftime("%Y-%m-%d")
    slug = "".join(ch for ch in str(title) if ch.isalnum() or ch in ("-", "_"))[:48] or "article"
    relative_path = f"wiki/原始资料/文章/wechat-{kind}-{slug}-{_timestamp()}.md"
    raw_frontmatter = f"---\nsource_url: \ningested: {today}\nsha256: {sha}\n---\n\n"
    return relative_path, raw_frontmatter + body


def load_config(skill_root: Path) -> dict:
    config_path = skill_root / "config.json"
    if not config_path.exists():
        raise FileNotFoundError(f"Missing config.json. Copy config.example.json to {config_path}")
    config = json.loads(config_path.read_text(encoding="utf-8-sig"))
    token = (config.get("tikhub_token") or "").strip()
    archive_fallback = bool(config.get("archive_fallback"))
    if (not token or token == "YOUR_TIKHUB_TOKEN_HERE") and not archive_fallback:
        raise ValueError(
            "Fill primary provider token in shared/config.json first, or set archive_fallback=true to use backup mode without the primary provider"
        )
    return config


def endpoint_path(config: dict, key: str) -> str:
    return config.get(f"{key}_path") or config.get(key) or DEFAULT_PATHS[key]


def _clean_body(body: dict | None) -> dict:
    """Remove None/empty optional values to avoid strict API validation failures."""
    if body is None:
        return {}
    return {k: v for k, v in body.items() if v is not None and v != ""}


def _api_cache_dir() -> Path:
    """Local disk cache for provider API responses, keyed by request signature."""
    skill_root = Path(__file__).resolve().parent.parent
    cache_dir = skill_root / "shared" / "cache" / "api_responses"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def _api_cache_key(path: str, body: dict | None, method: str) -> str:
    key_data = json.dumps(
        {"method": method.upper(), "path": path, "body": body},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(key_data.encode("utf-8")).hexdigest()


def _read_api_cache(cache_path: Path, ttl_seconds: int) -> dict | None:
    if not cache_path.exists():
        return None
    try:
        if time.time() - cache_path.stat().st_mtime > ttl_seconds:
            return None
        return json.loads(cache_path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _write_api_cache(cache_path: Path, data: dict) -> None:
    try:
        cache_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _delete_api_cache(path: str, body: dict | None = None, method: str = "POST") -> None:
    """Remove a local disk cache entry (useful when a cached response is known to be useless)."""
    try:
        cache_path = _api_cache_dir() / f"{_api_cache_key(path, _clean_body(body), method)}.json"
        if cache_path.exists():
            cache_path.unlink()
            logger.info("[ProviderCache] deleted stale cache for %s %s", method.upper(), path)
    except Exception:
        pass


def delete_api_cache(config: dict, path: str, body: dict | None = None, method: str = "POST") -> None:
    """Public helper to delete both local disk and MySQL cache entries for a request."""
    clean_body = _clean_body(body)
    cache_key = _api_cache_key(path, clean_body, method)
    _delete_api_cache(path, body, method)
    if bool(config.get("enable_mysql_cache", True)) and _HAS_PYMYSQL:
        _delete_mysql_cache(config, cache_key)


# ---------------------------------------------------------------------------
# MySQL cache layer: persistent cache shared across skill reinstalls / servers.
# ---------------------------------------------------------------------------

try:
    import pymysql

    _HAS_PYMYSQL = True
except ImportError:
    _HAS_PYMYSQL = False


def _skill_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _find_server_config_path() -> Path | None:
    """Locate the Go server config (aiblog.yaml / aiblog_prod.yaml) relative to the skill."""
    skill_root = _skill_root()
    candidates = []
    current = skill_root
    for _ in range(5):
        current = current.parent
        candidates.append(current / "aiblog.yaml")
        candidates.append(current / "aiblog_prod.yaml")
    for path in candidates:
        if path.exists():
            return path
    return None


def _parse_yaml_top_level_value(text: str, key: str) -> str | None:
    """Minimal YAML parser for top-level `key: value` lines (sufficient for MySqlUrl)."""
    pattern = re.compile(rf"^{re.escape(key)}:\s*(.+)$", re.MULTILINE)
    match = pattern.search(text)
    if match:
        return match.group(1).strip().strip('"').strip("'")
    return None


def _resolve_mysql_url(config: dict) -> str | None:
    """Return MySQL DSN from config.json, server aiblog.yaml, or MYSQL_URL env var."""
    dsn = (config.get("mysql_url") or "").strip()
    if dsn:
        return dsn
    config_path = _find_server_config_path()
    if config_path is not None:
        try:
            dsn = _parse_yaml_top_level_value(config_path.read_text(encoding="utf-8"), "MySqlUrl")
            if dsn:
                return dsn
        except Exception:
            pass
    dsn = (os.environ.get("MYSQL_URL") or "").strip()
    if dsn:
        return dsn
    return None


def _parse_mysql_dsn(dsn: str) -> dict:
    """Parse Go-style MySQL DSN into pymysql connection kwargs.

    Expected format: user:password@tcp(host:port)/dbname?params...
    """
    pattern = re.compile(
        r"^(?P<user>[^:]+):(?P<password>[^@]*)@tcp\((?P<host>[^:]+):(?P<port>\d+)\)/(?P<db>[^\?]+)(?:\?.*)?$"
    )
    match = pattern.match(dsn)
    if not match:
        raise ValueError(f"Unsupported MySQL DSN format: {dsn}")
    return {
        "user": match.group("user"),
        "password": match.group("password"),
        "host": match.group("host"),
        "port": int(match.group("port")),
        "database": match.group("db"),
        "charset": "utf8mb4",
    }


def _mysql_connection(config: dict):
    """Create a pymysql connection; returns None if MySQL is unavailable or misconfigured."""
    if not _HAS_PYMYSQL:
        return None
    dsn = _resolve_mysql_url(config)
    if not dsn:
        return None
    try:
        kwargs = _parse_mysql_dsn(dsn)
        return pymysql.connect(**kwargs)
    except Exception as e:
        logger.warning("[MySQLCache] failed to connect: %s", e)
        return None


def _read_mysql_cache(config: dict, cache_key: str) -> dict | None:
    """Read cached response from MySQL if present and not expired."""
    conn = _mysql_connection(config)
    if conn is None:
        return None
    try:
        with conn.cursor() as cursor:
            now_ms = int(time.time() * 1000)
            cursor.execute(
                "SELECT response_data FROM t_tikhub_cache WHERE cache_key = %s AND expires_at > %s",
                (cache_key, now_ms),
            )
            row = cursor.fetchone()
            if row:
                logger.info("[MySQLCache] hit key=%s", cache_key)
                return json.loads(row[0])
    except Exception as e:
        logger.warning("[MySQLCache] read failed: %s", e)
    finally:
        try:
            conn.close()
        except Exception:
            pass
    return None


def _write_mysql_cache(config: dict, cache_key: str, api_path: str, request_body: dict | None, response_data: dict, ttl_seconds: int) -> None:
    """Persist a successful API response to MySQL cache."""
    conn = _mysql_connection(config)
    if conn is None:
        return
    now_ms = int(time.time() * 1000)
    expires_ms = now_ms + ttl_seconds * 1000
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO t_tikhub_cache (cache_key, api_path, request_body, response_data, create_time, update_time, expires_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    api_path = VALUES(api_path),
                    request_body = VALUES(request_body),
                    response_data = VALUES(response_data),
                    update_time = VALUES(update_time),
                    expires_at = VALUES(expires_at)
                """,
                (
                    cache_key,
                    api_path,
                    json.dumps(request_body or {}, ensure_ascii=False),
                    json.dumps(response_data, ensure_ascii=False),
                    now_ms,
                    now_ms,
                    expires_ms,
                ),
            )
        conn.commit()
        logger.info("[MySQLCache] stored key=%s ttl=%ds", cache_key, ttl_seconds)
    except Exception as e:
        logger.warning("[MySQLCache] write failed: %s", e)
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _delete_mysql_cache(config: dict, cache_key: str) -> None:
    """Remove a MySQL cache entry when the cached response is known to be useless."""
    conn = _mysql_connection(config)
    if conn is None:
        return
    try:
        with conn.cursor() as cursor:
            cursor.execute("DELETE FROM t_tikhub_cache WHERE cache_key = %s", (cache_key,))
        conn.commit()
        logger.info("[MySQLCache] deleted key=%s", cache_key)
    except Exception as e:
        logger.warning("[MySQLCache] delete failed: %s", e)
    finally:
        try:
            conn.close()
        except Exception:
            pass


def request_json(config: dict, path: str, body: dict | None = None, method: str = "POST", timeout: int = 45) -> dict:
    host = config.get("api_host", "api.tikhub.io")
    token = config.get("tikhub_token", "").strip()
    clean_body = _clean_body(body)

    cache_enabled = bool(config.get("enable_api_cache", True))
    cache_ttl = int(config.get("api_cache_ttl_seconds", 86400))
    mysql_cache_enabled = bool(config.get("enable_mysql_cache", True)) and _HAS_PYMYSQL
    cache_key = _api_cache_key(path, clean_body, method)
    cache_path = None

    # 1. MySQL cache: shared across servers / skill reinstalls.
    if cache_enabled and mysql_cache_enabled:
        cached = _read_mysql_cache(config, cache_key)
        if cached is not None:
            logger.info("[Provider] mysql cache hit %s %s", method.upper(), path)
            return cached

    # 2. Local disk cache: fallback when MySQL is unavailable.
    if cache_enabled:
        cache_path = _api_cache_dir() / f"{cache_key}.json"
        cached = _read_api_cache(cache_path, cache_ttl)
        if cached is not None:
            logger.info("[ProviderCache] hit %s %s ttl=%ds", method.upper(), path, cache_ttl)
            return cached

    if not token or token == "YOUR_TIKHUB_TOKEN_HERE":
        raise RuntimeError("Primary provider token is not configured; enable archive_fallback or provide a valid token")

    payload = "" if not clean_body else json.dumps(clean_body, ensure_ascii=False)
    headers = {"Authorization": f"Bearer {token}"}
    if method.upper() != "GET":
        headers["Content-Type"] = "application/json"

    # Retry transient errors / rate limits; do not retry auth errors.
    max_retries = 2
    base_delay = 1.0
    last_status = 0
    last_text = ""
    for attempt in range(max_retries):
        conn = http.client.HTTPSConnection(host, timeout=timeout)
        try:
            conn.request(method.upper(), path, payload.encode("utf-8") if payload else "", headers)
            res = conn.getresponse()
            text = res.read().decode("utf-8")
            last_status = res.status
            last_text = text
        except (http.client.HTTPException, OSError) as e:
            last_text = str(e)
            last_status = 0
        finally:
            conn.close()

        logger.info("[Provider] %s %s attempt=%d status=%d body_len=%d", method.upper(), path, attempt + 1, last_status, len(last_text))

        if last_status < 400:
            try:
                result = json.loads(last_text)
            except json.JSONDecodeError:
                result = {"raw": last_text}
            # Log a concise summary to help diagnose empty-result scenarios.
            data = result.get("data") if isinstance(result, dict) else {}
            if isinstance(data, str):
                try:
                    data = json.loads(data)
                except json.JSONDecodeError:
                    data = {}
            item_count = 0
            if isinstance(data, dict):
                for key in ("items", "articles"):
                    if isinstance(data.get(key), list):
                        item_count = len(data[key])
                        break
            logger.info(
                "[Provider] success %s %s items=%d",
                method.upper(),
                path,
                item_count,
            )
            # Persist successful responses to both MySQL and local disk.
            if cache_enabled:
                if mysql_cache_enabled:
                    _write_mysql_cache(config, cache_key, path, clean_body, result, cache_ttl)
                if cache_path is not None:
                    _write_api_cache(cache_path, result)
            return result

        # Auth failures: fail fast.
        if last_status in (401, 403):
            break

        # Transient server/rate-limit errors: retry with exponential backoff + jitter.
        if last_status >= 500 or last_status == 429 or last_status == 0:
            if attempt < max_retries - 1:
                delay = base_delay * (2 ** attempt) + (time.time() % 1)
                time.sleep(delay)
            continue

        # 400/422 and other client errors: fail immediately.
        break

    safe_text = last_text.replace(token, "***REDACTED***") if token else last_text
    logger.error("[Provider] request failed after %d attempts: %s %s -> HTTP %d: %s", max_retries, method.upper(), path, last_status, safe_text)
    raise RuntimeError(f"HTTP {last_status} from {host}{path}: {safe_text}")


def _fetch_html(url: str, data: bytes | None = None, timeout: int = 20) -> str:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
        ),
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


def _parse_duckduckgo_results(html_text: str, limit: int) -> list[dict]:
    results = []
    seen_urls = set()
    for block in re.split(r'<div class="result[^"]*"[^>]*>', html_text):
        if '<a class="result__a"' not in block:
            continue
        title_match = re.search(r'<a class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not title_match:
            continue
        href = html.unescape(title_match.group(1))
        title = re.sub(r"<[^>]+>", "", title_match.group(2)).strip()

        url_match = re.search(r'<a class="result__url"[^>]*href="([^"]+)"', block)
        display_url = html.unescape(url_match.group(1)) if url_match else ""

        if href.startswith("//"):
            href = "https:" + href
        if href.startswith("/"):
            href = urllib.parse.urljoin("https://html.duckduckgo.com/", href)

        parsed_href = urllib.parse.urlparse(href)
        if parsed_href.netloc == "duckduckgo.com" or parsed_href.netloc.endswith("duckduckgo.com"):
            qs = urllib.parse.parse_qs(parsed_href.query)
            redirect_urls = qs.get("uddg") or qs.get("q")
            if redirect_urls:
                href = urllib.parse.unquote(redirect_urls[0])

        if display_url and "mp.weixin.qq.com" in display_url:
            href = display_url

        if "mp.weixin.qq.com" not in href:
            continue

        href = href.split("#")[0]
        if href in seen_urls:
            continue
        seen_urls.add(href)

        snippet_match = re.search(r'<div class="result__snippet">(.*?)</div>', block, re.S)
        snippet = re.sub(r"<[^>]+>", "", snippet_match.group(1)).strip() if snippet_match else ""

        results.append({"title": title, "url": href, "digest": snippet})
        if len(results) >= limit:
            break
    return results


def _decode_bing_redirect(value: str) -> str:
    """Decode Bing's redirect parameter (URL-safe base64 of URL-encoded URL or plain URL)."""
    value = urllib.parse.unquote(value)
    # Bing often base64-encodes the URL using URL-safe alphabet.
    padded = value + "=" * (-len(value) % 4)
    try:
        decoded = base64.urlsafe_b64decode(padded).decode("utf-8", errors="replace")
        if decoded.startswith("http"):
            return urllib.parse.unquote(decoded)
    except Exception:
        pass
    # If it was not base64, return as-is if it already looks like a URL.
    return value


def _parse_bing_results(html_text: str, limit: int) -> list[dict]:
    results = []
    seen_urls = set()
    # Bing results are <li class="b_algo">. Title link: <a target="_blank" href="...">
    for block in re.split(r'<li class="b_algo"[^>]*>', html_text):
        title_match = re.search(r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not title_match:
            continue
        href = html.unescape(title_match.group(1))
        title = re.sub(r"<[^>]+>", "", title_match.group(2)).strip()

        if href.startswith("/"):
            href = urllib.parse.urljoin("https://www.bing.com/", href)
        parsed = urllib.parse.urlparse(href)
        if parsed.netloc == "www.bing.com" or parsed.netloc.endswith("bing.com"):
            qs = urllib.parse.parse_qs(parsed.query)
            redirect_urls = qs.get("u") or qs.get("q")
            if redirect_urls:
                href = _decode_bing_redirect(redirect_urls[0])

        if "mp.weixin.qq.com" not in href:
            continue

        href = href.split("#")[0]
        if href in seen_urls:
            continue
        seen_urls.add(href)

        snippet_match = re.search(r'<p>(.*?)</p>', block, re.S)
        snippet = re.sub(r"<[^>]+>", "", snippet_match.group(1)).strip() if snippet_match else ""

        results.append({"title": title, "url": href, "digest": snippet})
        if len(results) >= limit:
            break
    return results


def fallback_search_wechat_articles(keyword: str, limit: int = 10, engine: str = "duckduckgo") -> list[dict]:
    """Search WeChat article URLs via public search engine when the primary provider is unavailable.

    Supports ``duckduckgo`` (default) and ``bing``. Returns a list of dicts compatible
    with primary-provider search items: ``{"title": ..., "url": ..., "digest": ...}``.

    This is a best-effort fallback: public search engines may rate-limit or block
    automated requests. If no results are found, callers should ask the user for URLs.
    """
    query = f"site:mp.weixin.qq.com {keyword}"
    engines = [engine, "bing"] if engine == "duckduckgo" else [engine, "duckduckgo"]

    for current_engine in engines:
        try:
            if current_engine == "duckduckgo":
                logger.info("[SearchFallback] DuckDuckGo search for keyword: %s", keyword)
                data = urllib.parse.urlencode({"q": query, "kl": "zh-cn"}).encode("utf-8")
                html_text = _fetch_html("https://html.duckduckgo.com/html/", data=data)
                results = _parse_duckduckgo_results(html_text, limit)
            else:
                logger.info("[SearchFallback] Bing search for keyword: %s", keyword)
                url = f"https://www.bing.com/search?q={quote_plus(query)}&setmkt=zh-CN&setlang=zh-Hans"
                html_text = _fetch_html(url)
                results = _parse_bing_results(html_text, limit)

            logger.info("[SearchFallback] %s found %d unique WeChat URLs for %s", current_engine, len(results), keyword)
            if results:
                return results
        except urllib.error.URLError as exc:
            logger.error("[SearchFallback] %s request failed: %s", current_engine, exc)
        except Exception as exc:
            logger.error("[SearchFallback] %s parser failed: %s", current_engine, exc)

    return []


def fetch_article_detail_via_archive(url: str) -> dict:
    """Fallback to local archive scraper when the primary article_detail provider is unavailable.

    Runs the archive script for a single URL, reads the generated Markdown,
    and returns a provider-compatible payload so the rest of the pipeline can
    consume it without changes.
    """
    archive_script = Path("/proj/aiblog/server/aiset_skills/skills/wechat-article-archive/scripts/collect_articles.py")
    if not archive_script.exists():
        raise RuntimeError(f"Archive scraper not found: {archive_script}")

    output_root = Path(tempfile.mkdtemp(prefix="wechat-archive-fallback-"))
    try:
        cmd = [
            sys.executable,
            str(archive_script),
            "--author-root", str(output_root),
            "--limit", "1",
            "--workers", "1",
            "--image-workers", "1",
            "--article-delay", "2",
            url,
        ]
        logger.info("[ArchiveFallback] running archive scraper for %s", url)
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if result.returncode != 0:
            logger.error("[ArchiveFallback] scraper failed: %s", result.stderr or result.stdout)
            raise RuntimeError(f"Archive scraper failed: {result.stderr or result.stdout}")

        # Locate the markdown for the requested URL via the article list CSV.
        # Never pick "the first .md in the archive": a mismatch here would
        # silently feed an unrelated article into the pipeline.
        key = url.split("?")[0].strip()
        md_path = None
        for csv_path in output_root.glob("*-文章清单.csv"):
            with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
                for row in csv.DictReader(handle):
                    article_dir = (row.get("article_dir") or "").strip()
                    markdown_file = (row.get("markdown_file") or "").strip()
                    if not article_dir or not markdown_file:
                        continue
                    if key not in (row.get("url") or ""):
                        continue
                    candidate = output_root / article_dir / markdown_file
                    if candidate.is_file():
                        md_path = candidate
                        break
            if md_path:
                break

        if not md_path or not md_path.exists():
            raise RuntimeError("Archive scraper did not produce a Markdown file for the requested URL")

        markdown = md_path.read_text(encoding="utf-8")
        _assert_markdown_matches_url(markdown, url)
        return _archive_markdown_to_tikhub_payload(markdown, url)
    finally:
        # Best-effort cleanup of temporary archive output.
        import shutil
        try:
            shutil.rmtree(output_root, ignore_errors=True)
        except Exception:
            pass


def _assert_markdown_matches_url(markdown: str, url: str) -> None:
    """Refuse to consume an archived article whose source URL differs from the request."""
    source_url = ""
    for line in markdown.splitlines():
        if line.startswith("- 原文链接："):
            source_url = line.split("：", 1)[1].strip()
            break
    if not source_url:
        raise RuntimeError("Archive markdown is missing the source URL header")
    if source_url.split("?")[0].strip() != url.split("?")[0].strip():
        raise RuntimeError(
            f"Archive markdown source mismatch: {source_url} (requested {url})"
        )


def _archive_markdown_to_tikhub_payload(markdown: str, url: str) -> dict:
    """Parse archive Markdown into a provider-compatible detail payload."""
    lines = markdown.splitlines()
    title = ""
    author_name = ""
    publish_time = ""
    content_lines = []
    in_content = False

    for line in lines:
        if line.startswith("# ") and not title:
            title = line[2:].strip()
            continue
        if line.startswith("- 公众号："):
            author_name = line.split("：", 1)[1].strip()
            continue
        if line.startswith("- 原文链接："):
            url = line.split("：", 1)[1].strip() or url
            continue
        if line.startswith("- 发布时间："):
            publish_time = line.split("：", 1)[1].strip()
            continue
        if line.strip() == "---":
            in_content = True
            continue
        if in_content:
            content_lines.append(line)

    content_text = "\n".join(content_lines).strip()
    # Remove image references to keep content text clean.
    content_text = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", content_text)

    return {
        "data": {
            "content": {
                "title": title,
                "nick_name": author_name,
                "user_name": "",
                "author": "",
                "desc": content_text[:500],
                "create_time": publish_time,
                "ori_create_time": publish_time,
                "cdn_url": "",
                "comment_id": "",
                "appmsgalbuminfo": {},
                "content_text": content_text,
            }
        }
    }


def ensure_output_dir(skill_root: Path) -> Path:
    output_dir = skill_root / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


def safe_slug(text: str, fallback: str = "output", max_len: int = 48) -> str:
    value = "".join(ch for ch in str(text) if ch.isalnum() or ch in ("-", "_"))
    return value[:max_len] or fallback


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def stringify_bigints(value):
    if isinstance(value, dict):
        return {str(k): stringify_bigints(v) for k, v in value.items()}
    if isinstance(value, list):
        return [stringify_bigints(v) for v in value]
    if isinstance(value, int) and abs(value) > 9007199254740991:
        return str(value)
    return value


def save_json(skill_root: Path, prefix: str, data: dict | list, suffix: str = "") -> Path:
    output_dir = ensure_output_dir(skill_root)
    parts = [prefix]
    if suffix:
        parts.append(safe_slug(suffix))
    parts.append(timestamp())
    output_path = output_dir / ("_".join(parts) + ".json")
    output_path.write_text(json.dumps(stringify_bigints(data), ensure_ascii=False, indent=2), encoding="utf-8")
    return output_path


def print_payload(data: dict, raw: bool = False) -> None:
    payload = stringify_bigints(data)
    if raw:
        print(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))


def maybe_json(value):
    current = value
    for _ in range(5):
        if not isinstance(current, str):
            return current
        text = current.strip()
        if not text or text[0] not in "[{":
            return current
        try:
            current = json.loads(text)
        except json.JSONDecodeError:
            return current
    return current


def unwrap_data(payload):
    if not isinstance(payload, dict):
        return payload
    data = maybe_json(payload.get("data"))
    if isinstance(data, dict) and "data" in data:
        nested = maybe_json(data.get("data"))
        return nested
    return data


def walk(value):
    yield value
    if isinstance(value, dict):
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


def count_to_int(value) -> int:
    if value is None:
        return 0
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).strip().replace(",", "")
    if not text or text in {"-", "N/A", "None"}:
        return 0
    try:
        if text.endswith("亿"):
            return int(float(text[:-1]) * 100000000)
        if text.endswith("万") or text.lower().endswith("w"):
            return int(float(text[:-1]) * 10000)
        return int(float(re.sub(r"[^\d.]", "", text) or "0"))
    except ValueError:
        return 0


def log_metric(value: int, multiplier: int = 1) -> float:
    return math.log(count_to_int(value) * multiplier + 1)


def article_scores(metrics: dict) -> dict:
    read_num = count_to_int(metrics.get("read_num"))
    like_count = count_to_int(metrics.get("like_count"))
    old_like_count = count_to_int(metrics.get("old_like_count"))
    share_count = count_to_int(metrics.get("share_count"))
    collect_count = count_to_int(metrics.get("collect_count"))
    comment_count = count_to_int(metrics.get("comment_count"))

    propagation = (
        log_metric(read_num) * 0.70
        + log_metric(old_like_count, 10) * 0.10
        + log_metric(like_count, 10) * 0.08
        + log_metric(share_count, 10) * 0.12
    )
    topic_value = (
        log_metric(read_num) * 0.45
        + log_metric(collect_count, 10) * 0.18
        + log_metric(comment_count, 10) * 0.14
        + log_metric(share_count, 10) * 0.10
        + log_metric(old_like_count, 10) * 0.08
        + log_metric(like_count, 10) * 0.05
    )
    return {
        "propagation_score_raw": round(propagation, 4),
        "topic_value_score_raw": round(topic_value, 4),
    }


def normalize_scores(rows: list[dict]) -> list[dict]:
    for key in ("propagation_score_raw", "topic_value_score_raw"):
        values = [float(row.get(key) or 0) for row in rows]
        max_value = max(values) if values else 0
        out_key = key.replace("_raw", "")
        for row in rows:
            row[out_key] = round((float(row.get(key) or 0) / max_value) * 100, 1) if max_value else 0.0
    return rows


def clean_text(value: str) -> str:
    return " ".join(str(value or "").split())


def is_mp_article_url(value: str) -> bool:
    try:
        parsed = urlparse(value)
        return parsed.scheme in {"http", "https"} and parsed.netloc == "mp.weixin.qq.com" and parsed.path.startswith("/s")
    except Exception:
        return False


def extract_urls(value) -> list[str]:
    urls = []
    for item in walk(value):
        if isinstance(item, str):
            for match in re.findall(r"https?://mp\.weixin\.qq\.com/s[^\s\"'<>]+", item):
                if match not in urls:
                    urls.append(match)
        elif isinstance(item, dict):
            for key in ("url", "link", "ContentUrl", "SourceUrl", "article_url", "jump_url"):
                candidate = item.get(key)
                if isinstance(candidate, str) and is_mp_article_url(candidate) and candidate not in urls:
                    urls.append(candidate)
    return urls


def article_from_account_item(item: dict, account: str = "") -> dict:
    return {
        "source": "account_articles",
        "account": account,
        "app_msg_id": str(item.get("app_msg_id") or item.get("appmsgid") or ""),
        "title": clean_text(item.get("title")),
        "digest": clean_text(item.get("digest")),
        "url": item.get("url") or "",
        "cover": item.get("cover") or "",
        "create_time": item.get("create_time") or "",
        "update_time": item.get("update_time") or "",
        "idx": item.get("idx") or "",
        "msg_type": item.get("msg_type") or "",
        "item_show_type": item.get("item_show_type") or "",
    }


def article_from_search_item(item: dict, keyword: str = "") -> dict:
    url = ""
    urls = extract_urls(item)
    if urls:
        url = urls[0]
    return {
        "source": "wechat_search",
        "keyword": keyword,
        "title": clean_text(re.sub(r"</?em>", "", str(item.get("title") or ""))),
        "digest": clean_text(item.get("desc") or item.get("digest") or item.get("summary") or ""),
        "url": url,
        "doc_id": str(item.get("docID") or item.get("docId") or ""),
        "raw_item": stringify_bigints(item),
    }


def merge_detail(row: dict, detail_payload: dict) -> dict:
    data = unwrap_data(detail_payload)
    content = data.get("content") if isinstance(data, dict) else {}
    if not isinstance(content, dict):
        content = {}
    row = dict(row)
    row.update(
        {
            "detail_title": clean_text(content.get("title")),
            "account_name": clean_text(content.get("nick_name")),
            "gh_username": content.get("user_name") or row.get("account") or "",
            "author": clean_text(content.get("author")),
            "content_desc": clean_text(content.get("desc")),
            "publish_time_text": content.get("create_time") or "",
            "publish_timestamp": content.get("ori_create_time") or row.get("create_time") or "",
            "cover": content.get("cdn_url") or row.get("cover") or "",
            "comment_id": str(content.get("comment_id") or ""),
            "album_title": ((content.get("appmsgalbuminfo") or {}).get("title") if isinstance(content.get("appmsgalbuminfo"), dict) else ""),
            "content_text": clean_text(content.get("content_text"))[:8000],
        }
    )
    if not row.get("title"):
        row["title"] = row.get("detail_title")
    if not row.get("digest"):
        row["digest"] = row.get("content_desc")
    return row


def merge_stats(row: dict, stats_payload: dict) -> dict:
    data = unwrap_data(stats_payload)
    metrics = {}
    if isinstance(data, dict):
        for key in METRIC_KEYS:
            metrics[key] = count_to_int(data.get(key))
    row = dict(row)
    row.update(metrics)
    row.update(article_scores(metrics))
    return row


def extract_comments(payload: dict, limit: int = 30) -> list[dict]:
    data = unwrap_data(payload)
    comments = data.get("comments") if isinstance(data, dict) else []
    if not isinstance(comments, list):
        return []
    rows = []
    for item in comments[:limit]:
        if not isinstance(item, dict):
            continue
        rows.append(
            {
                "content_id": str(item.get("content_id") or ""),
                "nick_name": clean_text(item.get("nick_name")),
                "content": clean_text(item.get("content")),
                "like_num": count_to_int(item.get("like_num")),
                "create_time": item.get("create_time") or "",
                "reply_total": count_to_int(item.get("reply_total")),
                "is_top": bool(item.get("is_top")),
                "is_elected": bool(item.get("is_elected")),
            }
        )
    return rows


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)

