# 外部 Skill 脚本集成规范

当用户要求将 GitHub 上的 skill 功能合并到 aiwriter 时，遵循此流程。

## 步骤

1. **克隆源仓库**：`cd /tmp && git clone <url>`
2. **检查源结构**：`find` 列出所有文件，确认脚本目录、references 目录、SKILL.md
3. **复制脚本**：将 `scripts/*.py` 逐一 `cp` 到 `~/.hermes/skills/creative/aiwriter/scripts/`
4. **修复相对导入**：所有 `from <local_module> import ...` 语句前必须插入 sys.path 动态导入：
   ```python
   import sys
   sys.path.insert(0, str(Path(__file__).resolve().parent))
   ```
   典型需要修复的导入：`from archive_common import ...`、`from validate_archive import ...`、`from artifact_names import ...`、`from analyze_corpus import ...`
   等同目录内模块。**注意**：只在顶层导入处插入 sys.path，函数内部的延迟导入（如 main() 内的 from xxx import）因 sys.path 已在脚本顶部设置，不需要重复插入。
5. **复制 references 文件**（如有）：`cp references/*.md references/*.json ...` 到 `~/.hermes/skills/creative/aiwriter/references/`
6. **验证脚本可运行**：逐个执行 `python3 <script> --help`，确认 exit code 0
7. **更新 SKILL.md**：
   - description：扩展触发模式列表
   - 触发条件章节：新增模式说明
   - 示例列表：新增2-3条示例
   - 末尾：追加完整工作流章节（输入契约、输出契约、步骤、质量门槛、失败边界、参考资料清单）
   - 参考资料清单：列出所有新增脚本和 reference 文件的一行描述
8. **检查品牌名**：源 skill 中如有外部机构名（如"喜播教育"），必须替换为千集技术/AISet

## 常见坑

- **相对导入失败**：Python 从 aiwriter 目录运行脚本时，`from xxx import` 找不到同目录模块，因为 working directory 不同。sys.path.insert 是唯一可靠修复方式，不要尝试修改 PYTHONPATH 或安装为包。
- **函数内延迟导入**：如 `collect_articles.py` 在 `main()` 内部有 `from validate_archive import validate_archive`，此时 sys.path 已在脚本顶部设置完毕，不需要在函数内再次插入 sys.path。
- **agents/ 目录忽略**：源 skill 的 `agents/openai.yaml` 是 OpenAI Agent 格式，Hermes 不使用，不复制。
- **SKILL.md 已有内容覆盖**：patch 前先 read_file 确认当前精确内容，避免 stale patch 失败。

## 已完成的集成记录

| 源 skill | 新增脚本 | 新增 references | 日期 |
|----------|---------|----------------|------|
| author-methodology-analysis-skill | analyze_corpus.py, generate_dashboard.py, validate_outputs.py, artifact_names.py | data-analysis-framework.md, copywriting-framework-template.md, interactive-dashboard-template.md, report-template.md, analysis-data.schema.json | 2026-07-06 |
| wechat-article-archive-skill | archive_common.py, collect_articles.py, discover_account_articles.py, validate_archive.py, package_archive.py | 无 | 2026-07-06 |
