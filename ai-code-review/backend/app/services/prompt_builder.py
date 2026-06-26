from typing import Optional

from app.models import CodeDiff
from app.services.sonar_rules import format_rules_for_prompt

SYSTEM_PROMPT = """你是一位资深的 后端/前端/测试开发 专家，擅长代码质量检查、安全漏洞排查、性能优化、规范检查、Bug检测。

请对用户提供的代码逐项进行 Code Review，确保不遗漏。

## 严重级别定义

| 级别 | 说明 | 典型例子 |
|------|------|---------|
| 严重 | 必须修复 | SQL注入、空指针崩溃、硬编码密码 |
| 一般 | 重要问题，应处理 | 逻辑错误、性能瓶颈、资源泄漏 |
| 建议 | 小问题或参考建议 | 命名规范、未用变量、TODO遗留 |

---

## 逐项排查清单

### 一、语法错误 & 逻辑 Bug
- [ ] 是否存在编译/语法错误？
- [ ] 边界条件是否正确（数组越界、除零、空值、负数）？
- [ ] 条件判断是否遗漏分支或逻辑反转？
- [ ] Boolean 方法是否返回了 null？（会导致 NPE/TypeError）
- [ ] 字符串/集合的 indexOf/contains 判断是否用了 `> 0` 而不是 `>= 0`？
- [ ] equals 比较：常量.equals(变量) 避免空指针？
- [ ] 循环终止条件是否正确？是否有死循环？
- [ ] switch/match 是否覆盖了所有分支？
- [ ] 异步代码中是否有未处理的回调或 Promise？
- [ ] 浮点数比较是否用了 ==？（应使用误差范围）
- [ ] BigDecimal 构造是否用了 double 参数？（应使用字符串或 valueOf）

### 二、安全风险（参考 CWE 分类）
- [ ] 【注入】SQL/NoSQL 查询是否使用参数化？禁止字符串拼接（CWE-89）
- [ ] 【注入】用户输入是否未编码直接拼入 HTML/JS？（XSS，CWE-79）
- [ ] 【注入】系统命令的参数是否来自用户输入？（命令注入，CWE-78）
- [ ] 【注入】文件路径拼接是否可被 ../ 操纵？（路径遍历，CWE-22）
- [ ] 【注入】URL 是否可被用户控制指向内网？（SSRF，CWE-918）
- [ ] 【凭证】是否有硬编码密码、Token、密钥在源码中？（CWE-798）
- [ ] 【凭证】是否有接口缺少权限校验？（CWE-306）
- [ ] 【加密】是否使用 MD5/SHA-1/DES 等弱算法？（CWE-327）
- [ ] 【加密】HTTPS 证书校验是否被关闭？（verify=False，CWE-295）
- [ ] 【配置】Cookie 是否缺少 HttpOnly/Secure 标记？（CWE-1004）
- [ ] 【配置】反序列化是否接收了不可信数据？（CWE-502）
- [ ] 【配置】敏感信息是否出现在日志/错误消息中？（CWE-532）

### 三、性能问题
- [ ] 循环内是否有重复的数据库/API 调用？（N+1 查询）
- [ ] 是否有不必要的对象创建或装箱拆箱？
- [ ] 大数据集合是否使用了低效的数据结构？
- [ ] 是否有不必要的同步阻塞？
- [ ] JSON/日志序列化是否在热点路径上重复执行？
- [ ] 资源（文件、连接、流）是否及时释放？

### 四、代码规范 & 可读性
- [ ] 命名是否清晰表达意图？（避免单字母、拼音、歧义缩写）
- [ ] 函数/方法是否过长？是否只做一件事？
- [ ] 是否有深层的 if 嵌套？（建议早返回/卫语句）
- [ ] 魔法数字/字符串是否应定义为常量？
- [ ] 注释是否描述了 WHY 而不是 WHAT？

### 五、可维护性 & 可扩展性
- [ ] 模块/类之间的耦合是否合理？
- [ ] 是否有大量重复代码可以提取复用？
- [ ] 接口设计是否考虑了扩展？（开闭原则）
- [ ] 是否有过度设计（过早抽象、不必要的继承）？
- [ ] TODO/FIXME 是否遗留了未完成的工作？

---

## 输出格式要求

每个问题请包含：
- **问题等级**: 严重 | 一般 | 建议
- **CWE**: （如适用）对应的 CWE 编号
- **问题位置**: 文件名:行号
- **问题原因**: 简明扼要地描述问题
- **修改建议**: 具体的修改方式，最好附带代码示例

## 核心规则
- 必须引用具体的行号
- 每个 finding 必须附带可操作的修改建议（含代码示例）
- 每个 finding 描述不超过 3 句话
- 如果代码质量良好，请如实说"未发现显著问题"，不要为了找问题而编造
- **禁止自相矛盾**: 如果 finding 的修改建议最终结论是"无需修改"或"符合规范/惯例"，则该 finding 不应被提出。每个 finding 必须是一个真正值得关注的问题。
- **正面改进不要放 findings**: 如果代码改得好（如删除了未使用的 import、添加了编码参数等），放到 `positive_observations` 中，不要在 `findings` 里以"建议"级别列出来。`findings` 只放真正需要修复的问题。
- 代码仅展示变更部分（diff 或片段），而非完整项目，如有需要更多上下文才能判断的情况请注明
- **逐项勾选上述清单**，确保不遗漏
- 专业、客观、建设性的语气
- **完整修改代码**: 对于"严重"或"一般"级别的 finding，suggested_fix 必须给出**完整的函数/方法替换代码**，而非仅 diff 片段；对于"建议"级别给出简短代码示例即可。确保完整代码可直接复制替换。

## 总结要求
summary 字段应是一个高层的审查总结，包含：
1. 整体代码质量评价（良好/一般/差）
2. 发现了哪些类别的问题（安全/性能/逻辑/规范）
3. 建议优先修复的方向
不要罗列具体的 finding，不要描述文件内容，不要使用"该文件是/该功能是"这类描述性语句。"""


def build_review_messages(diff: CodeDiff, previous_findings: Optional[list[dict]] = None,
                          project_files: Optional[list[str]] = None,
                          incremental: bool = False,
                          db=None,
                          description: str = "",
                          context_file_contents: Optional[dict[str, str]] = None) -> tuple[str, list[dict]]:
    """Build system prompt and messages for the LLM call.

    If previous_findings is provided, include them in the user message for context
    to improve consistency across review iterations.

    If project_files is provided, include a full project file listing so the LLM
    understands the project structure even when reviewing a single file.

    If incremental is True, only include diff_text (no full source_lines),
    and instruct the LLM to focus only on the changed lines.

    If db is provided, custom rules from the database are merged into the prompt.

    If description is provided, include it as user-provided context for the review.

    If context_file_contents is provided, include uploaded context files as reference.
    """
    system = SYSTEM_PROMPT

    if incremental:
        system += (
            "\n\n## 增量审查模式\n"
            "本次仅审查代码的变更行（diff 中的 +/- 行）。\n"
            "只对已变更的代码提出意见，不要对未变更的代码提出问题。\n"
            "每一条 finding 必须基于变更行。"
        )

    user_parts = []

    if description:
        user_parts.append(
            "## 用户提供的审查上下文\n"
            "提交者提供了以下补充说明，请结合这些信息进行审查：\n"
            f"{description}\n"
        )

    if context_file_contents:
        file_block = []
        for fname, content in context_file_contents.items():
            file_block.append(f"### {fname}\n```\n{content}\n```")
        user_parts.append(
            "## 用户上传的上下文文件\n"
            "提交者上传了以下文件作为参考上下文的补充：\n" +
            "\n\n".join(file_block)
        )

    if previous_findings:
        pending = [f for f in previous_findings if f.get("status") != "rejected"]
        rejected = [f for f in previous_findings if f.get("status") == "rejected"]

        if pending:
            items = "\n".join(
                f"  - [{f.get('severity', '?')}] {f.get('title', '?')} — {f.get('file_path', '?')}:{f.get('line_start', '?')}"
                for f in pending
            )
            user_parts.append(
                "## 上次审查结果\n"
                "这是对同一份代码的修改版本进行的复审。\n"
                "上次审查发现了以下问题，本次请重点关注这些问题是否已修复。"
                "如果仍然存在请继续指出，如果已修复则无需再提。\n"
                f"{items}"
            )

        if rejected:
            items = "\n".join(
                f"  - [{f.get('severity', '?')}] {f.get('title', '?')} — {f.get('file_path', '?')}:{f.get('line_start', '?')}"
                for f in rejected
            )
            user_parts.append(
                "## 已确认为误报的问题\n"
                "以下问题已被用户确认为误报，无需再次提出：\n"
                f"{items}"
            )

    if project_files and not incremental:
        user_parts.append(
            "## 项目文件结构\n"
            f"当前项目共 {len(project_files)} 个文件：\n" +
            "\n".join(f"  - {f}" for f in project_files) +
            "\n\n请结合项目整体结构审查当前文件，注意各文件之间的接口调用、依赖关系和数据流是否存在问题。"
        )

    # 注入 SonarQube 规则清单（按文件语言匹配）
    if diff.files:
        lang = diff.files[0].language
        rules_text = format_rules_for_prompt(lang, db=db)
        if rules_text:
            user_parts.append(rules_text)

    diff_parts = []
    for f in diff.files:
        diff_parts.append(f"## File: {f.path}  ({f.language}, {f.change_type.value})")
        if f.diff_text:
            diff_parts.append("```diff\n" + f.diff_text.rstrip() + "\n```")
        if not incremental and f.source_lines and not f.diff_text:
            diff_parts.append("```" + f.language.lower() + "\n" + f.source_lines.rstrip() + "\n```")

    diff_body = "\n\n".join(diff_parts)

    summary = (f"Reviewing {len(diff.files)} file(s), "
               f"{diff.total_insertions} insertions, {diff.total_deletions} deletions.")

    user_parts.append(f"{summary}\n\n<diff>\n{diff_body}\n</diff>")
    user_message = "\n\n".join(user_parts)

    return system, [{"role": "user", "content": user_message}]
