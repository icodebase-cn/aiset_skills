---
name: wechat-article-comments
description: Fetch WeChat MP article comments for the AI千集/AISet research suite. Use when mining reader questions, objections, content demand, pain points, or high-like comment signals for a WeChat topic library.
---

# WeChat Article Comments

Fetch one or more pages of selected comments from a WeChat MP article.

## Command

You MUST use the `skill_execute` tool. **Do not** output Python code blocks or pretend to run commands.

```json
{
  "skill_name": "aiset-wechat-mp",
  "args": "--sub-skill wechat-article-comments --url 'https://mp.weixin.qq.com/s/xxxx' --pages 1 --save"
}
```

Options:

- `--buffer`: pass the previous response buffer for pagination.
- `--pages`: defaults to 1 to control cost.

Use `wechat-comment-replies` only for high-value comments that need deeper mining.

