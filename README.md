# aiset_skills

English | [中文](./README.zh.md)

Skills shared by aiset for improving daily work efficiency with Claude Code.

## Prerequisites

- Node.js environment installed
- Ability to run `npx bun` commands

## Installation

### Quick Install (Recommended)

```bash
npx skills add icodebase-cn/aiset_skills
```

### Register as Plugin Marketplace

Run the following command in Claude Code:

```bash
/plugin marketplace add icodebase-cn/aiset_skills
```

### Install Skills

**Option 1: Via Browse UI**

1. Select **Browse and install plugins**
2. Select **aiset_skills**
3. Select the plugin(s) you want to install
4. Select **Install now**

**Option 2: Direct Install**

```bash
# Install specific plugin
/plugin install content-skills@aiset_skills
/plugin install ai-generation-skills@aiset_skills
/plugin install utility-skills@aiset_skills
```

**Option 3: Ask the Agent**

Simply tell Claude Code:

> Please install Skills from github.com/icodebase-cn/aiset_skills

**Option 4: Use AISet Client Directly**

Download: https://aiqianji.com/download/

Type "/" in the chat interface to invoke skills directly.

### Available Plugins

| Plugin | Description | Skills |
|--------|-------------|--------|
| **content-skills** | Content generation and publishing | [xhs-images](#aiset-xhs-images), [infographic](#aiset-infographic), [cover-image](#aiset-cover-image), [slide-deck](#aiset-slide-deck), [comic](#aiset-comic), [article-illustrator](#aiset-article-illustrator), [post-to-x](#aiset-post-to-x), [post-to-wechat](#aiset-post-to-wechat), [manga-drama](#aiset-manga-drama), [manga-style-video](#aiset-manga-style-video) |
| **ai-generation-skills** | AI-powered generation backends | [image-gen](#aiset-image-gen), [danger-gemini-web](#aiset-danger-gemini-web), [seedance-video](#aiset-seedance-video) |
| **utility-skills** | Utility tools for content processing | [url-to-markdown](#aiset-url-to-markdown), [danger-x-to-markdown](#aiset-danger-x-to-markdown), [compress-image](#aiset-compress-image), [format-markdown](#aiset-format-markdown), [wechat-article-extractor](#aiset-wechat-article-extractor), [markdown-to-html](#aiset-markdown-to-html), [find-skills](#find-skills), [obsidian-skills](#obsidian-skills), [obsidian-bases](#obsidian-bases), [obsidian-markdown](#obsidian-markdown), [remotion-best-practices](#remotion-best-practices), [skill-creator](#skill-creator), [volcengine-video-understanding](#aiset-volcengine-video-understanding) |
| **marketing-skills** | Marketing growth and conversion optimization | [product-marketing-context](#product-marketing-context), [seo-audit](#seo-audit), [copywriting](#copywriting), [page-cro](#page-cro), [signup-flow-cro](#signup-flow-cro), [onboarding-cro](#onboarding-cro), [analytics-tracking](#analytics-tracking), [content-strategy](#content-strategy), [customer-research](#customer-research), [pricing-strategy](#pricing-strategy) |
| **writing-skills** | Creative writing and storytelling | [salt-story](#salt-story), [fiction-writer](#fiction-writer) |

## Update Skills

To update skills to the latest version:

1. Run `/plugin` in Claude Code
2. Switch to **Marketplaces** tab (use arrow keys or Tab)
3. Select **aiset_skills**
4. Choose **Update marketplace**

You can also **Enable auto-update** to get the latest versions automatically.

![Update Skills](./screenshots/update-plugins.png)

## Available Skills

Skills are organized into three categories:

### Content Skills

Content generation and publishing skills.

#### aiset-manga-drama

Manga drama generator - creates comic-style short dramas based on Seedance. Supports automatic storyboard script generation with a character image as the base.

```bash
# Generate manga drama with character image
/aiset-manga-drama generate --image /path/to/character.png --theme "campus life" --scenes 3

# From custom script
/aiset-manga-drama from-script --script my_drama.json --image /path/to/character.png
```

**Built-in Scene Types**: `introduction` (character entry), `action` (action scene), `emotion` (emotion expression), `interaction` (interaction scene), `ending` (closing shot)

#### aiset-manga-style-video

Manga-style video generator - specialized in generating anime-style animated videos. 8 built-in manga style templates, supports image-to-video.

```bash
# Basic generation with Japanese style
/aiset-manga-style-video "A girl reading under cherry blossoms"

# Specify style
/aiset-manga-style-video "Landscape painting" --style chinese
/aiset-manga-style-video "Cute animals" --style cartoon
/aiset-manga-style-video "Rural scenery" --style ghibli

# With reference image
/aiset-manga-style-video "Grandma making dumplings" --style japanese --image ~/Desktop/character.png
```

**8 Manga Styles**:
- `japanese` - Japanese healing style (default)
- `ghibli` - Studio Ghibli style
- `chinese` - Chinese ink wash style
- `cartoon` - American cartoon style
- `sketch` - Pencil sketch
- `watercolor` - Watercolor hand-drawn
- `manga_comic` - Japanese manga
- `chibi` - Q-style cute


#### aiset-xhs-images

Xiaohongshu (RedNote) infographic series generator. Breaks down content into 1-10 cartoon-style infographics with **Style × Layout** two-dimensional system.

```bash
# Auto-select style and layout
/aiset-xhs-images posts/ai-future/article.md

# Specify style
/aiset-xhs-images posts/ai-future/article.md --style notion

# Specify layout
/aiset-xhs-images posts/ai-future/article.md --layout dense

# Combine style and layout
/aiset-xhs-images posts/ai-future/article.md --style tech --layout list

# Direct content input
/aiset-xhs-images 今日星座运势
```

**Styles** (visual aesthetics): `cute` (default), `fresh`, `warm`, `bold`, `minimal`, `retro`, `pop`, `notion`, `chalkboard`

**Style Previews**:

| | | |
|:---:|:---:|:---:|
| ![cute](./screenshots/xhs-images-styles/cute.webp) | ![fresh](./screenshots/xhs-images-styles/fresh.webp) | ![warm](./screenshots/xhs-images-styles/warm.webp) |
| cute | fresh | warm |
| ![bold](./screenshots/xhs-images-styles/bold.webp) | ![minimal](./screenshots/xhs-images-styles/minimal.webp) | ![retro](./screenshots/xhs-images-styles/retro.webp) |
| bold | minimal | retro |
| ![pop](./screenshots/xhs-images-styles/pop.webp) | ![notion](./screenshots/xhs-images-styles/notion.webp) | ![chalkboard](./screenshots/xhs-images-styles/chalkboard.webp) |
| pop | notion | chalkboard |

**Layouts** (information density):
| Layout | Density | Best for |
|--------|---------|----------|
| `sparse` | 1-2 pts | Covers, quotes |
| `balanced` | 3-4 pts | Regular content |
| `dense` | 5-8 pts | Knowledge cards, cheat sheets |
| `list` | 4-7 items | Checklists, rankings |
| `comparison` | 2 sides | Before/after, pros/cons |
| `flow` | 3-6 steps | Processes, timelines |

**Layout Previews**:

| | | |
|:---:|:---:|:---:|
| ![sparse](./screenshots/xhs-images-layouts/sparse.webp) | ![balanced](./screenshots/xhs-images-layouts/balanced.webp) | ![dense](./screenshots/xhs-images-layouts/dense.webp) |
| sparse | balanced | dense |
| ![list](./screenshots/xhs-images-layouts/list.webp) | ![comparison](./screenshots/xhs-images-layouts/comparison.webp) | ![flow](./screenshots/xhs-images-layouts/flow.webp) |
| list | comparison | flow |

#### aiset-infographic

Generate professional infographics with 20 layout types and 17 visual styles. Analyzes content, recommends layout×style combinations, and generates publication-ready infographics.

```bash
# Auto-recommend combinations based on content
/aiset-infographic path/to/content.md

# Specify layout
/aiset-infographic path/to/content.md --layout pyramid

# Specify style (default: craft-handmade)
/aiset-infographic path/to/content.md --style technical-schematic

# Specify both
/aiset-infographic path/to/content.md --layout funnel --style corporate-memphis

# With aspect ratio
/aiset-infographic path/to/content.md --aspect portrait
```

**Options**:
| Option | Description |
|--------|-------------|
| `--layout <name>` | Information layout (20 options) |
| `--style <name>` | Visual style (17 options, default: craft-handmade) |
| `--aspect <ratio>` | landscape (16:9), portrait (9:16), square (1:1) |
| `--lang <code>` | Output language (en, zh, ja, etc.) |

**Layouts** (information structure):

| Layout | Best For |
|--------|----------|
| `bridge` | Problem-solution, gap-crossing |
| `circular-flow` | Cycles, recurring processes |
| `comparison-table` | Multi-factor comparisons |
| `do-dont` | Correct vs incorrect practices |
| `equation` | Formula breakdown, input-output |
| `feature-list` | Product features, bullet points |
| `fishbone` | Root cause analysis |
| `funnel` | Conversion processes, filtering |
| `grid-cards` | Multiple topics, overview |
| `iceberg` | Surface vs hidden aspects |
| `journey-path` | Customer journey, milestones |
| `layers-stack` | Technology stack, layers |
| `mind-map` | Brainstorming, idea mapping |
| `nested-circles` | Levels of influence, scope |
| `priority-quadrants` | Eisenhower matrix, 2x2 |
| `pyramid` | Hierarchy, Maslow's needs |
| `scale-balance` | Pros vs cons, weighing |
| `timeline-horizontal` | History, chronological events |
| `tree-hierarchy` | Org charts, taxonomy |
| `venn` | Overlapping concepts |

**Layout Previews**:

| | | |
|:---:|:---:|:---:|
| ![bridge](./screenshots/infographic-layouts/bridge.webp) | ![circular-flow](./screenshots/infographic-layouts/circular-flow.webp) | ![comparison-table](./screenshots/infographic-layouts/comparison-table.webp) |
| bridge | circular-flow | comparison-table |
| ![do-dont](./screenshots/infographic-layouts/do-dont.webp) | ![equation](./screenshots/infographic-layouts/equation.webp) | ![feature-list](./screenshots/infographic-layouts/feature-list.webp) |
| do-dont | equation | feature-list |
| ![fishbone](./screenshots/infographic-layouts/fishbone.webp) | ![funnel](./screenshots/infographic-layouts/funnel.webp) | ![grid-cards](./screenshots/infographic-layouts/grid-cards.webp) |
| fishbone | funnel | grid-cards |
| ![iceberg](./screenshots/infographic-layouts/iceberg.webp) | ![journey-path](./screenshots/infographic-layouts/journey-path.webp) | ![layers-stack](./screenshots/infographic-layouts/layers-stack.webp) |
| iceberg | journey-path | layers-stack |
| ![mind-map](./screenshots/infographic-layouts/mind-map.webp) | ![nested-circles](./screenshots/infographic-layouts/nested-circles.webp) | ![priority-quadrants](./screenshots/infographic-layouts/priority-quadrants.webp) |
| mind-map | nested-circles | priority-quadrants |
| ![pyramid](./screenshots/infographic-layouts/pyramid.webp) | ![scale-balance](./screenshots/infographic-layouts/scale-balance.webp) | ![timeline-horizontal](./screenshots/infographic-layouts/timeline-horizontal.webp) |
| pyramid | scale-balance | timeline-horizontal |
| ![tree-hierarchy](./screenshots/infographic-layouts/tree-hierarchy.webp) | ![venn](./screenshots/infographic-layouts/venn.webp) | |
| tree-hierarchy | venn | |

**Styles** (visual aesthetics):

| Style | Description |
|-------|-------------|
| `craft-handmade` (Default) | Hand-drawn illustration, paper craft aesthetic |
| `claymation` | 3D clay figures, playful stop-motion |
| `kawaii` | Japanese cute, big eyes, pastel colors |
| `storybook-watercolor` | Soft painted illustrations, whimsical |
| `chalkboard` | Colorful chalk on black board |
| `cyberpunk-neon` | Neon glow on dark, futuristic |
| `bold-graphic` | Comic style, halftone dots, high contrast |
| `aged-academia` | Vintage science, sepia sketches |
| `corporate-memphis` | Flat vector people, vibrant fills |
| `technical-schematic` | Blueprint, isometric 3D, engineering |
| `origami` | Folded paper forms, geometric |
| `pixel-art` | Retro 8-bit, nostalgic gaming |
| `ui-wireframe` | Grayscale boxes, interface mockup |
| `subway-map` | Transit diagram, colored lines |
| `ikea-manual` | Minimal line art, assembly style |
| `knolling` | Organized flat-lay, top-down |
| `lego-brick` | Toy brick construction, playful |

**Style Previews**:

| | | |
|:---:|:---:|:---:|
| ![craft-handmade](./screenshots/infographic-styles/craft-handmade.webp) | ![claymation](./screenshots/infographic-styles/claymation.webp) | ![kawaii](./screenshots/infographic-styles/kawaii.webp) |
| craft-handmade | claymation | kawaii |
| ![storybook-watercolor](./screenshots/infographic-styles/storybook-watercolor.webp) | ![chalkboard](./screenshots/infographic-styles/chalkboard.webp) | ![cyberpunk-neon](./screenshots/infographic-styles/cyberpunk-neon.webp) |
| storybook-watercolor | chalkboard | cyberpunk-neon |
| ![bold-graphic](./screenshots/infographic-styles/bold-graphic.webp) | ![aged-academia](./screenshots/infographic-styles/aged-academia.webp) | ![corporate-memphis](./screenshots/infographic-styles/corporate-memphis.webp) |
| bold-graphic | aged-academia | corporate-memphis |
| ![technical-schematic](./screenshots/infographic-styles/technical-schematic.webp) | ![origami](./screenshots/infographic-styles/origami.webp) | ![pixel-art](./screenshots/infographic-styles/pixel-art.webp) |
| technical-schematic | origami | pixel-art |
| ![ui-wireframe](./screenshots/infographic-styles/ui-wireframe.webp) | ![subway-map](./screenshots/infographic-styles/subway-map.webp) | ![ikea-manual](./screenshots/infographic-styles/ikea-manual.webp) |
| ui-wireframe | subway-map | ikea-manual |
| ![knolling](./screenshots/infographic-styles/knolling.webp) | ![lego-brick](./screenshots/infographic-styles/lego-brick.webp) | |
| knolling | lego-brick | |

#### aiset-cover-image

Generate cover images for articles with 5 dimensions: Type × Palette × Rendering × Text × Mood. Combines 9 color palettes with 6 rendering styles for 54 unique combinations.

```bash
# Auto-select all dimensions based on content
/aiset-cover-image path/to/article.md

# Quick mode: skip confirmation, use auto-selection
/aiset-cover-image path/to/article.md --quick

# Specify dimensions (5D system)
/aiset-cover-image path/to/article.md --type conceptual --palette cool --rendering digital
/aiset-cover-image path/to/article.md --text title-subtitle --mood bold

# Style presets (backward-compatible shorthand)
/aiset-cover-image path/to/article.md --style blueprint

# Specify aspect ratio (default: 16:9)
/aiset-cover-image path/to/article.md --aspect 2.35:1

# Visual only (no title text)
/aiset-cover-image path/to/article.md --no-title
```

**Five Dimensions**:
- **Type**: `hero`, `conceptual`, `typography`, `metaphor`, `scene`, `minimal`
- **Palette**: `warm`, `elegant`, `cool`, `dark`, `earth`, `vivid`, `pastel`, `mono`, `retro`
- **Rendering**: `flat-vector`, `hand-drawn`, `painterly`, `digital`, `pixel`, `chalk`
- **Text**: `none`, `title-only` (default), `title-subtitle`, `text-rich`
- **Mood**: `subtle`, `balanced` (default), `bold`

#### aiset-slide-deck

Generate professional slide deck images from content. Creates comprehensive outlines with style instructions, then generates individual slide images.

```bash
# From markdown file
/aiset-slide-deck path/to/article.md

# With style and audience
/aiset-slide-deck path/to/article.md --style corporate
/aiset-slide-deck path/to/article.md --audience executives

# Target slide count
/aiset-slide-deck path/to/article.md --slides 15

# Outline only (no image generation)
/aiset-slide-deck path/to/article.md --outline-only

# With language
/aiset-slide-deck path/to/article.md --lang zh
```

**Options**:

| Option | Description |
|--------|-------------|
| `--style <name>` | Visual style: preset name or `custom` |
| `--audience <type>` | Target: beginners, intermediate, experts, executives, general |
| `--lang <code>` | Output language (en, zh, ja, etc.) |
| `--slides <number>` | Target slide count (8-25 recommended, max 30) |
| `--outline-only` | Generate outline only, skip images |
| `--prompts-only` | Generate outline + prompts, skip images |
| `--images-only` | Generate images from existing prompts |
| `--regenerate <N>` | Regenerate specific slide(s): `3` or `2,5,8` |

**Style System**:

Styles are built from 4 dimensions: **Texture** × **Mood** × **Typography** × **Density**

| Dimension | Options |
|-----------|---------|
| Texture | clean, grid, organic, pixel, paper |
| Mood | professional, warm, cool, vibrant, dark, neutral |
| Typography | geometric, humanist, handwritten, editorial, technical |
| Density | minimal, balanced, dense |

**Presets** (pre-configured dimension combinations):

| Preset | Dimensions | Best For |
|--------|------------|----------|
| `blueprint` (default) | grid + cool + technical + balanced | Architecture, system design |
| `chalkboard` | organic + warm + handwritten + balanced | Education, tutorials |
| `corporate` | clean + professional + geometric + balanced | Investor decks, proposals |
| `minimal` | clean + neutral + geometric + minimal | Executive briefings |
| `sketch-notes` | organic + warm + handwritten + balanced | Educational, tutorials |
| `watercolor` | organic + warm + humanist + minimal | Lifestyle, wellness |
| `dark-atmospheric` | clean + dark + editorial + balanced | Entertainment, gaming |
| `notion` | clean + neutral + geometric + dense | Product demos, SaaS |
| `bold-editorial` | clean + vibrant + editorial + balanced | Product launches, keynotes |
| `editorial-infographic` | clean + cool + editorial + dense | Tech explainers, research |
| `fantasy-animation` | organic + vibrant + handwritten + minimal | Educational storytelling |
| `intuition-machine` | clean + cool + technical + dense | Technical docs, academic |
| `pixel-art` | pixel + vibrant + technical + balanced | Gaming, developer talks |
| `scientific` | clean + cool + technical + dense | Biology, chemistry, medical |
| `vector-illustration` | clean + vibrant + humanist + balanced | Creative, children's content |
| `vintage` | paper + warm + editorial + balanced | Historical, heritage |

**Style Previews**:

| | | |
|:---:|:---:|:---:|
| ![blueprint](./screenshots/slide-deck-styles/blueprint.webp) | ![chalkboard](./screenshots/slide-deck-styles/chalkboard.webp) | ![bold-editorial](./screenshots/slide-deck-styles/bold-editorial.webp) |
| blueprint | chalkboard | bold-editorial |
| ![corporate](./screenshots/slide-deck-styles/corporate.webp) | ![dark-atmospheric](./screenshots/slide-deck-styles/dark-atmospheric.webp) | ![editorial-infographic](./screenshots/slide-deck-styles/editorial-infographic.webp) |
| corporate | dark-atmospheric | editorial-infographic |
| ![fantasy-animation](./screenshots/slide-deck-styles/fantasy-animation.webp) | ![intuition-machine](./screenshots/slide-deck-styles/intuition-machine.webp) | ![minimal](./screenshots/slide-deck-styles/minimal.webp) |
| fantasy-animation | intuition-machine | minimal |
| ![notion](./screenshots/slide-deck-styles/notion.webp) | ![pixel-art](./screenshots/slide-deck-styles/pixel-art.webp) | ![scientific](./screenshots/slide-deck-styles/scientific.webp) |
| notion | pixel-art | scientific |
| ![sketch-notes](./screenshots/slide-deck-styles/sketch-notes.webp) | ![vector-illustration](./screenshots/slide-deck-styles/vector-illustration.webp) | ![vintage](./screenshots/slide-deck-styles/vintage.webp) |
| sketch-notes | vector-illustration | vintage |
| ![watercolor](./screenshots/slide-deck-styles/watercolor.webp) | | |
| watercolor | | |

After generation, slides are automatically merged into `.pptx` and `.pdf` files for easy sharing.

#### aiset-comic

Knowledge comic creator with flexible art style × tone combinations. Creates original educational comics with detailed panel layouts and sequential image generation.

```bash
# From source material (auto-selects art + tone)
/aiset-comic posts/turing-story/source.md

# Specify art style and tone
/aiset-comic posts/turing-story/source.md --art manga --tone warm
/aiset-comic posts/turing-story/source.md --art ink-brush --tone dramatic

# Use preset (includes special rules)
/aiset-comic posts/turing-story/source.md --style ohmsha
/aiset-comic posts/turing-story/source.md --style wuxia

# Specify layout and aspect ratio
/aiset-comic posts/turing-story/source.md --layout cinematic
/aiset-comic posts/turing-story/source.md --aspect 16:9

# Specify language
/aiset-comic posts/turing-story/source.md --lang zh

# Direct content input
/aiset-comic "The story of Alan Turing and the birth of computer science"
```

**Options**:
| Option | Values |
|--------|--------|
| `--art` | `ligne-claire` (default), `manga`, `realistic`, `ink-brush`, `chalk` |
| `--tone` | `neutral` (default), `warm`, `dramatic`, `romantic`, `energetic`, `vintage`, `action` |
| `--style` | `ohmsha`, `wuxia`, `shoujo` (presets with special rules) |
| `--layout` | `standard` (default), `cinematic`, `dense`, `splash`, `mixed`, `webtoon` |
| `--aspect` | `3:4` (default, portrait), `4:3` (landscape), `16:9` (widescreen) |
| `--lang` | `auto` (default), `zh`, `en`, `ja`, etc. |

**Art Styles** (rendering technique):

| Art Style | Description |
|-----------|-------------|
| `ligne-claire` | Uniform lines, flat colors, European comic tradition (Tintin, Logicomix) |
| `manga` | Large eyes, manga conventions, expressive emotions |
| `realistic` | Digital painting, realistic proportions, sophisticated |
| `ink-brush` | Chinese brush strokes, ink wash effects |
| `chalk` | Chalkboard aesthetic, hand-drawn warmth |

**Tones** (mood/atmosphere):

| Tone | Description |
|------|-------------|
| `neutral` | Balanced, rational, educational |
| `warm` | Nostalgic, personal, comforting |
| `dramatic` | High contrast, intense, powerful |
| `romantic` | Soft, beautiful, decorative elements |
| `energetic` | Bright, dynamic, exciting |
| `vintage` | Historical, aged, period authenticity |
| `action` | Speed lines, impact effects, combat |

**Presets** (art + tone + special rules):

| Preset | Equivalent | Special Rules |
|--------|-----------|---------------|
| `ohmsha` | manga + neutral | Visual metaphors, NO talking heads, gadget reveals |
| `wuxia` | ink-brush + action | Qi effects, combat visuals, atmospheric elements |
| `shoujo` | manga + romantic | Decorative elements, eye details, romantic beats |

**Layouts** (panel arrangement):
| Layout | Panels/Page | Best for |
|--------|-------------|----------|
| `standard` | 4-6 | Dialogue, narrative flow |
| `cinematic` | 2-4 | Dramatic moments, establishing shots |
| `dense` | 6-9 | Technical explanations, timelines |
| `splash` | 1-2 large | Key moments, revelations |
| `mixed` | 3-7 varies | Complex narratives, emotional arcs |
| `webtoon` | 3-5 vertical | Ohmsha tutorials, mobile reading |

**Layout Previews**:

| | | |
|:---:|:---:|:---:|
| ![standard](./screenshots/comic-layouts/standard.webp) | ![cinematic](./screenshots/comic-layouts/cinematic.webp) | ![dense](./screenshots/comic-layouts/dense.webp) |
| standard | cinematic | dense |
| ![splash](./screenshots/comic-layouts/splash.webp) | ![mixed](./screenshots/comic-layouts/mixed.webp) | ![webtoon](./screenshots/comic-layouts/webtoon.webp) |
| splash | mixed | webtoon |

#### aiset-article-illustrator

Smart article illustration skill with Type × Style two-dimension approach. Analyzes article structure, identifies positions requiring visual aids, and generates illustrations.

```bash
# Auto-select type and style based on content
/aiset-article-illustrator path/to/article.md

# Specify type
/aiset-article-illustrator path/to/article.md --type infographic

# Specify style
/aiset-article-illustrator path/to/article.md --style blueprint

# Combine type and style
/aiset-article-illustrator path/to/article.md --type flowchart --style notion
```

**Types** (information structure):

| Type | Description | Best For |
|------|-------------|----------|
| `infographic` | Data visualization, charts, metrics | Technical articles, data analysis |
| `scene` | Atmospheric illustration, mood rendering | Narrative, personal stories |
| `flowchart` | Process diagrams, step visualization | Tutorials, workflows |
| `comparison` | Side-by-side, before/after contrast | Product comparisons |
| `framework` | Concept maps, relationship diagrams | Methodologies, architecture |
| `timeline` | Chronological progression | History, project progress |

**Styles** (visual aesthetics):

| Style | Description | Best For |
|-------|-------------|----------|
| `notion` (default) | Minimalist hand-drawn line art | Knowledge sharing, SaaS, productivity |
| `elegant` | Refined, sophisticated | Business, thought leadership |
| `warm` | Friendly, approachable | Personal growth, lifestyle |
| `minimal` | Ultra-clean, zen-like | Philosophy, minimalism |
| `blueprint` | Technical schematics | Architecture, system design |
| `watercolor` | Soft artistic with natural warmth | Lifestyle, travel, creative |
| `editorial` | Magazine-style infographic | Tech explainers, journalism |
| `scientific` | Academic precise diagrams | Biology, chemistry, technical |

**Style Previews**:

| | | |
|:---:|:---:|:---:|
| ![notion](./screenshots/article-illustrator-styles/notion.webp) | ![elegant](./screenshots/article-illustrator-styles/elegant.webp) | ![warm](./screenshots/article-illustrator-styles/warm.webp) |
| notion | elegant | warm |
| ![minimal](./screenshots/article-illustrator-styles/minimal.webp) | ![blueprint](./screenshots/article-illustrator-styles/blueprint.webp) | ![watercolor](./screenshots/article-illustrator-styles/watercolor.webp) |
| minimal | blueprint | watercolor |
| ![editorial](./screenshots/article-illustrator-styles/editorial.webp) | ![scientific](./screenshots/article-illustrator-styles/scientific.webp) | |
| editorial | scientific | |

#### aiset-post-to-x

Post content and articles to X (Twitter). Supports regular posts with images and X Articles (long-form Markdown). Uses real Chrome with CDP to bypass anti-automation.

```bash
# Post with text
/aiset-post-to-x "Hello from Claude Code!"

# Post with images
/aiset-post-to-x "Check this out" --image photo.png

# Post X Article
/aiset-post-to-x --article path/to/article.md
```

#### aiset-post-to-wechat

Post content to WeChat Official Account (微信公众号). Two modes available:

**Image-Text (贴图)** - Multiple images with short title/content:

```bash
/aiset-post-to-wechat 贴图 --markdown article.md --images ./photos/
/aiset-post-to-wechat 贴图 --markdown article.md --image img1.png --image img2.png --image img3.png
/aiset-post-to-wechat 贴图 --title "标题" --content "内容" --image img1.png --submit
```

**Article (文章)** - Full markdown/HTML with rich formatting:

```bash
/aiset-post-to-wechat 文章 --markdown article.md
/aiset-post-to-wechat 文章 --markdown article.md --theme grace
/aiset-post-to-wechat 文章 --html article.html
```

**Publishing Methods**:

| Method | Speed | Requirements |
|--------|-------|--------------|
| API (Recommended) | Fast | API credentials |
| Browser | Slow | Chrome, login session |

**API Configuration** (for faster publishing):

```bash
# Add to .aiset_skills/.env (project-level) or ~/.aiset_skills/.env (user-level)
WECHAT_APP_ID=your_app_id
WECHAT_APP_SECRET=your_app_secret
```

To obtain credentials:
1. Visit https://developers.weixin.qq.com/platform/
2. Go to: 我的业务 → 公众号 → 开发密钥
3. Create development key and copy AppID/AppSecret
4. Add your machine's IP to the whitelist

**Browser Method** (no API setup needed): Requires Google Chrome. First run opens browser for QR code login (session preserved).

#### aiset-manga-drama

Manga drama generator - creates comic-style short dramas based on Seedance. Supports automatic storyboard script generation with a character image as the base.

```bash
# Generate manga drama with character image
/aiset-manga-drama generate --image /path/to/character.png --theme "campus life" --scenes 3

# From custom script
/aiset-manga-drama from-script --script my_drama.json --image /path/to/character.png
```

**Built-in Scene Types**: `introduction` (character entry), `action` (action scene), `emotion` (emotion expression), `interaction` (interaction scene), `ending` (closing shot)

#### aiset-manga-style-video

Manga-style video generator - specialized in generating anime-style animated videos. 8 built-in manga style templates, supports image-to-video.

```bash
# Basic generation with Japanese style
/aiset-manga-style-video "A girl reading under cherry blossoms"

# Specify style
/aiset-manga-style-video "Landscape painting" --style chinese
/aiset-manga-style-video "Cute animals" --style cartoon
/aiset-manga-style-video "Rural scenery" --style ghibli

# With reference image
/aiset-manga-style-video "Grandma making dumplings" --style japanese --image ~/Desktop/character.png
```

**8 Manga Styles**:
- `japanese` - Japanese healing style (default)
- `ghibli` - Studio Ghibli style
- `chinese` - Chinese ink wash style
- `cartoon` - American cartoon style
- `sketch` - Pencil sketch
- `watercolor` - Watercolor hand-drawn
- `manga_comic` - Japanese manga
- `chibi` - Q-style cute

### AI Generation Skills

AI-powered generation backends.

#### aiset-image-gen

AI SDK-based image generation using official OpenAI, Google and DashScope (Aliyun Tongyi Wanxiang) APIs. Supports text-to-image, reference images, aspect ratios, and quality presets.

```bash
# Basic generation (auto-detect provider)
/aiset-image-gen --prompt "A cute cat" --image cat.png

# With aspect ratio
/aiset-image-gen --prompt "A landscape" --image landscape.png --ar 16:9

# High quality (2k)
/aiset-image-gen --prompt "A banner" --image banner.png --quality 2k

# Specific provider
/aiset-image-gen --prompt "A cat" --image cat.png --provider openai

# DashScope (Aliyun Tongyi Wanxiang)
/aiset-image-gen --prompt "一只可爱的猫" --image cat.png --provider dashscope

# With reference images (Google multimodal only)
/aiset-image-gen --prompt "Make it blue" --image out.png --ref source.png
```

**Options**:
| Option | Description |
|--------|-------------|
| `--prompt`, `-p` | Prompt text |
| `--promptfiles` | Read prompt from files (concatenated) |
| `--image` | Output image path (required) |
| `--provider` | `google`, `openai` or `dashscope` (default: google) |
| `--model`, `-m` | Model ID |
| `--ar` | Aspect ratio (e.g., `16:9`, `1:1`, `4:3`) |
| `--size` | Size (e.g., `1024x1024`) |
| `--quality` | `normal` or `2k` (default: normal) |
| `--ref` | Reference images (Google multimodal only) |

**Environment Variables** (see [Environment Configuration](#environment-configuration) for setup):
| Variable | Description | Default |
|----------|-------------|---------|
| `OPENAI_API_KEY` | OpenAI API key | - |
| `GOOGLE_API_KEY` | Google API key | - |
| `DASHSCOPE_API_KEY` | DashScope API key (Aliyun) | - |
| `OPENAI_IMAGE_MODEL` | OpenAI model | `gpt-image-1.5` |
| `GOOGLE_IMAGE_MODEL` | Google model | `gemini-3-pro-image-preview` |
| `DASHSCOPE_IMAGE_MODEL` | DashScope model | `z-image-turbo` |
| `OPENAI_BASE_URL` | Custom OpenAI endpoint | - |
| `GOOGLE_BASE_URL` | Custom Google endpoint | - |
| `DASHSCOPE_BASE_URL` | Custom DashScope endpoint | - |

**Provider Auto-Selection**:
1. If `--provider` specified → use it
2. If only one API key available → use that provider
3. If multiple available → default to Google

#### aiset-danger-gemini-web

Interacts with Gemini Web to generate text and images.

**Text Generation:**

```bash
/aiset-danger-gemini-web "Hello, Gemini"
/aiset-danger-gemini-web --prompt "Explain quantum computing"
```

**Image Generation:**

```bash
/aiset-danger-gemini-web --prompt "A cute cat" --image cat.png
/aiset-danger-gemini-web --promptfiles system.md content.md --image out.png
```

#### aiset-seedance-video

Generate AI videos using ByteDance Seedance. Supports text-to-video and image-to-video, with multiple model options.

```bash
# Text-to-video
/aiset-seedance-video create --prompt "A cute cat yawning at the camera" --wait --download ~/Desktop

# Image-to-video from local file
/aiset-seedance-video create --prompt "Character slowly turns head and smiles" --image /path/to/photo.jpg --wait --download ~/Desktop

# First + last frame
/aiset-seedance-video create --prompt "Flower blooms from bud to full blossom" --image first.jpg --last-frame last.jpg --wait --download ~/Desktop

# Custom parameters
/aiset-seedance-video create --prompt "City nightscape timelapse" --ratio 21:9 --duration 8 --resolution 1080p --wait --download ~/Desktop
```

**Supported Models**:
- `doubao-seedance-1-5-pro-251215` (default, with audio)
- `doubao-seedance-1-0-pro-250428`
- `doubao-seedance-1-0-pro-fast-250528`
- `doubao-seedance-1-0-lite-t2v-250219` (text-to-video only)
- `doubao-seedance-1-0-lite-i2v-250219` (image-to-video with reference images)

### Marketing Skills

Marketing growth and conversion optimization skills. Migrated from [Marketing Skills](https://github.com/coreyhaines31/marketingskills) and localized, focused on SaaS and software product marketing automation.

#### product-marketing-context

Product Marketing Context - Create and maintain product marketing foundation documents, defining product positioning, target audience, value proposition, and competitive differentiation. The foundation for all other marketing skills.

**Triggers**: product marketing, marketing context, product positioning, target audience, value proposition

**Use Cases**:
- Establish marketing foundation before new product launch
- Redefine product positioning and audience
- Ensure team alignment on product messaging
- Communicate product information to external partners

#### seo-audit

SEO Audit & Optimization - Audit, diagnose, and optimize website SEO issues to improve search engine rankings. Analyzes technical SEO, content SEO, and backlink profile.

**Triggers**: SEO audit, search engine optimization, website ranking, SEO diagnosis, keyword optimization

**Use Cases**:
- Pre-launch SEO foundation check
- Diagnose ranking drops
- Regular SEO health monitoring
- Competitor SEO strategy analysis

#### copywriting

Marketing Copywriting - Write, rewrite, and optimize marketing copy for homepages, landing pages, product pages, ad copy, and more.

**Triggers**: copywriting, marketing copy, landing page copy, ad copy, product description

**Use Cases**:
- Create copy for new pages
- Optimize existing copy for conversion
- Create A/B test variations
- Write ad campaign copy

#### page-cro

Page Conversion Rate Optimization - Optimize conversion rates for marketing pages including homepages, landing pages, and product pages.

**Triggers**: conversion rate optimization, CRO, landing page optimization, page optimization, conversion improvement

**Use Cases**:
- Establish conversion foundation for new pages
- Diagnose conversion rate drops
- Design and analyze A/B tests
- Optimize seasonal campaign pages

#### signup-flow-cro

Signup Flow Optimization - Optimize user registration, login, and trial activation flows to reduce friction and improve activation rates.

**Triggers**: signup flow optimization, login flow optimization, user activation, trial conversion, signup conversion rate

**Use Cases**:
- Optimize new user registration experience
- Diagnose signup flow abandonment
- Improve trial-to-paid conversion
- Integrate social login

#### onboarding-cro

User Onboarding Optimization - Optimize new user first-run experience and activation flows to help users quickly discover product value.

**Triggers**: user onboarding, new user activation, first-run experience, product guidance, user education

**Use Cases**:
- Design new user onboarding flow
- Improve user activation rates
- Guide users to discover new features
- Create user education materials

#### analytics-tracking

Analytics & Tracking - Set up, improve, and audit website analytics tracking and measurement systems.

**Triggers**: analytics, tracking setup, conversion tracking, event tracking, data audit

**Use Cases**:
- Establish data tracking for new websites
- Audit data accuracy
- Build conversion funnel analysis
- Create custom reports

#### content-strategy

Content Strategy Planning - Plan and execute content marketing strategies, determining content themes, formats, publishing schedules, and distribution channels.

**Triggers**: content strategy, content planning, content marketing, content calendar, content themes

**Use Cases**:
- Develop content strategy for new brands
- Plan organic traffic growth
- Create SEO-friendly content
- Build lead generation content strategy

#### customer-research

Customer Research - Conduct, analyze, and synthesize customer research to deeply understand customer needs, pain points, and behavior patterns.

**Triggers**: customer research, user research, needs analysis, user interviews, customer insights

**Use Cases**:
- Research user needs for new products
- Discover product improvement opportunities
- Create user personas
- Gather user insights for marketing strategy

#### pricing-strategy

Pricing Strategy - Help make pricing decisions, product packaging, and monetization strategy.

**Triggers**: pricing strategy, price optimization, product pricing, monetization strategy, price testing

**Use Cases**:
- Determine pricing for new products
- Adjust pricing for existing products
- Redesign product tiers
- Optimize revenue strategy

### Writing Skills

Creative writing and storytelling skills.

#### salt-story

Salt Selection Story Writing - Generate plot-twisting, engaging, non-AI-tasting Zhihu Salt Selection paid stories. Designed for Zhihu's paid content platform, specializing in building suspense, creating twists, and developing characters.

**Triggers**: salt story, Zhihu story, paid story, story writing, write story, salt selection

**Use Cases**:
- Create stories for Zhihu Salt Selection submissions
- Write short stories suitable for paid reading
- Practice suspense and twist-based storytelling
- Create monetizable story content

**Story Characteristics**:
- Gripping openings with immediate conflict
- Fast-paced, high-density plotting
- Three-dimensional characters with flaws
- Natural plot twists with proper foreshadowing
- Authentic, non-AI writing style

#### fiction-writer

Chinese creative writing skill combining story generation and human-touch polishing in one. Two modes: **Generation Mode** (turn a theme/idea into a complete, gripping Chinese short story with hooks, escalation, and anti-AI-language) and **Polish Mode** (polish your own writing by only removing AI-scent, preserving your voice and presence).

**Generation Mode** — write a new story:

```
Help me write a wuxia short story about a scholar who can't fight, trapped in a deadly jianghu scheme
```

**Generation Mode** — get options first:

```
Generate a story for me, give me some directions to choose from first
```

**Generation Mode** — reference a classic structure without copying:

```
Use the "fall from grace and comeback" structure from God of Cookery, but set it in a cultivation world
```

**Polish Mode** — refine your own writing:

```
I wrote this, help me polish it but don't change too much:
[paste your text]
```

**Polish Mode** — remove AI taste:

```
This text has too much AI flavor, make it sound like a real person wrote it:
[paste text]
```

**Supported Genres**: Wuxia, Cultivation/Xianxia, Suspense/Mystery, Modern Workplace/Urban, Sci-Fi, Romance/Emotional, Short-drama style, Web novel samples

**Key Features**:
- Option-based prewrite flow before drafting (emotion, pressure relationship, conflict arena)
- 9 classic beat cards (R/S/E/P categories) for remix without copying protected works
- Genre-aware quality rubrics (7 genres with reader promise + specific checkpoints)
- Anti-AI-language gate (8 high-risk signal types + replacement reference)
- Post-edit checklist with per-change documentation
- 2 complete case studies (original vs AI-polish-fail vs correct-polish, three versions side by side)

**License**: MIT

### Utility Skills

Utility tools for content processing.

#### aiset-wechat-article-extractor

Extract metadata and content from WeChat Official Account articles. Parses WeChat article URLs (`mp.weixin.qq.com`) to extract title, author, description, publish time, and content.

```bash
# Auto extract when providing a WeChat article URL
/aiset-wechat-article-extractor https://mp.weixin.qq.com/s/...
```

#### aiset-url-to-markdown

Fetch any URL via Chrome CDP and convert to clean markdown. Supports two capture modes for different scenarios.

```bash
# Auto mode (default) - capture when page loads
/aiset-url-to-markdown https://example.com/article

# Wait mode - for login-required pages
/aiset-url-to-markdown https://example.com/private --wait

# Save to specific file
/aiset-url-to-markdown https://example.com/article -o output.md
```

**Capture Modes**:
| Mode | Description | Best For |
|------|-------------|----------|
| Auto (default) | Captures immediately after page load | Public pages, static content |
| Wait (`--wait`) | Waits for user signal before capture | Login-required, dynamic content |

**Options**:
| Option | Description |
|--------|-------------|
| `<url>` | URL to fetch |
| `-o <path>` | Output file path |
| `--wait` | Wait for user signal before capturing |
| `--timeout <ms>` | Page load timeout (default: 30000) |

#### aiset-danger-x-to-markdown

Converts X (Twitter) content to markdown format. Supports tweet threads and X Articles.

```bash
# Convert tweet to markdown
/aiset-danger-x-to-markdown https://x.com/username/status/123456

# Save to specific file
/aiset-danger-x-to-markdown https://x.com/username/status/123456 -o output.md

# JSON output
/aiset-danger-x-to-markdown https://x.com/username/status/123456 --json

# Download media (images/videos) to local files
/aiset-danger-x-to-markdown https://x.com/username/status/123456 --download-media
```

**Supported URLs:**
- `https://x.com/<user>/status/<id>`
- `https://twitter.com/<user>/status/<id>`
- `https://x.com/i/article/<id>`

**Authentication:** Uses environment variables (`X_AUTH_TOKEN`, `X_CT0`) or Chrome login for cookie-based auth.

#### aiset-compress-image

Compress images to reduce file size while maintaining quality.

```bash
/aiset-compress-image path/to/image.png
/aiset-compress-image path/to/images/ --quality 80
```

#### aiset-format-markdown

Format plain text or markdown files with proper frontmatter, titles, summaries, headings, bold, lists, and code blocks.

```bash
# Format a markdown file
/aiset-format-markdown path/to/article.md

# Format with specific output
/aiset-format-markdown path/to/draft.md
```

**Workflow**:
1. Read source file and analyze content structure
2. Check/create YAML frontmatter (title, slug, summary, coverImage)
3. Handle title: use existing, extract from H1, or generate candidates
4. Apply formatting: headings, bold, lists, code blocks, quotes
5. Save to `{filename}-formatted.md`
6. Run typography script: ASCII→fullwidth quotes, CJK spacing, autocorrect

**Frontmatter Fields**:
| Field | Processing |
|-------|------------|
| `title` | Use existing, extract H1, or generate candidates |
| `slug` | Infer from file path or generate from title |
| `summary` | Generate engaging summary (100-150 chars) |
| `coverImage` | Check for `imgs/cover.png` in same directory |

**Formatting Rules**:
| Element | Format |
|---------|--------|
| Titles | `#`, `##`, `###` hierarchy |
| Key points | `**bold**` |
| Parallel items | `-` unordered or `1.` ordered lists |
| Code/commands | `` `inline` `` or ` ```block``` ` |
| Quotes | `>` blockquote |

#### aiset-markdown-to-html

Converts Markdown files to styled HTML with WeChat-compatible themes. Supports code highlighting, math, PlantUML, footnotes, alerts, and infographics.

```bash
# Basic conversion (uses default theme)
/aiset-markdown-to-html article.md

# With specific theme (default, grace, simple)
/aiset-markdown-to-html article.md --theme grace
```

#### find-skills

A discovery helper for the agent-skills ecosystem. It maps user goals to searchable keywords, finds candidate skills with `npx skills`, and suggests concrete install commands.

#### obsidian-skills

An Obsidian-focused skill bundle for knowledge-work workflows, combining note authoring, structured views, and canvas-based organization in one package.

#### obsidian-bases

Build and maintain Obsidian Bases (`.base`) with reliable YAML structure, including multi-view setups, filter logic, computed formulas, and summary fields.

#### obsidian-markdown

Work with Obsidian Flavored Markdown safely: wikilinks, embeds, callouts, metadata/frontmatter, tags, and other vault-native syntax conventions.

#### remotion-best-practices

A rule-driven reference set for building Remotion videos in React, with patterns for timing, composition design, captions, transitions, assets, and rendering quality.

#### skill-creator

Methodology for designing and iterating skills: compact SKILL.md writing, progressive-loading structure, and clean separation of scripts, references, and assets.

#### aiset-volcengine-video-understanding

Volcengine video understanding - analyzes video content using Volcengine Ark video understanding API. Uploads videos via Files API (recommended, up to 512MB), supports video content analysis, object recognition, action understanding, etc.

```bash
# Basic video analysis
/aiset-volcengine-video-understanding /path/to/video.mp4 "Describe the content of this video"

# Video Q&A
/aiset-volcengine-video-understanding /path/to/video.mp4 "What characters appear in the video?"

# Emotion analysis
/aiset-volcengine-video-understanding /path/to/video.mp4 "Analyze the emotional changes of the characters in the video"

# Specify model and FPS
/aiset-volcengine-video-understanding /path/to/video.mp4 "Summarize the key points of the video" --model doubao-seed-2-0-pro-260215 --fps 2
```

**Supported Models**:
- `doubao-seed-2-0-pro-260215` (default)
- `doubao-seed-2-0-lite-250728`
- `doubao-seed-1-6-251015`

**Key Features**:
- Upload videos up to 512MB via Files API
- Video content analysis, scene/character/action recognition
- Video Q&A based on content
- Automatic video description and summary generation
- Files stored for 7 days for reuse

#### Skill Provenance and Personal Repos

Many skills in this repository are adapted from BaoYu's skill work and then refined for local workflows, tooling, and prompt styles. Source repository: [https://github.com/JimLiu/baoyu-skills](https://github.com/JimLiu/baoyu-skills).
The practical recommendation is to keep a personal skills repository: each person can version their own conventions, templates, scripts, and domain-specific defaults instead of relying on one shared baseline forever.

## Environment Configuration

Some skills require API keys or custom configuration. Environment variables can be set in `.env` files:

**Load Priority** (higher priority overrides lower):
1. CLI environment variables (e.g., `OPENAI_API_KEY=xxx /aiset-image-gen ...`)
2. `process.env` (system environment)
3. `<cwd>/.aiset_skills/.env` (project-level)
4. `~/.aiset_skills/.env` (user-level)

**Setup**:

```bash
# Create user-level config directory
mkdir -p ~/.aiset_skills

# Create .env file
cat > ~/.aiset_skills/.env << 'EOF'
# OpenAI
OPENAI_API_KEY=sk-xxx
OPENAI_IMAGE_MODEL=gpt-image-1.5
# OPENAI_BASE_URL=https://api.openai.com/v1

# Google
GOOGLE_API_KEY=xxx
GOOGLE_IMAGE_MODEL=gemini-3-pro-image-preview
# GOOGLE_BASE_URL=https://generativelanguage.googleapis.com/v1beta

# DashScope (Aliyun Tongyi Wanxiang)
DASHSCOPE_API_KEY=sk-xxx
DASHSCOPE_IMAGE_MODEL=z-image-turbo
# DASHSCOPE_BASE_URL=https://dashscope.aliyuncs.com/api/v1
EOF
```

**Project-level config** (for team sharing):

```bash
mkdir -p .aiset_skills
# Add .aiset_skills/.env to .gitignore to avoid committing secrets
echo ".aiset_skills/.env" >> .gitignore
```

## Customization

All skills support customization via `EXTEND.md` files. Create an extension file to override default styles, add custom configurations, or define your own presets.

**Extension paths** (checked in priority order):
1. `.aiset_skills/<skill-name>/EXTEND.md` - Project-level (for team/project-specific settings)
2. `~/.aiset_skills/<skill-name>/EXTEND.md` - User-level (for personal preferences)

**Example**: To customize `aiset-cover-image` with your brand colors:

```bash
mkdir -p .aiset_skills/aiset-cover-image
```

Then create `.aiset_skills/aiset-cover-image/EXTEND.md`:

```markdown
## Custom Palettes

### corporate-tech
- Primary colors: #1a73e8, #4A90D9
- Background: #F5F7FA
- Accent colors: #00B4D8, #48CAE4
- Decorative hints: Clean lines, subtle gradients
- Best for: SaaS, enterprise, technical
```

The extension content will be loaded before skill execution and override defaults.

## Disclaimer

### aiset-danger-gemini-web

This skill uses the Gemini Web API (reverse-engineered).

**Warning:** This project uses unofficial API access via browser cookies. Use at your own risk.

- First run opens a browser to authenticate with Google
- Cookies are cached for subsequent runs
- No guarantees on API stability or availability

**Supported browsers** (auto-detected): Google Chrome, Chrome Canary/Beta, Chromium, Microsoft Edge

**Proxy configuration**: If you need a proxy to access Google services (e.g., in China), set environment variables inline:

```bash
HTTP_PROXY=http://127.0.0.1:7890 HTTPS_PROXY=http://127.0.0.1:7890 /aiset-danger-gemini-web "Hello"
```

### aiset-danger-x-to-markdown

This skill uses a reverse-engineered X (Twitter) API.

**Warning:** This is NOT an official API. Use at your own risk.

- May break without notice if X changes their API
- Account restrictions possible if API usage detected
- First use requires consent acknowledgment
- Authentication via environment variables or Chrome login

## License

MIT
