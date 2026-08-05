# WeChat MP Topic Library Workflows

## Shared Config

All scripts use:

```text
shared\config.json
```

Copy from `config.example.json` and fill `tikhub_token`.

## Common Chains

Keyword to topic library:

```text
wechat-search --business-type article
-> wechat-article-stats for article URLs
-> wechat-article-detail for top rows
-> wechat-article-comments for top rows
-> wechat-topic-library report
```

Competitor account to topic library:

```text
wechat-account-articles
-> wechat-article-stats
-> wechat-article-detail
-> optional wechat-article-comments
-> wechat-topic-library report
```

Account discovery:

```text
wechat-search --business-type account
-> use jumpInfo.userName / gh_username
-> wechat-account-articles
```

