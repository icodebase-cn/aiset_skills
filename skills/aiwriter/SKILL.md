---
name: aiwriter
description: |
  一键扩写公众号长文。当用户输入 "/aiwriter"、"aiwriter"、"一键写文"、"快速写文章"、"用AI写" + 任意素材内容时触发。使用 aiset-writer skill 将该内容扩写为一篇完整的公众号长文。有自己的观点，不可以抄袭原文，可上网搜索资料进行补充。
  触发模式：用户输入以 "/aiwriter " 开头，或提到"aiwriter"、"一键写文"、"快速写文章"等关键词，后面跟的是素材内容（可以是8点推送的某一条新闻标题、一段话题、一个产品名等任何内容）。
---

# AIWriter — 一键生成公众号长文

## 触发条件

用户输入 `/aiwriter ` + 任意内容时触发。后面的内容就是写作素材。

示例：
- `/aiwriter Ring-2.6-1T开源并上线OpenRouter` — 用这条AI HOT新闻写公众号文章
- `/aiwriter antirez/ds4 DeepSeek 4 Flash` — 用这个GitHub趋势仓库写公众号文章
- `/aiwriter OpenAI大规模重组` — 用这条行业动态写公众号文章
- `更新文章5413` 或 `修改articleId=5413` — 更新已提交到千集网站的文章（用edit接口）
- `跑humanizer` / `用服务降AI率` / `帮我降AI率` — 对已写好的文章执行humanizer服务降AI率处理（步骤7）

当用户提到"更新文章"、"修改文章"并带有articleId数字时，跳过写作流程（步骤1-6），直接读取已有文章文件。edit接口用 X-Internal-Key header（与create相同），title和content必填。

## 执行流程

1. **提取素材关键词**：从 `/aiwriter ` 命令后面提取用户给出的内容（标题、话题、产品名等）
2. **从推送数据源找回完整信息+链接**：
   - 先运行 `python3 ~/.hermes/scripts/github-trending.py` 获取8点推送的完整数据
   - 在输出中搜索用户给出的关键词，定位到具体条目
   - GitHub Trending 条目：提取仓库名、描述、语言、星数
   - AI HOT 条目：提取标题、来源、摘要、**URL链接**
   - 如果关键词在AI HOT条目中，还要用 aihot skill 的 API（带UA）再次查询获取完整字段（summary全文、url等）
3. **访问原始链接获取详细内容**：
   - 用 browser_navigate 或 curl 访问从推送数据中提取到的 URL（GitHub仓库→读README；AI HOT新闻→读原文）
   - 提取原文的核心事实、关键数据、产品特性、团队背景等实质性信息
   - 这是写作的**核心素材**，不是抄原文，而是从中提取事实点
4. **上网搜索补充资料**：
   - 用搜索工具搜索该话题的背景资料、各方观点、竞品对比、用户反馈
   - 搜索3-5个不同角度的资料，确保信息充分
   - 记录所有来源链接（文章末尾需要列出）
5. **加载 aiset-writer skill**：调用 `skill_view(name="aiset-writer")` 获取完整写作规范
6. **写作公众号长文**：
   - 严格遵循 aiset-writer 的风格内核（节奏感、私人视角、判断力、亲自下场、句式断裂）
   - **有自己的观点**：不是复述素材，而是从素材出发，表达AISet的独立判断和看法
   - **不可以抄袭**：不能照搬原文的表述方式，必须用全新故事线和叙述结构
   - 只保留素材的核心事实/观点内核，表达方式完全换一套
   - 用原始链接内容+搜索补充资料增加文章的信息量和深度
7. **降AI率处理（可选）**：默认不执行，仅当用户明确要求时才跑（如"跑humanizer"、"用服务降AI率"、"帮我降AI率"）

   **降AI率优先级**：humanizer服务 > reduce-ai-detection手动改写

   实测结论：原文100%疑似AI → humanizer后69%人工特征，效果远优于手动改写4段AI信号（仍100%）。humanizer虽有翻译腔问题，但降AI率数值碾压手动改写，提交网站必须用humanized版本。

   **两种降AI率方式**：

   **方式A：humanizer服务（首选，降AI率效果最强）**
   - 运行命令（后台，因处理耗时5-10分钟）：
     ```
     conda activate aienv && python -m src.humanizer -f {输入文件} --output {输出文件}
     ```
   - 完整命令示例：
     ```
     conda activate aienv && python -m src.humanizer -f /home/aiset/Workspace/output/article/aiwriter-xxx.md --output /home/aiset/Workspace/output/article/aiwriter-xxx-humanized.md
     ```
   - 如需指定方法，加 `--method translation_chain`（默认方法已在config.toml中配置）
   - 输入文件=写好的文章md，输出文件=humanized版本（命名规范：原文件名加`-humanized`后缀）
   - 如需先检测AI率，加 `--detect` 参数查看当前AI率，再决定是否需要降AI率处理：
     ```
     conda activate aienv && python -m src.humanizer --detect -f {输入文件}
     ```
   - 因humanizer逐段处理耗时较长（5000字约5-10分钟），**必须用 terminal(background=true) 运行**，配合 notify_on_complete=true 等待完成
   - humanizer完成后，必须检查输出文件的可读性：断句是否合理、段落结构是否被破坏
   - 将 humanized 版本内容读入，逐段对比原文，确认口语流和叙事节奏没有被摧毁
   - **方式B：reduce-ai-detection手动改写（补充手段）**
   - 加载 reduce-ai-detection skill，识别AI信号段落，逐段改写
   - 优点：保持口语流和aiset-writer风格，可控性强
   - 缺点：实测效果远不如humanizer（手动改写4段后仍100%疑似AI）
   - 适合：humanizer不可用时的备用方案
8. **保存文章**：写入 `/home/aiset/Workspace/output/article/` 目录，文件名格式 `aiwriter-{主题关键词}-{日期}.md`
9. **提交/更新到 aiqianji.com**：将文章通过内部API发布或更新到千集网站
   - 读取最终版文章文件（经过降AI率处理的版本）的全部内容
   - 从文章内容中提取标题（通常是第一行或最醒目的标题句）
   - 从文章内容中提取摘要（取前100-200字的精炼概括，不要照搬开头原文）
   - 从来源列表中提取 sourceUrl（文章末尾来源列表的第一条链接）
   - 根据文章主题生成2-3个标签（如 ["AI","开源","自动化"]）
   - **判断是创建还是更新**：
     - 如果用户提供了 articleId（如"更新文章5413"、"修改articleId=5413"），则用 edit 接口更新
     - 如果没有 articleId，则用 create 接口创建新文章
   - **创建新文章**（无articleId时）：
     ```
     curl -s -X POST https://aiqianji.com/api/internal/article/create \
       -H "Content-Type: application/json" \
       -H "X-Internal-Key: aiqianji-ynpan7domrk82it2ufkgv82q" \
       -d '{JSON_BODY}'
     ```
     JSON_BODY 结构：
     ```json
     {
       "userId": 7,
       "title": "{文章标题}",
       "summary": "{摘要，100-200字}",
       "content": "{文章全文markdown，必须≥100字符}",
       "contentType": "markdown",
       "tags": ["{标签1}", "{标签2}"],
       "sourceUrl": "{原始素材链接}",
       "isFree": true
     }
     ```
   - **更新已有文章**（有articleId时）：
     ```\n     curl -s -X POST https://aiqianji.com/api/internal/article/edit \
       -H "Content-Type: application/json" \
       -H "X-Internal-Key: aiqianji-ynpan7domrk82it2ufkgv82q" \
       -d '{JSON_BODY}'\n     ```
     JSON_BODY 结构（title和content必填）：
     ```json
     {\n       "articleId": {数字ID},\n       "userId": 7,\n       "title": "{文章标题}",\n       "summary": "{摘要}",\n       "content": "{文章全文markdown，必须≥100字符}",\n       "tags": ["{标签1}", "{标签2}"],\n       "sourceUrl": "{原始素材链接}"\n     }\n     ```
     注意：edit 接口不含 contentType 和 isFree 字段。title 和 content 必填，缺少会报错
   - **重要**：content字段必须≥100字符，否则接口会返回错误
   - 检查返回结果：success=true 表示操作成功
     - create 成功时记录返回的 articleId，告知用户（后续修改需此ID）
     - edit 成功时返回对应的 articleId
   - 如果返回 success=false，报告错误信息给用户
   - 用Python的json.dumps生成JSON字符串再传给curl（避免shell转义问题）
   - 创建成功后，将 articleId 写入文章文件的末尾注释行：`<!-- articleId: {ID} -->`，方便后续更新时自动识别

## 写作硬性规则

- 字数：1800-2800字
- 不加小标题，从头到尾一口气顺下来
- 禁编号列表、禁bullet point
- 叙事聊天流，像跟朋友聊一件事
- 禁用词/禁用标点/广告法违禁词严格按aiset-writer规范
- 冒号禁令、破折号禁令、双引号禁令
- 结尾固定格式：`以上，既然看到这里了...` + 来源列表
- 来源必须包含具体标题、来源网站名、链接

## 不能抄袭的核心原则

原文是新闻/素材 → 我写的是公众号文章，两者读者、场景、表达方式完全不同：
- 不能照搬原文的句子结构和表述
- 不能用原文的叙事顺序（新闻是"X公司发布了Y产品"，公众号要从人的感受切入）
- 只提取核心事实（产品名、功能点、关键数据），然后用自己的故事线重新组织
- 必须加入AISet的个人观点和判断（"我觉得"、"我试了一下"、"说实话"）
- 用搜索到的补充资料（竞品对比、历史背景、用户反馈）增加原创内容占比

## 补充资料搜索策略

搜索时要覆盖：
1. **事实核实**：素材提到的产品/事件的具体细节
2. **背景故事**：创始人/团队的背景，产品的起源故事
3. **竞品对比**：同类产品有哪些，各有什么特点
4. **用户声音**：社交媒体上的用户反馈和讨论
5. **历史纵深**：这个趋势/事件的更大背景（行业发展阶段、前因后果）

搜索来源优先级：官方文档 > 科技媒体报道 > 社交媒体讨论 > 个人博客