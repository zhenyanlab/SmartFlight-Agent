# SmartFlight - Intelligent Flight-Discovery Agent

**[项目铁律](AGENTS.md)　语义判断必须由大模型完成。模型根据需求和每次执行结果动态选择工具，禁止固定业务流程。每次改完必须通过真实用户入口做点对点测试。**

### 当前旅行 Agent

聊天入口每轮创建独立的 LangChain `create_agent`，由 LangGraph 执行模型与工具之间的循环。`TodoListMiddleware` 管理可修改的任务清单。模型使用原生工具调用，右侧展示任务清单、公开选择依据、实际返回和复核。技术详情可查看当步开放的工具及参数。

- [主调度](backend/src/smartflight/services/trip_graph.py) 提供旅行工具，由模型结合当前原话、历史、偏好和结果填写机场、日期、人数、城市及预算等参数。初步 Trip 提取只作上下文，不再用缺失的中间字段隐藏工具；机票直接复用模型参数，避免重复语义提取。唯一的旅行 Agent 决定查询、补查、追问或交付。
- [景点筛选和路线](backend/src/smartflight/services/visit_graph.py) 接收当前 ReAct 模型直接提交的逐日安排，只校验地点来源与日程参数。筛选工具按需选择，不强制“筛选→另一次模型编排→另一次模型复核”。模型读取实际结果后自行决定补查、修订或结束。
- 支持模型选择一批独立工具，包括额度内不同关键词的补查。工具按运行并发上限执行以保护共享状态，业务调用顺序不预设。无效批次向模型返回关联的工具反馈、剩余额度和具体字段错误；不由程序补齐语义参数。
- 计划、筛选和路线工具按需使用，`finish` / `ask` 是交付或追问接口，不要求固定业务阶段；保留参数合法性、来源校验和全局执行上限。主 Agent 不保存跨轮工具消息，历史条件与业务结果保存在 MySQL。
- 本地运行需要 Python 3.11 以上。当前隔离验收入口为 http://127.0.0.1:8015；8001/8010 为此前实例。参见[修改报告](docs/changes-2026-12-08.md)、[HTML修改报告](docs/changes-2026-12-08.html)和[上海四轮对比验收](docs/reports/shanghai-comparison-2026-12-08.html)。主要流程已验证，内容准确性仍有部分失败，未宣称23项全量通过。

> An intelligent flight discovery platform developed as part of the NUS CS5260 course.

## Quick Start

### Prerequisites

- Python 3.11+
- Node.js 20+
- (Optional) Docker / Dev Containers

### Development

**Option 1: DevContainer (recommended)**

1. Open in VS Code/Cursor
2. "Reopen in Container"
3. In terminal:
   - Backend: `cd backend && python -m uvicorn smartflight.main:app --reload --host 0.0.0.0 --port 8000`
   - Frontend: `cd frontend && npm run dev`
4. Open http://localhost:5173

If an existing container reports a missing Python package such as `ModuleNotFoundError: No module named 'mcp'`, rerun the setup script from the workspace root:

```bash
bash .devcontainer/post-create.sh
```

Alternatively, rebuild the container so VS Code runs the script automatically.

**Option 2: Local**

```bash
# Backend
cd backend
cp .env.example .env
pip install -r requirements.txt
pip install -e ../flights-search
pip install -e .
python -m uvicorn smartflight.main:app --reload --port 8000

# Frontend (new terminal)
cd frontend
npm install
npm run dev
```

### Environment Variables

Backend-only secrets should stay in the backend runtime environment.

- `backend/.env.example` documents the expected variables.
- `OPENAI_API_KEY` must be set for the backend if you want OpenAI-backed extraction enabled.
- Do not put `OPENAI_API_KEY` in the frontend. Frontend `VITE_*` variables are exposed to the browser.

Example Docker Compose pattern for the backend service:

```yaml
services:
  backend:
    build: ./backend
    env_file:
      - ./backend/.env
    environment:
      OPENAI_API_KEY: ${OPENAI_API_KEY}
```

In production, inject `OPENAI_API_KEY` from the server or deployment platform's secret store at container runtime instead of baking it into the image.

### Tests

```bash
cd backend
pytest
```

## Project Structure

```
├── backend/          # FastAPI (src layout)
│   ├── src/smartflight/
│   │   ├── main.py
│   │   ├── agent/    # LangGraph AI agent
│   │   ├── routers/  # API endpoints
│   │   └── services/ # Business logic & API integrations
│   ├── tests/
│   └── pyproject.toml
├── frontend/         # React + Vite
│   └── src/
└── .devcontainer/
```

## 本地工作目录

### 2026-12-07 会话与档案持久化修订

当前修订版需要 MySQL。将 `backend/.env.example` 的 `SMARTFLIGHT_MYSQL_*` 配置填入后端 `.env`；应用账户须有目标数据库的 SELECT、INSERT、UPDATE、CREATE、INDEX 权限。数据库不可用时不会退回 JSON 文件或内存保存。

React 通过 `/api/conversations` 管理用户档案、会话、后台任务、事件和最终答复。页面地址中的 `session` 用于恢复同一浏览器工作区的历史；刷新时读取已保存结果。任务由后端执行，关闭页面不取消任务；取消后可点击“重新填入上次请求”，编辑并发送新任务。当前为单进程运行，服务重启会将未结束任务标为中断，可手动重试。

旧浏览器档案只作为一次性幂等导入来源，原副本保留；新档案以 MySQL 为准。工作区 Cookie 并非生产账户鉴权。旧价格提醒模块及可选本地工作目录不属于这次数据库迁移范围，不能宣称整个项目都已完成持久化迁移。

本机隔离验收入口为 [8015](http://127.0.0.1:8015)，使用 `smartflight_agent_test` 与独立供应商 8021 的固定成功样本，真实调用 DeepSeek。原有实例不受该启动器影响。记录见 [本次修改与点对点回归报告](../deployment/SmartFlight-修改与点对点回归报告-2026-12-07.html)，不能将旧基线或接口集成结果当成本次页面全量通过。

在本机 `backend` 目录启动隔离版：

```powershell
../.venv/Scripts/python.exe -X utf8 ../../deployment/start-smartflight-revision.py
```

### 可选的文件导出

右侧「工作目录」按对话手动开启。参考 [DeepSeek Harness 会话设计](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/subsystems/session.md) 中的工作目录绑定和追加记录。这里每次保存生成一个独立 Markdown 文件，不实现完整会话事件回放。

- 文件位于服务所在电脑的 `workspace/` 下，已排除出 Git。开启后每次成功解析，服务端只取模型标为已确认的旅行字段写入新版本。快照记录解析时的条件，不表示后续查询成功。
- 笔记和逐日路线按按钮保存。接口原始候选列表不会写入目录。旧文件不会自动进入模型上下文。需要沿用条件或笔记时，预览后填入聊天框，编辑并发送。查询仍须使用当轮接口。
- 新对话或刷新后，可通过同一浏览器、同一用户档案下的历史目录只读访问。浏览器保存随机访问凭据，清除站点数据会丢失入口，磁盘文件仍在。共享浏览器的档案切换不提供身份认证。仅供可信本地环境使用。
- 文件由服务端命名，模型没有任意文件读写或终端权限。目录不恢复完整聊天、执行链或 LangGraph 运行状态。

[工作目录点对点验收](docs/工作目录点对点验收.html)

## DSH 对照改进（2026-12-06）

参考官方 DSH 的 user-questions 交互，模型可给出快捷回答，点击后填入同一个聊天框，编辑并发送后继续。聊天、用户意图和复盘共享最终问题列表。此处按下一轮对话继续，未实现 DSH 的持久化等待、分组题或多选。

住宿推算的天数不作为后续游玩天数，推算退房日不列为用户确认。模型判断是否取消住宿专属日期。航班子图收到合并条件，仍负责机场映射和航班专用参数。每轮统计搜索尝试和有效响应，未成功请求时不宣称无匹配。原供应商失败后仍缺少自动换源能力。

同级 DSH_local 目录内有「本地版与DSH对比.html」和「对比用例.json」。报告保留修改前、修改后、官方 DSH 三列以及未取得实时报价的记录。

### 独立供应商测试服务

机票、酒店、景点测试接口已拆到同级 `travel-supplier-service` 项目（React + FastAPI + 独立 MySQL 3307）。本项目不再提供 `/api/mock/*` 内置样本路由。模型仍真实调用 DeepSeek，供应商返回固定测试样本。

Windows 在独立项目目录运行：

```powershell
./scripts/start.ps1
./scripts/start-agent.ps1 -Scenario success
```

| Agent 场景 | Agent 端口 | 供应商 URL 路径 |
| --- | --- | --- |
| success | 8010 | /api/v1/success |
| sha_error | 8011 | /api/v1/sha_error |
| empty | 8012 | /api/v1/empty |
| error | 8013 | /api/v1/error |

供应商默认 `http://127.0.0.1:8020`；验收用 `start-agent.ps1 -Test` 连接 8021 和专用测试库。测试启动器只覆盖旅行查询；Windows 原生实例的 POSIX 工作区文件工具不在此范围，原 8001 WSL 实例继续用于该功能。

跨平台启动时需同时配置 `SMARTFLIGHT_SIMULATION=success` 和 `SMARTFLIGHT_SUPPLIER_URL=http://127.0.0.1:8020/api/v1/success`，URL 必须从 Agent 所在环境可达；本机 WSL 与 Windows 的 loopback 不能假定互通。缺少地址会启动失败，不会退回内置假数据。`启动模拟.command` 支持此环境变量。

服务的 `/docs` 提供 POST `/api/v1/{scenario}/flights`、`hotels`、`sights`、`directory`，后三项为相同前缀。5A 名录属于景点接口。固定版本 v1，样本从 MySQL 读取并校验摘要；相同参数响应一致，记录单独持久化。日期、价格、景区等级和可售性仅用于测试。未设置模拟场景时仍按原路径使用真实供应商。
