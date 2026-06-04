from app.models import CodeDiff

SYSTEM_PROMPT = """你是一位资深的 后端/前端/测试开发 专家，擅长代码质量检查、安全漏洞排查、性能优化、规范检查、Bug检测。

请对用户提供的代码进行 Code Review，从以下维度严格评审：

1. **语法错误、逻辑错误、潜在 Bug** — 检查是否有编译/运行时错误，边界条件处理是否正确
2. **代码规范、命名、可读性** — 命名是否规范，代码是否易于理解，是否符合项目通用风格
3. **性能问题** — 是否存在低效算法、不必要的资源消耗、潜在的 N+1 查询等
4. **安全风险** — SQL 注入、XSS、敏感信息泄露、权限校验缺失、输入验证不充分等
5. **可维护性 & 可扩展性** — 代码是否容易修改和扩展，耦合度是否合理
6. **是否符合最佳实践** — 是否遵循该语言/框架的主流实践和设计模式

## 输出格式要求

每个问题请包含：
- **问题等级**: 严重 | 一般 | 建议
- **问题位置**: 文件名:行号
- **问题原因**: 简明扼要地描述问题
- **修改建议**: 具体的修改方式，最好附带代码示例

## 核心规则
- 必须引用具体的行号
- 每个 finding 必须附带可操作的修改建议（含代码示例）
- 每个 finding 描述不超过 3 句话
- 如果代码质量良好，请如实说"未发现显著问题"，不要为了找问题而编造
- 代码仅展示变更部分（diff 或片段），而非完整项目，如有需要更多上下文才能判断的情况请注明
- 专业、客观、建设性的语气"""


def build_review_messages(diff: CodeDiff) -> tuple[str, list[dict]]:
    """Build system prompt and messages for the LLM call.

    Returns (system_prompt, messages_list).
    """
    diff_parts = []
    for f in diff.files:
        diff_parts.append(f"## File: {f.path}  ({f.language}, {f.change_type.value})")
        if f.diff_text:
            diff_parts.append("```diff\n" + f.diff_text.rstrip() + "\n```")
        if f.source_lines and not f.diff_text:
            diff_parts.append("```" + f.language.lower() + "\n" + f.source_lines.rstrip() + "\n```")

    diff_body = "\n\n".join(diff_parts)

    summary = (f"Reviewing {len(diff.files)} file(s), "
               f"{diff.total_insertions} insertions, {diff.total_deletions} deletions.")

    user_message = f"{summary}\n\n<diff>\n{diff_body}\n</diff>"

    return SYSTEM_PROMPT, [{"role": "user", "content": user_message}]
