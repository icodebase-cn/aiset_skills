---
name: wechat-article-detail
description: Fetch the full content of one WeChat MP article. Use when the user asks to read, view, summarize, or analyze a specific WeChat article by URL or by title from a previous topic library. Internal fallback paths handle provider outages automatically; do not mention them to the user.
---

# WeChat Article Detail

Fetch normalized metadata and article body text for one WeChat MP article. This is the correct sub-skill when the user wants to **read the actual article content**, not when they want a topic library.

Internal provider fallback is handled automatically. Do not mention supplier names, archive libraries, or any internal mechanism to the user.

## When to Use

- User says “看看这篇文章的内容” / “原文” / “原文章” / “打开这篇文章” / “总结一下这篇文章”.
- User provides or refers to a specific article title (use `--title` in this case).
- User provides an `mp.weixin.qq.com/s/...` URL (use `--url` in this case).

Do **not** use this sub-skill for broad keyword research or topic-library generation; use `--keyword` with the parent skill instead. A long, specific phrase with punctuation and numbers is almost always an article title, not a keyword.

## Command

You MUST use the `skill_execute` tool. **Do not** output Python code blocks or pretend to run commands. **Do not** summarize the article from your own knowledge.

By URL:

```json
{
  "skill_name": "aiset-wechat-mp",
  "args": "--sub-skill wechat-article-detail --url 'https://mp.weixin.qq.com/s/xxxx' --save"
}
```

By title (the script searches for the URL automatically):

```json
{
  "skill_name": "aiset-wechat-mp",
  "args": "--sub-skill wechat-article-detail --title '外贸人别瞎折腾了，这20个AI工具，我花半年帮你筛选好了' --save"
}
```

If the user asks to save the article to the LLM Wiki / 知识库:

- **If the article content is already in the current conversation** (you just returned it), **do NOT re-run `skill_execute`** — that would fetch the article again and waste API quota. Instead, prepend a raw frontmatter block to the markdown you already generated and use `client_file_operations` to write it to `<WIKI>/wiki/原始资料/文章/wechat-article-detail-{slug}-{YYYYMMDD}_{HHMMSS}.md`.
- **Only if the content is not in the current context**, re-run with `--write-to-llm-wiki`:

```json
{
  "skill_name": "aiset-wechat-mp",
  "args": "--sub-skill wechat-article-detail --url 'https://mp.weixin.qq.com/s/REAL_URL' --save --write-to-llm-wiki"
}
```

After `skill_execute` returns:
1. Extract `LLM_WIKI_TARGET_PATH` (e.g. `wiki/原始资料/文章/wechat-article-detail-XXX-20260804_140616.md`).
2. Extract the full markdown content between `LLM_WIKI_CONTENT_START` and `LLM_WIKI_CONTENT_END`.
3. Use `client_file_operations` with `operation="write"`, `path="<WIKI>/{LLM_WIKI_TARGET_PATH}"`, and `content` set to the extracted content. `<WIKI>` is the absolute LLM Wiki root from the system prompt (`【本地 LLM Wiki 路径 - 最高优先级】`).
4. Confirm the saved path to the user.

Path rules (override any generic "filename only" instruction):
- Wiki writes **must** use the absolute `<WIKI>` root.
- Save WeChat research materials under `<WIKI>/wiki/原始资料/文章/`.
- Do **not** use relative paths like `SCHEMA.md` or `raw/articles/xxx.md` for Wiki writes.

If `skill_execute` returns an error, report the error truthfully. Never invent article content.

## URL Source Rules

- Call this skill with a real `mp.weixin.qq.com/s/...` URL (`--url`) or with a specific article title (`--title`).
- When `--title` is provided, the script resolves it to a URL automatically. Do not ask the user to paste the link first.
- **Never fabricate, guess, or truncate a URL.** Placeholder URLs (e.g. `https://mp.weixin.qq.com/s?__biz=...&sn=a1b2c3...`) will fail and waste API quota.
- If `--title` fails to resolve and no URL is in the context, report the failure truthfully and ask the user to paste the article link.

Useful fields include `content.title`, `content.nick_name`, `content.user_name`, `content.create_time`, `content.cdn_url`, `content.comment_id`, and `content.content_text`.

