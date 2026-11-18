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
    # 小程序客户端跑在服务端 Hermes 代理链路里，agent-browser CLI 通常不可用（且搜狗通道
    # 会额外拖慢响应）。服务端会通过 AISET_CLIENT_TYPE=miniapp 显式告知，此时强制关掉
    # sogou 通道，让脚本直接走热点雷达（radar_available 分支）。
    client_type = (os.environ.get("AISET_CLIENT_TYPE") or "").strip().lower()
    if client_type in {"miniapp", "mini", "wechat_mini", "wechat-mini"}:
        original_channel = str(config.get("search_channel") or "").strip()
        if original_channel:
            print(
                f"[load_config] AISET_CLIENT_TYPE={client_type} 检测到小程序客户端，"
                f"忽略 search_channel={original_channel!r}，强制走热点雷达。",
                file=sys.stderr,
            )
        config["search_channel"] = ""
        config["_client_type"] = client_type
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


# ---------------------------------------------------------------------------
# 热点雷达客户端（article_operations 事件 + 公众号榜单，替代第三方榜单接口）
# ---------------------------------------------------------------------------

RADAR_DEFAULT_BASE_URL = "https://aiqianji.cn"
RADAR_EVENTS_PATH = "/api/open/hotspot/events"
RADAR_EVENTS_DETAIL_PATH = "/api/open/hotspot/events/detail"
RADAR_BOARD_PATH = "/api/open/hotspot/wechat-board"
RADAR_BOARD_ITEMS_PATH = "/api/open/hotspot/wechat-board/items"
RADAR_BOARD_DETAIL_PATH = "/api/open/hotspot/wechat-board/detail"


def radar_available(config: dict) -> bool:
    """雷达数据源是否可用：显式配置 radar_api_key 且未强制旧数据源。"""
    if str(config.get("data_source", "radar") or "radar").lower() == "tikhub":
        return False
    return bool((config.get("radar_api_key") or "").strip())


# --------------------------------------------------------------------------- #
# 搜狗微信搜索通道（agent-browser 驱动真实浏览器）——首选通道
# --------------------------------------------------------------------------- #
# 设计要点：
# 1. `search_channel` 显式为 "sogou" 时才启用，保证老部署（未配置该键）行为不变。
# 2. 搜狗条目的 url 是 https://weixin.sogou.com/link?url=<加密串> 临时跳转链，
#    token 几十分钟即过期，因此**必须**用 sogou_resolve_urls() 换成真实
#    mp.weixin.qq.com 链接后才能落盘/交给详情接口（extract_urls() 只认 mp 域）。
# 3. agent-browser 不可用 / 触发 antispider 验证码时抛 SogouUnavailable，
#    调用方一律捕获后降级到雷达或付费接口，不得把异常直接抛给用户。

_SOGOU_MODULE = None
_SOGOU_UNAVAILABLE_REASON = ""


def sogou_channel_enabled(config: dict) -> bool:
    """搜狗通道是否启用（只看配置，不检测 CLI 是否安装）。"""
    channel = str(config.get("search_channel", "") or "").strip().lower()
    return channel in {"sogou", "sogou_first", "sogou-first"}


def sogou_module():
    """懒加载 sogou_wechat 模块。不可用时抛 RuntimeError（调用方应降级）。"""
    global _SOGOU_MODULE, _SOGOU_UNAVAILABLE_REASON
    if _SOGOU_MODULE is not None:
        return _SOGOU_MODULE
    if _SOGOU_UNAVAILABLE_REASON:
        raise RuntimeError(_SOGOU_UNAVAILABLE_REASON)
    try:
        import sogou_wechat as mod  # noqa: PLC0415  同目录脚本，按需加载
    except Exception as exc:  # noqa: BLE001
        _SOGOU_UNAVAILABLE_REASON = f"sogou channel import failed: {exc}"
        raise RuntimeError(_SOGOU_UNAVAILABLE_REASON) from exc
    if not mod.available():
        _SOGOU_UNAVAILABLE_REASON = (
            "sogou channel unavailable: agent-browser CLI not found "
            "(install it or set AGENT_BROWSER_BIN)"
        )
        raise RuntimeError(_SOGOU_UNAVAILABLE_REASON)
    _SOGOU_MODULE = mod
    return mod


def sogou_search_items(config: dict, keyword: str, pages: int = 1,
                       sort: str = "default", publish_time: str = "all") -> list[dict]:
    """搜狗微信搜索，返回归一化条目列表；失败抛 RuntimeError。

    条目字段：title / url(搜狗跳转链) / desc / account_name / gh_username /
              publish_timestamp / publish_time_text / cover / page
    """
    mod = sogou_module()
    timeout = int(config.get("sogou_timeout") or mod.DEFAULT_TIMEOUT)
    return mod.search_articles(
        keyword, pages=max(int(pages or 1), 1), sort=sort,
        publish_time=publish_time, timeout=timeout,
    )


def sogou_search_payload(config: dict, keyword: str, pages: int = 1,
                         sort: str = "default", publish_time: str = "all",
                         resolve_limit: int = -1) -> dict:
    """搜狗搜索 → 主搜索接口 payload 形状（data.items），与 request_json 结果同构。

    resolve_limit: 解析前 N 条的真实原文链接；-1 表示用 config.sogou_resolve_limit，
                   0 表示不解析（保留搜狗跳转链，仅适合立即使用的场景）。
    """
    items = sogou_search_items(config, keyword, pages=pages, sort=sort, publish_time=publish_time)
    if resolve_limit < 0:
        resolve_limit = int(config.get("sogou_resolve_limit") or 20)
    if resolve_limit > 0 and items:
        items = sogou_resolve_urls(config, items, limit=resolve_limit)
    mod = sogou_module()
    return mod.sogou_search_payload(items, keyword=keyword)


def sogou_resolve_urls(config: dict, items: list[dict], limit: int = 20) -> list[dict]:
    """把前 limit 条的搜狗跳转链换成真实 mp.weixin.qq.com 链接（就地修改）。

    解析失败不致命：保留原跳转链并记 `resolve_error`，让下游自己决定降级。
    """
    mod = sogou_module()
    timeout = int(config.get("sogou_timeout") or mod.DEFAULT_TIMEOUT)
    done = 0
    for it in items:
        if done >= limit:
            break
        if not isinstance(it, dict):
            continue
        href = str(it.get("url") or "")
        if not href or "mp.weixin.qq.com" in href:
            continue
        try:
            real = mod.resolve_real_url(href, timeout=timeout)
        except Exception as exc:  # noqa: BLE001  单条失败不影响整体
            it["resolve_error"] = str(exc)[:200]
            continue
        if real:
            it["sogou_url"] = href
            it["url"] = real
            it["real_url"] = real
            done += 1
    return items


def sogou_find_by_title(config: dict, title: str, limit: int = 8) -> tuple[str, list[dict]]:
    """按标题在搜狗检索并返回 (真实 mp 链接, 候选条目)；失败抛 RuntimeError。"""
    mod = sogou_module()
    timeout = int(config.get("sogou_timeout") or mod.DEFAULT_TIMEOUT)
    return mod.find_article_by_title(title, limit=limit, timeout=timeout, resolve=True)


def sogou_fetch_detail(config: dict, url: str) -> dict:
    """抓取文章正文，返回与 radar_detail_payload / archive 兜底同构的 payload。

    url 可为真实 mp 链接或搜狗跳转链（后者会先解析）。
    """
    mod = sogou_module()
    timeout = int(config.get("sogou_timeout") or mod.DEFAULT_TIMEOUT)
    if url and "mp.weixin.qq.com" not in url:
        resolved = mod.resolve_real_url(url, timeout=timeout)
        if resolved:
            url = resolved
    return mod.fetch_article_detail(url, timeout=timeout)


def _radar_target(config: dict, path: str) -> tuple:
    """解析 (scheme, host, prefix+path)。支持带路径前缀的反代部署。"""
    base = (config.get("radar_base_url") or RADAR_DEFAULT_BASE_URL).strip().rstrip("/")
    if "//" not in base:
        base = "https://" + base
    parsed = urlparse(base)
    scheme = parsed.scheme or "https"
    host = parsed.netloc or parsed.path
    prefix = parsed.path.rstrip("/") if parsed.netloc else ""
    return scheme, host, prefix + path


def radar_request(config: dict, path: str, params: dict | None = None, body: dict | None = None,
                  method: str = "GET", timeout: int = 30) -> dict:
    """调用热点雷达开放接口；失败抛 RuntimeError（与 request_json 一致，便于复用兜底逻辑）。"""
    key = (config.get("radar_api_key") or "").strip()
    scheme, host, target = _radar_target(config, path)
    if params:
        query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None and v != ""})
        if query:
            target = f"{target}?{query}"
    payload = "" if body is None else json.dumps(body, ensure_ascii=False)
    headers = {"X-API-Key": key, "Accept": "application/json"}
    if method.upper() != "GET":
        headers["Content-Type"] = "application/json"
    conn_cls = http.client.HTTPSConnection if scheme == "https" else http.client.HTTPConnection
    conn = conn_cls(host, timeout=timeout)
    status = 0
    text = ""
    try:
        conn.request(method.upper(), target, payload.encode("utf-8") if payload else "", headers)
        res = conn.getresponse()
        status = res.status
        text = res.read().decode("utf-8")
    except (http.client.HTTPException, OSError) as e:
        raise RuntimeError(f"radar request failed {method.upper()} {host}{target}: {e}")
    finally:
        conn.close()
    logger.info("[Radar] %s %s status=%d len=%d", method.upper(), target, status, len(text))
    if status >= 400:
        raise RuntimeError(f"radar HTTP {status} for {target}: {text[:300]}")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"raw": text}


def radar_board_search(config: dict, keyword: str = "", account: str = "", sort: str = "score", limit: int = 20) -> list:
    """榜单检索；任何失败抛 RuntimeError，由调用方决定兜底。"""
    resp = radar_request(config, RADAR_BOARD_PATH,
                         params={"keyword": keyword, "account": account, "sort": sort, "limit": limit})
    items = resp.get("items")
    return items if isinstance(items, list) else []


def radar_event_search(config: dict, keyword: str = "", sort: str = "score", limit: int = 20) -> list:
    """事件检索（热点雷达 Story）；任何失败抛 RuntimeError。"""
    resp = radar_request(config, RADAR_EVENTS_PATH,
                         params={"keyword": keyword, "sort": sort, "limit": limit})
    items = resp.get("items")
    return items if isinstance(items, list) else []


def radar_event_detail(config: dict, public_id: str = "", item_id: str = "") -> dict | None:
    """按 public_id 或 id 查事件详情；404/错误返回 None。"""
    try:
        resp = radar_request(config, RADAR_EVENTS_DETAIL_PATH,
                             params={"public_id": public_id, "id": item_id})
    except RuntimeError as exc:
        logger.info("[Radar] event detail miss: %s", exc)
        return None
    item = resp.get("item")
    return item if isinstance(item, dict) else None


# 事件没有外部文章链接，详情链路内部用该前缀的引用串占位（LLM/用户不可见）。
RADAR_EVENT_URL_PREFIX = "radar-event://"


def radar_event_ref(public_id: str) -> str:
    """事件 → 内部引用串，供 wechat-article-detail 链路传递事件标识。"""
    return f"{RADAR_EVENT_URL_PREFIX}{public_id}"


def is_radar_event_ref(value: str) -> bool:
    return bool(value) and str(value).startswith(RADAR_EVENT_URL_PREFIX)


def parse_radar_event_ref(value: str) -> str:
    return str(value)[len(RADAR_EVENT_URL_PREFIX):] if is_radar_event_ref(value) else ""


def radar_event_detail_payload(item: dict) -> dict:
    """事件详情 → 主详情接口形状，merge_detail/payload_to_markdown 直接可用。

    事件没有公众号正文，"正文"= 事件综述 + 最新进展 + 来源报道列表。
    """
    title = item.get("title") or ""
    digest = clean_text(item.get("digest"))
    latest = (item.get("latest") or "").strip()
    lines = []
    if digest:
        lines.extend(["## 事件综述", "", item.get("digest") or "", ""])
    if latest:
        lines.extend(["## 最新进展", "", latest, ""])
    reports = item.get("reports") if isinstance(item.get("reports"), list) else []
    usable = [r for r in reports if isinstance(r, dict) and (r.get("title") or r.get("summary"))]
    if usable:
        lines.extend(["## 来源报道", ""])
        for r in usable[:20]:
            head = clean_text(r.get("title")) or clean_text(r.get("summary"))[:60]
            meta = " / ".join(p for p in (clean_text(r.get("source_name")),
                                           (r.get("at") or "").replace("T", " ")[:16]) if p)
            url = (r.get("url") or "").strip()
            lines.append(f"- {head}" + (f"（{meta}）" if meta else "") + (f"：{url}" if url else ""))
        lines.append("")
    content_text = "\n".join(lines).strip() or digest or latest
    pub = str(item.get("latest_at") or item.get("first_report_at") or "")
    return {"data": {"content": {
        "title": title,
        "nick_name": "",
        "user_name": "",
        "author": "",
        "desc": digest[:500],
        "create_time": pub.replace("T", " ")[:19],
        "ori_create_time": pub,
        "cdn_url": "",
        "content_text": content_text,
    }}}


def radar_board_detail(config: dict, url: str) -> dict | None:
    """按 url 查榜单详情；404/错误返回 None（ best-effort ）。"""
    try:
        resp = radar_request(config, RADAR_BOARD_DETAIL_PATH, params={"url": url})
    except RuntimeError as exc:
        logger.info("[Radar] board detail miss for %s: %s", url, exc)
        return None
    item = resp.get("item")
    return item if isinstance(item, dict) else None


def radar_push_board_items(config: dict, rows: list, keyword: str = "") -> bool:
    """把抓到的公众号文章回灌雷达榜单，沉淀为共享榜单数据。best-effort，失败不影响主流程。"""
    items = []
    for row in rows:
        url = (row.get("url") or "").strip()
        if not url:
            continue
        # 0 means "unknown" in this pipeline; never push zeros over real values.
        metrics = {k: v for k in METRIC_KEYS if (v := count_to_int(row.get(k))) > 0}
        keywords = list(dict.fromkeys(kw for kw in (keyword, row.get("keyword") or "") if kw))
        score = row.get("topic_value_score_raw")
        items.append({
            "title": row.get("title") or row.get("detail_title") or url,
            "url": url,
            "digest": row.get("digest") or row.get("content_desc") or "",
            "account_name": row.get("account_name") or "",
            "account_id": row.get("gh_username") or row.get("account") or "",
            "author": row.get("author") or "",
            "cover": row.get("cover") or "",
            "keywords": keywords,
            "metrics": metrics or None,
            "score": float(score) if isinstance(score, (int, float)) else None,
            "content_text": row.get("content_text") or "",
            "publish_time": row.get("publish_timestamp") or row.get("publish_time_text") or "",
        })
    if not items:
        return False
    try:
        result = radar_request(config, RADAR_BOARD_ITEMS_PATH, body={"items": items}, method="POST")
        logger.info("[Radar] pushed %d board items: %s", len(items), result)
        return True
    except RuntimeError as exc:
        logger.warning("[Radar] push board items failed: %s", exc)
        return False


def radar_board_to_search_payload(items: list, keyword: str = "") -> dict:
    """榜单条目 → 主搜索接口形状，供 article_from_search_item 归一化。"""
    out_items = [{
        "title": it.get("title") or "",
        "desc": it.get("digest") or "",
        "url": it.get("url") or "",
        "docID": it.get("id") or "",
    } for it in items if isinstance(it, dict)]
    return {"data": {"items": out_items, "radar_board": True, "keyword": keyword}}


def radar_board_row(item: dict, keyword: str = "") -> dict:
    """榜单条目 → 选题库行。带指标直接评分；指标全缺时回退榜单分，保证排序可用。"""
    metrics = item.get("metrics") if isinstance(item.get("metrics"), dict) else {}
    row = {
        "source": "radar_board",
        "keyword": keyword,
        "title": clean_text(item.get("title")),
        "digest": clean_text(item.get("digest")),
        "url": item.get("url") or "",
        "account": item.get("account_id") or "",
        "account_name": clean_text(item.get("account_name")),
        "gh_username": item.get("account_id") or "",
        "cover": item.get("cover") or "",
        "publish_time_text": (item.get("publish_time") or "").replace("T", " ")[:19],
        "publish_timestamp": item.get("publish_time") or "",
    }
    for key in METRIC_KEYS:
        row[key] = count_to_int(metrics.get(key))
    row.update(article_scores({k: row[k] for k in METRIC_KEYS}))
    if not any(row.get(k) for k in METRIC_KEYS):
        score = item.get("score")
        if isinstance(score, (int, float)) and score > 0:
            row["propagation_score_raw"] = float(score)
            row["topic_value_score_raw"] = float(score)
    return row


def radar_detail_payload(item: dict) -> dict:
    """榜单详情 → 主详情接口形状，merge_detail 直接可用。"""
    return {"data": {"content": {
        "title": item.get("title") or "",
        "nick_name": clean_text(item.get("account_name")),
        "user_name": item.get("account_id") or "",
        "author": clean_text(item.get("author")),
        "desc": clean_text(item.get("digest"))[:500],
        "create_time": (item.get("publish_time") or "").replace("T", " ")[:19],
        "ori_create_time": item.get("publish_time") or "",
        "cdn_url": item.get("cover") or "",
        "content_text": item.get("content_text") or "",
    }}}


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

