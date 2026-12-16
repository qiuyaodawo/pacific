# Pacific 用户使用指南（User Guide）

本指南介绍如何启动、配置并使用 **Pacific** 多模态视频研究工作台，完成从视频导入、时间轴浏览、精准片段提问、按需视觉精读到结构化产物导出的完整流程。

---

## 1. 核心概念速览

- **工作区（Workspace）**：按主题组织视频与对话的容器（例如「分布式系统课程」「前端性能优化调研」）。同一工作区内的多个视频支持跨视频联合检索与横向对比。
- **视频资源（Media Asset）**：支持本地视频文件（如 `.mp4` / `.mkv` / `.mov`）与在线视频链接（Bilibili / YouTube）。导入后后台自动完成探针解析、字幕提取或句级 ASR 转写、语义章节切分与场景变化关键帧抽取。
- **渐进式按需视觉（Agentic Vision）**：平时仅索引轻量关键帧与字幕；当你询问画面细节（公式、PPT 表格、终端报错、代码截图）时，Agent 会自动调用 `vision_inspect_frames` 抽取对应区间的高清帧交给 VLM 精读。
- **技能（Skill）**：封装好的场景化分析工作流，位于 `skills/<id>/` 目录，支持零代码热加载。
- **产物（Artifact）**：对话或 Skill 生成的结构化研究文档，在右侧画布中以专属视图渲染，支持多版本切换与一键导出。

---

## 2. 安装与启动

### 2.1 配置环境变量

在仓库根目录复制环境变量模板并填入 Google AI Studio API Key：

```powershell
cp .env.example .env
```

编辑 `.env`：

```env
GEMINI_API_KEY=your_google_ai_studio_api_key_here
```

> 如果暂时没有 API Key，可使用下文提到的 `-Provider demo` 离线体验工作台全部交互流程。

### 2.2 启动 Web 工作台（推荐）

仓库根目录提供一键脚本，自动拉起数据库、FastAPI 后端与 Vite 前端，退出时自动清理子进程：

```powershell
# 默认模式：Docker PostgreSQL 17 (pgvector) + Google AI Studio
.\start-web.cmd

# 零 Docker 轻量模式（本地 SQLite，无需安装 Docker）
.\scripts\start-web.ps1 -DbMode sqlite

# 完全离线 Demo 模式（SQLite + 模拟模型，不消耗 API 额度）
.\scripts\start-web.ps1 -DbMode sqlite -Provider demo
```

启动后浏览器会自动打开前端页面（默认 `http://localhost:5173`，后端 API 运行在 `http://127.0.0.1:8000`）。

### 2.3 启动 MyGo 原生桌面端

如需体验原生桌面窗口、系统原生文件选择器与大视频零拷贝 HTTP Range 秒开：

```powershell
# 开发热重载模式
.\start-desktop.cmd

# 打包并运行独立可执行文件
.\scripts\start-desktop.ps1 -Mode build
```

---

## 3. 三栏工作台使用指南

Pacific 桌面端与宽屏 Web 采用三栏独立滚动布局（窄屏/移动端自动折叠为顶部三标签切换）。

### 3.1 顶部导航栏（TopBar）

- **左侧**：点击 **Pacific** 标识随时返回工作台；通过下拉框切换工作区，或点击 **新建工作区（New Workspace）** 创建新合集。
- **右侧**：
  - **太阳 / 月亮图标**：一键切换浅色模式与深色模式。
  - **设置（Settings）**：打开设置页面，配置语言、主题、Runtime 与 Retriever。
  - **Web / Desktop 徽标**：指示当前运行环境。

### 3.2 左栏：播放器与媒体工作室

左栏采用**顶部播放器固定 + 下方四标签分段**设计，避免浏览章节或关键帧时视频被滚出视野：

1. **顶部视频播放器**
   - 标题行显示当前视频名称、解析状态（`就绪 / 解析中 / 等待中 / 失败`）以及右侧的「切换视频」快捷按钮。
   - 播放器底部提供播放/暂停、进度条拖动、静音切换及等宽时间码（`mm:ss / mm:ss`）。
2. **时间范围选择器（Range Selector）**
   - 紧贴播放器下方，支持直接拖动起止滑块，或点击 **起点（Start）** / **终点（End）** 将当前播放时刻钉选为区间边界。
   - 点击 **附加 `[mm:ss–mm:ss]`（Attach）**，即可将该视频片段绑定到中栏对话输入框中，让 Agent 聚焦分析这一小段内容。
3. **四标签分段面板**
   - **章节（Chapters）**：展示自动生成的语义章节与摘要，当前播放位置所在章节自动高亮，点击任意章节立即跳转播放。
   - **关键帧（Keyframes）**：以双列网格展示场景变化抽帧，处于当前选中时间范围内的关键帧会以 Teal 边框高亮，点击任意帧即可跳转。
   - **媒体（Media）**：查看当前工作区的全部视频与解析状态，点击右上角刷新按钮可更新解析进度，点击视频条目切换播放。
   - **技能（Skills）**：浏览已加载的场景 Skill，点击即可在当前工作区一键启动；修改 `skills/` 文件后点击右上角刷新按钮热重载。
4. **底部固定导入栏**
   - 无论当前处于哪个标签页，底部始终提供 **导入本地（Import Local）** 与 **导入链接（Import URL）** 按钮：
     - **桌面端**点击「导入本地」会弹出系统原生文件选择器（支持多选）。
     - **Web 端**点击「导入本地」后输入服务端可访问的本地路径（如 `E:/videos/lecture01.mp4`）。
     - 点击「导入链接」可粘贴 Bilibili 或 YouTube 链接自动下载并建立索引。

### 3.3 中栏：研究对话流（Research Stream）

1. **发起提问**
   - 在底部输入框输入问题，按 `Enter` 发送（`Shift + Enter` 换行）。
   - 如果已从左栏附加了时间范围或选中了某个 Skill，输入框上方会显示对应标签芯片，可随时点击 `×` 取消。
   - 生成过程中可随时点击 **停止（Stop）** 中断流式输出。
2. **透明的推理与证据卡片**
   - **路由标识**：顶栏显示当前对话走的是快速问答（`fast_chat`）还是深度技能图（`deep_skill_graph`）。
   - **执行计划确认（HITL）**：复杂任务触发人工确认时，会展示计划步骤卡片，点击 **确认并执行（Approve & Run）** 继续运行。
   - **MCP 工具调用卡片**：可折叠展开查看 Agent 调用的检索/字幕工具名称、入参及结果摘要。
   - **视觉帧检查卡片（VLM Frame Inspection）**：展示 Agent 按需截取的高清帧缩略图与视觉观察结论，点击任意帧可精准跳转到对应时刻。
   - **可点击时间引用**：回复正文中的 `[mm:ss]` 均为可点击链接；即使引用来自当前工作区的**其他视频**，点击后也会自动切换视频并跳转到对应秒数。
   - **断言核验徽标（Claim Verification）**：显示本轮回答的引用核验通过数（如 `4/4`），如有未完全匹配项可展开查看具体提示。

### 3.4 右栏：产物画布（Artifact Canvas）

当运行 Skill 或请求生成结构化文档时，产物会自动流式写入右侧画布，并根据类型自动匹配渲染视图：

| 渲染类型 | 适用场景 | 交互特性 |
|---|---|---|
| `structured_report` | 技术调研报告、录屏排错分析 | 分节卡片、要点列表、点击引用跳转、底部核心要点高亮 |
| `study_deck` | 网课学习笔记与自测 | 顶部切换「笔记（Notes）」与「闪卡（Flashcards）」，支持点击翻卡与上一张/下一张 |
| `comparison_matrix` | 多视频横向对比 | 统一维度的多视频对比表格、单元格时间戳跳转与总结建议 |
| `markdown` | 自由格式长文 | 清晰的 Markdown 排版与时间戳引用跳转 |

- **版本切换**：顶栏下拉框可在同一会话产生的多个产物版本（如 `v1`、`v2`）之间切换。
- **导出产物**：选择导出格式后点击 **导出（Export）** 下载到本地，支持：
  - `Markdown + Frames`（带关键帧引用的 Markdown）
  - `Obsidian Note`（适配 Obsidian 双链与 Frontmatter 的笔记）
  - `JSON Export`（原始结构化 JSON）

---

## 4. 内置场景 Skill 实战

| Skill ID | 名称 | 适用范围 | 视觉模式 | 典型用法 |
|---|---|---|---|---|
| `course-study-notes` | Course Study Notes & Flashcards | 单视频或整个工作区 | 按需精读 (`on_demand`) | 导入网课或公开课后一键生成带时间戳的学习笔记、核心概念与复习闪卡 |
| `tech-debug-screencast` | Tech Debug Screencast Analyzer | 单视频 | 高精度视觉 (`high`) | 导入终端录屏或 Bug 复现视频，自动精读堆栈报错、CLI 命令并提炼复现步骤与修复方案 |
| `multi-video-comparison` | Multi-Video Comparison Matrix | 多视频工作区 | 按需精读 (`on_demand`) | 在同一工作区导入 2 个以上同类评测/教程视频，按统一维度生成带证据锚点的横向对比矩阵 |

**自定义扩展**：在 `skills/<your-skill>/` 下新建 `manifest.yaml`、`SKILL.md` 与 `schema.json`（格式参考 [skill-spec.md](file:///e:/code/demo/01_videoagent/docs/contracts/skill-spec.md)），回到左栏「技能」标签点击刷新按钮即可热加载，无需重启服务。

---

## 5. 设置页（Settings）说明

点击顶部栏右上角的 **设置（Settings）** 进入设置页，所有更改自动保存至浏览器本地并在后续对话中生效：

1. **应用语言（Application Language）**：在 **English** 与 **中文 (简体)** 之间即时切换全站界面语言。
2. **外观主题（Appearance）**：选择 **浅色模式（Light）**、**深色模式（Dark）** 或 **跟随系统（System）**。
3. **运行时（Agent Runtime）**：查看后端注册的全部 Runtime 及其可用状态（例如默认 `LangGraph`，以及已配置密钥的外部 SDK 适配器），选择当前执行引擎。
4. **检索器（Retriever Strategy）**：在线切换检索策略：
   - `pg_hierarchical_hybrid`（默认）：层次化语义章节 + `pgvector` 向量检索 + 全文 BM25/FTS + RRF 融合。
   - `zero_vector_tree`：无向量依赖的纯树状章节/关键词对照检索策略。

---

## 6. 常见问题排查（FAQ）

- **导入视频后状态一直显示 `pending` 或 `parsing`？**
  - 长视频的 ASR 转写与关键帧抽取需要一定时间，可在左栏「媒体」标签点击刷新按钮查看最新状态；若持续失败，请检查后端终端日志以及 `.env` 中的 `GEMINI_API_KEY` 与网络连通性（可运行 `cd backend && uv run python scripts/verify_live_gemini.py` 验证）。
- **本地没有安装 Docker 怎么办？**
  - 使用 SQLite 模式启动即可：`.\scripts\start-web.ps1 -DbMode sqlite`。
- **想先体验界面和功能，但暂时没有 API Key？**
  - 使用离线 Demo 模式：`.\scripts\start-web.ps1 -DbMode sqlite -Provider demo`。
- **大体积本地视频（数百 MB 以上）在 Web 端拖动卡顿？**
  - 推荐使用 MyGo 桌面端（`.\start-desktop.cmd`），其内置的本地 HTTP Range 代理可直接零拷贝流式读取本地磁盘视频。
