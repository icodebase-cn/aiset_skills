---
name: wechat-topic-library
description: Build a AI千集/AISet branded WeChat official-account topic library from keywords, gh_username competitor accounts, or MP article URLs. Use when the user wants article samples, interaction scoring, title patterns, reader-demand mining, reusable topic angles, Markdown/CSV/JSON outputs, or end-to-end WeChat content intelligence.
---

# AISet WeChat Topic Library

Build a AI千集 / AISet branded topic library from WeChat MP article samples.

## Inputs

- Keyword, such as `AI工具`.
- Official account `gh_username`, such as `gh_xxxxxxxxxxxx`.
- One or more `mp.weixin.qq.com/s/...` article URLs.

## Command

You MUST use the `skill_execute` tool. **Do not** output Python code blocks or pretend to run commands.

Keyword research:

```json
{
  "skill_name": "aiset-wechat-mp",
  "args": "--keyword 'AI工具' --search-pages 1 --max-articles 20 --detail-top 10 --comment-top 3"
}
```

Competitor account research:

```json
{
  "skill_name": "aiset-wechat-mp",
  "args": "--account 'gh_xxxxxxxxxxxx' --account-pages 1 --max-articles 20 --detail-top 10 --comment-top 3"
}
```

Article URL set:

```json
{
  "skill_name": "aiset-wechat-mp",
  "args": "--url 'https://mp.weixin.qq.com/s/xxxx' --url 'https://mp.weixin.qq.com/s/yyyy'"
}
```

## Outputs

- Raw JSON files in `shared\output`.
- `topic_library_*.json`: structured scored rows.
- `topic_library_*.csv`: spreadsheet-friendly output.
- `topic_library_*.md`: readable report.

## Output Consumption Rules

After running the command above, you MUST read the generated `shared/output/topic_library_*.md` file and use its exact content as the basis for your final answer. Specifically:

- Use the `generated_at` timestamp in the markdown frontmatter as the report generation time. Do not use your training cutoff or any other date.
- Use the article rows, scores (`propagation_score`, `topic_value_score`), and counts exactly as they appear in the markdown table or the accompanying `topic_library_*.json`.
- If the report contains the empty-result warning (no valid articles fetched), tell the user truthfully that no samples were returned — do not invent article counts, scores, or article lists. **Do not** automatically retry with different keywords, time ranges, sort orders, or sub-skills; only retry if the user explicitly asks for it.
- Do not rewrite the report into a different layout unless the user explicitly asks for it. Prefer rendering the markdown report directly.

## Scoring

Do not call these official WeChat indexes. This skill computes internal research scores:

- `propagation_score`: reads, wow/in-view, likes, and shares.
- `topic_value_score`: reads plus favorites, comments, shares, wow/in-view, and likes.

Favorites (`collect_count`) are treated as a value signal, not a public front-page metric. Scores are normalized to 0-100 within the captured sample.

## Cost Guardrails

Defaults are intentionally small: one search/account page, up to 20 article stats calls, details for top 10, and comments for top 3. Increase limits only when the user explicitly asks for deeper research.

