# SmartFlight - Intelligent Flight-Discovery Agent

**[项目铁律](AGENTS.md)　语义判断必须由大模型完成。模型根据需求和每次执行结果动态选择工具，禁止固定业务流程。每次改完必须通过真实用户入口做点对点测试。**

### 当前旅行 Agent

聊天入口每轮创建独立的 LangChain `create_agent`，由 LangGraph 执行模型与工具之间的循环。`TodoListMiddleware` 管理可修改的任务清单。模型使用原生工具调用，右侧展示任务清单、公开选择依据、实际返回和复核。技术详情可查看当步开放的工具及参数。

- [主调度](backend/src/smartflight/services/trip_graph.py) 按本轮授权、数据依赖和执行上限提供工具。机票和酒店沿用已确认的查询条件。官方名录、附近检索、关键词检索可独立选择。机票初查和补查共用航班工具。唯一的旅行 Agent 负责计划、工具选择和复核。航班工具保留最近五轮查询条件与待确认问题，每次重新获取报价。
- [景点筛选和路线](backend/src/smartflight/services/visit_graph.py) 分开记录通过、排除、未评估和实际安排的地点。复核要求修订时，模型可补查或重排。普通不确定项随结果说明，不能验证的硬条件需要追问。
- 每轮最多三次关键词检索、三次路线草拟和三次整体复核，另有图执行上限。主 Agent 不保存跨轮工具消息。服务端临时错误重试沿用原策略。
- 本地运行需要 Python 3.11 以上，更新依赖请使用下方 pip 安装步骤。当前验收入口为本地 8001。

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

### 本地模拟查询

先在 frontend 构建页面。双击「启动模拟.command」或在项目根目录执行下表命令，按提示输入 DeepSeek Key。模型真实调用，旅行供应商由本机 HTTP 接口模拟。每次请求重新生成样本。浏览器打开对应端口，页面顶部显示模拟场景。

| 命令 | 场景 |
| --- | --- |
| ./启动模拟.command success 8010 | 航班、酒店、附近景点和 5A 样本 |
| ./启动模拟.command sha_error 8011 | 虹桥持续返回 503，浦东正常，用于观察服务端重试及模型补查 |
| ./启动模拟.command empty 8012 | 正常返回空列表 |
| ./启动模拟.command error 8013 | 供应商持续返回 503 |

模拟实例的 /docs 提供 POST /api/mock/flights、/hotels、/directory、/sights（均在 /api/mock 下）。航班按人数生成三档 SGD 样本，酒店按星级和预算过滤，5A 名录仅含五条演示记录。样本日期、价格、景点和可售性仅用于测试。常规启动仍连接真实供应商。
