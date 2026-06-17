# AiCodeReview

LLM 驱动的代码审查平台，支持多种代码提交方式、审查结果持久化、历史对比分析。

> 基于 Claude (Anthropic) API 或兼容接口（如 DeepSeek），对提交的代码进行智能化审查，发现潜在的 Bug、安全风险、性能问题等。

---

## 功能特性

| 特性 | 说明 |
|------|------|
| **多输入方式** | 粘贴代码、上传文件/压缩包、Git 仓库 URL 三种方式 |
| **多维度审查** | 语法/Bug、代码规范、性能、安全、可维护性、最佳实践 |
| **审查对比** | 支持与上次审查结果对比，自动分类为 已解决/仍有/新发现 |
| **结果管理** | 每条 finding 可 Accept/Reject，支持人工备注 |
| **审查历史** | 所有审查记录持久化，支持分页查看 |
| **实时推送** | WebSocket + 轮询双通道状态更新 |
| **Webhook** | 审查完成后可通过 Webhook 通知 CI/CD 系统 |
| **配置灵活** | 支持自定义 API 地址（兼容 DeepSeek 等第三方接口） |
| **Docker 部署** | 一键启动，前后端分离架构 |

---

## 技术栈

| 层 | 技术 |
|---|------|
| **后端** | Python 3.11+, FastAPI, SQLAlchemy 2.0, Alembic |
| **前端** | React 18, TypeScript 5.6, Vite 6 |
| **数据库** | SQLite（默认，可切换 PostgreSQL） |
| **LLM** | Anthropic Claude SDK（支持自定义 Base URL） |
| **容器化** | Docker + Docker Compose |

---

## 快速开始

### 方式一：Docker Compose（推荐）

```bash
git clone https://gitee.com/CommeDesVV/ai-code-review.git
cd ai-code-review

# 创建后端环境变量文件
cp backend/.env.example backend/.env
# 编辑 .env，填入 ANTHROPIC_API_KEY

docker-compose up --build
```

- 前端：http://localhost:3000
- 后端 API：http://localhost:9876
- API 文档：http://localhost:9876/docs

### 方式二：本地开发

#### 后端

```bash
cd backend
cp .env.example .env
# 编辑 .env 填入 ANTHROPIC_API_KEY

pip install -r requirements.txt
uvicorn app.main:app --reload --port 9877 --host 0.0.0.0
```

#### 前端

```bash
cd frontend
npm install
npm run dev
```

前端开发服务器：http://localhost:5173（自动代理 /api 到后端）

---

## 配置说明

环境变量文件 `backend/.env`：

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `ANTHROPIC_API_KEY` | — | **必填**。Anthropic API 密钥 |
| `API_BASE_URL` | — | 自定义 API 地址（可用于 DeepSeek 等兼容接口） |
| `MODEL` | `claude-sonnet-4-20250514` | Claude 模型名称 |
| `MAX_TOKENS` | `4096` | 每次 LLM 响应的最大 Token 数 |
| `DATABASE_URL` | `sqlite:///./data/reviews.db` | 数据库连接字符串 |
| `AUTH_TOKEN` | — | API 认证令牌（空=不开启） |
| `CORS_ORIGINS` | `http://localhost:5173` | 允许的跨域来源（逗号分隔） |
| `MAX_UPLOAD_SIZE_MB` | `50` | 文件上传大小限制 |

示例——使用 DeepSeek 兼容接口：

```env
ANTHROPIC_API_KEY=sk-your-deepseek-key
API_BASE_URL=https://api.deepseek.com/anthropic
MODEL=deepseek-chat
```

---

## API 文档

### 审查相关

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/review` | 提交代码审查（粘贴或 Git） |
| POST | `/api/review/upload` | 上传文件/压缩包审查 |
| GET | `/api/review` | 审查列表（分页） |
| GET | `/api/review/{id}` | 审查详情 + 发现的问题 |
| PUT | `/api/review/{id}/findings/{finding_id}` | Accept/Reject 某个 finding |
| POST | `/api/review/{id}/retry` | 重新审查 |
| GET | `/api/review/{id}/diff` | 与上次审查结果对比 |

### 其他

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/webhook/{id}/notify` | 发送 Webhook 通知 |
| GET | `/api/ws/{id}` | WebSocket 实时状态 |
| GET | `/api/health` | 健康检查 |

完整 API 文档在服务启动后访问 `/docs`（Swagger UI）。

---

## 使用指南

### 提交审查

1. 打开首页，选择输入方式：
   - **Paste Code**：直接粘贴代码片段，指定文件名
   - **Upload File**：上传文件或 `.zip` 压缩包（支持 30+ 语言）
   - **Git Repository**：输入 Git 仓库 URL 和分支
2. 可选：勾选"与上次审查对比"，选择上次审查作为基线
3. 点击 "Start Code Review"，等待 LLM 分析完成

### 审查结果

- 每个 finding 包含：位置、严重级别、分类、标题、描述、修改建议、代码上下文
- 可对每条 finding 操作：**Accept**（确认）、**Reject**（驳回）
- 对比模式自动将问题分类：已解决 / 仍有 / 新发现

### 历史记录

- 所有审查记录持久化保存
- 支持分页浏览，查看评分、耗时、花费等指标

---

## 项目结构

```
ai-code-review/
├── docker-compose.yml       # Docker 编排
├── backend/
│   ├── app/
│   │   ├── main.py           # FastAPI 入口
│   │   ├── config.py         # 配置管理
│   │   ├── database.py       # 数据库连接
│   │   ├── db_models.py      # ORM 模型
│   │   ├── models.py         # Pydantic 模型
│   │   ├── routers/          # API 路由
│   │   │   ├── review.py     # 审查 CRUD
│   │   │   ├── webhook.py    # Webhook
│   │   │   ├── ws.py         # WebSocket
│   │   │   └── auth_router.py
│   │   ├── services/         # 核心服务
│   │   │   ├── llm_client.py     # LLM 客户端
│   │   │   ├── prompt_builder.py # 提示词构建
│   │   │   ├── matcher.py        # 审查结果匹配
│   │   │   ├── chunking.py       # 大文件分块
│   │   │   └── prepare.py        # 代码预处理
│   │   └── tasks/
│   │       └── review_task.py    # 后台审查任务
│   ├── alembic/              # 数据库迁移
│   └── tests/                # 测试
└── frontend/
    ├── src/
    │   ├── pages/
    │   │   ├── UploadPage.tsx    # 提交页面
    │   │   ├── ReviewPage.tsx    # 结果页面
    │   │   └── HistoryPage.tsx   # 历史页面
    │   ├── components/
    │   │   ├── DiffSection.tsx   # 对比结果组件
    │   │   └── ErrorBoundary.tsx
    │   └── api/
    │       └── client.ts         # API 客户端
    └── vite.config.ts
```

---

## 审查流程

```
用户提交代码 → 代码预处理 → LLM 分析 → 结果持久化 → Web UI 展示
                                              ↓
                                          WebSocket 实时推送
```

对于 Git 仓库：`git clone --depth 1` → diff 生成 → 按文件分块 → LLM 逐块审查 → 汇总结果

---

## 开发指南

### 数据库迁移

```bash
cd backend
alembic revision --autogenerate -m "description"
alembic upgrade head
```

### 测试

```bash
cd backend
pytest
```

### 前端构建

```bash
cd frontend
npm run build     # 输出到 dist/
npm run preview   # 本地预览生产构建
```

---

## 对比审查功能

支持在两次审查之间进行差异对比：

- **提交时**：勾选"与上次审查对比"，选择基准审查
- **LLM 提示**：前次审查结果会注入到 LLM 提示中，指导 LLM 关注已修复和遗留问题
- **结果对比**：审查完成后，系统自动按文件位置、分类、标题相似度等多层级匹配算法，将问题分为：
  - 已解决（Fixed）：上次有、这次没有
  - 仍有（Remaining）：两次都存在
  - 新发现（New）：这次新增的

---

## 许可证

本项目基于 MIT 许可证开源。
