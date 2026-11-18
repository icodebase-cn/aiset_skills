#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
aiset-wechat-mp skill entry point.

The aiset-wechat-mp suite shares helper scripts under shared/scripts. This
dispatcher selects the correct script based on the --sub-skill argument and
forwards all remaining arguments to it.
"""

import os
import re
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(SCRIPT_DIR)
SHARED_SCRIPTS = os.path.join(SKILL_ROOT, "shared", "scripts")

SCRIPT_MAP = {
    "wechat-topic-library": "build_topic_library.py",
    "wechat-search": "fetch_search.py",
    "wechat-account-articles": "fetch_account_articles.py",
    "wechat-article-detail": "fetch_article_detail.py",
    "wechat-article-stats": "fetch_article_stats.py",
    "wechat-article-comments": "fetch_article_comments.py",
    "wechat-comment-replies": "fetch_comment_replies.py",
    "wechat-sogou-search": "sogou_wechat.py",
}

DEFAULT_SUB_SKILL = "wechat-topic-library"

# Auto-route bare WeChat article URLs to article-detail even if the LLM forgets --sub-skill.
_MP_WECHAT_URL_RE = re.compile(r"https?://mp\.weixin\.qq\.com/s/[A-Za-z0-9_\-]+")

# Heuristic to detect a full article title mistakenly passed as --keyword.
_TITLE_PUNCTUATION_RE = re.compile(r"[，。！？、：；\"\"''（）《》【】]")


def _args_contain_url(args: list[str]) -> bool:
    """Return True if args include --url or a bare mp.weixin.qq.com URL."""
    for arg in args:
        if arg == "--url" or arg.startswith("--url="):
            return True
        if _MP_WECHAT_URL_RE.search(arg):
            return True
    return False


def _extract_url_from_args(args: list[str]) -> str | None:
    """Extract the first WeChat article URL from args, if present."""
    for arg in args:
        if arg.startswith("--url="):
            return arg.split("=", 1)[1]
    for i, arg in enumerate(args):
        if arg == "--url" and i + 1 < len(args):
            return args[i + 1]
    for arg in args:
        match = _MP_WECHAT_URL_RE.search(arg)
        if match:
            return match.group(0)
    return None


def _extract_keyword_value(args: list[str]) -> str | None:
    """Extract the value of --keyword (either --keyword VALUE or --keyword=VALUE)."""
    for i, arg in enumerate(args):
        if arg == "--keyword" and i + 1 < len(args):
            return args[i + 1]
        if arg.startswith("--keyword="):
            return arg.split("=", 1)[1]
    return None


def _looks_like_title(text: str) -> bool:
    """Return True if text looks like a full article title rather than a keyword."""
    if not text:
        return False
    # Long phrases with Chinese punctuation are almost always titles, not keywords.
    if len(text) >= 15 and _TITLE_PUNCTUATION_RE.search(text):
        return True
    # Very long single phrase without punctuation is also likely a title.
    if len(text) >= 30:
        return True
    return False


def parse_sub_skill(args: list[str]) -> tuple[str, list[str]]:
    """Extract --sub-skill and return (sub_skill, remaining_args)."""
    sub_skill = None
    remaining = []
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--sub-skill":
            if i + 1 >= len(args):
                print("Error: --sub-skill requires a value", file=sys.stderr)
                sys.exit(1)
            sub_skill = args[i + 1]
            i += 2
        elif arg.startswith("--sub-skill="):
            sub_skill = arg.split("=", 1)[1]
            i += 1
        else:
            remaining.append(arg)
            i += 1
    # Safety net: if a WeChat URL is present but the LLM routed to search/topic-library,
    # override to article-detail. This avoids unnecessary paid searches when the user only
    # wants to read a specific article.
    if _args_contain_url(args):
        url = _extract_url_from_args(args)
        if sub_skill in (None, "wechat-topic-library", "wechat-search") and url:
            print(f"[SkillRouter] URL detected; overriding sub-skill to wechat-article-detail ({url})", file=sys.stderr)
            # Rebuild args for article-detail: keep only --save/--raw and add --url.
            clean_args = ["--url", url]
            for flag in ("--save", "--raw", "--raw-response", "--write-to-llm-wiki"):
                if flag in remaining:
                    clean_args.append(flag)
            return "wechat-article-detail", clean_args

    # Safety net 2: if the LLM passed a title-like phrase as --keyword, route to
    # article-detail with --title instead of generating a topic library.
    if sub_skill in (None, "wechat-topic-library"):
        keyword = _extract_keyword_value(args)
        if keyword and _looks_like_title(keyword):
            print(f"[SkillRouter] title-like --keyword detected; overriding to wechat-article-detail --title ({keyword[:60]}...)", file=sys.stderr)
            clean_args = ["--title", keyword]
            for flag in ("--save", "--raw", "--raw-response", "--write-to-llm-wiki"):
                if flag in remaining:
                    clean_args.append(flag)
            return "wechat-article-detail", clean_args

    return sub_skill or DEFAULT_SUB_SKILL, remaining


def main() -> int:
    raw_args = sys.argv[1:]
    sub_skill, target_args = parse_sub_skill(raw_args)

    script_name = SCRIPT_MAP.get(sub_skill)
    if not script_name:
        print(f"Error: unknown sub-skill '{sub_skill}'", file=sys.stderr)
        print(f"Supported: {', '.join(SCRIPT_MAP.keys())}", file=sys.stderr)
        return 1

    script_path = os.path.join(SHARED_SCRIPTS, script_name)
    if not os.path.exists(script_path):
        print(f"Error: script not found: {script_path}", file=sys.stderr)
        return 1

    cmd = [sys.executable, "-X", "utf8", script_path] + target_args
    return subprocess.call(cmd)


if __name__ == "__main__":
    sys.exit(main())
