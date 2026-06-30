# CI/CD 集成 — 用户使用流程

## 1. 配置 CI/CD（一次性）

用户在我们的平台看到一个 CI/CD 配置页，三步完成：

1. 复制 workflow YAML 到仓库 `.github/workflows/review.yml`
2. 在 GitHub Secrets 配置 `REVIEW_API_URL` 和 `REVIEW_API_KEY`
3. 之后提 PR 自动触发审查

## 2. PR 审查自动触发

提 PR → GitHub Actions 触发 → clone 代码 → `npx ocr review --from/--to --format json` → 解析 JSON → 行内评论回写到 PR

## 3. 用户看到的结果

GitHub PR 的 Files changed tab 里直接显示行内评论，带 suggestion 语法，可一键 Apply。

可选：审查结果也同步存到平台 ReviewSession，History 页面可查看 CI 触发的审查记录。

## 4. 前端需要新增

| 页面 | 加什么 |
|------|--------|
| 新增 CI/CD 配置页 | 步骤指引 + YAML 模板 + Secrets 说明 |
| ReviewPage | 标记来源为 `ci` 的 review |
| HistoryPage | 显示 CI 触发的记录，来源列显示 "CI" |

## 实现方案

两种方式选一：

### 方案 A：直接用 OCR CLI（推荐）
- YAML 里跑 `npx @alibaba-group/open-code-review review --from/--to --format json`
- 搬 OCR 的评论回写脚本（已含限流重试），改 JSON 字段映射
- 审查引擎 = OCR Agent
- 开发量：1 个 YAML 文件

### 方案 B：自研 CLI
- YAML 里跑 `python -m app.cli review --from/--to`
- 审查引擎 = 我们自有 LLM
- 开发量：CLI + 评论回写 + YAML，~275 行

**建议**：先用方案 A 快速上线。

---

## 用户使用流程

### 第一次配置（5 分钟）

1. 复制 workflow YAML 到仓库 `.github/workflows/review.yml`
2. 在 GitHub Secrets 配置 `REVIEW_API_URL` 和 `REVIEW_TOKEN`
3. 提交到 main 分支

### 之后每次提 PR 自动触发

提 PR → GitHub Actions 自动跑 → 调我们 API → 审查 → 回写 PR 行内评论

也可以在 PR 评论 `/review` 手动触发。

## OCR 的 CI/CD vs 我们的做法

| 步骤 | OCR 的做法 | 我们的做法 |
|------|----------|-----------|
| 安装 | CI 里 `npm install -g @alibaba-group/open-code-review` | 无需安装，API 部署在服务器 |
| 配 LLM | 用户自备 `OCR_LLM_URL` + `OCR_LLM_AUTH_TOKEN` | 用户配我们的 `REVIEW_TOKEN`（JWT 登录凭证） |
| 跑审查 | `ocr review --from/--to`（本地 CLI） | `curl POST /api/review/ci`（调我们 API） |
| 审查引擎 | OCR Agent | 同（我们都用 OCR） |
| 评论回写 | YAML 内 js 脚本调 GitHub API | 同 |
| LLM 费用 | 用户自己承担 | 走我们平台 |
| 配置复杂度 | 用户需准备 LLM 密钥 | 用户只需登录复制 Token |

**核心区别**：OCR 把 CLI 装到 CI 里跑，我们把 API 部署在服务器上让 CI 调。结果一样，但我们省去了用户自备 LLM 密钥的步骤。
