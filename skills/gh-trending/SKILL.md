---
name: gh-trending
description: 抓取 GitHub Trending 仓库列表，返回结构化排名（项目名、语言、Stars、今日增长、简介）。支持按时间范围和语言筛选。
triggers:
  - github趋势
  - github trending
  - gh trending
  - trending repos
---

# github趋势(gh-trending)

## 描述
抓取 GitHub Trending 仓库列表，返回结构化排名（项目名、语言、Stars、今日增长、简介）。

## 步骤

1. **导航到 GitHub Trending 页面**
   ```
   browser_navigate → https://github.com/trending
   ```
   如需按语言筛选，URL 改为 `https://github.com/trending/{language}`（如 `python`、`rust`）。
   如需按时间范围筛选，URL 改为 `https://github.com/trending?since=weekly` 或 `?since=monthly`（默认 today）。

2. **用 JS 提取所有仓库数据**
   ```
   browser_console(expression=...)
   ```
   expression 内容：
   ```javascript
   const articles = document.querySelectorAll('article.Box-row');
   const results = [];
   articles.forEach(a => {
     const h2 = a.querySelector('h2');
     const repoName = h2 ? h2.textContent.trim().replace(/\s+/g, ' ') : '';
     const p = a.querySelector('p');
     const desc = p ? p.textContent.trim() : '';
     const starLink = a.querySelector('a[href*="/stargazers"]');
     const stars = starLink ? starLink.textContent.trim() : '';
     const forkLink = a.querySelector('a[href*="/forks"]');
     const forks = forkLink ? forkLink.textContent.trim() : '';
     const langSpan = a.querySelector('[itemprop="programmingLanguage"]');
     const lang = langSpan ? langSpan.textContent.trim() : '';
     const todayStars = a.querySelector('.float-sm-right');
     const today = todayStars ? todayStars.textContent.trim() : '';
     results.push({repoName, desc, stars, forks, lang, today});
   });
   JSON.stringify(results, null, 2);
   ```

3. **格式化输出**
   用中文呈现，表格格式：
   ```
   #  | 项目 | 语言 | Stars | 今日增长 | 简介
   ```
   - Stars 数值用缩写（51.8k、146.4k）
   - 简介翻译成中文，保持简洁（一行内）
   - 末尾加趋势关键词总结（3-5个关键词）

4. **如果用户指定了筛选条件**
   - 语言：在步骤1用 `https://github.com/trending/{language}`
   - 时间范围：today 默认，weekly/monthly 用 `?since=` 参数
   - 两者组合：`https://github.com/trending/python?since=weekly`

## 注意

- GitHub Trending 页面不需要登录即可访问
- 如果 JS 提取结果为空，用 browser_snapshot(full=true) 作为备用方案手动读取
- 输出不超过 25 个项目（页面默认显示数量）
