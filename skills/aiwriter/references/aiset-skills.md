# aiset_skills 项目参考

> 千集技术团队的开源 AI 技能插件集，用于各类 AI Agent（Claude Code / OpenCode / Hermes Agent 等）。MIT 协议。
> 仓库：https://github.com/icodebase-cn/aiset_skills

## 五大插件类别

| 类别 | 插件名 | 核心技能 |
|------|--------|---------|
| content-skills | 内容生成和发布 | xhs-images, infographic, cover-image, slide-deck, comic, article-illustrator, post-to-x, post-to-wechat, manga-drama, manga-style-video |
| ai-generation-skills | AI生成后端 | image-gen, danger-gemini-web, seedance-video |
| utility-skills | 内容处理工具 | url-to-markdown, danger-x-to-markdown, compress-image, format-markdown, wechat-article-extractor, markdown-to-html, find-skills, obsidian-skills, skill-creator, volcengine-video-understanding 等 |
| marketing-skills | 营销增长 | product-marketing-context, seo-audit, copywriting, page-cro, signup-flow-cro, onboarding-cro, analytics-tracking, content-strategy, customer-research, pricing-strategy |
| writing-skills | 创意写作 | salt-story（盐选故事） |

## 关键技能参数速查

- **aiset-xhs-images**: 9风格 × 6布局（sparse/balanced/dense/list/comparison/flow）
- **aiset-infographic**: 20布局 × 17风格 = 340组合
- **aiset-cover-image**: 五维系统（类型×配色×渲染×文字×氛围），54种效果
- **aiset-comic**: 5画风 × 7基调，3预设（欧姆社/武侠/少女），6分镜布局
- **aiset-manga-drama**: 基于Seedance，5种分镜类型
- **aiset-manga-style-video**: 8漫画风格模板，支持图生视频
- **aiset-image-gen**: 多服务商（OpenAI/Google/阿里通义万相），自动选择
- **aiset-seedance-video**: 字节Seedance，支持首帧+末帧指定
- **aiset-post-to-wechat**: 贴图模式和文章模式，API/浏览器两种发布方式
- **aiset-post-to-x**: Chrome CDP绕反自动化检测

## 安装方式

```bash
# 一行命令
npx skills add icodebase-cn/aiset_skills

# 或注册插件市场
/plugin marketplace add icodebase-cn/aiset_skills

# 或下载千集客户端 → 聊天界面输入"/"调用
# 下载：https://aiqianji.com/download/
```

## 营销技能组来源

基于 [coreyhaines31/marketingskills](https://github.com/coreyhaines31/marketingskills) 迁移并本地化，聚焦 SaaS 和软件产品营销自动化。

## 技能来源声明

部分技能在宝玉老师（JimLiu/baoyu-skills）和苍何（freestylefly/canghe-skills）的技能基础上二次修改和本地化。仓库鼓励每人维护自己的技能仓库。

## 环境配置

- 优先级：命令行环境变量 > process.env > `<cwd>/.aiset_skills/.env`（项目级） > `~/.aiset_skills/.env`（用户级）
- 支持 EXTEND.md 自定义扩展（项目级 `.aiset_skills/<skill-name>/EXTEND.md` 或用户级 `~/.aiset_skills/<skill-name>/EXTEND.md`）
