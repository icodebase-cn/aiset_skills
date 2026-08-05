---
name: wechat-search
description: Search WeChat universal search for the AI千集/AISet WeChat MP research suite. Use when the user wants to discover WeChat official accounts, MP articles, article samples, or keyword competitors before building a topic library.
---

# WeChat Search

Fetch WeChat universal search results. Prefer `business_type=article` for topic research and `business_type=account` to resolve an official account `gh_username`.

## Command

You MUST use the `skill_execute` tool. **Do not** output Python code blocks or pretend to run commands.

```json
{
  "skill_name": "aiset-wechat-mp",
  "args": "--sub-skill wechat-search --keyword 'AI工具' --business-type article --sort hot --publish-time half_year --save"
}
```

Options:

- `--business-type account|article|all|weixin_index`: choose the search vertical.
- `--sort default|latest|hot`: relevance, newest, or most liked.
- `--publish-time all|day|week|half_year`: time filter.
- `--cursor`: pass the previous response cursor for pagination.
- `--limit N`: return at most N search items (client-side truncation).

Use `wechat-topic-library` instead for interpreted topic research.

