# Module 4 — Build an Enhanced MCP Server

هذه الوحدة تنقلك من خادم يعرض أداة واحدة إلى خادم يعرض **Tools وResources
وPrompts**، ويتعامل مع **Roots وSampling وElicitation** بأمان.

## المراحل

| المرحلة | الملف | ماذا تبني؟ |
|---|---|---|
| 1 | `hello_server.py` | Hello World MCP Server يعيد `hello from mcp` |
| 2 | `enhanced_server.py` + `permissions.py` | خادم موسّع بأدوات وموارد وقوالب وسياسة صلاحيات |
| 3 | `client.py` | عميل MCP مخصص يكتشف ويستدعي القدرات الثلاث |
| 4-5 | `client_advanced.py` | Streamable HTTP + Roots + Sampling + Elicitation |
| 6 | مشروع Module 2/3 | ربط عدة خوادم بوكيل LangGraph |

## 1) Hello World MCP Server

- **What:** خادم MCP بأداة واحدة اسمها `hello`.
- **Why:** للتأكد من أن دورة (server → tool → client) تعمل قبل التعقيد.
- **How:** `MCPServer` + `@mcp.tool()` + `mcp.run(transport="stdio")`.
- **Expect:** `hello from mcp`.
- **Verify:** من القائمة `python main.py` ثم الخيار `8`.

```powershell
python main.py   # option 8
```

## 2) Enhanced MCP Server

### Tools

| الأداة | الوظيفة |
|---|---|
| `list_files` | عرض الملفات داخل workspace |
| `read_file` | قراءة ملف نصي |
| `write_file` | كتابة ملف (يتطلب صلاحية وموافقة) |
| `delete_file` | حذف ملف (يتطلب صلاحية وموافقة) |
| `client_roots` | سؤال العميل عن Roots المسموحة |
| `summarize_file` | تلخيص ملف عبر Sampling من العميل |

### Resources

| URI | الوظيفة |
|---|---|
| `workspace://info` | معلومات الجذر والسياسة |
| `workspace://files/{path}` | قراءة ملف كـ MCP Resource |

### Prompts

| الاسم | الوظيفة |
|---|---|
| `review_file` | قالب مراجعة ملف داخل workspace |

### سياسة الصلاحيات

`permissions.py` يضمن:

- كل المسارات داخل جذر واحد (`MCP_WORKSPACE`).
- رفض المسارات المطلقة و`..`.
- `resolve()` يمنع الهروب عبر symlinks.
- حد أقصى لحجم الملفات وعدد الملفات.
- الكتابة/الحذف معطّلان افتراضيًا (`MCP_ALLOW_WRITES=0`).
- عند التفعيل، يطلبان موافقة عبر **Elicitation** (`MCP_REQUIRE_APPROVAL=1`).

## 3) Custom MCP Client

```powershell
python module_04_enhanced_server\client.py
```

يعرض:

- `list_tools()` و`list_resources()` و`list_resource_templates()` و`list_prompts()`.
- `read_resource("workspace://info")`.
- `get_prompt("review_file", ...)`.
- `call_tool("read_file")` و`call_tool("list_files")`.
- رفض الكتابة بدون صلاحية ورفض مسار `../`.

## 4-5) Streamable HTTP + Roots + Sampling + Elicitation

### التشغيل

الطرفية الأولى (الخادم مع صلاحية الكتابة):

```powershell
$env:MCP_ALLOW_WRITES = "1"
python module_04_enhanced_server\enhanced_server.py --transport streamable-http --port 8020
```

الطرفية الثانية (العميل):

```powershell
python module_04_enhanced_server\client_advanced.py --url http://127.0.0.1:8020/mcp
```

أو من القائمة:

```powershell
python main.py   # option 10
```

### Roots

الخادم يسأل العميل: ما الجذور المسموحة؟ العميل يجيب عبر
`list_roots_callback`. هذا يوضح كيف يمكن للخادم احترام حدود العميل.

### Sampling

الخادم يطلب من العميل توليد نص (`create_message`)، والعميل ينفذ الطلب
باستخدام LLM المحلي/المهيأ أو ملخص استخراجي بسيط إن لم يوجد موديل.

> ملاحظة موثقة من SDK: قدرتا Roots وSampling أصبحتا deprecated في بروتوكول
> `2026-07-28` (SEP-2577)، لكنهما ما زالتا مدعومتين في `2025-11-25` المستخدم
> هنا. Elicitation هي المسار الحالي لطلب الموافقة.

### Elicitation

قبل الكتابة أو الحذف، الخادم يرسل طلب موافقة مع schema:

```json
{"approve": "boolean", "reason": "string"}
```

العميل يعرض الطلب في الطرفية ويجمع الجواب. يمكن التخطي في العرض عبر
`MCP_AUTO_APPROVE=1`.

## الاختبارات

```powershell
python -m pytest tests\test_enhanced_server.py -q
```

تغطي:

- sandbox ورفض المسارات الخارجة.
- Tools/Resources/Templates/Prompts.
- أخطاء الصلاحيات.
- Roots وSampling وElicitation مع موافقة تلقائية.

## الأمان

- لا وصول خارج `MCP_WORKSPACE`.
- لا shell ولا حذف بدون موافقة.
- لا أسرار في الكود.
- الخادم محلي فقط عند استخدام HTTP.
