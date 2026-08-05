---
name: wechat-comment-replies
description: Fetch second-level replies under a WeChat MP article comment for the AI千集/AISet research suite. Use when the user wants deeper discussion mining for a specific first-level comment content_id.
---

# WeChat Comment Replies

Fetch replies under a first-level comment. First get `content_id` from `wechat-article-comments`.

## Command

You MUST use the `skill_execute` tool. **Do not** output Python code blocks or pretend to run commands.

```json
{
  "skill_name": "aiset-wechat-mp",
  "args": "--sub-skill wechat-comment-replies --url 'https://mp.weixin.qq.com/s/xxxx' --content-id 'COMMENT_CONTENT_ID' --save"
}
```

Options:

- `--all-pages`: fetch all replies for the chosen comment.
- Omit `--content-id` only when it is acceptable for the API to auto-pick the first comment with replies.

