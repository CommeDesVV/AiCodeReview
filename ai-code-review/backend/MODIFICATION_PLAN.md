# 项目修改计划（OCR 参考方案）

记录于 2026-06-22，基于项目全面回顾 + 阿里 Open Code Review 对比分析。

---

## 背景

本项目的 AI 代码审查平台与阿里开源的 OCR（open-code-review）在架构上各有所长。本计划参考 OCR 的设计思想，在不改变现有 Python/FastAPI + React 架构的前提下，针对性地吸收其可借鉴的部分。

总体原则：**不照搬代码，只吸收设计，在现有架构中用 Python 实现。**

---

## 第一阶段：核心审查质量提升（建议优先做）

### 1.1 文件关联打包

**现状**：[backend/app/services/chunking.py:24-34] 每文件一个独立 chunk，丢失文件间上下文

**目标**：将关联文件（同目录、同组件）合并为一个审查单元

**改动**：
- [ ] `backend/app/services/chunking.py` — 新增 `group_related_files()` 函数，按目录前缀分组
- [ ] `backend/app/tasks/review_task.py:141-144` — 调用 `group_related_files` 替代直接的 `chunk_by_file`

**预期效果**：LLM 看到关联文件（如 .tsx + .css）的完整上下文

---

### 1.2 完整文件上下文注入

**现状**：[backend/app/tasks/review_task.py:163] 仅发送 diff_text / source_lines，LLM 缺乏完整文件上下文

**目标**：增量审查时额外附带被修改文件的完整内容，使 LLM 能理解变更的全局影响

**改动**：
- [ ] `backend/app/tasks/review_task.py`（第156-158行附近）— 收集被修改文件的磁盘完整内容
- [ ] `backend/app/services/prompt_builder.py` — 新增完整文件上下文的注入逻辑

**预期效果**：增量审查不再只看几行 diff，而是理解函数/文件的完整结构

---

### 1.3 场景化 Prompt 模板

**现状**：[backend/app/services/prompt_builder.py:6-91] 单一 SYSTEM_PROMPT 适用于所有情况

**目标**：根据审查规模、语言、模式动态组装 prompt

**改动**：
- [ ] `backend/app/services/prompt_builder.py` — 拆分出多个模板片段
  - 大批量文件（>20）→ 侧重全局结构和组织问题
  - 小批量文件（<=3）→ 深度逐行审查，要求更详细
  - 静态语言（Java/Go/TS）→ 附加类型安全、接口设计相关规则
  - 增量模式 → 聚焦变更行的影响分析

**预期效果**：小文件审得更深，大文件不超 token 限制，语言相关规则更精准

---

## 第二阶段：CI/CD 集成（建议第二优先级）

### 2.1 CLI 入口（在 CI 中直接调用）

**现状**：审查必须通过 HTTP API 提交，CI 集成只能通过 webhook（被动等待）

**目标**：提供 CLI 命令，让用户在 CI 中可以一行命令提交并等待结果

**改动**：
- [ ] `backend/app/cli.py` — 新增 CLI 模块，支持：
  ```bash
  python -m app.cli review --git-url https://github.com/xxx/repo
  python -m app.cli list                     # 列出最近审查
  python -m app.cli get <session-id>          # 查看审查结果
  ```
- [ ] `backend/pyproject.toml` — 注册 console_scripts 入口点

**预期效果**：GitHub Actions / GitLab CI 中可像 OCR 一样一行命令触发审查

---

### 2.2 PR 评论自动回写

**现状**：审查结果只能在平台内查看，需要手动导出或通知

**目标**：审查完成后自动将 findings 以评论形式回写到 GitHub/GitLab PR

**改动**：
- [ ] `backend/app/services/pr_commenter.py` — 新增 PR 评论服务
  - 解析 PR URL → owner/repo/pr_number
  - 调用 GitHub/GitLab REST API 发布评论
  - 格式：按严重级别分组的 markdown 表格
- [ ] `backend/app/tasks/review_task.py`（第236行后）— 审查完成时调用 PR 评论回写
- [ ] `backend/app/routers/webhook.py` — webhook 触发时携带 PR URL 参数

**预期效果**：开发者在 PR 页面直接看到审查意见，无需切换到平台

---

### 2.3 审查状态 Badge

**现状**：无外部状态指示

**目标**：提供 SVG badge 接口，可嵌入 README

**改动**：
- [ ] `backend/app/routers/review.py` — 新增 `/api/review/{id}/badge` 接口
- [ ] 返回动态 SVG 徽章（通过 shields.io 或自渲染）

**预期效果**：PR 描述或 README 中嵌入 badge，一眼看到审查状态

---

## 第三阶段：规则引擎增强（远期，按需做）

### 3.1 规则代码化执行

**现状**：[backend/app/services/sonar_rules.py] 规则仅作为文本注入 prompt，靠 LLM 自觉遵守

**目标**：对部分可程序化检测的规则做 post-check，精确匹配

**改动**：
- [ ] `backend/app/services/static_checker.py` — 新增静态检查模块
  - 模式匹配：硬编码密码（正则匹配 `password\s*=\s*["'][^"']+`）
  - SQL 注入检测（检测 f-string/拼接的 SQL 查询）
  - NPE 检测（Java/TS 中可空值未检查）
- [ ] `backend/app/tasks/review_task.py`（第199行前）— LLM 审查完成后追加静态检查结果

**预期效果**：确定性规则 100% 检出，不被 LLM 幻觉影响

---

### 3.2 规则按语言细分

**现状**：[backend/app/services/sonar_rules.py] 只有 6 种语言，部分语言共用规则

**目标**：扩展到 12+ 种语言，每语言独立规则集

**改动**：
- [ ] `backend/app/services/sonar_rules.py` — 补充 C#、Swift、Ruby、PHP、Kotlin、Rust、Scala、Shell 规则

**预期效果**：覆盖更多语言的常见问题模式

---

## 第四阶段：已知 Bugfix（独立于 OCR 参考）

### 4.1 高优先级

- [ ] `backend/app/tasks/review_task.py:78-97` — `_load_previous_findings` 重复创建 DB 会话，改为接收 `db` 参数共享会话
- [ ] `backend/app/services/rate_limiter.py` — 全局单例限流改为用户级（按 user_id 隔离）

### 4.2 中优先级

- [ ] `backend/app/services/llm_client.py:156-163` — JSON 修复用 `permutations` 穷举低效，改为顺序补括号
- [ ] `frontend/src/pages/ReviewPage.tsx:43` — WebSocket + 2s 轮询双通道冗余，改为 WS 为主、10s 轮询兜底
- [ ] `frontend/src/App.tsx:26` 和 `ReviewPage.tsx:303` — 直接用 `fetch` 而非 `client.ts` 的 `request` 函数，token 逻辑分散

### 4.3 低优先级

- [ ] `backend/app/services/prepare.py:233` — 浅克隆 + `git show HEAD` 对初始提交无效，可考虑 `--depth=2` + `git diff HEAD~1`
- [ ] `backend/app/auth.py:38` — `"dev-secret"` 硬编码 JWT 降级密钥
- [ ] `frontend/tsconfig.json` — 开启 `strict: true` 提前捕获 null/undefined

---

## 改动量总计

| 阶段 | 新增文件 | 修改文件 | 预估代码量 | 建议时间 |
|------|----------|----------|-----------|---------|
| 一、审查质量提升 | 0 | 2 | ~70 行 | 1-2 天 |
| 二、CI/CD 集成 | 2 | 3 | ~165 行 | 2-3 天 |
| 三、规则引擎增强 | 1 | 2 | ~130 行 | 2-3 天 |
| 四、Bugfix | 0 | 5 | ~60 行 | 1 天 |
| **合计** | **3 个新文件** | **12 个已有文件** | **~425 行** | **5-8 天** |
