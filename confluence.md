# AI Code Review Platform — 项目交付总览

## 项目简介

基于 LLM（Claude / DeepSeek / OCR）的智能代码审查平台。支持提交代码、上传文件、Git 仓库或本地工作区，自动进行多维度代码审查并生成可视化报告。

---

## 交付路线图

| Sprint | 主题 | 关键交付 | 状态 |
|--------|------|---------|------|
| Sprint 1 | 核心平台搭建 | 审查闭环：提交 → LLM 分析 → 结果展示 → 人工审核 | ✅ |
| Sprint 2 | Git 集成 + 安全防护 | Git 审查、增量审查(Diff-Only)、报告导出、并发控制、超时保护、限流 | ✅ |
| Sprint 3 | 规则引擎 + 多用户 | 自定义规则引擎(CRUD+LLM注入)、JWT登录/注册、Admin管理面板、RBAC权限 | ✅ |
| Sprint 4 | Dashboard + 分页 | 统计看板(6图表)、全页面分页优化 | ✅ |
| Sprint 4.5 | 白名单 + 搜索优化 | 规则白名单、用户搜索筛选、规则页面重构 | ✅ |
| Sprint 5 | 本地审查 + OCR 集成 | OCR 适配器、工作区/Commit/分支审查、LLM 后处理、CheckboxTree 文件选择 | ✅ |
| Sprint 6 | CI/CD 集成 | GitLab/Jenkins Webhook 自动触发审查、结果回调、Git 认证支持 | ⏳ 待做 |

---

## Sprint 1 交付说明

### 核心审查闭环

搭建完整的代码审查流程，覆盖从提交到人工审核的全链路。

**三种提交方式**：Paste（粘贴代码）、Upload（上传文件/ZIP，自动解压遍历）、Git（克隆远程仓库）

**LLM 六维审查**：语法错误与 Bug、安全风险（SQL注入/XSS/硬编码密码等）、性能问题、代码规范、可维护性、最佳实践

**问题描述**：所有提交方式（Paste/Upload/Git/OCR）都支持输入问题描述，作为审查背景传给 LLM，让审查更有针对性。例如「请重点检查登录模块的安全性」。

**附件上传**：支持上传日志、配置文件等附件，作为额外上下文传给 LLM，辅助审查判断。最多 24 小时自动清理。

**多 API 切换**：支持配置多个 LLM 预设（Claude / DeepSeek 等），前端可选切换。OCR 模式使用 OCR 自带的模型，不受此影响。

**审查结果展示**：按文件分组、严重级别标签（严重/一般/建议）、代码上下文高亮、修改建议

**人工审核闭环**：Accept / Reject / Edit / Undo，实时统计已处理/待处理数量

### 对比审查模式

支持对同一代码的两次审查结果进行自动对比。三层降级匹配算法（行号 ±5 → 标题相似度 → 文件级分类），前端三色卡片展示已解决（绿）、仍有（黄）、新发现（红）。

### WebSocket 实时推送

审查状态变更通过 WebSocket 实时推送到前端，5 秒轮询兜底。

### SonarQube 规则集成

提炼 6 语言（Python/JavaScript/TypeScript/Java/Go/C++）120+ 条规则，按语言自动匹配注入 LLM 提示词。

---

## Sprint 2 交付说明

### Git 审查 & 增量模式

- 支持三种提交方式：粘贴代码、上传文件/ZIP、Git 仓库
- Git 模式默认只审查分支变更行（类似 CodeRabbit），可切换为全量扫描
- 自动对比上次审查结果，标记已解决/仍有/新发现的问题

### 目录式文件浏览

Git 和 OCR 选项卡都支持 IDE 风格的树形目录浏览，替代传统的平铺文件列表：

**Git 远程仓库**：输入 URL 后点击"浏览目录"，拉取远程仓库文件列表，按目录树展示，勾选要审查的文件。也可在提交后 ReviewPage 左侧通过文件树筛选查看 finding。

**OCR 本地仓库**：输入本地路径后点击"浏览目录"，显示 tracked + untracked 所有文件，目录树勾选排除不需要审查的文件，精确控制审查范围。

**ReviewPage 文件树**：审查结果页面左侧 FileTree 组件，按目录树展示所有文件，每个文件旁显示 finding 数量，点击文件筛选只看该文件的 finding。

### Git 文件筛选

- **全选/取消全选**：顶部按钮一键切换
- **目录级勾选**：勾选文件夹 = 选择所有子文件，取消 = 全部取消
- **部分选中**：文件夹内文件有选有没选时，复选框显示半选状态
- **提交时只审勾选的文件**：未勾选的文件不传给 LLM，节省 token 和时间

### Git 能力增强（Sprint 5 补充）

- **工作区审查**：审查本地未提交变更（staged + unstaged + untracked），支持输入本地仓库路径
- **指定 Commit**：浅拉远程指定 commit 后审查，不依赖完整 git 历史
- **分支对比**：clone 后 `merge-base` 找到分叉点，`git diff A..B` 审查整个分支变更
- **首次 commit 兼容**：`git show HEAD` 空结果时自动 fallback `git diff --root`
- **本地路径改进**：改用 `rev-parse --show-toplevel`，支持 bare repo 和工作区自动识别

### 报告导出

支持 Markdown / JSON / PDF 三种格式下载审查报告。

### 安全防护

- 并发控制：ThreadPoolExecutor 隔离审查线程，最多 2 个并发
- 超时保护：单次审查最多 10 分钟，超时自动标记失败
- 限流：每分钟最多 10 次提交
- 取消机制：支持取消正在运行的审查（ReviewPage 页面）
- 启动恢复：服务重启时自动清理 stuck 的审查任务

### 错误处理

分类捕获所有异常类型，前端显示中文友好提示（Git 路径错误、API Key 无效、频率限制等）。

---

## Sprint 3 交付说明

### 自定义规则引擎

将 124 条 SonarQube 内置规则导入数据库，支持用户通过界面自定义审查规则。

- **内置规则**（124 条）：覆盖 Python/JavaScript/TypeScript/Java/Go/C++，可在页面启用/禁用
- **自定义规则**：admin 可通过 UI 新增/编辑/删除/启禁用
- **规则合并**：审查时自动合并内置规则和启用的自定义规则，统一注入 LLM 提示词
- **筛选与分页**：按类型/严重级别/来源筛选，20 条一页

### 多用户系统 & RBAC 权限

从单用户模式升级为完整的用户体系。

- **JWT 认证**：注册/登录，Token 有效期 7 天，密码 bcrypt 加密
- **双角色权限**：
  - **admin**：用户管理（列表/改角色/删除）、规则管理、查看所有审查记录
  - **user**：提交审查、查看自己的记录
- **登录页面**：渐变背景、卡片式设计、回车提交
- **Admin 面板**：用户列表、角色切换、删除用户

---

## Sprint 4 交付说明

### Dashboard 数据看板

新增全局 Dashboard 页面，所有用户可见，提供审查数据的可视化概览。

**四个聚合接口**（admin 可筛选其他用户）：
- 摘要卡片：总审查数、总问题数、平均分、总花费
- 每日趋势：折线图展示分数变化，柱状图展示审查量
- 问题分布：严重级别饼图、分类横向柱状图
- 来源分布：Paste/Upload/Git 占比、完成/失败状态分布

**前端交互**：
- 时间范围选择（7/15/30 天），图表联动更新，日期按顺序排列
- recharts 图表库，深色主题适配
- 悬停显示数值、取消动画确保流畅

### 全页面分页优化

- Review 详情页：每页 5 条，带页码输入跳转
- History 历史页：每页 10 条，Prev/Next + 输入跳转
- Rules 规则页：每页 10 条，同上

### 耗时显示

ReviewPage 顶部卡片新增 Duration 字段，格式 `Xm Ys`。

---

## Sprint 4.5 交付说明

### 规则白名单

新增白名单机制，避免重复出现被用户拒绝的问题。

- **IgnoredRule 表**：存储白名单规则（规则名称、类型、正则 pattern）
- **关键词匹配**：finding 标题匹配正则的被自动过滤，不入库
- **前端管理**：Rules 页面新增"白名单"Tab，表格展示，支持新增/编辑/删除/启禁用
- **双保险**：后端入库前过滤 + LLM 提示词告知忽略

### 规则页面重构

- **Tabs 切换**：审查规则和白名单两个 Tab
- **表格布局**：卡片改表格，内置规则可直接启用/禁用
- **搜索筛选**：关键词搜索、按类型/严重级别/来源筛选
- **分页**：每页 10 条

### 管理员查找用户

- **搜索框**：Admin 用户列表、History、Dashboard 都加了搜索筛选
- **模糊匹配**：输入用户名关键词即时过滤

---

## Sprint 5 交付说明

### OCR 集成方案

评估了两种方案后选定方案 B（适配器模式）实施。

#### 方案 A：模仿 OCR 审查方式（改自家代码）

**核心思路**：不直接使用 OCR，而是把 OCR 的多轮 Agent 对话审查模式搬到我们自己的 Python 后端里。保留现有架构，但重写审查流程。

**具体要做什么**：

1. **审查流程从单次 LLM 调用改为多轮 Agent 循环**
   - 现有流程：收到代码 → 一次 LLM 调用 → 出结果
   - 新流程：收到代码 → Agent 自主决定下一步（审查文件/搜索代码/提问）→ 多轮后出结果

2. **新增 Agent 调度模块**
   - 控制 LLM 调用的循环逻辑：决定什么时候调用 LLM、什么时候读取文件、什么时候结束
   - 设定最大工具调用轮次，防止无限循环
   - 维护对话上下文：每次 LLM 调用都把之前的分析结果带回去

3. **新增代码搜索能力**
   - Agent 审查一个文件时，如果遇到看不懂的函数调用或变量，能自动去查其他文件
   - 使用 `git grep` 搜索关键字、读取关联文件内容等

4. **LLM 客户端支持工具调用（tool_use）**
   - 现有的 LLM 客户端只支持 `messages.create()` 单轮对话
   - 需要扩展为支持 LLM 返回工具调用请求、执行工具、返回结果给 LLM 的完整循环

**优点**：完全掌控 prompt 和流程、token 可优化避免 OCR 的上下文堆积、无外部依赖、结果格式一致
**缺点**：开发成本高（~600 行，3-5 天）、Agent 调试非常耗时、LLM 多轮对话不稳定、维护成本高

#### 方案 B：导入 OCR 输出结果（适配器模式）← 已实施

**核心思路**：不动现有审查流程，加一个 OCR 导入通道。用户发起审查 → 调 OCR CLI → 拿回结果 → 转成我们的格式 → 存入数据库。

**具体要做什么**：

1. **OCR CLI 调用层（adapter）**
   - 从后端调 `ocr review --format json` 子进程
   - 传参：仓库路径、审查模式（review/scan）、--background（问题描述）、--exclude（排除文件）
   - 接收 JSON 输出，传给 converter

2. **OCR 输出转换层（converter）**
   - OCR 返回的 finding 只有一段 `content`（英文描述），没有 title/severity/category
   - 我们需要：关键词推断 severity 和 category、LLM 批量重写为中文 title + description、格式化 code_snippet 加行号

3. **OCR 审查端点**
   - 新增 `POST /api/review/ocr`，接收仓库路径和参数
   - 后台异步执行（不阻塞前端）、异常处理 + 超时保护
   - 结果存同一张 ReviewSession + Finding 表，与自有审查统一展示

4. **前端 OCR 入口**
   - UploadPage 新增 "OCR (Local)" 选项卡
   - 本地路径输入 + 文件树浏览（CheckboxTree，可选文件排除）
   - 支持 Diff 审查（工作区/Commit/分支）和全量扫描两种模式
   - 问题描述传 `--background`，影响 OCR 审查焦点

5. **LLM 后处理**
   - OCR 返回英文结果后，调我们的 LLM 批量重写为中文 title + description
   - LLM 统计审查概况生成中文 summary
   - 超过 40 条 finding 时分块处理，避免 prompt 超 token

6. **文件排除机制**
   - `--exclude`：传给 OCR CLI，逐文件路径精确跳过
   - `selected_paths`：后端二次过滤，只保留用户勾选的文件
   - `should_ignore`：硬编码规则，全局过滤 test/ 等目录

**优点**：零侵入不改已有审查逻辑、开发快、两种审查可并行运行、可开关
**缺点**：依赖外部 CLI（Node.js + OCR）、子进程有额外开销、无法定制 OCR 内部的审查逻辑

#### 方案对比

| 维度 | 方案 A（模仿） | 方案 B（适配器） |
|------|--------------|----------------|
| 开发时间 | 3-5 天 | 半天（实际 1 天） |
| 代码量 | ~600 行 | ~320 行 |
| 现有代码改动 | 大改核心模块 | 零改动 |
| 审查质量可控性 | 完全可控 | 不可控（OCR 决定） |
| 维护负担 | 高 | 低 |
| 外部依赖 | 无 | Node.js + OCR CLI |

#### 后续方向

如果 OCR 审查质量明显优于自有平台，可考虑方案 A 迁移核心审查逻辑。

### OCR 本地审查适配器

集成阿里 Open Code Review CLI，新增本地仓库审查通道。

**两种审查模式**：

| 模式 | 命令 | 适用场景 |
|------|------|---------|
| Diff 审查 | `ocr review` | 审查变更行（工作区/Commit/分支对比） |
| 全量扫描 | `ocr scan` | 扫描整个仓库或子目录，支持 Token 预算上限 |

**OCR 选项卡（前端）**：
- 仓库路径输入 + 文件树浏览（tracked + untracked 文件）
- Diff 审查：工作区变更 / 指定 Commit / 分支对比 三种子模式
- 全量扫描：子目录 + Token 预算上限输入
- 问题描述传入 `--background`，影响 OCR 审查焦点

**三层文件排除机制**：
- `--exclude`：传给 OCR CLI，逐文件路径精确跳过（目录模式 OCR 不支持）
- `selected_paths`：后端二次过滤，只保留用户勾选的文件
- `should_ignore`：全局规则，硬编码过滤 test/ 等目录

### LLM 后处理

OCR 返回的结果经过我们的 LLM 二次加工，与平台自有审查体验一致。

- **批量重写**：一条 prompt 传入所有 finding，LLM 生成中文 title + description
- **分块保护**：超过 40 条时自动分块，避免 prompt 超 token
- **摘要生成**：统计严重度/分类后 LLM 生成中文审查总结
- **严重度/分类推断**：关键词规则匹配（安全类→严重、逻辑 bug→一般、风格→建议）
- **描述去重**：自动去除与 title 重复的描述前缀
- **评分公式**：`max(3, 10 - 严重×2 - 一般×1 - 建议×0.5)`

### CheckboxTree 组件

通用的树形文件选择组件，替代原有的平铺文件列表。

- **树形目录**：文件夹展开/折叠、全选/取消
- **半选状态**：部分文件选中时文件夹显示 indeterminate
- **排除后过滤**：Git 选项卡和 OCR 选项卡均使用，统一体验
- **workspace-files 端点**：新 API，返回本地仓库 tracked + untracked 文件（对应 OCR 实际审查范围）

### 路径验证 & 错误提示

- **git 仓库检测**：`git rev-parse --git-dir` 替代 `.git` 目录检查，支持 bare repo
- **路径遍历防护**：`os.path.join` 后验证在 repo 根目录内
- **路径输入重置**：输入变化时自动清空文件树和错误
- **中文错误分类**：路径不存在/不是 git 仓库/无权限，分别显示中文提示

### 关键 Bugfix

| Bug | 修复 |
|-----|------|
| 工作区审查未统计变更行数 | 补回 `total_ins`/`total_del` 计算 |
| 分支对比 `git show A..B` 不支持 | 自动切换 `git diff` |
| 本地路径 `.git` 后缀不兼容 bare repo | 改用 `rev-parse --show-toplevel` |
| OCR 子进程弹 cmd 窗口 | 加 `CREATE_NO_WINDOW` |
| OCR 请求阻塞页面 | 改为后台异步执行（ThreadPoolExecutor） |
| 文件句柄泄漏 | `open()` → `with open()` |
| LLM prompt 超 token | 超过 40 条时分块 |
| 中文文件名显示为数字目录 | `git -c core.quotepath=false` |
| `useEffect` 清理不执行 | 清理函数移到顶层 |
| 评分公式太狠 | 最低 1 → 3 分，增加建议扣分 |

---

## Sprint 6 规划说明

### CI/CD 流水线集成

目标：在 CI/CD 流程中自动触发代码审查，审查结果回传给流水线。

**Git clone 认证**：支持 Token / SSH Key 方式认证内网 Git 仓库，解决 CI 环境下拉取代码的权限问题。

**Webhook 接收**：修复已有的 Webhook 接收端点，支持 GitLab / GitHub 原生 payload 格式，自动解析仓库 URL 和分支信息。

**Webhook 回调**：审查完成后，自动回调外部系统（钉钉、企业微信或 CI 回调地址），通知审查结果。

**CI 集成示例**：
- GitLab CI pipeline 模板（upload 方式和 webhook 方式）
- Jenkins pipeline 模板
- 普通 Shell 脚本触发示例

---

## 技术栈

| 层级 | 技术 |
|------|------|
| 后端框架 | FastAPI + Uvicorn |
| 数据库 | SQLAlchemy + SQLite（可切换 PostgreSQL） |
| LLM | Claude / DeepSeek（Anthropic SDK）+ 阿里 Open Code Review CLI |
| 前端 | React 18 + TypeScript + Vite 6 |
| 图表 | recharts |
| 部署 | Docker Compose（nginx + uvicorn） |
