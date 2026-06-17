# AI Code Review Platform — Sprint 规划总览

---

## 1. 项目路线图

| Sprint | 周期 | 主题 | 核心交付 |
|--------|------|------|---------|
| ✅ Sprint 1 | 已完成 | 核心平台搭建 | 审查闭环：提交 → LLM 分析 → 结果展示 → 人工审核 |
| 🎯 Sprint 2 | 2-3 周 | Git 稳定化 + 增量审查 + 报告导出 | Git 审查可用、Diff-Only 模式、三种格式报告 |
| 🎯 Sprint 3 | 3-4 周 | 规则引擎 + 多用户系统 | 用户可自定义规则、注册登录 + RBAC 权限 |
| 🎯 Sprint 4 | 3-4 周 | Dashboard + 团队协作 | 统计图表看板、评论指派、项目空间 |
| 🎯 Sprint 5 | 2-3 周 | CI/CD 集成 | 流水线自动触发审查、结果回调 |

---

## 2. Sprint 2：Git 稳定化 + 增量审查 + 报告导出

**目标**：让 Git 仓库审查在生产可用，补齐 Diff-Only 审查能力和报告下载功能。

### 2.1 Git 仓库审查集成测试

| 模块 | 类型 | 说明 |
|------|------|------|
| `tests/test_prepare.py` | 新增测试 | `prepare_from_git` 单元测试：覆盖正常 clone、指定分支、空 diff、clone 失败四种场景 |
| `tests/test_e2e.py` | 新增测试 | 端到端测试：提交 git URL → 轮询等待完成 → 验证审查结果 |
| `services/prepare.py` | 修复 | 处理 diff 解析边界情况：空仓库、rename 检测、空提交等 |

**验收标准**：
- Git 审查在三种场景下均可稳定工作（公共仓库、私有仓库、本地文件）
- FileDiff 的 change_type 准确识别 added / modified / deleted / renamed

### 2.2 增量审查（Diff-Only Review）

| 模块 | 类型 | 说明 |
|------|------|------|
| `models.py` | 新增字段 | `ReviewRequest` 增加 `incremental` 布尔开关 |
| `services/prompt_builder.py` | 修改 | 增量模式只发 diff_text 不给 source_lines；调整 Prompt 指示 LLM 聚焦变更行 |
| `tasks/review_task.py` | 修改 | 根据 incremental 标志控制传给 LLM 的内容 |
| `pages/UploadPage.tsx` | 修改 | Git Tab 增加 "仅审查变更行（Diff Only）" 开关 |
| `api/client.ts` | 修改 | 新增接口字段 |

**验收标准**：
- 开启增量模式时 LLM 收到的代码只有变更行
- 审查结果按 diff 行号报告
- 关闭增量模式行为不变，向后兼容

### 2.3 审查报告导出

| 模块 | 类型 | 说明 |
|------|------|------|
| `services/report.py` | 新增 | Markdown 报告生成器：按文件分组、严重级别标识 |
| `services/report.py` | 新增 | JSON 导出：完整数据结构，可供程序解析 |
| `services/report.py` | 新增 | PDF 导出：Markdown → PDF 转换，排版整洁 |
| `routers/review.py` | 新增端点 | `GET /api/review/{id}/export?format=md|json|pdf` |
| `pages/ReviewPage.tsx` | 修改 | 结果页面增加 "导出" 下拉按钮 |
| `requirements.txt` | 新增依赖 | 追加 `weasyprint` 或 `pdfkit` |

**验收标准**：
- 三种格式均可从页面直接下载
- Markdown 格式包含所有 finding 详情，可直接阅读
- PDF 排版整洁，含严重级别颜色标识
- JSON 格式完整可被程序解析

---

## 3. Sprint 3：自定义规则引擎 + 多用户 RBAC

**目标**：让代码审查可配置，建立用户体系实现数据隔离。

### 3.1 自定义规则引擎

**设计思路**：将硬编码的 `sonar_rules.py` 改为可扩展架构，内置规则和用户自定义规则共存，合并后统一注入 LLM 提示词。

| 模块 | 类型 | 说明 |
|------|------|------|
| `db_models.py` | 新增模型 | `Rule` 表：关联用户、语言、严重级别、分类、规则描述、启用开关 |
| `routers/rules.py` | 新增路由 | 规则 CRUD：`POST /api/rules`、`GET /api/rules`、`PUT /api/rules/{id}`、`DELETE /api/rules/{id}` |
| `services/sonar_rules.py` | 重构 | 改为内置规则 + 用户自定义规则双层加载，合并后注入 Prompt |
| `services/prompt_builder.py` | 修改 | 规则注入改为从合并后的规则池读取 |
| `pages/RulesPage.tsx` | 新增页面 | 规则列表、新增/编辑表单、启用/禁用开关 |
| `App.tsx` | 修改 | 导航栏增加 Rules 入口 |
| `alembic/versions/` | 新增迁移 | 创建 rules 表 |

**验收标准**：
- 用户可通过 API 和 UI 增加/编辑/删除自定义规则
- LLM 审查时自动将启用的自定义规则注入提示词
- 内置 SonarQube 120+ 条规则保持不变

### 3.2 多用户系统 + RBAC

**设计思路**：从当前单 Token 认证升级为完整的用户体系。

| 模块 | 类型 | 说明 |
|------|------|------|
| `db_models.py` | 新增模型 | `User` 表（用户名、密码哈希、角色）、`Role` 表 |
| `routers/auth_router.py` | 重写 | 用户注册 `POST /api/auth/register`、登录 `POST /api/auth/login`，返回 JWT |
| `routers/admin.py` | 新增路由 | 用户管理：`GET /api/admin/users`、`PUT /api/admin/users/{id}` |
| `auth.py` | 重构 | 从单 Token 校验升级为 JWT 验证 + 角色依赖注入 |
| `routers/review.py` | 修改 | 审查会话关联 `user_id`，数据按用户隔离 |
| `pages/LoginPage.tsx` | 新增页面 | 登录/注册表单 |
| `App.tsx` | 修改 | 路由守卫、Token 存储、未登录自动跳转 |
| `requirements.txt` | 新增依赖 | `python-jose[cryptography]`、`passlib[bcrypt]` |
| `alembic/versions/` | 新增迁移 | 创建 users 表、roles 表、review_sessions 加 user_id 外键 |

**验收标准**：
- 用户可注册新账号并登录
- JWT Token 有过期机制
- 各用户只能看到自己的审查记录
- API 有角色权限校验（admin / user 两级）
- 现有数据兼容（无 user_id 的旧记录归 admin 账号）

---

## 4. Sprint 4：Dashboard + 团队协作

**目标**：从单人工具升级为团队平台。

### 4.1 Dashboard 与统计图表

| 模块 | 类型 | 说明 |
|------|------|------|
| `routers/stats.py` | 新增路由 | `GET /api/stats/overview`：审查总数、完成率、失败率 |
| `routers/stats.py` | 新增路由 | `GET /api/stats/by-language`、`/by-category`、`/by-severity`、`/by-user` |
| `pages/DashboardPage.tsx` | 新增页面 | 评分趋势折线图、问题分类饼图、严重级别柱状图、语言分布图 |
| `components/charts/` | 新增组件 | 通用折线图、饼图、柱状图组件 |
| `App.tsx` | 修改 | 导航栏增加 Dashboard 入口 |
| `package.json` | 新增依赖 | `chart.js` 或 `recharts` |

**验收标准**：
- Dashboard 展示审查总数、完成率、失败率、总花费
- 近 30 天审查趋势折线图
- 问题按分类（Bug / Security / Code Smell）分布饼图
- 按语言和按用户的统计
- 所有数据来自真实审查记录

### 4.2 团队协作空间

| 模块 | 类型 | 说明 |
|------|------|------|
| `db_models.py` | 新增模型 | `Project` 表（项目信息、所有者）、`ProjectMember` 表（项目-成员关联） |
| `db_models.py` | 新增模型 | `Comment` 表：在 Finding 上的评论 |
| `db_models.py` | 修改 | Finding 增加 `assignee_id` 外键（责任人） |
| `routers/projects.py` | 新增路由 | 项目 CRUD、成员增删 |
| `routers/comments.py` | 新增路由 | 评论 CRUD |
| `routers/review.py` | 修改 | 审查会话关联 project_id，Finding 支持指派 |
| `pages/ProjectsPage.tsx` | 新增页面 | 项目列表、创建项目、管理成员 |
| `components/CommentSection.tsx` | 新增组件 | Finding 下方评论区 |
| `components/AssigneePicker.tsx` | 新增组件 | 分配责任人下拉组件 |
| `App.tsx` | 修改 | 导航栏增加 Projects 入口 |
| `alembic/versions/` | 新增迁移 | 创建 projects、project_members、comments 表，加外键 |

**验收标准**：
- 用户可创建项目并邀请其他成员
- 审查会话关联到项目
- 在 Finding 上可评论
- 可将 Finding 指派给项目成员
- 项目维度的权限控制

---

## 5. Sprint 5：CI/CD 集成

**目标**：打通 CI/CD 流水线，实现提交代码自动触发审查、结果回调通知。

### 5.1 修复现有 Webhook Bug

| 模块 | 类型 | 说明 |
|------|------|------|
| `routers/webhook.py` | 修复 | `receive_webhook` 存储 `request_payload`，支持 retry |
| `routers/webhook.py` | 修复 | `notify_webhook` 实际查询 accepted findings（当前硬编码为空列表） |
| `tasks/review_task.py` | 修复 | webhook source_type 映射到 `prepare_from_git`（当前会走到 else 抛 ValueError） |
| `routers/webhook.py` | 新增 | 可选的 Webhook Secret 校验头 |

### 5.2 Git clone 认证支持

| 模块 | 类型 | 说明 |
|------|------|------|
| `config.py` | 新增配置 | `git_token`、`git_username`、`git_password` |
| `services/prepare.py` | 修改 | `prepare_from_git` 支持 Token / 账密注入 clone URL |
| `routers/webhook.py` | 修改 | Webhook payload 可接收 `git_token` 临时凭证 |

### 5.3 CI Pipeline 集成

| 模块 | 类型 | 说明 |
|------|------|------|
| `.gitlab-ci.yml` | 新增 | GitLab CI 集成示例（upload 方式和 webhook 方式） |
| `Jenkinsfile` | 新增 | Jenkins Pipeline 集成示例 |
| 文档 | 新增 | 普通 Shell 脚本触发示例 |
| `routers/webhook.py` | 可选 | 支持 GitLab / GitHub 原生 Webhook payload 解析 |

**CI 集成模板示例：**

**方式一（推荐）—— CI 直接上传代码：**

```yaml
# .gitlab-ci.yml
code-review:
  stage: review
  script:
    - apt-get update && apt-get install -y zip curl
    - zip -r /tmp/code.zip . -x "node_modules/*" ".git/*"
    - curl -X POST http://review-service:9877/api/review/upload \
        -F "file=@/tmp/code.zip"
```

**方式二——Webhook 触发 Git 审查：**

```yaml
# .gitlab-ci.yml
code-review-webhook:
  stage: review
  script:
    - curl -X POST http://review-service:9877/api/webhook/ci \
        -H "Content-Type: application/json" \
        -H "X-Webhook-Secret: ${REVIEW_WEBHOOK_SECRET}" \
        -d "{\"git_url\": \"${CI_REPOSITORY_URL}\", \"branch\": \"${CI_COMMIT_BRANCH}\", \"git_token\": \"${CI_JOB_TOKEN}\"}"
```

**验收标准**：
- CI 流水线中可触发代码审查
- 审查完成后可通过 Webhook 或轮询获取结果
- 支持至少一种 CI 系统
- 失败可重试

---

## 6. Sprint 依赖关系

```
Sprint 2 ──────────────────────────────────────────
  │  Git 测试（无外部依赖）
  │  增量审查（依赖 Prompt 工程）
  │  报告导出（依赖 Review 结果）
  │
  ▼
Sprint 3 ──────────────────────────────────────────
  │  规则引擎（依赖 Sprint 2 的 Prompt 工程基础）
  │  多用户 RBAC（可独立开发）
  │
  ▼
Sprint 4 ──────────────────────────────────────────
  │  Dashboard（依赖 Sprint 3 的多用户数据）
  │  团队协作（依赖 Sprint 3 的多用户系统）
  │
  ▼
Sprint 5 ──────────────────────────────────────────
  │  CI/CD（独立，可在任意 Sprint 后启动）
```

---

## 7. 持续性工作

| 事项 | 说明 |
|------|------|
| 测试覆盖率 | 每个 Sprint 覆盖新功能的单元测试和集成测试 |
| 数据库迁移 | 每次数据模型变更对应一个 Alembic 迁移版本 |
| API 文档 | 每个 Sprint 同步更新 Swagger / OpenAPI 描述 |
| Docker 部署 | 保持 docker-compose.yml 与代码同步更新 |
