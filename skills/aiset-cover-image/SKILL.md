---
name: aiset-cover-image
description: Generates article cover images with 5 dimensions (type, palette, rendering, text, mood) combining 9 color palettes and 6 rendering styles. Supports cinematic (2.35:1), widescreen (16:9), and square (1:1) aspects. Also ships a photographic mode for WeChat official-account covers (1080×460) with automatic Pexels photo selection, natural left outpainting and Chinese typography. Use when user asks to "generate cover image", "create article cover", "make cover", "生成封面", "公众号封面", "做张封面图" or asks for a photo-based cover.
---

# 文章封面生成器（aiset-cover-image）

## 描述

为文章生成优雅的封面图片，支持五维定制（类型、调色板、渲染风格、文字、氛围），结合9种调色板和6种渲染风格。支持电影宽屏(2.35:1)、宽屏(16:9)和方形(1:1)等多种比例。另提供摄影封面模式：以真实摄影照片为底图，自动选图、向左自然扩图、中文排版，输出 1080×460 公众号封面。

## 功能

- 五维定制：类型、调色板、渲染、文字、氛围
- 9种调色板：温暖、优雅、冷色、暗色、大地、鲜艳、柔和、单色、复古
- 6种渲染风格：扁平矢量、手绘、绘画风、数字风、像素风、粉笔风
- 多种比例支持：16:9、2.35:1、4:3、3:2、1:1、3:4
- 摄影封面模式：真实照片选图 + 向左自然扩图 + 中文排版，1080×460 公众号封面，带尺寸检查与版本化保存

## 两种模式

| 模式 | 触发 | 底图 | 输出 |
|------|------|------|------|
| **graphic** | 用户明确要插画/图形/几何/信息图封面，或说“不要照片” | AI 生成的图形/插画 | 五维定制，默认 16:9 |
| **photo（摄影封面，aiset 应用内默认）** | 默认行为；也响应公众号封面、摄影封面、真实照片、Pexels、左文右图、指定公众号名称 | 真实照片 + 向左自然扩图 | 1080×460 PNG，栏目 `{公众号名称}` + 两行/三行主标题 |

- 显式选择：`--mode photo` / `--mode graphic`。aiset 应用内未明确要求插画时一律按 photo 执行（图形模式只能让生图模型连字一起画，中文标题极易错字）。
- 自动判定：出现“图形封面”“插画封面”“不要照片”“信息图封面”等语义时进入 graphic；否则 photo。用户明确指定时以用户为准。
- photo 模式完整规范见 [references/photo-cover/design-system.md](references/photo-cover/design-system.md)，验收见 [references/photo-cover/acceptance.md](references/photo-cover/acceptance.md)。
- 执行方式有两种：宿主能跑脚本时用 `scripts/main.ts photo` 一站式出图（见下）；只能在对话里逐步操作时按 [摄影封面模式（photo）流程](#摄影封面模式photo流程) 手工执行。

## Usage

```bash
# Auto-select dimensions based on content
/aiset-cover-image path/to/article.md

# Quick mode: skip confirmation
/aiset-cover-image article.md --quick

# Specify dimensions
/aiset-cover-image article.md --type conceptual --palette warm --rendering flat-vector

# Style presets (shorthand for palette + rendering)
/aiset-cover-image article.md --style blueprint

# With reference images
/aiset-cover-image article.md --ref style-ref.png

# Direct content input
/aiset-cover-image --palette mono --aspect 1:1 --quick
[paste content]

# Photographic WeChat-account cover (asks for account name if missing)
/aiset-cover-image article.md --mode photo --account "某某公众号"

# Photographic cover with explicit title and output directory
/aiset-cover-image --mode photo --account "某某公众号" --title "如果觉得生活没盼头，那就增加生活支点" --output-dir ./covers

# Photographic revisions: show photo candidates first
/aiset-cover-image article.md --mode photo --account "某某公众号" --pick-photo

# One-shot pipeline (script-capable host / aiset app): photo → outpaint → typography → exact 1080×460
node <skill>/scripts/main.ts photo --account "某某公众号" --line "如果觉得生活没盼头" --line "那就增加生活支点" \
  --query "morning window plant sunlight" --out ./covers/cover.png
```

## 一键流水线（photo）

脚本把「选图 → 扩图 → 中文排版 → 尺寸校验」一次跑完，中文标题由打包字体确定性绘制（不会错字），输出精确尺寸。

用户对颜色/配图有要求时，必须落到脚本参数上，不能只在回复里描述：

- **标题颜色**：用户说“标题要金色/白色/红色”等，必须传 `--text-color "#RRGGBB"`（金色 `#D4AF37`）。不传就是默认深色 `#151515`。脚本检测到亮色标题会自动把左侧遮罩从白色 0.5 换成黑色 0.55（压暗背景）并给字加极淡暗描边，否则白底金字看不清。
- **强调色**：栏目与分隔线颜色用 `--accent`，不要拿来当标题色。
- **配图**：`--query` 必须呼应标题的核心意象（标题讲“大纲改了七遍、人物是纸片人”→ `manuscript drafts crossed out red pen desk night`；讲开店 → `storefront window dusk`），不要只用“氛围感”类泛词，也不要拿与标题无关的风景/建筑凑数。

```bash
node <skill>/scripts/main.ts photo --account "公众号名称" --title "第一行|第二行" --out /path/cover.png
node <skill>/scripts/main.ts typeset --input base.png --account "公众号名称" --title "第一行|第二行" --out out.png
node <skill>/scripts/main.ts selftest        # 检查字体是否可用
```

执行顺序（脚本内部）：Pexels 选 1 张横图 → ARK 图生图向左扩图（失败自动回退本地镜像扩图）→ 左侧浅色渐变 + 栏目/主标题排字 → 输出 1080×460 PNG，并打印 `__COVER_RESULT__{...}` 结果行（含底图来源、摄影署名、尺寸）。

依赖与环境：

- `sharp` + `opentype.js`：声明在本技能根 `package.json`，服务端首次执行会自动 `npm install`；离线或私有源失败时手动执行一次 `npm install --registry=https://registry.npmmirror.com`。
- `PEXELS_API_KEY`：在 aiblog.yaml 顶层配置（服务端执行 skill 时自动注入进程环境），也可直接配进程环境变量；未配置时自动改用 AI 生成底图（文字仍然由脚本绘制）。
- `opentype.js` 1.x 与 2.x 均可（脚本统一走 `opentype.parse`，不依赖已被 2.x 移除的 `loadSync`）；`scripts/main.ts selftest` 会打印实际加载到的版本号。
- `ARK_API_KEY` / `aiset_API_KEY` + `aiset_BASE_URL`：图生图扩图与 AI 底图；缺失时扩图回退本地镜像方案。
- 字体：`assets/fonts/NotoSansSC-Bold.otf`（SIL OFL 1.1，全量简体字形），可用 `COVER_FONT_PATH` 覆盖。

## Options

| Option | Description |
|--------|-------------|
| `--mode <name>` | graphic (default), photo (photographic WeChat-account cover) |
| `--type <name>` | hero, conceptual, typography, metaphor, scene, minimal |
| `--palette <name>` | warm, elegant, cool, dark, earth, vivid, pastel, mono, retro |
| `--rendering <name>` | flat-vector, hand-drawn, painterly, digital, pixel, chalk |
| `--style <name>` | Preset shorthand (see [Style Presets](references/style-presets.md)) |
| `--text <level>` | none, title-only, title-subtitle, text-rich |
| `--mood <level>` | subtle, balanced, bold |
| `--font <name>` | clean, handwritten, serif, display |
| `--aspect <ratio>` | 16:9 (default), 2.35:1, 4:3, 3:2, 1:1, 3:4 |
| `--lang <code>` | Title language (en, zh, ja, etc.) |
| `--no-title` | Alias for `--text none` |
| `--quick` | Skip confirmation, use auto-selection |
| `--ref <files...>` | Reference images for style/composition guidance |
| `--account <name>` | photo mode: 公众号名称 shown as the left column label (required in photo mode) |
| `--title <text>` | photo mode: exact title to typeset, bypassing content analysis |
| `--episode <n>` | photo mode: only when user explicitly asks to show 期数 |
| `--output-dir <dir>` | photo mode: absolute or relative save directory |
| `--pick-photo` | photo mode: show 5 candidates and wait for user's pick |
| `--query <text>` | 一键流水线：Pexels 搜图关键词（缺省取标题前 8 字） |
| `--line <text>` | 一键流水线：重复传入多行标题（等价于 `--title "行1|行2"`） |
| `--photo <path>` | 一键流水线：直接指定本地底图，跳过联网搜图 |
| `--source <mode>` | 一键流水线：photo（默认）｜ai（无 PEXELS_API_KEY 时自动回退） |
| `--outpaint <mode>` | 一键流水线：model（默认，图生图）｜local（本地镜像）｜off |
| `--veil <0-0.85>` | 一键流水线：左侧渐变遮罩强度，默认 0.5（白）；亮色标题自动改用黑色遮罩 0.55 |
| `--text-color <#RRGGBB>` | 一键流水线：主标题颜色，默认 `#151515`；金色用 `#D4AF37` |
| `--out <path>` | 一键流水线：输出 PNG 路径（缺省写入系统临时目录） |

## Five Dimensions

| Dimension | Values | Default |
|-----------|--------|---------|
| **Type** | hero, conceptual, typography, metaphor, scene, minimal | auto |
| **Palette** | warm, elegant, cool, dark, earth, vivid, pastel, mono, retro | auto |
| **Rendering** | flat-vector, hand-drawn, painterly, digital, pixel, chalk | auto |
| **Text** | none, title-only, title-subtitle, text-rich | title-only |
| **Mood** | subtle, balanced, bold | balanced |
| **Font** | clean, handwritten, serif, display | clean |

Auto-selection rules: [references/auto-selection.md](references/auto-selection.md)

## Galleries

**Types**: hero, conceptual, typography, metaphor, scene, minimal
→ Details: [references/types.md](references/types.md)

**Palettes**: warm, elegant, cool, dark, earth, vivid, pastel, mono, retro
→ Details: [references/palettes/](references/palettes/)

**Renderings**: flat-vector, hand-drawn, painterly, digital, pixel, chalk
→ Details: [references/renderings/](references/renderings/)

**Text Levels**: none (pure visual) | title-only (default) | title-subtitle | text-rich (with tags)
→ Details: [references/dimensions/text.md](references/dimensions/text.md)

**Mood Levels**: subtle (low contrast) | balanced (default) | bold (high contrast)
→ Details: [references/dimensions/mood.md](references/dimensions/mood.md)

**Fonts**: clean (sans-serif) | handwritten | serif | display (bold decorative)
→ Details: [references/dimensions/font.md](references/dimensions/font.md)

**摄影样板（photo 模式）**: [assets/photo-cover/](assets/photo-cover/) 内置 8 张版式/风格样板与 2 张真实案例
→ 用法与索引: [references/photo-cover/design-system.md](references/photo-cover/design-system.md#样板与用途)

## File Structure

Output directory per `default_output_dir` preference:
- `same-dir`: `{article-dir}/`
- `imgs-subdir`: `{article-dir}/imgs/`
- `independent` (default): `cover-image/{topic-slug}/`

```
<output-dir>/
├── source-{slug}.{ext}    # Source files
├── refs/                  # Reference images (if provided)
│   ├── ref-01-{slug}.{ext}
│   └── ref-01-{slug}.md   # Description file
├── prompts/cover.md       # Generation prompt
└── cover.png              # Output image
```

**Slug**: 2-4 words, kebab-case. Conflict: append `-YYYYMMDD-HHMMSS`

摄影模式（photo）输出改用公众号命名约定，由 `scripts/cover-output.mjs finalize` 写入：

```
<output-dir>/                      # 默认 <root>/<公众号名称>/<主题短名>/封面/
└── {公众号名称}[_EP{NN}]_封面_{主题短名}_{宽}x{高}.png
                                    # 同名重存自动追加 _V2、_V3，不覆盖旧版
```

同时在文章目录内保留 `source-{slug}.{ext}`（下载的原始照片）与 `prompts/cover.md`，并记录照片原页链接。

## Workflow

### Progress Checklist

```
Cover Image Progress:
- [ ] Step 0: Check preferences (EXTEND.md) ⛔ BLOCKING
- [ ] Step 1: Analyze content + save refs + determine output dir
- [ ] Step 2: Confirm options (6 dimensions) ⚠️ unless --quick
- [ ] Step 3: Create prompt
- [ ] Step 4: Generate image
- [ ] Step 5: Completion report
```

### Flow

```
Input → [Step 0: Preferences] ─┬─ Found → Continue
                               └─ Not found → First-Time Setup ⛔ BLOCKING → Save EXTEND.md → Continue
        ↓
Analyze + Save Refs → [Output Dir] → [Confirm: 6 Dimensions] → Prompt → Generate → Complete
                                              ↓
                                     (skip if --quick or all specified)
```

`--mode photo` 走独立分支，见下文（摄影封面模式（photo）流程）。

### Step 0: Load Preferences ⛔ BLOCKING

Check EXTEND.md existence (priority: project → user):
```bash
test -f .aiset_skills/aiset-cover-image/EXTEND.md && echo "project"
test -f "$HOME/.aiset_skills/aiset-cover-image/EXTEND.md" && echo "user"
```

| Result | Action |
|--------|--------|
| Found | Load, display summary → Continue |
| Not found | ⛔ Run first-time setup ([references/config/first-time-setup.md](references/config/first-time-setup.md)) → Save → Continue |

**CRITICAL**: If not found, complete setup BEFORE any other steps or questions.

例外：`--mode photo` 不强制首次配置（不阻塞）。若 EXTEND.md 已存在仍读取其中的公众号名称、默认尺寸与输出目录；不存在时跳过 setup，直接进入 Step P1。

### Step 1: Analyze Content

1. **Save reference images** (if provided) → [references/workflow/reference-images.md](references/workflow/reference-images.md)
2. **Save source content** (if pasted, save to `source.md`)
3. **Analyze content**: topic, tone, keywords, visual metaphors
4. **Deep analyze references** ⚠️: Extract specific, concrete elements (see reference-images.md)
5. **Detect language**: Compare source, user input, EXTEND.md preference
6. **Determine output directory**: Per File Structure rules

### Step 2: Confirm Options ⚠️

Full confirmation flow: [references/workflow/confirm-options.md](references/workflow/confirm-options.md)

| Condition | Skipped | Still Asked |
|-----------|---------|-------------|
| `--quick` or `quick_mode: true` | 6 dimensions | Aspect ratio (unless `--aspect`) |
| All 6 + `--aspect` specified | All | None |

### Step 3: Create Prompt

Save to `prompts/cover.md`. Template: [references/workflow/prompt-template.md](references/workflow/prompt-template.md)

**CRITICAL - References in Frontmatter**:
- Files saved to `refs/` → Add to frontmatter `references` list
- Style extracted verbally (no file) → Omit `references`, describe in body
- Before writing → Verify: `test -f refs/ref-NN-{slug}.{ext}`

**Reference elements in body** MUST be detailed, prefixed with "MUST"/"REQUIRED", with integration approach.

### Step 4: Generate Image

1. **Backup existing** `cover.png` if regenerating
2. **Check image generation skills**; if multiple, ask preference
3. **Process references** from prompt frontmatter:
   - `direct` usage → pass via `--ref` (use ref-capable backend)
   - `style`/`palette` → extract traits, append to prompt
4. **Generate**: Call skill with prompt file, output path, aspect ratio
5. On failure: auto-retry once

### Step 5: Completion Report

```
Cover Generated!

Topic: [topic]
Type: [type] | Palette: [palette] | Rendering: [rendering]
Text: [text] | Mood: [mood] | Font: [font] | Aspect: [ratio]
Title: [title or "visual only"]
Language: [lang] | Watermark: [enabled/disabled]
References: [N images or "extracted style" or "none"]
Location: [directory path]

Files:
✓ source-{slug}.{ext}
✓ prompts/cover.md
✓ cover.png
```

## 摄影封面模式（photo）流程

仅在 `--mode photo` 或触发词命中时使用。完整版式与验收：
[design-system.md](references/photo-cover/design-system.md) ｜ [acceptance.md](references/photo-cover/acceptance.md)

### Progress Checklist

```
Photo Cover Progress:
- [ ] Step P0: 确认公众号名称（缺失必问）⛔
- [ ] Step P1: 检索并比较 5 张 Pexels 照片，自动择优
- [ ] Step P2: 扩图（向左自然延伸），首次通过即锁定底图
- [ ] Step P3: 中文排版（栏目 + 两/三行主标题）
- [ ] Step P4: inspect / finalize 输出与版本保存
- [ ] Step P5: 交付报告（含照片来源）
```

| Step | 关键要求 |
|------|----------|
| **P0** | 未提供 `--account` 时先问“你的公众号名称是什么？”并等待回答；**不得**从旧样板、目录或历史文章推断。默认只显示名称，不加 EP/期数/分隔符 |
| **P1** | 用当前可用的联网能力（优先 agent-reach 网页搜索流程）在 Pexels 搜 5 张具体照片，查看原页、横向尺寸和可下载性后自动择优；仅 `--pick-photo` 或用户明确要求时才列 1–5 候选等待选择。不选外国人物；人物来源无法证实中国背景时改用无人场景（并排除画面边缘的手、半身、镜面人像） |
| **P2** | 保留原图与来源；只等比缩放/平移，主体放右侧；调用图像生成能力（如 `aiset-image-gen` / 内置 imagegen）向左延伸环境，扩图阶段不加文字、不新增无关物件、不重绘手部。首次扩图检查通过即锁定整张结果为底图，**不做**例行接缝修正/羽化/回贴原图；不合格则调提示重扩并另存 |
| **P3** | 按 [EP46 排版参数](references/photo-cover/design-system.md#ep46-确认版排版与保真流程)：栏目 x≈52/y≈64、22–24px；主标题 x≈52/y≈132、52–54px 粗黑体、行顶距≈72px、略宽字距；按留白与语义选两行或三行，不拆词组、各行同字号同字重 |
| **P4** | 用输出工具检查真实尺寸并版本化保存（见下）。宽高比偏差 >1% 或源图分辨率不足时报错重做构图，不拉伸、不默认放大。一键流水线（`scripts/main.ts photo`）已在脚本内完成尺寸校验与 1080×460 落盘，P4 只需核对结果行里的 `width/height` |
| **P5** | 交付预览、绝对路径、准确尺寸、生成方式摘要与照片署名/原页链接 |

### 输出工具

```text
<node> <skill>/scripts/cover-output.mjs inspect  --input <图片> --width 1080 --height 460 [--node-modules <dir>]
<node> <skill>/scripts/cover-output.mjs finalize --input <生成图> --account "公众号名称" --topic "主题短名" \
        --width 1080 --height 460 [--output-dir <dir>] [--episode <n>] [--allow-upscale] [--node-modules <dir>]
```

- 依赖 `sharp`：优先使用环境已有依赖并通过 `--node-modules` 传入；缺失时工具直接报错不会自动安装，确需安装需经用户同意后在 `scripts/` 目录执行一次 `npm install`。
- 工具只做尺寸整理与不覆盖保存（自动 `_V2`/`_V3`），不改版式；尺寸以工具输出的实际值为准，不只凭文件名或提示词声称。
- 摄影模式不套用图形模式的 EXTEND.md 水印偏好；只有用户明确要求时才算署名/水印。

### Completion Report

```
Photo Cover Generated!

Account: [公众号名称]（默认无 EP；显式要求时为 EP07）
Title: [逐行标题]
Photo: [Pexels 原页链接 / 作者] ｜ Candidates compared: 5
Base: [锁定底图文件名] ｜ Outpaint: left-extended
Size: [1080x460 实测尺寸] ｜ Version: [V1/V2/...]
Location: [绝对路径]
```

## Image Modification

| Action | Steps |
|--------|-------|
| **Regenerate** | Backup → Update prompt file FIRST → Regenerate |
| **Change dimension** | Backup → Confirm new value → Update prompt → Regenerate |

## Composition Principles

- **Whitespace**: 40-60% breathing room
- **Visual anchor**: Main element centered or offset left
- **Characters**: Simplified silhouettes; NO realistic humans
- **Title**: Use exact title from user/source; never invent

## Extension Support

Custom configurations via EXTEND.md. See **Step 0** for paths.

Supports: Watermark | Preferred dimensions | Default aspect/output | Quick mode | Custom palettes | Language

Schema: [references/config/preferences-schema.md](references/config/preferences-schema.md)

## References

**Dimensions**: [text.md](references/dimensions/text.md) | [mood.md](references/dimensions/mood.md) | [font.md](references/dimensions/font.md)
**Palettes**: [references/palettes/](references/palettes/)
**Renderings**: [references/renderings/](references/renderings/)
**Types**: [references/types.md](references/types.md)
**Auto-Selection**: [references/auto-selection.md](references/auto-selection.md)
**Style Presets**: [references/style-presets.md](references/style-presets.md)
**Compatibility**: [references/compatibility.md](references/compatibility.md)
**Visual Elements**: [references/visual-elements.md](references/visual-elements.md)
**Workflow**: [confirm-options.md](references/workflow/confirm-options.md) | [prompt-template.md](references/workflow/prompt-template.md) | [reference-images.md](references/workflow/reference-images.md)
**Photo Cover**: [design-system.md](references/photo-cover/design-system.md) | [acceptance.md](references/photo-cover/acceptance.md) | 样板 [assets/photo-cover/](assets/photo-cover/)
**Photo Pipeline**: [scripts/main.ts](scripts/main.ts) ｜ 字体 [assets/fonts/](assets/fonts/) ｜ 依赖 [package.json](package.json)
**Output Tool**: [scripts/cover-output.mjs](scripts/cover-output.mjs) | 测试 [cover-output.test.mjs](scripts/cover-output.test.mjs)
**Config**: [preferences-schema.md](references/config/preferences-schema.md) | [first-time-setup.md](references/config/first-time-setup.md) | [watermark-guide.md](references/config/watermark-guide.md)
