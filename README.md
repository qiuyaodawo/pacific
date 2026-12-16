# Pacific — 可插拔多场景 Video Agent 工作台

`Pacific` 是一个轻量、开箱即用、面向多场景视频分析与跨视频调研的开源 Video Agent 平台。围绕 **「渐进式多模态时间轴 + 可插拔 Skill + 可插拔 Agent Runtime + 可插拔检索策略」** 构建，使用 **MyGo (`egoist/mygo`)** 原生桌面壳 + **React 19** 三栏工作台 + **Python FastAPI** 核心引擎 + **PostgreSQL 17 (`pgvector`)** 单一基础设施底座。

> 详细功能说明与操作教程请查阅 [用户使用指南（User Guide）](docs/user-guide.md)。

## 核心特性

- **渐进式按需视觉（Agentic Vision）**：原生字幕优先，无字幕走句级时间戳 ASR；画面仅做场景变化轻量抽帧索引，分析期由 Agent 按需调用 `vision_inspect_frames` 抽取高清帧交 VLM 精读并缓存结果。
- **可插拔 Agent Runtime（MCP 契约统一）**：9 个标准视频工具通过 MCP 暴露，支持 `LangGraph`（默认双轨 Router + StateGraph + Checkpoint）以及 `Claude Agent SDK`、`OpenAI Agents / Codex SDK`、`Vercel AI SDK` 扩展适配。
- **分层混合式 Skill 系统**：在 `skills/<id>/` 下通过 `manifest.yaml` + `SKILL.md` + `schema.json` 零代码热加载场景策略（内置网课笔记 `course-study-notes`、技术录屏诊断 `tech-debug-screencast`、多视频横评 `multi-video-comparison`），并开放代码级 Exporter（Markdown + Frames / Obsidian / JSON）。
- **可插拔检索策略**：支持 `pg_hierarchical_hybrid`（默认：层次化语义章节 + `pgvector(768)` + 全文 BM25/FTS + RRF 融合）与 `zero_vector_tree`（零向量对照）在线切换。
- **双模数据库与异步队列**：主线支持 PostgreSQL 17（`pgvector` + `tsvector` + `FOR UPDATE SKIP LOCKED` 队列 + Alembic 迁移），同时兼容本地零 Docker SQLite 模式以便快速体验。
- **MyGo 原生桌面端**：纯 Go 无 CGO，内置 `127.0.0.1` 本地视频 HTTP Range 代理（零拷贝秒开大视频）、系统文件选择器与 Python Sidecar 托管。

## 快速开始

### 一键启动脚本（推荐）

仓库根目录提供了完整拉起数据库、后端与前端/桌面的脚本（退出时自动清理子进程）：

```powershell
# 1. 启动 Web 工作台（默认：Docker PostgreSQL 17 + Google AI Studio）
.\start-web.cmd

#    可选：零 Docker SQLite 模式 / Demo 离线模式 / 不自动打开浏览器
.\scripts\start-web.ps1 -DbMode sqlite -Provider demo -NoBrowser

# 2. 启动 MyGo 原生桌面端（热重载开发模式）
.\start-desktop.cmd

#    打包并运行独立桌面可执行文件（或加 -BuildOnly 仅打包）
.\scripts\start-desktop.ps1 -Mode build
```

### 1. 环境与密钥配置

```bash
cp .env.example .env
```

在 `.env` 中填入你的 Google AI Studio API Key：

```env
GEMINI_API_KEY=your_google_ai_studio_api_key_here
```

默认模型配置（已预设在 `.env.example` 与 `Settings` 中）：
- LLM / VLM：`gemini-4-hydrogen`
- ASR：`gemini-transcribe-1`
- Embedding：`gemini-embedding-2`（`output_dimensionality=768`）

### 2. 启动数据库

**方式 A：PostgreSQL 17 + `pgvector`（推荐生产/完整特性）**

```powershell
docker compose up -d
cd backend
uv sync --python 3.12
uv run alembic upgrade head
```

**方式 B：零 Docker 本地 SQLite 模式（快速体验）**

```powershell
$env:PACIFIC_DATABASE_URL = "sqlite+aiosqlite:///E:/code/demo/01_videoagent/.pacific_data/pacific.db"
cd backend
uv sync --python 3.12
```

### 3. 启动后端与工作台

```powershell
# 验证 Google AI Studio Key 与模型连通性
cd backend
uv run python scripts/verify_live_gemini.py

# 启动 FastAPI 核心引擎（如仅做离线/无额度体验可设 PACIFIC_MODEL_PROVIDER=demo 与 PACIFIC_ASR_PROVIDER=demo）
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Web 工作台：**

```powershell
cd apps/web
pnpm install
pnpm dev
```

**MyGo 桌面端（Windows / macOS / Linux，需 Go 1.27+ 与 `mygo` CLI）：**

```powershell
cd apps/desktop-mygo
mygo generate
go test ./...
mygo dev
```

## 扩展指南

- **新增场景 Skill**：在 `skills/<your-skill>/` 新建 `manifest.yaml`、`SKILL.md` 与 `schema.json`，调用 `POST /api/skills/reload` 热加载即可在工作台启用。
- **新增检索策略**：实现 `backend/app/core/protocols.py` 中的 `RetrieverProvider` 协议并在 `backend/app/main.py` 注册至 `retrievers` 注册表。
- **新增 Agent Runtime**：实现 `AgentRuntimeAdapter` 协议并挂载 `PacificToolbox` / 内置 MCP Server，按 `UnifiedAgentEvent` 输出事件流即可接入前端画布与工具卡片。

## 验证与质量门禁

```powershell
cd backend
uv run python scripts/check_boundaries.py
uv run ruff check app tests
uv run pytest -v

cd ../apps/web
pnpm exec tsc --noEmit
pnpm build

cd ../apps/desktop-mygo
go test -v ./...
go build ./...
```
