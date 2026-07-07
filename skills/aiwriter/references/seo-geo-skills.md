# seo-geo-claude-skills 项目速查

GitHub: https://github.com/aaron-he-zhu/seo-geo-claude-skills
Stars: 2.3k, License: Apache 2.0

## 项目概述

20个skill + 5个命令，面向Claude Code和AI Agent的SEO/GEO技能库。
核心框架：CORE-EEAT（80项内容质量评分）+ CITE（40项域名权威评分）= 120项完整评估。

## CORE-EEAT 框架

**CORE（GEO优先，40项）**：4维度×10项
- 上下文清晰度（Contextual Clarity）
- 组织结构（Organization Structure）
- 可引用性（Quotability）
- 独特性（Uniqueness）

**EEAT（SEO优先，40项）**：4维度×10项
- 经验（Experience）
- 专业（Expertise）
- 权威（Authoritativeness）
- 可信度（Trustworthiness）

**MECE边界规则**：CORE只管文章内容本身，EEAT只管作者/机构/网站信誉，互不重叠合起来恰好完整。

关键GEO评分项：
- Direct Answer：核心答案出现在前150字里（GEO优先级）
- Quotable Statement：25-50字可引用陈述块
- AI Citation Frequency：域名在≥2个AI引擎被引用≥10次
- AI Citation Prominence：≥50%的AI引用中是主要/唯一来源

## CITE 框架（40项）

4维度×10项的域名权威评分。具体维度名待补充（项目README中标注为CITE Domain Rating benchmark）。

## Skill 分类（5个阶段）

**研究（Research）**：4 skill — 关键词机会、竞品差距、搜索意图、内容缺口
**构建（Build）**：4 skill — 内容草稿、AI引用优化、标题元描述、结构化数据
**优化（Optimize）**：4 skill — 页面审计、技术SEO、内链优化、旧内容刷新
**监控（Track）**：4 skill — 排名变化、外链质量、报告生成、预警规则
**协议层（Cross-cutting）**：4 skill — content-quality-auditor（80项发布门）、domain-authority-auditor（40项信任门）、entity-optimizer（实体事实档案）、memory-management（热温冷记忆）

## 命令（5个）

- `aaron:auto` — 推断意图，走最小够用工作流
- `aaron:research` — 关键词和竞品调研
- `aaron:create` — 写文章做内容
- `aaron:audit` — 审计质量和技术问题
- `aaron:track` — 追踪排名和告警

## 质量判定

content-quality-auditor 输出三档：SHIP（可发）/ FIX（有问题但不致命）/ BLOCK（严重信任问题必须停）

## geo-content-optimizer 核心功能

让内容更容易被AI引擎引用，自动添加：
- 25-50字可引用定义块
- 有来源的陈述句
- 专家身份信号
- FAQ格式和结构化表格

## 相关数据（2026年）

- 27%美国消费者用AI聊天框替代传统搜索
- Gartner预测2026年25%搜索走生成式AI
- 传统搜索与AI引用重合度从70%降至<20%
- Perplexity月活8000万，日均搜索4.2次
- ChatGPT日处理25亿次提示
- Google AI Overview：92-94%会话零点击结束
