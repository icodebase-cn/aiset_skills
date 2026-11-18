#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""搜狗微信搜索通道（agent-browser 驱动真实浏览器）。

这是本技能获取公众号文章/搜索结果的**首选**通道：免费、无需付费接口、
返回真实的 mp.weixin.qq.com 原文链接。其余通道（热点雷达榜单、付费接口、
本地归档）仅在搜狗通道不可用时作为兜底。

依赖：agent-browser CLI（https://github.com/vercel-labs/agent-browser）
      以及其自带的 Chromium。缺失时先自动 `npm install --prefix` 装到技能本地
      目录（shared/.agent-browser，AGENT_BROWSER_AUTO_INSTALL=0 可关闭）；
      仍不可用时抛 SogouUnavailable，调用方应捕获后降级。

关键经验（踩坑记录，改动前务必阅读）：
1. 搜狗链接形如 https://weixin.sogou.com/link?url=<加密串>，其中 token /
   sst0 参数**几十分钟即过期**，必须尽快打开换取真实 mp.weixin.qq.com 链接；
   需要长期保存的场景应把真实链接落盘。
2. agent-browser eval 返回的是 JSON **字符串字面量**，可能需要多次 json.loads
   才能拿到真正的对象，见 _eval_json。
3. 无头模式容易触发 antispider 点选汉字验证码；有头模式（--headed）实测可绕过。
   服务器无显示环境时只能无头，遇到验证码会抛 SogouCaptchaRequired。
4. 翻页参数：第 1 页不带 page，第 2 页起带 &page=N。排序/时间范围参数
   搜狗经常静默忽略，因此**不要**依赖返回顺序做质量判断。
5. 结果条目的发布时间藏在 .s2 里的 <script>timeConvert('1712345678')</script>，
   不是可见文本，必须正则提取。
"""

from __future__ import annotations

import datetime
import html as html_lib
import json
import logging
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time
import urllib.parse

logger = logging.getLogger("sogou_wechat")
if not logger.handlers:
    logging.basicConfig(level=logging.INFO, format="%(message)s")

SOGOU_HOME = "https://weixin.sogou.com/"
SOGOU_SEARCH = "https://weixin.sogou.com/weixin"
SESSION_NAME = "aiset-sogou"
DEFAULT_TIMEOUT = 180

_MP_URL_RE = re.compile(r"https?://mp\.weixin\.qq\.com/s[/?][^\s\"'<>\\)]+")
_TIMECONVERT_RE = re.compile(r"timeConvert\(\s*'(\d+)'\s*\)")


class SogouUnavailable(RuntimeError):
    """搜狗通道不可用（agent-browser 缺失、浏览器启动失败等），调用方应降级。"""


class SogouCaptchaRequired(SogouUnavailable):
    """搜狗弹出了 antispider 点选验证码，需要人工介入或改用有头模式。"""


# --------------------------------------------------------------------------- #
# agent-browser 底层封装
# --------------------------------------------------------------------------- #

# 各平台原生二进制文件名（npm 包 bin/ 下随包分发，postinstall 下载对应平台那个）
_NATIVE_NAMES = (
    "agent-browser-win32-x64.exe",
    "agent-browser-win32-arm64.exe",
    "agent-browser-darwin-arm64",
    "agent-browser-darwin-x64",
    "agent-browser-linux-x64",
    "agent-browser-linux-arm64",
    "agent-browser-linux-musl-x64",
    "agent-browser-linux-musl-arm64",
)

# 解析结果缓存：exe 路径 + （源码安装时）配套的 node 入口脚本
_AB_EXE: str | None = None
_AB_JS: str | None = None


def _native_binary(pkg_root: pathlib.Path) -> str | None:
    """在 agent-browser npm 包目录下找当前平台的原生可执行文件。"""
    bin_dir = pkg_root / "bin"
    if not bin_dir.is_dir():
        return None
    for name in _NATIVE_NAMES:
        cand = bin_dir / name
        if cand.is_file():
            return str(cand)
    return None


def _pkg_root_from(entry: str) -> pathlib.Path | None:
    """由任意一个入口（.cmd / .js / 裸二进制）反推 npm 包根目录。"""
    try:
        p = pathlib.Path(entry).resolve()
    except OSError:
        return None
    for parent in (p.parent, *p.parents):
        if parent.name == "agent-browser" and (parent / "package.json").is_file():
            return parent
        if parent.name == "agent-browser" and (parent / "bin").is_dir():
            return parent
        nm = parent / "node_modules" / "agent-browser"
        if nm.is_dir():
            return nm
    return None


def _npm_global_root() -> str | None:
    """`npm root -g`，失败返回 None（离线 / 无 npm 环境常见）。"""
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm:
        return None
    try:
        r = subprocess.run([npm, "root", "-g"], capture_output=True, timeout=30,
                           encoding="utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    lines = [x for x in (r.stdout or "").strip().splitlines() if x.strip()]
    return lines[-1].strip() if lines else None


def _pkg_candidates() -> list[pathlib.Path]:
    """按优先级列出可能的 npm 包根目录（去重、仅保留存在的）。"""
    roots: list[pathlib.Path] = []
    seen: set[str] = set()

    def push(p: pathlib.Path | None) -> None:
        if not p:
            return
        try:
            key = str(p.resolve())
        except OSError:
            return
        if key in seen or not p.is_dir():
            return
        seen.add(key)
        roots.append(p)

    # 技能本地自动安装目录（_ensure_agent_browser 写入），优先级最高
    push(_local_prefix() / "node_modules" / "agent-browser")

    for name in ("agent-browser", "agent-browser.cmd", "agent-browser.exe", "agent-browser.js"):
        found = shutil.which(name)
        if found:
            push(_pkg_root_from(found))

    g = _npm_global_root()
    if g:
        push(pathlib.Path(g) / "agent-browser")

    for prefix in (os.environ.get("APPDATA"), os.environ.get("NPM_CONFIG_PREFIX"),
                   os.environ.get("PREFIX"), "/usr/local/lib", "/usr/lib"):
        if prefix:
            push(pathlib.Path(prefix) / "node_modules" / "agent-browser")

    return roots


# --------------------------------------------------------------------------- #
# agent-browser 自动安装（技能本地 prefix，不依赖全局权限）
# --------------------------------------------------------------------------- #
# 设计要点：
# 1. 装到 shared/.agent-browser（AGENT_BROWSER_PREFIX 可覆写），用
#    `npm install --prefix`，不碰全局 node_modules，服务器无需 root；
#    _pkg_candidates() 已把该目录列为最高优先级，装完立即可被探测到。
# 2. 每进程最多尝试一次（_INSTALL_ATTEMPTED）；失败写 .install-failed 标记，
#    冷却 1 小时，避免离线/无源环境下每次请求都锤 npm。
# 3. .install.lock 跨进程互斥：别的进程正在装时轮询等待片刻；
#     stale 锁（>15 分钟）才接管。抢锁失败本次直接降级，不抛异常。
# 4. 任何失败（无 npm / 超时 / 非零退出）只记日志并返回 False，
#    调用方照旧降级到雷达 / 付费接口，绝不影响主链路。

_INSTALL_ATTEMPTED = False
_INSTALL_COOLDOWN_SECONDS = 3600
_INSTALL_LOCK_STALE_SECONDS = 900
_INSTALL_WAIT_SECONDS = 120


def _local_prefix() -> pathlib.Path:
    """自动安装的目标 prefix（可用 AGENT_BROWSER_PREFIX 覆写）。"""
    env = (os.environ.get("AGENT_BROWSER_PREFIX") or "").strip()
    if env:
        return pathlib.Path(env)
    return pathlib.Path(__file__).resolve().parent.parent / ".agent-browser"


def _auto_install_enabled() -> bool:
    """自动安装开关（AGENT_BROWSER_AUTO_INSTALL=0/false/no/off 关闭）。"""
    return (os.environ.get("AGENT_BROWSER_AUTO_INSTALL") or "1").strip().lower() not in {
        "0", "false", "no", "off",
    }


def _ensure_agent_browser() -> bool:
    """缺失 agent-browser 时自动安装到技能本地 prefix。

    返回 True 表示本次新装成功且可执行文件已就绪；False 表示未装/装失败，
    调用方应照旧降级。
    """
    global _INSTALL_ATTEMPTED
    if _INSTALL_ATTEMPTED or not _auto_install_enabled():
        return False
    _INSTALL_ATTEMPTED = True

    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm:
        logger.info("[sogou] agent-browser missing and npm not found, skip auto-install")
        return False

    prefix = _local_prefix()
    pkg = prefix / "node_modules" / "agent-browser"
    lock = prefix / ".install.lock"
    failed = prefix / ".install-failed"

    def _installed() -> bool:
        return bool(_native_binary(pkg)) or (pkg / "bin" / "agent-browser.js").is_file()

    # 失败冷却：离线/无源时 1 小时内不重复安装
    if failed.is_file():
        age = time.time() - failed.stat().st_mtime
        if age < _INSTALL_COOLDOWN_SECONDS:
            logger.info("[sogou] agent-browser auto-install in cooldown (%.0fs ago), skip", age)
            return False

    # 别的进程正在安装：轮询等待结果，不并行叠 npm install
    if lock.is_file():
        age = time.time() - lock.stat().st_mtime
        if age < _INSTALL_LOCK_STALE_SECONDS:
            logger.info("[sogou] another process is installing agent-browser, waiting up to %ds", _INSTALL_WAIT_SECONDS)
            deadline = time.time() + _INSTALL_WAIT_SECONDS
            while time.time() < deadline:
                if _installed() or not lock.is_file():
                    return _installed()
                time.sleep(3)
            return _installed()
        logger.info("[sogou] stale install lock (%.0fs), taking over", age)
        try:
            lock.unlink()
        except OSError:
            pass

    try:
        prefix.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.close(fd)
    except FileExistsError:
        logger.info("[sogou] agent-browser install lock contended, skip this run")
        return False
    except OSError as exc:
        logger.info("[sogou] cannot create install dir/lock under %s: %s", prefix, exc)
        return False

    timeout = 600
    raw_timeout = (os.environ.get("AGENT_BROWSER_INSTALL_TIMEOUT") or "").strip()
    if raw_timeout.isdigit():
        timeout = max(60, int(raw_timeout))
    cmd = [npm, "install", "--prefix", str(prefix), "--no-fund", "--no-audit",
           "--loglevel=error", "agent-browser"]
    logger.info("[sogou] auto-installing agent-browser into %s (timeout=%ds)", prefix, timeout)
    install_ok = False
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=timeout,
                                encoding="utf-8", errors="replace")
        if result.returncode == 0 and _installed():
            install_ok = True
            logger.info("[sogou] agent-browser auto-install succeeded: %s", pkg)
        else:
            detail = ((result.stderr or result.stdout) or "").strip()[:500]
            logger.info("[sogou] agent-browser auto-install failed (exit=%s): %s", result.returncode, detail)
    except (OSError, subprocess.SubprocessError) as exc:
        logger.info("[sogou] agent-browser auto-install error: %s", exc)
    finally:
        try:
            lock.unlink()
        except OSError:
            pass

    if install_ok:
        try:
            failed.unlink(missing_ok=True)
        except OSError:
            pass
        return True
    try:
        failed.write_text(datetime.datetime.now().isoformat(), encoding="utf-8")
    except OSError:
        pass
    return False


def _detect_agent_browser() -> str | None:
    """扫描已存在的安装位置（env 指定 / PATH / npm 全局 / 本地 prefix）。"""
    global _AB_EXE, _AB_JS
    if _AB_EXE:
        return _AB_EXE

    env = (os.environ.get("AGENT_BROWSER_BIN") or "").strip()
    if env:
        # 直接给了可执行文件
        if pathlib.Path(env).is_file():
            _AB_EXE, _AB_JS = env, None
            return _AB_EXE
        # 给的是包根目录，或者是 PATH 上的名字
        found = shutil.which(env)
        root = _pkg_root_from(found or env) or pathlib.Path(env)
        native = _native_binary(root)
        if native:
            _AB_EXE, _AB_JS = native, None
            return _AB_EXE

    for root in _pkg_candidates():
        native = _native_binary(root)
        if native:
            _AB_EXE, _AB_JS = native, None
            logger.info("[sogou] agent-browser native binary: %s", native)
            return _AB_EXE
        js = root / "bin" / "agent-browser.js"
        if js.is_file():
            node = shutil.which("node.exe") or shutil.which("node")
            if node:
                _AB_EXE, _AB_JS = node, str(js)
                logger.info("[sogou] agent-browser via node: %s %s", node, js)
                return _AB_EXE

    # 最后兜底：PATH 上的原生 agent-browser（Linux/macOS 通常是真二进制，无 cmd 问题）
    fallback = shutil.which("agent-browser")
    _AB_EXE, _AB_JS = fallback, None
    return _AB_EXE


def agent_browser_path() -> str | None:
    """定位 agent-browser 可执行文件，返回可直接 spawn 的路径。

    **务必绕开 Windows 的 .CMD 包装器**：npm 全局安装的 `agent-browser.cmd` 会经
    cmd.exe 执行，搜索 URL 里的 `&`（如 `type=2&ie=utf8`）被当成命令分隔符截断，
    报 `'ie' 不是内部或外部命令`；`%E5%` 之类的 URL 编码也有被 cmd 变量展开的风险。
    因此这里优先返回 bin/ 下当前平台的原生二进制，直接 CreateProcess spawn；
    源码安装（无预编译二进制）时退回 node + bin/agent-browser.js。

    可用 AGENT_BROWSER_BIN 强制指定（支持可执行文件或包根目录）。
    探测不到时自动安装一次到技能本地 prefix（见 _ensure_agent_browser），
    AGENT_BROWSER_AUTO_INSTALL=0 可关闭。
    """
    exe = _detect_agent_browser()
    if exe is None and _ensure_agent_browser():
        exe = _detect_agent_browser()
    return exe


def available() -> bool:
    """搜狗通道是否可用（只检查 CLI 存在性，不启动浏览器）。"""
    return agent_browser_path() is not None


def _ab(args: list[str], timeout: int = DEFAULT_TIMEOUT) -> str:
    """执行一条 agent-browser 命令，返回 stdout。失败抛 SogouUnavailable。"""
    exe = agent_browser_path()
    if not exe:
        raise SogouUnavailable(
            "agent-browser CLI not found on PATH; install it or set AGENT_BROWSER_BIN"
        )
    cmd = [exe]
    if _AB_JS and exe.lower().endswith(("node", "node.exe")):
        cmd.append(_AB_JS)
    cmd += args
    logger.debug("[sogou] $ %s", " ".join(cmd))
    env = dict(os.environ)
    # agent-browser 输出 UTF-8（含 ✓ 等符号）；Windows 默认 locale 是 GBK，
    # 不显式指定编码会在 subprocess 读取线程里抛 UnicodeDecodeError 并连带
    # 把 returncode 弄成非 0，误判为命令失败。
    env.setdefault("PYTHONIOENCODING", "utf-8")
    try:
        result = subprocess.run(
            cmd, capture_output=True, timeout=timeout,
            encoding="utf-8", errors="replace", env=env,
        )
    except subprocess.TimeoutExpired as exc:
        raise SogouUnavailable(f"agent-browser timed out after {timeout}s: {' '.join(args[:2])}") from exc
    except OSError as exc:
        raise SogouUnavailable(f"agent-browser failed to start: {exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()[:500]
        raise SogouUnavailable(f"agent-browser {' '.join(args[:1])} exited {result.returncode}: {detail}")
    return result.stdout


def _headed_flags() -> list[str]:
    """是否需要显示浏览器窗口（有头模式可显著降低验证码概率）。"""
    if os.environ.get("AGENT_BROWSER_HEADED", "").strip() in {"1", "true", "True", "yes"}:
        return ["--headed"]
    return []


def _open(url: str, timeout: int = DEFAULT_TIMEOUT) -> None:
    _ab(["open", url, "--session", SESSION_NAME] + _headed_flags(), timeout=timeout)


def _eval(js: str, timeout: int = DEFAULT_TIMEOUT) -> str:
    return _ab(["eval", js, "--session", SESSION_NAME, "--json"], timeout=timeout).strip()


def _unwrap_json_envelope(node):
    """剥掉 agent-browser `--json` 的输出信封。

    信封形状（实测 0.27.0）::

        {"success": true,
         "data": {"origin": "<url>", "result": "<被 JSON 字符串化过的结果>"},
         "error": null}

    注意 `data.result` 本身**又是一个 JSON 字符串**，需要再 loads 一次。
    这是本通道最容易踩的坑：直接把最外层 dict 当业务数据用，会得到
    `{"success":..., "data":...}`，所有 `.get("items")` 全部落空（表现为
    「搜索成功但 0 条结果」）。

    返回：解开一层后的对象；若不是信封则原样返回（用 `is` 判断有没有变化）。
    """
    if not isinstance(node, dict):
        return node
    if "success" not in node or "data" not in node:
        return node
    if not node.get("success"):
        err = node.get("error") or "unknown error"
        raise SogouUnavailable(f"agent-browser eval returned failure: {str(err)[:300]}")
    inner = node.get("data")
    if isinstance(inner, dict):
        for key in ("result", "value", "data"):
            if key in inner:
                return inner[key]
        return inner
    return inner


def _eval_json(js: str, timeout: int = DEFAULT_TIMEOUT):
    """eval 一段返回 JSON 的 JS，并逐层解开 agent-browser 的多重字符串编码。

    循环处理三种形态：JSON 字符串 → loads；信封 dict → unwrap；普通 dict/list → 返回。
    """
    raw = _eval(js, timeout=timeout)
    node: object = raw
    for _ in range(8):
        if isinstance(node, str):
            try:
                node = json.loads(node)
            except json.JSONDecodeError as exc:
                raise SogouUnavailable(
                    f"cannot decode agent-browser eval output: {raw[:300]}"
                ) from exc
            continue
        unwrapped = _unwrap_json_envelope(node)
        if unwrapped is node:
            return node
        node = unwrapped
    raise SogouUnavailable(
        f"cannot decode agent-browser eval output (too many layers): {raw[:300]}"
    )


def close() -> None:
    """关闭专用浏览器会话（best-effort，不抛异常）。"""
    try:
        _ab(["close", "--session", SESSION_NAME], timeout=30)
    except (SogouUnavailable, Exception):  # noqa: BLE001
        pass


# --------------------------------------------------------------------------- #
# 反爬 / 页面状态检测
# --------------------------------------------------------------------------- #

def _assert_not_captcha() -> None:
    """当前页面若是 antispider 验证码页，抛 SogouCaptchaRequired。"""
    try:
        info = _eval_json("JSON.stringify({href: location.href, title: document.title})")
    except SogouUnavailable:
        return
    href = str(info.get("href") or "")
    title = str(info.get("title") or "")
    if "antispider" in href or "antispider" in title or "验证码" in title:
        raise SogouCaptchaRequired(
            f"搜狗触发了 antispider 点选验证码（{href[:120]}）；"
            f"可设置环境变量 AGENT_BROWSER_HEADED=1 用有头浏览器重试，或稍后再试"
        )


# --------------------------------------------------------------------------- #
# 搜索结果抓取
# --------------------------------------------------------------------------- #

# 一次性抓完当前页所有条目。选择器按"新版 → 旧版"顺序兜底，
# 任一版式变化都尽量不至于返回空结果。
_EXTRACT_JS = r"""
(function(){
  function clean(s){ return (s||'').replace(/\s+/g,' ').trim(); }
  function pick(li){
    var a = li.querySelector('h3 a') || li.querySelector('.txt-box h3 a') || li.querySelector('a[href*="/link?url="]');
    if(!a) return null;
    var title = clean(a.innerText) || clean(a.textContent);
    var href = a.getAttribute('href') || '';
    if(href.indexOf('http') !== 0) href = location.origin + href;
    var acc = li.querySelector('.account') || li.querySelector('.s-p a') || li.querySelector('.all-time-y2');
    var account = acc ? clean(acc.innerText) : '';
    var gh = '';
    if(acc){ var h = acc.getAttribute('href')||''; var m = h.match(/openid=([^&]+)/); if(m) gh = decodeURIComponent(m[1]); }
    var s = li.querySelector('.txt-info') || li.querySelector('p.txt-info');
    var summary = s ? clean(s.innerText) : '';
    var ts = 0;
    var scripts = li.querySelectorAll('script');
    for(var i=0;i<scripts.length;i++){
      var m2 = scripts[i].textContent.match(/timeConvert\(\s*'(\d+)'\s*\)/);
      if(m2){ ts = parseInt(m2[1],10); break; }
    }
    if(!ts){
      var t = li.querySelector('.s2') || li.querySelector('.s-p');
      if(t){ var m3 = clean(t.innerText).match(/(\d{4})[-\/年](\d{1,2})[-\/月](\d{1,2})/);
             if(m3){ ts = Math.floor(new Date(+m3[1], +m3[2]-1, +m3[3]).getTime()/1000); } }
    }
    var img = li.querySelector('img');
    return {title:title, href:href, account:account, gh_username:gh, summary:summary, ts:ts,
            cover: img ? (img.getAttribute('src')||'') : ''};
  }
  var out = [];
  var nodes = document.querySelectorAll('li[id^=sogou_vr], .news-list li, ul.news-list > li');
  for(var i=0;i<nodes.length;i++){
    var it = pick(nodes[i]);
    if(it && it.title) out.push(it);
  }
  var total = '';
  var pb = document.querySelector('#pagebar_container');
  if(pb){ var tm = clean(pb.innerText).match(/([\d,]+)\s*条/); if(tm) total = tm[1]; }
  var hasMore = !!(document.querySelector('#sogou_next') || document.querySelector('a#sogou_next'));
  return JSON.stringify({count: out.length, total: total, hasMore: hasMore,
                         href: location.href, items: out});
})()
"""


def _clean_title(text: str) -> str:
    """清掉搜狗标题里的 HTML 注释残留与高亮标签。"""
    text = re.sub(r"<!--.*?-->", "", text or "", flags=re.S)
    text = re.sub(r"</?em>", "", text)
    text = html_lib.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _link_fingerprint(href: str) -> str:
    """搜狗 /link?url= 加密串去重指纹：剥掉易变的 token/sst0/page/dr。"""
    h = href or ""
    for param in ("token", "sst0", "dr", "page", "sut", "lkt"):
        h = re.sub(r"[&?]%s=[^&]*" % param, "", h)
    return h


def _build_search_url(keyword: str, page: int, sort: str, publish_time: str) -> str:
    params = {
        "type": "2",           # 2=搜文章，1=搜公众号
        "ie": "utf8",
        "s_from": "input",
        "_sug_": "n",
        "_sug_type_": "",
        "query": keyword,
    }
    # 时间范围（搜狗 tsn：1=一天内 2=一周内 3=一月内 4=一年内）
    tsn_map = {"day": "1", "week": "2", "month": "3", "half_year": "4", "year": "4"}
    tsn = tsn_map.get(str(publish_time or "").lower())
    if tsn:
        params["tsn"] = tsn
    # 按时间排序：搜狗用 s_from=input + tsn/interation 组合，
    # 实测最稳的是直接带 sort 参数无效，故仅在 latest 时加 tsn=1 收窄时间。
    if str(sort or "").lower() in {"latest", "1", "time"} and "tsn" not in params:
        params["tsn"] = "1"
    if page and page > 1:
        params["page"] = str(page)
    return SOGOU_SEARCH + "?" + urllib.parse.urlencode(params)


def _ts_to_text(ts) -> str:
    try:
        ts = int(ts or 0)
    except (TypeError, ValueError):
        return ""
    if ts <= 0:
        return ""
    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


def search_articles(keyword: str, pages: int = 1, sort: str = "default",
                    publish_time: str = "all", timeout: int = DEFAULT_TIMEOUT,
                    settle: float = 2.5, search_type: int = 2) -> list[dict]:
    """搜狗微信搜索，返回归一化条目列表。

    每条包含：title / url(搜狗跳转链) / desc / account_name / gh_username /
              publish_timestamp / publish_time_text / cover / page。
    url 是搜狗的临时跳转链接，需要真实原文链接时调用 resolve_real_url()。
    """
    if not available():
        raise SogouUnavailable("agent-browser CLI not found")
    keyword = (keyword or "").strip()
    if not keyword:
        raise ValueError("keyword is required")

    pages = max(1, min(int(pages or 1), 10))   # 搜狗免费最多约 10 页
    collected: list[dict] = []
    seen: set[str] = set()

    for page in range(1, pages + 1):
        url = _build_search_url(keyword, page, sort, publish_time)
        if search_type == 1:
            url = url.replace("type=2", "type=1")
        logger.info("[sogou] searching page %d: %s", page, keyword)
        _open(url, timeout=timeout)
        time.sleep(settle)
        _assert_not_captcha()

        try:
            data = _eval_json(_EXTRACT_JS, timeout=timeout)
        except SogouUnavailable as exc:
            logger.warning("[sogou] page %d extract failed: %s", page, exc)
            data = None

        items = (data or {}).get("items") or []
        if not items and page == 1:
            # 首页空结果：可能是页面尚未渲染完，重试一次
            time.sleep(settle + 2)
            _assert_not_captcha()
            try:
                data = _eval_json(_EXTRACT_JS, timeout=timeout)
                items = (data or {}).get("items") or []
            except SogouUnavailable:
                items = []

        got = 0
        for it in items:
            if not isinstance(it, dict):
                continue
            href = it.get("href") or ""
            if not href:
                continue
            fp = _link_fingerprint(href)
            if fp in seen:
                continue
            seen.add(fp)
            collected.append({
                "title": _clean_title(it.get("title")),
                "url": href,
                "desc": _clean_title(it.get("summary")),
                "account_name": _clean_title(it.get("account")),
                "gh_username": it.get("gh_username") or "",
                "cover": it.get("cover") or "",
                "publish_timestamp": int(it.get("ts") or 0),
                "publish_time_text": _ts_to_text(it.get("ts")),
                "page": page,
                "source": "sogou_wechat",
            })
            got += 1
        logger.info("[sogou] page %d -> %d new items (%d total)", page, got, len(collected))

        if got == 0 or not (data or {}).get("hasMore"):
            break
        time.sleep(settle)

    return collected


def search_accounts(keyword: str, pages: int = 1, timeout: int = DEFAULT_TIMEOUT) -> list[dict]:
    """搜狗「搜公众号」(type=1)，返回公众号条目（名称/微信号/简介/头像）。"""
    if not available():
        raise SogouUnavailable("agent-browser CLI not found")
    js = r"""
(function(){
  function clean(s){ return (s||'').replace(/\s+/g,' ').trim(); }
  var out=[];
  var nodes=document.querySelectorAll('.gzh-box2, li[id^=sogou_vr], .news-list li');
  for(var i=0;i<nodes.length;i++){
    var li=nodes[i];
    var a=li.querySelector('h3 a')||li.querySelector('a[href*="/weixin?"]')||li.querySelector('p.tit a');
    if(!a) continue;
    var href=a.getAttribute('href')||'';
    if(href.indexOf('http')!==0) href=location.origin+href;
    var wxid='';
    var wxEl=li.querySelector('label[name=em_weixinhao]')||li.querySelector('.info label');
    if(wxEl) wxid=clean(wxEl.innerText).replace(/^微信号[:：]\s*/,'');
    var d=li.querySelector('.txt-info')||li.querySelector('p.txt-info');
    out.push({title:clean(a.innerText), href:href, weixin_id:wxid,
              desc:d?clean(d.innerText):'',
              cover:(li.querySelector('img')||{}).src||''});
  }
  return JSON.stringify({count:out.length, items:out});
})()
"""
    rows: list[dict] = []
    seen: set[str] = set()
    for page in range(1, max(1, min(int(pages or 1), 10)) + 1):
        params = {
            "type": "1", "ie": "utf8", "s_from": "input",
            "_sug_": "n", "_sug_type_": "", "query": keyword,
        }
        if page > 1:
            params["page"] = str(page)
        _open(SOGOU_SEARCH + "?" + urllib.parse.urlencode(params), timeout=timeout)
        time.sleep(2.5)
        _assert_not_captcha()
        try:
            data = _eval_json(js, timeout=timeout)
        except SogouUnavailable:
            data = None
        items = (data or {}).get("items") or []
        new = 0
        for it in items:
            href = it.get("href") or ""
            fp = _link_fingerprint(href)
            if not href or fp in seen:
                continue
            seen.add(fp)
            rows.append({
                "account_name": _clean_title(it.get("title")),
                "weixin_id": it.get("weixin_id") or "",
                "desc": _clean_title(it.get("desc")),
                "cover": it.get("cover") or "",
                "url": href,
                "source": "sogou_wechat",
            })
            new += 1
        if new == 0:
            break
        time.sleep(2.0)
    return rows


def sogou_search_payload(items: list[dict], keyword: str = "") -> dict:
    """搜狗条目 → 主搜索接口形状，供 article_from_search_item 直接归一化。"""
    out = [{
        "title": it.get("title") or "",
        "desc": it.get("desc") or "",
        "url": it.get("url") or "",
        "docID": "",
        "account_name": it.get("account_name") or "",
        "gh_username": it.get("gh_username") or "",
        "publish_time_text": it.get("publish_time_text") or "",
        "publish_timestamp": it.get("publish_timestamp") or 0,
        "cover": it.get("cover") or "",
    } for it in items if isinstance(it, dict)]
    return {"data": {"items": out, "sogou_wechat": True, "keyword": keyword}}


# --------------------------------------------------------------------------- #
# 搜狗跳转链 → 真实 mp.weixin.qq.com 链接
# --------------------------------------------------------------------------- #

def resolve_real_url(sogou_href: str, timeout: int = DEFAULT_TIMEOUT, settle: float = 3.0) -> str:
    """打开搜狗 /link?url= 跳转页，取出真实的 mp.weixin.qq.com 原文链接。

    搜狗跳转链的 token 有效期很短，拿到后应立即调用本函数或直接落盘真实链接。
    """
    if not sogou_href:
        return ""
    if "mp.weixin.qq.com" in sogou_href:
        return sogou_href
    if not available():
        raise SogouUnavailable("agent-browser CLI not found")

    _open(sogou_href, timeout=timeout)
    time.sleep(settle)
    _assert_not_captcha()

    js = r"""
(function(){
  var href = location.href || '';
  var found = '';
  var m = href.match(/https?:\/\/mp\.weixin\.qq\.com\/s[\/?][^\s"'<>\\)]+/);
  if(m) found = m[0];
  if(!found){
    var text = document.documentElement ? (document.documentElement.outerHTML||'') : '';
    var mm = text.match(/https?:\\?\/\\?\/mp\.weixin\.qq\.com\\?\/s[\\\/?][^\s"'<>\\)]+/);
    if(mm) found = mm[0].replace(/\\\//g,'/');
  }
  return JSON.stringify({href: href, found: found});
})()
"""
    try:
        info = _eval_json(js, timeout=timeout)
    except SogouUnavailable:
        info = {}
    real = (info or {}).get("found") or ""
    if not real:
        cur = (info or {}).get("href") or ""
        if "mp.weixin.qq.com" in cur:
            real = cur
    if not real:
        # 最后兜底：再等一次重定向
        time.sleep(settle)
        try:
            cur = _eval_json("JSON.stringify({href: location.href})", timeout=timeout).get("href") or ""
        except SogouUnavailable:
            cur = ""
        m = _MP_URL_RE.search(cur or "")
        real = m.group(0) if m else ""
    return real.strip()


# --------------------------------------------------------------------------- #
# 文章正文抓取
# --------------------------------------------------------------------------- #

# 从 mp.weixin.qq.com 文章页提取标题/公众号/发布时间/正文。
# 正文优先取 #js_content 的结构化文本（保留段落与图片占位），失败再退到 innerText。
_ARTICLE_JS = r"""
(function(){
  function clean(s){ return (s||'').replace(/\r/g,'').replace(/[ \t]+/g,' ').trim(); }
  function q(sel){ var e=document.querySelector(sel); return e?clean(e.innerText):''; }
  var title = q('#activity-name') || q('h1.rich_media_title') || q('h1') || clean(document.title);
  var account = q('#js_name') || q('.rich_media_meta_nickname') || q('#profileBt a');
  var author = q('#js_author_name') || q('.rich_media_meta_text');
  var pubTime = q('#publish_time') || q('em#publish_time') || q('.rich_media_meta_text');

  var body = document.querySelector('#js_content') || document.querySelector('.rich_media_content');
  var text = '';
  var html = '';
  if(body){
    html = body.innerHTML || '';
    // 按块级元素切段，保留阅读节奏；图片用 [图片] 占位，避免正文被压成一坨
    var blocks = body.querySelectorAll('p, section, h1, h2, h3, h4, li, blockquote, pre, img, figure');
    var lines = [];
    for(var i=0;i<blocks.length;i++){
      var el = blocks[i];
      var tag = (el.tagName||'').toLowerCase();
      if(tag === 'img'){
        var src = el.getAttribute('data-src') || el.getAttribute('src') || '';
        if(src) lines.push('[图片] ' + src);
        continue;
      }
      if(tag === 'figure'){ continue; }
      var t = clean(el.innerText);
      if(!t) continue;
      if(/^h[1-4]$/.test(tag)) lines.push('## ' + t);
      else if(tag === 'li') lines.push('- ' + t);
      else if(tag === 'blockquote') lines.push('> ' + t);
      else lines.push(t);
    }
    // 去重：section 会包含其子 p 的文本，按顺序保留首次出现的行
    var seen = {};
    var dedup = [];
    for(var j=0;j<lines.length;j++){
      var key = lines[j];
      if(seen[key]) continue;
      seen[key] = 1;
      dedup.push(key);
    }
    text = dedup.join('\n\n');
    if(clean(text).length < 40) text = clean(body.innerText);
  }
  if(!text){
    text = clean(document.body ? document.body.innerText : '');
  }

  var imgs = [];
  if(body){
    var ie = body.querySelectorAll('img');
    for(var k=0;k<ie.length && imgs.length<30;k++){
      var s = ie[k].getAttribute('data-src') || ie[k].getAttribute('src') || '';
      if(s) imgs.push(s);
    }
  }
  var cover = '';
  var ce = document.querySelector('meta[property="og:image"]');
  if(ce) cover = ce.getAttribute('content') || '';

  return JSON.stringify({
    url: location.href, title: title, account: account, author: author,
    publish_time: pubTime, content_text: text, images: imgs, cover: cover,
    body_len: text.length, html_len: html.length
  });
})()
"""


def fetch_article_page(url: str, timeout: int = DEFAULT_TIMEOUT, settle: float = 3.0) -> dict:
    """打开 mp.weixin.qq.com 文章页并提取正文，返回原始字段字典。"""
    if not available():
        raise SogouUnavailable("agent-browser CLI not found")
    if not url:
        raise ValueError("url is required")
    _open(url, timeout=timeout)
    time.sleep(settle)
    _assert_not_captcha()
    try:
        info = _eval_json(_ARTICLE_JS, timeout=timeout)
    except SogouUnavailable as exc:
        raise SogouUnavailable(f"failed to extract article body from {url}: {exc}") from exc
    if not isinstance(info, dict):
        raise SogouUnavailable(f"unexpected article payload for {url}")

    # 微信对无效/被删链接会渲染"参数错误""内容已被发布者删除"等提示页
    body = (info.get("content_text") or "").strip()
    joined = body + (info.get("title") or "")
    for marker in ("参数错误", "该内容已被发布者删除", "此内容因违规无法查看", "链接已失效", "页面不存在"):
        if marker in joined and len(body) < 200:
            raise SogouUnavailable(f"article page rejected ({marker}): {url}")
    if len(body) < 20:
        raise SogouUnavailable(f"article body too short ({len(body)} chars) for {url}")
    info["url"] = url
    return info


def fetch_article_detail(url: str, timeout: int = DEFAULT_TIMEOUT) -> dict:
    """文章正文 → 主详情接口形状（与 radar_detail_payload / archive 兜底一致）。"""
    info = fetch_article_page(url, timeout=timeout)
    desc = ""
    text = info.get("content_text") or ""
    if text:
        desc = re.sub(r"\[图片\]\s*\S+", "", text)
        desc = re.sub(r"\s+", " ", desc).strip()[:500]
    return {"data": {"content": {
        "title": info.get("title") or "",
        "nick_name": info.get("account") or "",
        "user_name": info.get("account") or "",
        "author": info.get("author") or "",
        "desc": desc,
        "create_time": info.get("publish_time") or "",
        "ori_create_time": info.get("publish_time") or "",
        "cdn_url": info.get("cover") or "",
        "content_text": text,
        "content_images": info.get("images") or [],
        "source_url": url,
        "fetch_channel": "sogou_agent_browser",
    }}}


def find_article_by_title(title: str, limit: int = 8, timeout: int = DEFAULT_TIMEOUT,
                          resolve: bool = True) -> tuple[str, list[dict]]:
    """按标题搜索并返回 (最匹配的真实链接, 候选列表)。

    匹配策略：完全一致 > 去标点后一致 > 包含关系 > 首条。
    resolve=True 时会把命中条目的搜狗跳转链换成真实 mp.weixin.qq.com 链接。
    """
    title = (title or "").strip()
    if not title:
        raise ValueError("title is required")
    items = search_articles(title, pages=1, timeout=timeout)
    if not items:
        raise SogouUnavailable(f"sogou found no article for title {title!r}")

    def norm(s: str) -> str:
        s = re.sub(r"[\s，。！？、：；\"'“”‘’（）《》【】!?,.:;()\[\]<>|-]+", "", s or "")
        return s.lower()

    want = norm(title)
    ranked = sorted(items[:max(limit, 3)], key=lambda it: (
        0 if norm(it.get("title")) == want else
        1 if want and (want in norm(it.get("title")) or norm(it.get("title")) in want) else 2,
    ))
    best = ranked[0]
    real = best.get("url") or ""
    if resolve and real and "mp.weixin.qq.com" not in real:
        try:
            resolved = resolve_real_url(real, timeout=timeout)
            if resolved:
                best["real_url"] = resolved
                real = resolved
        except (SogouUnavailable, Exception) as exc:  # noqa: BLE001
            logger.warning("[sogou] resolve real url failed: %s", exc)
    return real, items


# --------------------------------------------------------------------------- #
# CLI（便于单独验证本通道，也被 main.py 的 wechat-sogou-search 子技能调用）
# --------------------------------------------------------------------------- #

def _cli(argv: list[str]) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Sogou WeChat channel via agent-browser")
    parser.add_argument("--keyword", help="搜索关键词")
    parser.add_argument("--title", help="按文章标题定位真实原文链接")
    parser.add_argument("--url", help="抓取指定 mp.weixin.qq.com / 搜狗跳转链的正文")
    parser.add_argument("--pages", type=int, default=1)
    parser.add_argument("--sort", default="default")
    parser.add_argument("--publish-time", default="all")
    parser.add_argument("--search-accounts", action="store_true", help="搜公众号而非文章")
    parser.add_argument("--no-resolve", action="store_true", help="不把搜狗跳转链换成真实链接")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    parser.add_argument("--raw", action="store_true", help="输出紧凑 JSON")
    parser.add_argument("--keep-open", action="store_true", help="结束后不关闭浏览器会话")
    args = parser.parse_args(argv)

    if not available():
        print("SOGOU_UNAVAILABLE: agent-browser CLI not found on PATH", file=sys.stderr)
        return 2

    exit_code = 0
    try:
        if args.url:
            target = args.url
            if "mp.weixin.qq.com" not in target and not args.no_resolve:
                target = resolve_real_url(target, timeout=args.timeout) or target
            payload = fetch_article_detail(target, timeout=args.timeout)
        elif args.title:
            real, items = find_article_by_title(args.title, timeout=args.timeout,
                                                resolve=not args.no_resolve)
            payload = {"data": {"url": real, "matched_title": args.title,
                                "candidates": items, "source": "sogou_wechat"}}
        elif args.keyword:
            if args.search_accounts:
                rows = search_accounts(args.keyword, pages=args.pages, timeout=args.timeout)
                payload = {"data": {"items": rows, "keyword": args.keyword,
                                    "business_type": "account", "source": "sogou_wechat"}}
            else:
                items = search_articles(args.keyword, pages=args.pages, sort=args.sort,
                                        publish_time=args.publish_time, timeout=args.timeout)
                payload = sogou_search_payload(items, args.keyword)
        else:
            parser.error("one of --keyword / --title / --url is required")
            return 1
        print(json.dumps(payload, ensure_ascii=False, separators=(",", ":") if args.raw else None, indent=None if args.raw else 2))
    except SogouCaptchaRequired as exc:
        print(f"SOGOU_CAPTCHA_REQUIRED: {exc}", file=sys.stderr)
        exit_code = 3
    except SogouUnavailable as exc:
        print(f"SOGOU_UNAVAILABLE: {exc}", file=sys.stderr)
        exit_code = 2
    finally:
        if not args.keep_open:
            close()
    return exit_code


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
