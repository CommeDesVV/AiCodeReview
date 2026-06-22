"""
SonarQube 规则库（按语言分类）

供后续整合到 prompt_builder.py 中使用。
规则来源: SonarQube Community Build, GitHub sonar-[lang] 仓库。
格式: {language: [(rule_id, type, severity, message, detail)]}
"""

RULES = {
    "Python": [
        # ─── Bug ─────────────────────────────────
        ("S1075", "Bug", "Blocker", "URI 不应硬编码",
         "使用 urllib.parse 或 pathlib 拼接路径，不要硬编码 URL"),
        ("S1716", "Bug", "Critical", "不应使用裸 except",
         "捕获异常时指定具体类型（如 ValueError），不要用裸 except 吞掉所有异常"),
        ("S3776", "Bug", "Major", "圈复杂度超过阈值（默认 15）",
         "函数/方法圈复杂度过高，建议拆分"),
        ("S1542", "Bug", "Major", "函数名应遵循命名规范",
         "使用 snake_case 命名函数和方法"),
        ("S1541", "Bug", "Major", "函数行数超过阈值",
         "函数过长，建议拆分为多个小函数"),
        ("S1125", "Bug", "Major", "布尔表达式不需要显式比较 True/False",
         "直接写 if condition: 而不是 if condition == True:"),
        ("S2201", "Bug", "Major", "不应忽略可返回布尔值的函数返回值",
         "如 .pop()、.remove() 的返回值不应被忽略"),
        ("S5809", "Bug", "Major", "is 用于比较字面量而非 None",
         "is 应只用于 None、True、False 的比较，数字/字符串用 =="),
        ("S5624", "Bug", "Major", "使用了不安全的默认参数",
         "默认参数应是不可变类型，避免 [] {} 等可变默认值"),
        ("S2115", "Bug", "Major", "密码不应为空字符串",
         "检查密码/密钥是否被设为空字符串"),
        ("S2638", "Bug", "Critical", "不应在 except 块中直接 return",
         "except 中 return 会丢失异常上下文，建议先记录再返回"),
        ("S3457", "Bug", "Critical", "f-string/format 占位符与参数不匹配",
         "确保格式化字符串的参数数量和类型正确"),
        ("S4790", "Bug", "Critical", "哈希/签名算法不应是可变的",
         "使用固定算法而非动态算法参数"),
        ("S4840", "Bug", "Minor", "密码/密钥类型应为 str 而非 bytes",
         "避免在日志中意外输出密码明文"),

        # ─── Vulnerability ─────────────────────────
        ("S2068", "Vulnerability", "Blocker", "硬编码密码",
         "不要在源码中硬编码密码，使用环境变量或密钥管理服务"),
        ("S3649", "Vulnerability", "Blocker", "SQL 查询字符串拼接",
         "使用参数化查询（execute 带 ? 或 %s），禁止 f-string 拼接 SQL"),
        ("S5131", "Vulnerability", "Critical", "XSS - 用户输入未转义",
         "用户输入拼接 HTML/JS 前必须转义，使用 escape() 或模板引擎"),
        ("S2076", "Vulnerability", "Critical", "OS 命令注入",
         "使用 subprocess.run 时参数不应拼接到 shell 命令中，传列表"),
        ("S2083", "Vulnerability", "Critical", "路径遍历",
         "用户输入的文件路径应校验，避免 ../ 穿越目录"),
        ("S4423", "Vulnerability", "Critical", "使用了弱 TLS/SSL 协议",
         "使用 TLSv1.2+，禁用 SSLv3/TLSv1.0"),
        ("S4426", "Vulnerability", "Major", "使用了弱加密算法",
         "不要使用 MD5/SHA-1 做安全哈希，使用 SHA-256 或更强"),
        ("S4792", "Vulnerability", "Major", "日志中不应记录敏感信息",
         "密码、Token、身份证号不应输出到日志"),
        ("S4432", "Vulnerability", "Major", "反序列化不可信数据",
         "使用 json.loads 代替 pickle.loads，避免任意代码执行"),
        ("S3330", "Vulnerability", "Major", "Cookie 缺少 HttpOnly/Secure 标记",
         "敏感 Cookie 应设置 HttpOnly 和 Secure 标记"),
        ("S1313", "Vulnerability", "Minor", "使用了内网 IP 地址",
         "代码中不应硬编码 192.168.x.x 等内网地址"),
        ("S2245", "Vulnerability", "Minor", "使用了不安全的随机数生成器",
         "安全场景使用 secrets 模块而非 random"),

        # ─── Code Smell ────────────────────────────
        ("S107", "Code Smell", "Major", "函数参数过多（超过 7 个）",
         "考虑将参数打包为 dataclass 或减少参数"),
        ("S125", "Code Smell", "Minor", "遗留的注释代码",
         "不要注释代码，删除它，用版本控制找回"),
        ("S1135", "Code Smell", "Info", "遗留的 TODO 注释",
         "处理未完成的 TODO/FIXME 事项"),
        ("S1172", "Code Smell", "Major", "未使用的函数参数",
         "删除 unused 参数，或加 _ 前缀标记"),
        ("S1481", "Code Smell", "Minor", "未使用的局部变量",
         "删除未使用的变量赋值"),
        ("S1700", "Code Smell", "Major", "类中多个字段同名",
         "避免类属性与方法参数同名造成混淆"),
        ("S1854", "Code Smell", "Major", "无用的赋值",
         "变量赋值后未被使用，或是死代码"),
        ("S2864", "Code Smell", "Major", "不应重复造轮子",
         "使用标准库/框架提供的函数，而非手撸"),
        ("S3242", "Code Smell", "Major", "参数类型应为更抽象的基类",
         "使用 Sequence 而非 list，Mapping 而非 dict"),
        ("S3358", "Code Smell", "Major", "嵌套的三元表达式",
         "三元表达式不应嵌套，拆分为 if-else"),
        ("S3403", "Code Smell", "Info", "使用 type() 而非 isinstance()",
         "isinstance() 支持继承，type() 不支持"),
        ("S3626", "Code Smell", "Minor", "多余的 return 语句",
         "函数末尾的 return 是多余的"),
        ("S3878", "Code Smell", "Minor", "使用数组创建集合",
         "直接写 {1, 2, 3} 而非 set([1, 2, 3])"),
        ("S4042", "Code Smell", "Info", "使用 pathlib 而非 os.path",
         "pathlib 是现代 Python 的路径处理方式"),
        ("S5756", "Code Smell", "Info", "使用 async/await 而非回调",
         "在 async 函数中应使用 await 而非回调"),
    ],

    "JavaScript": [
        # ─── Bug ─────────────────────────────────
        ("S2424", "Bug", "Critical", "变量声明使用 const/let 而非 var",
         "var 有作用域提升问题，使用 const/let"),
        ("S2688", "Bug", "Blocker", "NaN 不应与自身比较",
         "NaN !== NaN 恒成立，使用 isNaN() 判断"),
        ("S1764", "Bug", "Major", "同一表达式不应重复",
         "如 a == a 是逻辑错误，应为 a == b"),
        ("S2757", "Bug", "Major", "赋值运算符 = 不应出现在条件中",
         "if (a = b) 通常是笔误，应为 if (a === b)"),
        ("S3776", "Bug", "Major", "圈复杂度超过阈值",
         "函数/方法复杂度过高，建议拆分"),
        ("S2870", "Bug", "Critical", "delete 不应删除数组元素",
         "delete 会留下空洞，使用 splice()"),
        ("S2123", "Bug", "Major", "不应修改循环计数器",
         "循环内部修改 i/j 可能导致死循环"),
        ("S3827", "Bug", "Major", "引用了未定义的变量",
         "确保变量在使用前已声明或导入"),
        ("S1848", "Bug", "Major", "对象创建后未赋值",
         "new 出来的对象应赋值给变量"),
        ("S3512", "Bug", "Minor", "使用了 arguments.callee/caller",
         "严格模式下不可用，改用命名函数"),

        # ─── Vulnerability ─────────────────────────
        ("S1523", "Vulnerability", "Blocker", "使用了 eval()",
         "eval 执行任意代码，禁止使用，改用 Function() 或 JSON.parse"),
        ("S2068", "Vulnerability", "Blocker", "硬编码密码/密钥",
         "使用环境变量，不要写在源码里"),
        ("S2076", "Vulnerability", "Critical", "innerHTML/outerHTML 不安全",
         "用户输入不应直接设为 innerHTML，使用 textContent"),
        ("S2611", "Vulnerability", "Critical", "document.write 不安全",
         "document.write 可被注入利用，使用 DOM API 替代"),
        ("S5131", "Vulnerability", "Critical", "XSS - 用户输入未转义",
         "用户输入拼入 HTML 前需使用 encodeURIComponent() 等转义"),
        ("S3649", "Vulnerability", "Critical", "SQL 查询字符串拼接",
         "使用参数化查询或 ORM，禁止拼接 SQL"),
        ("S4423", "Vulnerability", "Major", "使用了弱 TLS 协议",
         "HTTPS 连接应使用 TLSv1.2+"),
        ("S4792", "Vulnerability", "Info", "控制台输出了敏感信息",
         "生产环境应移除 console.log 中的敏感数据"),
        ("S2589", "Vulnerability", "Major", "正则表达式 ReDoS 风险",
         "检查正则是否存在灾难性回溯") ,

        # ─── Code Smell ────────────────────────────
        ("S1135", "Code Smell", "Info", "遗留的 TODO 注释",
         "处理未完成的 TODO/FIXME"),
        ("S1854", "Code Smell", "Major", "无用的赋值",
         "变量赋值后未被使用"),
        ("S107", "Code Smell", "Major", "函数参数过多",
         "参数超过 4 个建议用对象参数"),
        ("S125", "Code Smell", "Minor", "注释掉的代码",
         "删除注释代码"),
        ("S4261", "Code Smell", "Major", "箭头函数应简洁",
         "单行箭头函数不要加 {} return"),
        ("S1481", "Code Smell", "Minor", "未使用的局部变量",
         "删除未使用的变量"),
        ("S4030", "Code Smell", "Major", "导出了未使用的变量/函数",
         "未在模块外使用的导出应删除"),
        ("S3863", "Code Smell", "Minor", "单次导入应合并",
         "相同模块的多个导入应合并为一行"),
        ("S3499", "Code Smell", "Info", "switch 语句应覆盖 default",
         "default 分支应处理未预期的值"),
        ("S1442", "Code Smell", "Info", "使用了 alert()",
         "alert/confirm/prompt 仅用于调试，不应在生产环境"),
    ],

    "TypeScript": [
        ("S4124", "Bug", "Critical", "noImplicitAny 下应显式声明类型",
         "函数参数和返回值应显式标注类型"),
        ("S4325", "Bug", "Major", "使用 Array<T> 而非 T[]",
         "两者等价但项目中应保持风格一致"),
        ("S4327", "Bug", "Critical", "不应使用类型断言绕过类型检查",
         "as X 应谨慎使用，优先通过类型推导"),
        ("S4621", "Bug", "Major", "不应使用 any 类型",
         "any 绕过类型检查，使用 unknown 替代"),
        ("S4136", "Bug", "Major", "可选参数不应有初始值",
         "可选参数 ? 和默认值 = 二选一"),
        ("S4623", "Code Smell", "Major", "类型声明应保持最小化",
         "避免过于宽泛的类型声明"),
        ("S4119", "Code Smell", "Info", "使用 interface 而非 type",
         "对象类型优先使用 interface"),
        ("S4137", "Code Smell", "Major", "枚举成员值应是显式数字/字符串",
         "避免依赖默认值导致的意外行为"),
    ],

    "Java": [
        # ─── Bug ─────────────────────────────────
        ("S1065", "Bug", "Critical", "不应抛出 RuntimeException",
         "使用具体的异常类型如 IllegalArgumentException"),
        ("S112", "Bug", "Critical", "不应直接捕获 Exception",
         "捕获具体的异常类型"),
        ("S1068", "Bug", "Major", "未使用的私有字段",
         "删除未被使用的字段"),
        ("S3400", "Bug", "Major", "方法总是返回固定值",
         "检查是否忘记处理逻辑分支"),
        ("S2111", "Bug", "Minor", "BigDecimal(double) 存在精度问题",
         "使用 BigDecimal(String) 或 BigDecimal.valueOf()"),
        ("S2447", "Bug", "Critical", "Boolean 方法不应返回 null",
         "返回 null 导致调用方空指针，改用 Boolean.TRUE/FALSE"),
        ("S2692", "Bug", "Major", "indexOf 判断不应使用 > 0",
         "> 0 会跳过第 1 个元素，使用 >= 0 或 contains()"),
        ("S2184", "Bug", "Minor", "int 除法结果赋值给 float",
         "int/int 结果仍是 int，需要先转型"),
        ("S1215", "Bug", "Info", "不应直接调用 System.gc()",
         "GC 由 JVM 管理，手动调用无效且影响性能"),
        ("S2589", "Bug", "Major", "永远为 true/false 的条件",
         "检查条件判断是否总是返回同一个值"),

        # ─── Vulnerability ─────────────────────────
        ("S2078", "Vulnerability", "Blocker", "LDAP 查询注入",
         "LDAP 查询参数应使用转义而非拼接"),
        ("S2076", "Vulnerability", "Blocker", "OS 命令注入",
         "Runtime.exec() 不应接收用户拼接的命令"),
        ("S3649", "Vulnerability", "Blocker", "SQL 注入",
         "使用 PreparedStatement 而非 Statement"),
        ("S2068", "Vulnerability", "Blocker", "硬编码密码/密钥",
         "使用环境变量或密钥管理服务"),
        ("S5131", "Vulnerability", "Critical", "XSS - 输出未转义",
         "JSP/Thymeleaf 输出用户数据前需要转义"),
        ("S2228", "Vulnerability", "Minor", "System.out.print 不应出现在生产代码",
         "使用日志框架替代 System.out"),

        # ─── Code Smell ────────────────────────────
        ("S1135", "Code Smell", "Info", "遗留的 TODO 注释",
         "处理 TODO/FIXME"),
        ("S1068", "Code Smell", "Major", "未使用的私有字段",
         "删除无用字段"),
        ("S1481", "Code Smell", "Minor", "未使用的局部变量",
         "删除无用变量"),
        ("S1854", "Code Smell", "Major", "无用的赋值",
         "变量赋值后未被读取"),
        ("S107", "Code Smell", "Major", "方法参数过多（> 7）",
         "减少参数或将参数封装为对象"),
        ("S1905", "Code Smell", "Info", "不必要的装箱",
         "优先使用基本类型 int 而非 Integer"),
        ("S1612", "Code Smell", "Major", "Lambda 表达式可替代匿名类",
         "使用 lambda 简化代码"),
        ("S112", "Code Smell", "Critical", "通用异常捕获",
         "不应捕获 Exception/Throwable，应捕获具体异常"),
    ],

    "Go": [
        ("G104", "Bug", "Critical", "未处理 error 返回值",
         "Go 中错误必须被检查，使用 _ 忽略是有意的需加注释"),
        ("G108", "Bug", "Critical", "pprof 路由暴露在生产环境",
         "生产环境移除 pprof 端点"),
        ("G201", "Vulnerability", "Blocker", "SQL 查询字符串拼接",
         "使用参数化查询 (?)"),
        ("G202", "Vulnerability", "Blocker", "OS 命令注入",
         "不使用用户输入拼接 shell 命令"),
        ("G204", "Vulnerability", "Blocker", "文件路径遍历",
         "用户输入的文件路径应校验"),
        ("G401", "Vulnerability", "Major", "使用了弱哈希算法",
         "使用 SHA-256 而非 MD5/SHA-1"),
        ("G402", "Vulnerability", "Major", "TLS 证书校验被跳过",
         "InsecureSkipVerify 不应在生产环境设为 true"),
        ("G403", "Vulnerability", "Major", "密钥长度不足",
         "RSA 密钥应 >= 2048 位"),
        ("G404", "Vulnerability", "Major", "使用了不安全的随机数生成器",
         "密码学场景使用 crypto/rand 而非 math/rand"),
        ("G501", "Code Smell", "Major", "不应导入黑名单中的包",
         "避免使用已知不安全的第三方包"),
        ("G102", "Bug", "Major", "错误地使用空切片",
         "使用 make([]T, 0) 初始化切片而非 var s []T"),
        ("G103", "Bug", "Major", "未检查 map 键是否存在",
         "从 map 取值应检查第二个返回值"),
    ],

    "C++": [
        ("S995", "Bug", "Blocker", "解引用空指针",
         "指针使用前应检查是否为 nullptr"),
        ("S1125", "Bug", "Blocker", "缓冲区溢出风险",
         "使用 std::array/vector 替代 C 风格数组"),
        ("S1011", "Bug", "Critical", "资源未释放",
         "RAII 方式管理资源，使用智能指针"),
        ("S1017", "Bug", "Critical", "虚析构函数缺失",
         "基类应声明虚析构函数防止内存泄漏"),
        ("S1046", "Bug", "Major", "未初始化成员变量",
         "成员变量应在初始化列表中初始化"),
        ("S1050", "Bug", "Major", "异常不应从析构函数抛出",
         "析构函数中抛异常导致 terminate()"),
        ("S1077", "Bug", "Major", "不应使用 C 风格转型",
         "使用 static_cast/dynamic_cast/const_cast"),
        ("S1081", "Code Smell", "Major", "函数过长（超过 200 行）",
         "长函数应拆分为多个小函数"),
        ("S1087", "Code Smell", "Info", "函数参数过多",
         "参数超过 5 个考虑用结构体"),
        ("S1021", "Vulnerability", "Critical", "拷贝操作未重载",
         "类包含动态资源时应遵循 Rule of Three/Five"),
    ],
}


def get_builtin_rules() -> dict:
    """Return the built-in RULES dict (for merging with custom rules)."""
    return RULES


_SEVERITY_ORDER = {"Blocker": 0, "Critical": 1, "Major": 2, "Minor": 3, "Info": 4}

# SonarQube 5级 → 我们 3级映射
_SEVERITY_MAP = {
    "Blocker": "严重",
    "Critical": "严重",
    "Major": "一般",
    "Minor": "建议",
    "Info": "建议",
}


def map_severity(sq_level: str) -> str:
    """将 SonarQube 严重级别映射到系统 3 级（严重/一般/建议）。"""
    return _SEVERITY_MAP.get(sq_level, "建议")


def get_rules(language: str) -> list[tuple]:
    """获取指定语言的规则列表。"""
    lang_map = {
        "Python": "Python",
        "JavaScript": "JavaScript",
        "TypeScript": "TypeScript",
        "Java": "Java",
        "Go": "Go",
        "C++": "C++",
        "C": "C++",
        "C#": "C#",
        "Kotlin": "Java",
        "Swift": "Swift",
        "Ruby": "Ruby",
        "PHP": "PHP",
    }
    return RULES.get(lang_map.get(language, ""), [])


def get_rules_by_type(language: str, rule_type: str) -> list[tuple]:
    """按类型过滤规则（Bug / Vulnerability / Code Smell），按严重程度排序。"""
    rules = [r for r in get_rules(language) if r[1] == rule_type]
    rules.sort(key=lambda r: _SEVERITY_ORDER.get(r[2], 99))
    return rules


def format_rules_for_prompt(language: str, db=None) -> str:
    """生成可供 prompt_builder 直接使用的检查清单文本。

    从 DB 读取所有启用的规则（内置 + 自定义），按语言匹配。
    """
    if db is None:
        return ""

    from app.db_models import Rule as DBRule
    db_rules = (
        db.query(DBRule)
        .filter(DBRule.language == language, DBRule.enabled == True)
        .order_by(DBRule.rule_type, DBRule.severity, DBRule.title)
        .all()
    )

    if not db_rules:
        return ""

    lines = [f"\n## 规则检查清单（{language}）\n"]
    for rule_type in ("Bug", "Vulnerability", "Code Smell"):
        typed = [r for r in db_rules if r.rule_type == rule_type]
        if not typed:
            continue
        lines.append(f"\n### {rule_type}")
        current_sev = None
        for r in typed:
            if r.severity != current_sev:
                lines.append(f"\n**{r.severity}**")
                current_sev = r.severity
            prefix = "BUILTIN" if r.source == "builtin" else "CUSTOM"
            lines.append(f"- [{prefix}] {r.title}")
            if r.description:
                lines.append(f"  {r.description}")
    return "\n".join(lines)


# Reverse map: our 3-level → SonarQube 5-level (for custom rule storage)
_reverse_severity = {"严重": "Critical", "一般": "Major", "建议": "Minor"}
