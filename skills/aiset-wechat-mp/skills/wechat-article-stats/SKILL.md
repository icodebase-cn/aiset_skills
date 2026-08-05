---
name: wechat-article-stats
description: Fetch WeChat MP article interaction stats for the AI千集/AISet research suite. Use when the user needs reads, likes, wow/in-view, shares, favorites, comments, or scoring inputs for WeChat topic research.
---

# WeChat Article Stats

Fetch interaction metrics for one WeChat MP article.

## Command

You MUST use the `skill_execute` tool. **Do not** output Python code blocks or pretend to run commands.

```json
{
  "skill_name": "aiset-wechat-mp",
  "args": "--sub-skill wechat-article-stats --url 'https://mp.weixin.qq.com/s/xxxx' --save"
}
```

Main fields:

- `read_num`: reads.
- `like_count`: likes.
- `old_like_count`: wow / in-view count.
- `share_count`: shares.
- `collect_count`: favorites. This is an API/backstage-style metric, not usually a public front-page number.
- `comment_count`: comments.

