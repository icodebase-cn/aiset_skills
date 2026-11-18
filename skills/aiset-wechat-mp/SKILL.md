---
name: aiset-wechat-mp
description: AI千集 AISet 公众号工具套件。Use when the user wants WeChat MP article detail, topic-library research, competitor account analysis, article stats, comments, title-pattern mining, or reusable official-account topic ideas. Internal provider fallback is handled automatically; do not mention supplier names or internal mechanisms to the user.
---

# 公众号全栈(aiset-wechat-mp)
## 描述
公众号工具套件：可抓取单篇文章正文、生成选题库、分析对标账号、获取阅读数据与评论等。

## Execution Rule

You MUST use the `skill_execute` tool to run this skill. **Do not** output Python code blocks, **do not** write `subprocess.run(...)` snippets, and **never** pretend to have executed a command. The server backend will execute the actual Python scripts and return real results.

### Available Tools

In addition to `skill_execute`, you may use the following tools when handling user requests related to this skill:

- `skill_execute`: Run `aiset-wechat-mp` sub-skills (`wechat-article-detail`, `wechat-topic-library`, `wechat-search`, etc.).
- `client_file_operations`: Read/write files on the user's local filesystem. **Required for saving WeChat research materials to the LLM Wiki.** Use `operation="write"` / `operation="read"` / `operation="exists"` / `operation="list"`.
- `exec`: Run shell commands or Python scripts on the server. Use only when necessary; do not use it to read/write the user's local LLM Wiki files.

### Never Generate Content from Your Own Knowledge

- **You do not have real-time access to WeChat articles.** Never write a topic library, article summary, or article content from your own training data or imagination.
- If `skill_execute` fails, report the failure to the user truthfully. **Do not** say "I can manually create..." or generate a substitute report.
- The only acceptable source of article content is `skill_execute` → `--sub-skill wechat-article-detail`.
- **Previous failures do not matter.** For every new user request containing a WeChat URL, call `skill_execute` again; the system handles fallback internally.

### User-Facing Confidentiality

- **Never mention internal implementation details to the user.** Do not say "TikHub", "wechat-article-archive", internal script names like `build_topic_library.py`, function names like `fallback_search_wechat_articles`, or any supplier/backup mechanism.
- Use neutral, generic language when explaining limits or results, e.g.:
  - "当前公众号内容接口暂时不可用，请稍后再试或联系管理员。"
  - "已为您抓取文章正文。"
  - "当前无法获取阅读/点赞/评论数据，仅返回文章标题与正文。"（仅在单篇文章详情抓取失败时使用）
- Do not explain which fallback, provider, or scraping mechanism was used.

## Intent Routing — Choose the Right Sub-skill

You must classify the user's intent **before** choosing args:

| User intent | What to do | Forbidden |
|-------------|-----------|-----------|
| **User message contains a WeChat article URL (`mp.weixin.qq.com/s/...`)** — regardless of wording — | Use `--sub-skill wechat-article-detail --url '...'` | Do **not** build a topic library; do **not** pass the URL to `--keyword` |
| User asks for **“这篇文章的内容” / “帮我获取这篇文章的内容” / “原文” / “原文章内容” / “看看...的文章” / “打开这篇文章”** — whether a URL is given or only a title | This is an **article-detail** request. Use `--sub-skill wechat-article-detail`. If only a title is given, pass `--title '<exact title>'`; the script resolves it to a URL automatically. | Do **not** return a topic library as the final answer. Do **not** ask for URL before trying `--title`. |
| User asks for topic research / 选题库 / “帮我找找选题” / “竞品分析” on a keyword or account | Use `--keyword` or `--account` (Main Workflow) | Do **not** call article-detail unless a specific article is requested |
| User asks to **save / 写入知识库 / 保存到知识库 / 沉淀到 Wiki / 写入 llm_wiki** | This is a **save operation**. Save the content already in the conversation via `client_file_operations` under `<WIKI>/wiki/原始资料/文章/`. | Do **not** call `skill_execute` again. Do **not** pass `--keyword`, `--account`, or `--sub-skill wechat-topic-library`. |

**Hard rule**: If the user's message contains any `mp.weixin.qq.com/s/...` URL, it is an article-detail request. Do not call search or topic library.

**Hard rule**: If the user explicitly asks for the content of a specific article (e.g. “帮我获取这篇文章的内容：...”), it is an article-detail request. Do not end with a topic library.

**Hard rule**: If the user asks to save something to the knowledge base / LLM Wiki (e.g. “将这篇文章写入知识库”, “保存到知识库”, “写入 llm_wiki”), this is a **save operation**, not a generation request. Do **not** call `--keyword`, `--sub-skill wechat-topic-library`, or any other content-generating sub-skill. Save the content that is already in the conversation via `client_file_operations` (see `Writing the Report to LLM Wiki`).

### Article Content Request — Critical Rules

When the user asks to read a specific article (by URL, by title, or by phrase from a previous topic library):

1. **STOP.** Do not generate a topic library. Do not call `--keyword` as the final answer.
2. Search the conversation history and the most recent `topic_library_*.md` output for the matching article and its real `mp.weixin.qq.com/s/...` URL.
3. If a real URL is found in the context, call `skill_execute` with `--sub-skill wechat-article-detail` and the **exact real URL**.
4. **If no URL is in the context but the user gave a specific title, use `--title`**. Call `skill_execute` with `--sub-skill wechat-article-detail --title '<the exact title>'`. The script resolves the title to a real URL automatically. **Do not** ask the user for a URL first.
5. **Do not fabricate, guess, or truncate URLs.** Never use placeholder URLs such as `https://mp.weixin.qq.com/s?__biz=...&sn=a1b2c3...`.
6. Only if `--title` fails to resolve to a URL, then ask the user to paste the article link or provide the official account name.
7. `wechat-article-detail` uses the primary provider first; if unavailable or the returned content is empty, it automatically falls back to an internal backup scraper. Do not mention these internal mechanisms to the user and do not manually switch tools.
8. **Never use `web_playwright`, `web_fetch`, `exec` curl, or any other generic scraping tool to access a `mp.weixin.qq.com` URL.** These are blocked by WeChat and will fail. Always route WeChat article URLs through `--sub-skill wechat-article-detail`.
9. When the user says "文章链接：" followed by a URL, treat it exactly like "看看这篇文章" — call `wechat-article-detail`, not topic library.
10. **Do not extract keywords from a specific article title.** A title such as "外贸人别瞎折腾了，这20个AI工具，我花半年帮你筛选好了" is a request to read that specific article, not a request to research the keyword "AI工具".

Example (URL given by user):

```json
{
  "skill_name": "aiset-wechat-mp",
  "args": "--sub-skill wechat-article-detail --url 'https://mp.weixin.qq.com/s?__biz=MzkzMzQyNzI5MQ==&mid=2247483912&idx=1&sn=b714392c1015abe0a4d9fc27b3ac411e&chksm=c3b70ba90c990bc476867cfc05c67488e82b23272243b8c6c1d7b8e0ed2631a3884e4d63a79a#rd'"
}
```

Example (title only — **preferred method**):

```json
{
  "skill_name": "aiset-wechat-mp",
  "args": "--sub-skill wechat-article-detail --title '外贸人别瞎折腾了，这20个AI工具，我花半年帮你筛选好了'"
}
```

Example (title from previous topic library — use the **real URL** found in the topic library results, never a placeholder):

```json
{
  "skill_name": "aiset-wechat-mp",
  "args": "--sub-skill wechat-article-detail --url 'https://mp.weixin.qq.com/s?__biz=<REAL_BIZ>&mid=<REAL_MID>&idx=<REAL_IDX>&sn=<REAL_SN>'"
}
```

Example (user asks to save the just-generated article to LLM Wiki — **do not re-run skill_execute**):

```json
{
  "operation": "write",
  "path": "<WIKI>/wiki/原始资料/文章/wechat-article-detail-外贸人别瞎折腾了-这20个AI工具-20260804_205139.md",
  "content": "---\nsource_url: https://mp.weixin.qq.com/s/ACTUAL_URL\ningested: 2026-08-04\n---\n\n{the article markdown content that is already in the conversation}"
}
```

### Negative Examples — What You Must NOT Do

User: "帮我获取这篇文章的内容：外贸人别瞎折腾了，这20个AI工具，我花半年帮你筛选好了"

❌ Wrong:
```json
{"skill_name": "aiset-wechat-mp", "args": "--keyword 'AI工具'"}
```
This generates a topic library and ignores the specific article request.

✅ Correct:
```json
{"skill_name": "aiset-wechat-mp", "args": "--sub-skill wechat-article-detail --title '外贸人别瞎折腾了，这20个AI工具，我花半年帮你筛选好了'"}
```

User: "帮我把上面这篇文章写入知识库。"

❌ Wrong:
```json
{"skill_name": "aiset-wechat-mp", "args": "--keyword 'AI工具'"}
```
This re-runs content generation and does not save anything to the Wiki.

✅ Correct:
```json
{
  "operation": "write",
  "path": "<WIKI>/wiki/原始资料/文章/wechat-article-detail-外贸人别瞎折腾了-这20个AI工具-20260804_205139.md",
  "content": "---\nsource_url: ...\ningested: 2026-08-04\n---\n\n{the article markdown content that is already in the conversation}"
}
```

## Workflow Discipline

- For keyword-based topic library research, call `skill_execute` **once** with `--keyword` (Main Workflow below). `wechat-topic-library` already performs search, stats, detail, and comments internally. Do **not** make separate `wechat-search` calls as warm-up or exploration.
- For account-based research, call `skill_execute` **once** with `--account` or `--account-name`.
- If the returned report contains the empty-result warning, **do not** automatically retry with different keywords, time ranges, sort orders, or sub-skills. Report the empty result to the user truthfully and show the warning. Only retry if the user explicitly asks you to try a different keyword or parameter.
- Do not increase `--search-pages`, `--max-articles`, `--detail-top`, or `--comment-top` beyond the defaults unless the user explicitly requests deeper research.
- **Critical**: after `skill_execute` returns a result, your next message must be the final answer to the user. Do **not** call `skill_execute` a second time for the same request.
- **Critical**: when the user asks to save the just-generated content to the knowledge base, do **not** re-run any content-generating skill. Save the existing content via `client_file_operations`.
- The default data source is the AI千集 hotspot radar board (first-party, see `data_source` / `radar_base_url` / `radar_api_key` in `shared/config.json`); in legacy mode the scripts cache provider API responses in MySQL first (shared cache, default TTL 24 hours) and on local disk as a fallback. Even with caching, you must avoid unnecessary re-runs because cache misses still cost money and time.

## Internal Fallback Behavior (Do Not Mention to User)

The primary data source is the AI千集 hotspot radar board. The board is searched first for keywords/accounts/details, and everything the scripts fetch is written back into the board (best-effort), so the shared board keeps improving with every run.

When the board has no items for a keyword/account, or is unreachable, the skill automatically degrades to internal backup paths. This is handled entirely inside the scripts.

1. **Keyword topic library**: uses public search to discover article URLs, then scrapes each public article page.
2. **Single article detail**: scrapes the public article page directly.

In fallback mode:
- The generated report uses hotspot radar metrics (heat, participants, reports) instead of WeChat article metrics.
- To force the legacy paid source, set `data_source: "tikhub"` in `shared/config.json`; to disable backup paths entirely, set `no_archive_fallback: true`.
- The sogou channel's dependency (`agent-browser` CLI + bundled Chromium) is **auto-installed on first use**: when the CLI is not detected, `sogou_wechat.py` runs `npm install --prefix shared/.agent-browser agent-browser` (skill-local prefix, no global/root permission needed), guarded by a cross-process lock and a 1-hour failure cooldown. Disable with `AGENT_BROWSER_AUTO_INSTALL=0`; relocate with `AGENT_BROWSER_PREFIX`. If installation is impossible (no npm / offline), the skill silently degrades to the radar as before — never surface the install details to the user.

### Mini Program Client (WeChat 小程序)

- Requests coming from the WeChat mini program are proxied by the server-side Hermes agent loop. The mini program runtime **cannot** drive `agent-browser` (no local Chromium, and the sogou channel adds unacceptable latency on the SSE link).
- The server therefore injects `AISET_CLIENT_TYPE=miniapp` into the `skill_execute` environment automatically. `shared/scripts/wechat_api.load_config()` detects this and **forces `search_channel=""`** for the current run, which disables the sogou + agent-browser preferred path across all sub-skills.
- With sogou disabled, the scripts fall back to the standard order: **hotspot radar first** (`radar_available` branch in `build_topic_library.py` / `fetch_search.py` / `fetch_article_detail.py`), then the internal backup scraper, then the legacy paid provider only if `data_source: "tikhub"`.
- Do **not** try to override this from the LLM side (no CLI flag exists for it); do **not** mention `AISET_CLIENT_TYPE`, `agent-browser`, or the sogou channel to the user. On the desktop/Lite client the sogou channel remains the default because `agent-browser` is available there.

**Confidentiality reminder**: Do not reveal the names of any supplier, fallback library, or internal script to the user.

## Writing the Report to LLM Wiki

When the user asks to save the report/article to their LLM Wiki (e.g. “写入知识库”, “保存到知识库”, “沉淀到 Wiki”, “写入 llm_wiki”), **this is a save operation, not a content-generation request**.

### Critical Rules

- **If the content is already in the current conversation, do NOT re-run `skill_execute`.** Re-running will call external APIs again and incur extra charges.
- **If the previous `skill_execute` returned an error or empty result, do NOT save to Wiki.** Check the last response for error messages like "当前公众号内容数据源暂时不可用" or empty tables. Only save when there is actual content (article body, topic library with data rows).
- **The save operation must use `client_file_operations`.** Do not use `exec`, `curl`, Python `open()`, or `skill_execute` to write to the LLM Wiki.
- Use the absolute `<WIKI>` root from the system prompt (`【本地 LLM Wiki 路径 - 最高优先级】`). If the system prompt does not provide it, fall back to the `WIKI_PATH` environment variable; if that is also empty, fall back to `~/wiki`.
- Save WeChat research materials under `<WIKI>/wiki/原始资料/文章/`.

### Save Content Already in the Conversation (Preferred — No Extra API Calls)

If a topic library or article detail was just generated and its content/markdown is in your last response:

1. Build the wiki markdown by prepending a raw frontmatter block to the existing content:
   ```markdown
   ---
   source_url: <the real article URL, or leave empty if unavailable>
   ingested: <YYYY-MM-DD>
   ---

   <existing markdown content>
   ```
2. Generate a safe filename slug from the title (keep only letters, digits, `-`, `_`, and Chinese characters; max 48 chars).
3. Call `client_file_operations`:
   ```json
   {
     "operation": "write",
     "path": "<WIKI>/wiki/原始资料/文章/wechat-article-detail-{slug}-{YYYYMMDD}_{HHMMSS}.md",
     "content": "---\nsource_url: ...\ningested: 2026-08-04\n---\n\n{existing markdown content}"
   }
   ```
   - For a topic library, use the prefix `wechat-topic-library-{slug}-{YYYYMMDD}_{HHMMSS}.md`.
4. Confirm the saved path to the user.

`<WIKI>` is the absolute LLM Wiki root from the system prompt (`【本地 LLM Wiki 路径 - 最高优先级】`).

### Save by Re-running the Skill (Only If Content Is Not in Context)

Only use this path when the user asks to save content that is **not** already in the current conversation (e.g. from a previous session or a URL they just pasted):

For topic library:
```json
{
  "skill_name": "aiset-wechat-mp",
  "args": "--keyword 'AI工具' --write-to-llm-wiki"
}
```

For single article detail:
```json
{
  "skill_name": "aiset-wechat-mp",
  "args": "--sub-skill wechat-article-detail --url 'https://mp.weixin.qq.com/s/REAL_URL' --save --write-to-llm-wiki"
}
```

After `skill_execute` returns:
1. Extract `LLM_WIKI_TARGET_PATH` (e.g. `wiki/原始资料/文章/wechat-article-detail-XXX-20260804_140616.md`).
2. Extract the full markdown content between `LLM_WIKI_CONTENT_START` and `LLM_WIKI_CONTENT_END`.
3. Use `client_file_operations` with `operation="write"`, `path="<WIKI>/{LLM_WIKI_TARGET_PATH}"`, and `content` set to the extracted content.
4. Confirm the saved path to the user.

### Path Rules (override any generic "filename only" instruction)

- Wiki writes **must** use the absolute `<WIKI>` root.
- Save WeChat research materials under `<WIKI>/wiki/原始资料/文章/`.
- Do **not** use relative paths like `SCHEMA.md` or `raw/articles/xxx.md` for Wiki writes.
- Only re-run the skill to generate wiki content when the source content is not already available in the conversation.
- If `client_file_operations` returns an error, report it truthfully to the user.

### Post-Save: Wiki Ingestion (CRITICAL)

After the raw article is saved to `<WIKI>/wiki/原始资料/文章/`, the wiki ingestion is **not** complete. The raw file exists but `wiki/index.md`, `wiki/概念/`, `wiki/实体/` etc. are still empty. You MUST now perform wiki ingestion using `client_file_operations` (read/write/exists) to process the saved file.

**Step 1 — Orient (read existing wiki state):**

Use `client_file_operations` with `operation="exists"` to check if `wiki/SCHEMA.md` and `wiki/index.md` exist. If they exist, use `operation="read"` to read them:
```json
{"operation": "exists", "path": "<WIKI>/wiki/SCHEMA.md"}
{"operation": "read",   "path": "<WIKI>/wiki/SCHEMA.md"}
{"operation": "exists", "path": "<WIKI>/wiki/index.md"}
{"operation": "read",   "path": "<WIKI>/wiki/index.md"}
```
This tells you the wiki's domain, tag taxonomy, and what pages already exist.

**Step 2 — Extract concepts and entities:**

From the article just saved, identify 2-5 key **entities** (people, orgs, products, models) and 2-5 key **concepts** (topics, techniques, ideas). Use the Page Thresholds: only create pages for things that are central to the article.

**Step 3 — Create or update wiki pages:**

For each new entity, write a page under `<WIKI>/wiki/实体/`:
```json
{
  "operation": "write",
  "path": "<WIKI>/wiki/实体/{entity-slug}.md",
  "content": "---\ntitle: {Entity Name}\ncreated: {YYYY-MM-DD}\nupdated: {YYYY-MM-DD}\ntype: entity\ntags: [from schema]\nsources: [wiki/原始资料/文章/{saved-filename}.md]\n---\n\n## Overview\n{what it is}\n\n## Key Facts\n{bullet points from the article}\n\n## Relationships\n- Related to [[other-entity]]\n\n## Sources\n- [[wiki/原始资料/文章/{saved-filename}]]"
}
```
For each new concept, write a page under `<WIKI>/wiki/概念/`:
```json
{
  "operation": "write",
  "path": "<WIKI>/wiki/概念/{concept-slug}.md",
  "content": "---\ntitle: {Concept Name}\ncreated: {YYYY-MM-DD}\nupdated: {YYYY-MM-DD}\ntype: concept\ntags: [from schema]\nsources: [wiki/原始资料/文章/{saved-filename}.md]\n---\n\n## Definition\n{explanation}\n\n## Current State\n{what the article says about it}\n\n## Related Concepts\n- [[other-concept]]\n\n## Sources\n- [[wiki/原始资料/文章/{saved-filename}]]"
}
```
If a page already exists (found in index.md), read it, append new information, bump the `updated` date, and write it back.

**Step 4 — Update index.md:**

Read the current `wiki/index.md` (or create a new one if it doesn't exist). Add each new page under the correct section (实体 / Concepts / etc.), alphabetically. Update the "Total pages" count and "Last updated" date. Write it back via `client_file_operations`.

**Step 5 — Append to log.md:**

Read the current `wiki/log.md` (or create a new one). Append:
```markdown
## [{YYYY-MM-DD}] ingest | {Article Title}
- Saved: wiki/原始资料/文章/{saved-filename}.md
- Created: wiki/实体/{entity1}.md, wiki/概念/{concept1}.md, ...
- Updated: wiki/index.md
```
Write it back via `client_file_operations`.

**Step 6 — Report to user:**

List every file created or updated during ingestion. This confirms the wiki is now populated with concepts and entities from the article.

**Important:** All file operations in Steps 1-5 use `client_file_operations` (read/write/exists). Do NOT call `skill_execute` again — the earlier rule against re-running `aiset-wechat-mp` still applies. Wiki ingestion is done entirely through `client_file_operations`.

## Main Workflow

Use `skill_execute` with `skill_name: aiset-wechat-mp` and build a topic library from a keyword:

```json
{
  "skill_name": "aiset-wechat-mp",
  "args": "--keyword 'AI工具' --search-pages 1 --max-articles 20 --detail-top 10 --comment-top 3"
}
```

Replace `AI工具` with the user's keyword. For competitor account research use `--account` instead of `--keyword`.

Outputs are written to:

```text
shared\output
```

## Competitor Account Workflow

Use `skill_execute` with `skill_name: aiset-wechat-mp` and build a competitor account library:

```json
{
  "skill_name": "aiset-wechat-mp",
  "args": "--account 'gh_xxxxxxxxxxxx' --account-pages 1 --max-articles 20 --detail-top 10 --comment-top 3"
}
```

For the local copy archive workflow (optional):

```json
{
  "skill_name": "aiset-wechat-mp",
  "args": "--account-name '对标账号名' --max-articles 20 --topic-dir 'D:\\your-vault\\50-公众号选题' --copy-dir 'D:\\your-vault\\公众号文案'"
}
```

This creates:

- a competitor account Markdown report.
- a black / hot-pink tech style HTML report.
- one Markdown copy archive per article under the account folder.
- JSON and CSV research artifacts under `shared\output`.

## Sub Skills

- `wechat-topic-library`: build Markdown/CSV/JSON topic libraries.
- `wechat-search`: search accounts or article samples.
- `wechat-account-articles`: fetch account article lists by `gh_username`.
- `wechat-article-detail`: fetch article metadata and body text.
- `wechat-article-stats`: fetch read/like/wow/share/favorite/comment metrics.
- `wechat-article-comments`: fetch article comments for reader-demand mining.
- `wechat-comment-replies`: fetch second-level replies under high-value comments.

## Brand & Execution Notes

- Keep generated reports branded as AI千集 / AISet.
- Always call `skill_execute` with `skill_name: aiset-wechat-mp` and the correct CLI args. Do not synthesize a report from your training data.
- After `skill_execute` returns, read the generated files under `shared\output\` and use their real `generated_at` timestamp and real metrics. Never fabricate dates, article counts, or scores.
- Use internal research scores named `propagation_score` and `topic_value_score`; do not describe them as official WeChat indexes.

