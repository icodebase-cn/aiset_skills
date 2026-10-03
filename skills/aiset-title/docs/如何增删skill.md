# 如何增删 Skill

> 本仓库的 Skill 采用 Anthropic Agent Skills 规范：每个 Skill 是一个目录，目录内必须包含 `SKILL.md`，顶部必须有 `name` / `description` / `version` frontmatter。

## 技能分类约定（物理扁平 + 逻辑三层）

本仓库**不嵌套子目录**，所有 skill 都放在 `skills/<slug>/` 下，确保所有 Agent 客户端都能扫描到 `SKILL.md`。分类靠以下三层逻辑组织，新增 skill 必须在三处同步注册：

| 层 | 文件 | 改什么 |
|---|---|---|
| 1. 元信息分类 | `skills/skills.json` | 给新 skill 加一条，填 `category` |
| 2. 路由分发 | `skills/_hub/SKILL.md` | 路由决策树加一行 |
| 3. 文档呈现 | `README.md` | 「能力一览」表加一行 |

> 物理目录保持扁平，不要建 `skills/content/<slug>/` 这类嵌套——部分 Agent 客户端无法递归发现嵌套的 `SKILL.md`。

## 一、增加一个 Skill

### 1. 创建目录和文件

```bash
mkdir skills/<slug>
touch skills/<slug>/SKILL.md
```

`<slug>` 规则：
- 只能用小写字母、数字、连字符 `-`
- 例如：`video-script`、`gzh-cover`

### 2. 写 `SKILL.md`

```markdown
---
name: <slug>
version: 1.0.0
visibility: public
description: "触发词描述。当用户说 XX / YY / ZZ 时触发。"
---

# Skill 标题

## 角色定位
...

## 工作流程
...
```

### 3. 三处注册

1. `skills/skills.json` 加一条
2. `skills/_hub/SKILL.md` 路由决策树加一行
3. `README.md` 能力一览加一行

## 二、删除一个 Skill

1. 删除 `skills/<slug>/` 目录
2. 从 `skills/skills.json` 移除对应条目
3. 从 `skills/_hub/SKILL.md` 路由决策树移除
4. 从 `README.md` 能力一览移除

## 许可

MIT 许可，允许自由使用、修改、分发，含商业用途。
