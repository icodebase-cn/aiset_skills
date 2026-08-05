---
name: wechat-account-articles
description: Fetch WeChat MP account article lists by gh_username for the AI千集/AISet research suite. Use when the user provides an official account username or wants recent posts from a competitor account.
---

# WeChat Account Articles

Fetch one or more pages from a WeChat official account's article tab.

## Command

You MUST use the `skill_execute` tool. **Do not** output Python code blocks or pretend to run commands.

```json
{
  "skill_name": "aiset-wechat-mp",
  "args": "--sub-skill wechat-account-articles --username 'gh_xxxxxxxxxxxx' --pages 1 --page-size 20 --save"
}
```

Options:

- `--pages`: manual page count. Defaults to 1 to control cost.
- `--page-size`: 10-20, defaults to 20.
- `--offset`: pass a previous `next_offset`.
- `--item-show-type 0|5|7|8`: articles, videos, audios, or image-text posts.

Feed article URLs into `wechat-article-stats`, `wechat-article-detail`, or `wechat-topic-library`.

