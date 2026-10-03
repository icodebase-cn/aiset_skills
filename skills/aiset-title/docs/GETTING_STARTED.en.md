# AISet Title Skill Getting Started

> Complete manual for the [AISet Title Skill](../README.md).

---

## Table of Contents

- [Introduction](#introduction)
- [Installation](#installation)
- [Usage](#usage)
- [Common Scenarios](#common-scenarios)
- [FAQ](#faq)

---

## Introduction

Tell your Agent your content needs directly — it will call the corresponding skill and give you actionable methodology and next steps.

---

## Installation

### Method 1: Install to all clients (recommended)

```bash
npx -y skills add aiset/aiset-title -g --all
```

### Method 2: Install to specific clients

**WorkBuddy**

```bash
curl -sL https://raw.githubusercontent.com/aiset/aiset-title/main/bridge/install.sh | bash -s -- --target workbuddy
```

**Claude Code**

```bash
curl -sL https://raw.githubusercontent.com/aiset/aiset-title/main/bridge/install.sh | bash -s -- --target claude
```

**Codex / Cursor / Agents**

```bash
curl -sL https://raw.githubusercontent.com/aiset/aiset-title/main/bridge/install.sh | bash -s -- --target agents
```

### Install only specific skills

```bash
# Install only aiset-title
npx -y skills add aiset/aiset-title --skill aiset-title -g

# Preview available skills
npx -y skills add aiset/aiset-title --list
```

---

## Usage

After installation, just tell your Agent:

- "帮我起 10 个小红书标题"
- "公众号标题怎么写"
- "抖音爆款标题"

---

## FAQ

**Q: 支持哪些 Agent？**
A: WorkBuddy、Claude Code、Codex、Cursor 等所有支持 Anthropic Agent Skills 的客户端。

**Q: 需要联网吗？**
A: Skill 本身不联网。模型调用取决于你使用的 Agent 客户端配置。
