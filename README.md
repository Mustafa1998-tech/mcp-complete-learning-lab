# MCP Complete Learning Lab

مختبر تعليمي متكامل يعمل من الطرفية (terminal) ويجمع أهداف مختبرَي IBM Skills Network:

1. **Run Existing MCP Servers** — الاتصال بخوادم MCP الموجودة واستخدام أدواتها.
2. **Build an MCP Application** — بناء تطبيق MCP ووكيل ReAct باستخدام LangGraph.
3. **Build an Enhanced MCP Server** — خادم يعرض Tools وResources وPrompts مع Roots
   وSampling وElicitation وصلاحيات ملفات آمنة.

ينتقل المشروع من أبسط اتصال Client/Server إلى وكيل ذكي يختار أدواته من
**عدة خوادم MCP** لتنفيذ طلب واحد.

> المشروع تعليمي وليس منصة إنتاج. لا يحتوي على قاعدة بيانات أو Docker أو
> واجهة رسومية أو microservices.

🔗 **المستودع:** <https://github.com/Mustafa1998-tech/mcp-complete-learning-lab>

---

## 1. ما هذا المشروع؟

أربع وحدات متدرجة:

| الوحدة | ماذا تبني؟ |
|---|---|
| `module_01_existing_servers` | عملاء MCP عبر STDIO وStreamable HTTP + تكامل Context7 |
| `module_02_mcp_application` | MCP Manager + Tool Adapter + LangGraph ReAct agent |
| `module_03_integration` | أربعة سيناريوهات متعددة الخوادم |
| `module_04_enhanced_server` | خادم MCP موسّع: Tools/Resources/Prompts + Roots/Sampling/Elicitation |

والنتيجة التعليمية مستويان:

- **المستوى الأول:** كيف تتصل التطبيقات بخوادم MCP وتستخدم أدواتها.
- **المستوى الثاني:** كيف يبني الوكيل قراره ويختار الأدوات من عدة خوادم MCP
  لتنفيذ مهمة واحدة، وهو أساس فهم بناء **Orchestrator**.

---

## 2. المتطلبات المسبقة

| المتطلب | لماذا؟ | الحالة أثناء الإعداد |
|---|---|---|
| Python 3.12+ | تشغيل كل شيء | تم الاختبار على Python 3.15.1 |
| Node.js + npx | Context7 عبر STDIO فقط | متوفر: Node v26.12.1 / npm 11.20.0 |
| إنترنت | Context7 وGitMCP | متوفر |
| PowerShell | أوامر Windows | بيئة الاختبار Windows |

> لا تُفترض أي أداة مثبّتة تلقائيًا. تحقق منها كما في القسم 3.

Context7 عبر HTTP وGitMCP لا يحتاجان Node.js. Node.js مطلوب فقط عندما
تشغّل Context7 MCP server محليًا عبر STDIO.

---

## 3. الإعداد السريع (PowerShell)

### أ) جلب المشروع من GitHub

```powershell
git clone https://github.com/Mustafa1998-tech/mcp-complete-learning-lab.git
cd mcp-complete-learning-lab
```

أو نزّل ZIP من صفحة المستودع وفك الضغط ثم افتح PowerShell داخل المجلد.

### ب) الإعداد

```powershell
# التحقق من Python
python --version

# إنشاء وتفعيل virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# إذا مُنع التفعيل:
# Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass

# تثبيت الاعتماديات المثبتة الأصدار
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# إعداد المتغيرات المحلية
Copy-Item .env.example .env

# اختياري: التحقق من Node.js (Context7 STDIO فقط)
node --version
npx --version
```

الاعتماديات المثبتة:

```text
mcp==2.4.0
langgraph==1.3.5
langchain-core==1.9.6
langchain-openai==1.8.11
python-dotenv==1.2.4
jsonschema==4.26.0
pytest==9.2.0
pytest-asyncio==1.5.0
```

---

## 4. بنية المشروع

```text
MCP-Complete-Learning-Lab/
│
├── README.md
├── requirements.txt
├── .env.example
├── .gitignore
├── main.py                      ← القائمة التفاعلية
├── pytest.ini
├── conftest.py
│
├── module_01_existing_servers/
│   ├── stdio/
│   │   └── client.py
│   ├── http/
│   │   ├── server.py
│   │   └── client.py
│   └── context7/
│       ├── client_stdio.py
│       ├── client_http.py
│       └── common.py
│
├── module_02_mcp_application/
│   ├── agent.py
│   ├── graph.py
│   ├── mcp_manager.py
│   ├── tool_adapter.py
│   ├── config.py
│   └── README.md
│
├── module_03_integration/
│   ├── multi_server_agent.py
│   ├── scenarios.py
│   ├── tracing.py
│   └── README.md
│
├── module_04_enhanced_server/
│   ├── hello_server.py          ← Hello World: "hello from mcp"
│   ├── enhanced_server.py       ← Tools + Resources + Prompts
│   ├── permissions.py           ← sandbox وسياسة الكتابة
│   ├── client.py                ← عميل القدرات الثلاث
│   ├── client_advanced.py       ← Roots + Sampling + Elicitation
│   ├── README.md
│   └── workspace/               ← المساحة الوحيدة المسموحة للملفات
│
├── local_servers/
│   ├── demo_server.py
│   └── README.md
│
├── tests/
│   ├── test_stdio.py
│   ├── test_http.py
│   ├── test_mcp_manager.py
│   ├── test_agent.py
│   ├── test_enhanced_server.py
│   └── test_external.py
│
└── shared/
    ├── helpers.py
    └── logging_config.py
```

---

## 5. أساسيات MCP

### 5.1 ما هو MCP؟

**Model Context Protocol (MCP)** بروتوكول مفتوح يوحّد طريقة اتصال تطبيقات
الذكاء الاصطناعي بالأدوات والبيانات والخدمات. يعتمد على **JSON-RPC 2.0**،
ويحدد:

- دورة حياة الجلسة (initialization + capabilities).
- اكتشاف القدرات.
- تنفيذ الطلبات.
- transports مثل STDIO وStreamable HTTP.

### 5.2 MCP Host وClient وServer

```text
MCP Host (تطبيق مثل محرر أو chatbot)
   └── MCP Client  ←── MCP ──→  MCP Server
                                  ├── Tools
                                  ├── Resources
                                  └── Prompts
```

- **Host**: التطبيق الذي يدير التجربة ويتضمن عميلًا أو أكثر.
- **Client**: المكوّن الذي يفتح الاتصال بالخادم ويرسل الطلبات.
- **Server**: البرنامج الذي يعرض القدرات.

في هذا المختبر، `main.py` أو أي سكربت عميل يلعب دور الـ Client، والخوادم
هي `local_servers/demo_server.py` وContext7 وGitMCP.

### 5.3 Tools وResources وPrompts

| القدرة | معناها | مثال |
|---|---|---|
| **Tools** | دوال يمكن تنفيذها | `calculate_sum` |
| **Resources** | بيانات يُقرأها العميل عبر URI | ملف أو سجل |
| **Prompts** | قوالب جاهزة للاستخدام | قالب مراجعة كود |

هذا المختبر يركز على **Tools** لأنها جوهر دورة ReAct.

### 5.4 STDIO

**Standard Input/Output**: العميل يشغّل الخادم كـ subprocess، وتنتقل رسائل
MCP عبر stdin/stdout. لا شبكة ولا منفذ.

- مناسب للخوادم المحلية.
- stdout مخصص للبروتوكول، والسجلات تذهب إلى stderr.

### 5.5 Streamable HTTP

Transport HTTP حديث:

- نقطة نهاية واحدة افتراضيًا `/mcp`.
- POST يحمل رسالة JSON-RPC.
- يمكن أن يرد الخادم بـ JSON أو SSE stream.
- جلسات عبر `Mcp-Session-Id` وإغلاق عبر DELETE.

ليس هو **HTTP+SSE القديم** (نقطتان `/sse` و`/messages`).

### 5.6 STDIO مقابل Streamable HTTP

| الجانب | STDIO | Streamable HTTP |
|---|---|---|
| قناة النقل | stdin/stdout لعملية فرعية | HTTP إلى `/mcp` |
| شبكة/منفذ | لا | نعم |
| من يشغّل الخادم؟ | العميل | المستخدم أو خدمة |
| الأنسب لـ | أدوات محلية وCLI | خدمات وخوادم بعيدة |

### 5.7 FastMCP

**FastMCP** هو API عالي المستوى فوق SDK الرسمي: تكتب دالة Python عادية
بـ type hints وdocstring، ويولّد لك schema ووصف الأداة.

**تحديث مهم (تم التحقق منه):** في **MCP Python SDK 2.x** أُعيدت تسمية
`FastMCP` إلى `MCPServer` داخل `mcp.server.mcpserver`. الكود هنا يستخدم
`MCPServer` مع `mcp==2.4.0`، وهو نفس أسلوب FastMCP التعليمي:

```python
from mcp.server.mcpserver import MCPServer

mcp = MCPServer("Demo")

@mcp.tool()
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b
```

إذا تابعت شرحًا قديمًا يستخدم `from mcp.server.fastmcp import FastMCP`، فهذا
API الإصدار 1.x.

**توضيح مهم:** حزمة `fastmcp` المستقلة (من PrefectHQ، إصدار 4.x) ليست نفس
`FastMCP` التي كانت داخل SDK الرسمي. بعض الدروس (مثل IBM Cheat Sheet)
تستخدم:

```python
from fastmcp import Client
from fastmcp.client.transports import StdioTransport, StreamableHttpTransport
```

هذا API للحزمة المستقلة، وليس SDK الرسمي `mcp` المستخدم في هذا المشروع.
المفهوم واحد (Client + Transport + list_tools + call_tool)، لكن الاستيراد
مختلف:

```python
from mcp import ClientSession
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client
```

لا تخلط بين الحزمتين: هذا المشروع يعتمد `mcp==2.4.0` فقط.

### 5.8 البرمجة غير المتزامنة

كل اتصالات MCP عمليات I/O: انتظار pipes أو HTTP أو رد الخادم.

- `async def`: تعريف دالة غير متزامنة.
- `await`: انتظار نتيجة دون حجب event loop.
- `asyncio.run()`: تشغيل البرنامج وإنشاء event loop ثم إغلاقه.
- `async with`: context manager يضمن إغلاق الجلسة والـ transport.
- `AsyncExitStack`: إدارة عدة context managers (عدة خوادم) معًا.

### 5.9 الاكتشاف والتنفيذ

```text
initialize()  → capabilities
list_tools()  → [Tool(name, description, inputSchema), ...]
call_tool(name, arguments) → CallToolResult(content, is_error, structured_content)
```

`list_tools()` لا ينفّذ شيئًا؛ يخبرك بما هو متاح. `call_tool()` ينفّذ أداة
واحدة ويعيد النتيجة أو خطأ منظمًا.

---

## 6. LangGraph و ReAct

### 6.1 ما هو LangGraph؟

إطار لبناء workflows على شكل **graph**:

- **State**: بيانات مشتركة بين العقد.
- **Node**: دالة تعدّل الـ state.
- **Edge**: انتقال بين العقد، عادي أو شرطي.

في هذا المشروع:

```text
START → agent → tools_condition ─┬─→ tools → agent → ...
                                 └─→ END
```

### 6.2 ما هو ReAct؟

نمط:

```text
Reasoning → Action (tool) → Observation → Reasoning → ... → Final Answer
```

الوكيل لا يخمّن النتيجة؛ بل يستدعي أداة، يقرأ الملاحظة (observation)، ثم يحدّث قراره بناءً عليها.

### 6.3 كيف يفكّر الوكيل ويختار الأدوات؟

- الموديل يرى: طلب المستخدم + أسماء الأدوات وأوصافها وschemas.
- يقرر: هل أحتاج أداة؟ أي أداة؟ بأي وسائط؟
- LangGraph ينفّذ الأداة ويعيد النتيجة كـ `ToolMessage`.
- يعيد الموديل التفكير بالملاحظة الجديدة حتى يصل إلى إجابة نهائية.

### 6.4 كيف يستهلك LangGraph أدوات MCP؟

1. `MCPManager` يكتشف أدوات MCP ويسميها `server__tool`.
2. `tool_adapter` يحوّل كل أداة إلى LangChain `StructuredTool`.
3. `graph.py` يمررها إلى `ToolNode` وإلى `model.bind_tools(tools)`.
4. عند طلب الموديل أداة، ينفذها `ToolNode` عبر `MCPManager.call_tool()`
   التي تتصل بالخادم الأصلي عبر جلسته.

بهذا يبقى LangGraph غيرaware أن الأداة قادمة من MCP؛ الـ adapter والـ manager
هما الجسر.

### 6.5 ملاحظة عن API

في **LangGraph 1.x** أصبح `create_react_agent` من `langgraph.prebuilt`
مُهملًا (deprecated) وسيُزال في 2.0. لذلك نستخدم `StateGraph` + `ToolNode` +
`tools_condition` صراحةً. البديل عالي المستوى في LangChain 1.x هو
`langchain.agents.create_agent`.

---

## 7. Module 1 — Run Existing MCP Servers

### التمرين 1.1: STDIO

- **What:** عميل MCP يشغّل `local_servers/demo_server.py` كعملية فرعية.
- **Why:** لفهم STDIO كقناة بروتوكول، وإدارة دورة حياة الجلسة والعملية.
- **How:** `StdioServerParameters` → `stdio_client` → `ClientSession` →
  `initialize` → `list_tools` → `call_tool` → إغلاق تلقائي.
- **Expect:** 4 أدوات، نتيجة `calculate_sum` مثل `15.0`، ونموذجان خطأين
  لأداة غير موجودة ووسائط ناقصة.
- **Verify:** رمز الخروج 0، ورسالة `Session closed and subprocess stopped.`

```powershell
python module_01_existing_servers\stdio\client.py
```

### التمرين 1.2: Streamable HTTP

- **What:** خادم محلي على `/mcp` وعميل منفصل يتصل به.
- **Why:** لأن أغلب الخدمات الحقيقية تُستخدم عبر HTTP، ولعزل الخادم عن العميل.
- **How:** `mcp.run(transport="streamable-http")` ثم `streamable_http_client(url)`.
- **Expect:** 4 أدوات واستدعاءات ناجحة، وإنهاء الجلسة بـ DELETE.
- **Verify:** سجل الخادم يعرض `POST /mcp 200` و`DELETE /mcp 200`.

```powershell
# الطرفية الأولى
python module_01_existing_servers\http\server.py

# الطرفية الثانية
python module_01_existing_servers\http\client.py
```

### التمرين 1.3: Context7

- **What:** الاتصال بخادم Context7 الحقيقي عبر STDIO وHTTP، ثم جلب وثائق
  Angular وASP.NET Core وFastMCP.
- **Why:** هذا خادم MCP حقيقي موجود، ووثائقه الحديثة مفيدة فعليًا.
- **How:** `resolve-library-id` يحول اسم المكتبة إلى ID، ثم `query-docs`
  يجلب الوثائق. STDIO يستخدم `npx -y @upstash/context7-mcp`، وHTTP يستخدم
  `https://mcp.context7.com/mcp` مع Bearer header إن وُجد مفتاح.
- **Expect:** معرّفات مثل `/websites/angular_dev` و`/dotnet/aspnetcore.docs`
  و`/prefecthq/fastmcp` ثم مقتطفات وثائق.
- **Verify:** `All documentation lookups succeeded.` ورمز خروج 0.

```powershell
python module_01_existing_servers\context7\client_http.py
python module_01_existing_servers\context7\client_stdio.py
```

> مفتاح Context7 اختياري وموصى به: <https://context7.com/dashboard>.
> لا يُكتب في الكود؛ يوضع في `.env` باسم `CONTEXT7_API_KEY`.

---

## 8. Module 2 — Build an MCP Application

### التمرين 2.1: MCP Manager متعدد الجلسات

- **What:** فتح جلستين أو أكثر في نفس الوقت.
- **Why:** الوكيل الحقيقي يحتاج أدوات من عدة خوادم.
- **How:** `AsyncExitStack` يحتفظ بكل transports والجلسات مفتوحة.
- **Expect:** خادمان (`alpha`, `beta`) و8 أدوات (4 لكل خادم).
- **Verify:** `tests\test_mcp_manager.py`.

### التمرين 2.2: Tool Adapter ومنع التصادم

- **What:** تحويل أدوات MCP إلى أدوات LangChain.
- **Why:** LangGraph لا يعرف MCP؛ نحتاج جسرًا يحافظ على هوية الخادم.
- **How:** `server__tool` مع `args_schema` من MCP، ودالة تنفذ عبر المدير.
- **Expect:** `alpha__calculate_sum` و`beta__calculate_sum` أداتان مختلفتان.
- **Verify:** الاختبارات تؤكد تفرّد الأسماء واستدعاء كل خادم.

### التمرين 2.3: LangGraph ReAct Agent

- **What:** وكيل reasoning/tool-selection/observation.
- **Why:** هذا هو "المستوى الثاني" من الهدف التعليمي.
- **How:** `StateGraph` + `ToolNode` + `tools_condition` + موديل يدعم tool calling.
- **Expect:** عند سؤال `2+3` يختار أداة الجمع ثم يجيب `5`.
- **Verify:** `tests\test_agent.py` بموديل scripted يعمل دون API خارجي.

### التمرين 2.4: القائمة التفاعلية

- **What:** تجربة terminal لأشغيل العروض وعرض الخوادم والأدوات وإرسال طلب.
- **Why:** مختبر تعليمي بلا واجهة رسومية.
- **How:** `main.py` مع خيارات مرقمة.
- **Expect:** قائمة تعرض الخيارات 0–7.
- **Verify:** اختيار `7` يعرض الإعدادات، و`4` يسرد الأدوات، و`0` يخرج نظيفًا.

```powershell
python main.py
```

---

## 9. Module 3 — Multi-Server Scenarios

كل سيناريو: **What / Why / How / Expect / Verify**.

### السيناريو 1: Context7

- **What:** جلب وثائق Angular.
- **Why:** مكتبة واحدة، خادم واحد، نقطة بداية بسيطة.
- **How:** `resolve-library-id` ثم `query-docs`.
- **Expect:** library ID ثم مقتطف Signals.
- **Verify:** ظهور `All documentation lookups succeeded` أو نتيجة الأداة.

### السيناريو 2: GitMCP

- **What:** فحص مستودع GitHub عام (`langchain-ai/langgraph`).
- **Why:** خادم MCP آخر مختلف الأدوات، بلا مصادقة.
- **How:** `fetch_langgraph_documentation` ثم `search_langgraph_documentation`.
- **Expect:** فهرس وثائق LangGraph ونتائج بحث.
- **Verify:** أسماء الأدوات تبدأ بـ `gitmcp__`.

### السيناريو 3: Context7 + GitMCP

- **What:** وثائق FastMCP من Context7 + أمثلة كود من مستودع FastMCP.
- **Why:** طلب واحد يحتاج **خادمين**؛ هذا جوهر multi-server integration.
- **How:** المدير يفتح جلستين، والوكيل (أو الوضع المباشر) يستدعي من كليهما.
- **Expect:** IDs من Context7 ونتائج كود من GitMCP في نفس التشغيل.
- **Verify:** قائمة الخوادم تعرض `context7` و`gitmcp-fastmcp` معًا.

### السيناريو 4: محلي + خارجي

- **What:** `calculate_sum` من الخادم المحلي + وثائق FastMCP من Context7.
- **Why:** يثبت الجمع بين عملية محلية وخدمة خارجية في جلسة واحدة.
- **How:** جلسة STDIO محلية + جلسة HTTP خارجية تحت مدير واحد.
- **Expect:** `42.0` ثم معرّف مكتبة ووثائق.
- **Verify:** ظهور `local-demo` و`context7` في قائمة الخوادم.

```powershell
python module_03_integration\scenarios.py --scenario 1
python module_03_integration\scenarios.py --scenario 2
python module_03_integration\scenarios.py --scenario 3
python module_03_integration\scenarios.py --scenario 4
```

بدون LLM تعمل السيناريوهات في **direct mode**: استدعاءات MCP حقيقية لكن
بدون استدلال الوكيل. مع LLM يعمل **agent mode**.

---

## 10. Module 4 — Build an Enhanced MCP Server

هذه الوحدة تنقلك من خادم يعرض أداة واحدة إلى خادم يعرض **Tools
وResources وPrompts** ويتعامل مع **Roots وSampling وElicitation** بصلاحيات
مقيدة. التفاصيل الكاملة في `module_04_enhanced_server/README.md`.

### التمرين 4.1: Hello World MCP Server

- **What:** خادم MCP بأداة واحدة `hello`.
- **Why:** التأكد من دورة server → tool → client قبل التعقيد.
- **How:** `MCPServer` + `@mcp.tool()` + `mcp.run(transport="stdio")`.
- **Expect:** `hello from mcp`.
- **Verify:** من القائمة: `python main.py` ثم الخيار `8`.

### التمرين 4.2: Enhanced MCP Server

- **What:** خادم يعرض أدوات وموارد وقوالب، مع sandbox للملفات.
- **Why:** لفهم الفرق بين Action (Tool) وData (Resource) وTemplate (Prompt)،
  وكيف تُقيّد الصلاحيات.
- **How:** `@mcp.tool()` و`@mcp.resource("workspace://files/{path}")`
  و`@mcp.prompt()`، مع `permissions.py` الذي يرفض المسارات المطلقة و`..`
  والهروب عبر symlinks.
- **Expect:**

| القدرة | أمثلة |
|---|---|
| Tools | `list_files`, `read_file`, `write_file`, `delete_file`, `client_roots`, `summarize_file` |
| Resources | `workspace://info`, `workspace://files/{path}` |
| Prompts | `review_file` |

- **Verify:** `python -m pytest tests\test_enhanced_server.py -q`.

### التمرين 4.3: Custom MCP Client

- **What:** عميل يكتشف القدرات الثلاث ويستخدمها.
- **Why:** للتأكد أن الخادم يعمل من منظور عميل حقيقي لا من الاختبارات فقط.
- **How:** `list_tools` + `list_resources` + `list_resource_templates` +
  `list_prompts` + `read_resource` + `get_prompt` + `call_tool`.
- **Expect:** قراءة README، وعرض قالب المراجعة، ورفض الكتابة بدون صلاحية،
  ورفض مسار `../`.
- **Verify:** `python module_04_enhanced_server\client.py` ينتهي برمز 0.

### التمرين 4.4: Streamable HTTP + Roots + Sampling

- **What:** تشغيل الخادم الموسّع عبر HTTP، وإضافة Roots وSampling من جهة العميل.
- **Why:** لفهم طلبات يبدأها الخادم نحو العميل (server-initiated requests).
- **How:** العميل يمرر `list_roots_callback` و`sampling_callback`؛ الخادم
  يستدعي `ctx.session.list_roots()` و`ctx.session.create_message()`.
- **Expect:** جذر `workspace` يظهر، وملخص للملف يُولد عبر Ollama المحلي
  (أو ملخص استخراجي إن لم يوجد LLM).
- **Verify:** `python module_04_enhanced_server\client_advanced.py --url ...`.

> ملاحظة موثقة: Roots وSampling أصبحتا deprecated في بروتوكول `2026-07-28`
> (SEP-2577)، لكنهما مدعومتان في `2025-11-25` المستخدم هنا. Elicitation هي
> المسار الحالي لطلب الموافقة.

### التمرين 4.5: Elicitation والصلاحيات

- **What:** الخادم يطلب موافقة المستخدم قبل الكتابة أو الحذف.
- **Why:** لا يكفي sandbox للمسار؛ العمليات الحساسة تحتاج موافقة صريحة.
- **How:** `ctx.elicit(message, schema=ApprovalRequest)`، والعميل يعرض
  الطلب ويجمع `approve` و`reason`.
- **Expect:** الكتابة تنجح بعد الموافقة، وتُرفض عند الرفض أو غياب الصلاحية.
- **Verify:** الاختبار الآلي مع callback موافقة، والتجربة اليدوية مع `y`/`N`.

### التمرين 4.6: ربط الخادم الموسّع بالوكيل

- **What:** استخدام أدوات Module 4 عبر نفس `MCPManager` وLangGraph agent.
- **Why:** لإثبات أن أي خادم MCP متوافق يعمل مع طبقة الوكيل نفسها.
- **How:** أضف `MCPServerConfig` يشير إلى `enhanced_server.py` عبر STDIO.
- **Expect:** أدوات الخادم تظهر في قائمة الوكيل تحت namespace خاص.

---

## 11. إعداد الـ LLM (اختياري)

لا تحتاج أي API مدفوع لإكمال تمارين MCP. الـ LLM مطلوب فقط لاستدلال الوكيل الحي.

### مزوّد متوافق مع OpenAI

```powershell
# في .env
LLM_PROVIDER=openai-compatible
LLM_MODEL=<model-you-can-access>
LLM_API_KEY=<your-key>
```

### موديل محلي (بدون API مدفوع)

```powershell
# Ollama (تم اختبار هذا المسار بهذا الموديل المحلي)
LLM_MODEL=qwen2.5:7b
LLM_BASE_URL=http://localhost:11434/v1

# LM Studio
LLM_MODEL=<model>
LLM_BASE_URL=http://localhost:1234/v1
```

> Ollama يوفر OpenAI-compatible API على المنفذ 11434. الموديل المستخدم في
> الاختبار هو `qwen2.5:7b`، وهو يدعم tool calling. لا حاجة لمفتاح API.

الكود لا يفترض GPT-5 ولا أي موديل بعينه. إذا لم تُضبط بيانات الاعتماد:

- تمارين MCP وModule 1 تعمل.
- السيناريوهات تعمل بالوضع المباشر.
- الوكيل يخبرك أن الاستدلال معطّل بدل أن يفشل بغموض.

---

## 12. تشغيل كل شيء

```powershell
# القائمة الرئيسية
python main.py

# Module 1
python module_01_existing_servers\stdio\client.py
python module_01_existing_servers\http\server.py      # طرفية 1
python module_01_existing_servers\http\client.py      # طرفية 2
python module_01_existing_servers\context7\client_http.py
python module_01_existing_servers\context7\client_stdio.py

# Module 3
python module_03_integration\scenarios.py --scenario 4

# Module 4 - Hello World + Enhanced client
python main.py                                   # options 8 and 9
python module_04_enhanced_server\client.py

# Module 4 - Advanced client (Roots/Sampling/Elicitation)
$env:MCP_ALLOW_WRITES = "1"
python module_04_enhanced_server\enhanced_server.py --transport streamable-http --port 8020   # طرفية 1
python module_04_enhanced_server\client_advanced.py --url http://127.0.0.1:8020/mcp          # طرفية 2

# الاختبارات
python -m pytest -q
```

الاختبارات الخارجية (تحتاج إنترنت) تُستبعد افتراضيًا:

```powershell
$env:RUN_EXTERNAL_TESTS = "1"
python -m pytest tests\test_external.py -v
```

---

## 13. نتائج الاختبار الفعلية

تم التشغيل في **2026-12-22** على Windows:

- Python 3.15.1 (المشروع يدعم 3.12+)
- MCP Python SDK 2.4.0، بروتوكول `2025-11-25`
- LangGraph 1.3.5، LangChain Core 1.9.6
- Context7 MCP 4.9.16
- GitMCP 1.1.0
- Ollama 0.40.25 مع `qwen2.5:7b` (LLM محلي)

| الاختبار | النتيجة |
|---|---|
| `pytest -q` (بدون اختبارات خارجية) | ✅ **13 passed, 2 skipped** |
| `RUN_EXTERNAL_TESTS=1 pytest tests\test_external.py` | ✅ **2 passed** |
| Module 1: STDIO connect/list/call/errors | ✅ رمز خروج 0 |
| Module 1: HTTP server + client | ✅ رمز خروج 0 |
| Module 1: Context7 HTTP بمفتاح | ✅ 3 مكتبات |
| Module 1: Context7 STDIO بمفتاح | ✅ 3 مكتبات |
| Scenario 1 (Context7) | ✅ |
| Scenario 2 (GitMCP) | ✅ |
| Scenario 3 (Context7 + GitMCP) | ✅ |
| Scenario 4 (Local + Context7) | ✅ |
| Module 4: Hello World server | ✅ أعاد `hello from mcp` |
| Module 4: Enhanced client (Tools/Resources/Prompts) | ✅ رمز خروج 0 |
| Module 4: متقدم عبر HTTP (Roots/Sampling/Elicitation) | ✅ كتابة وحذف بعد الموافقة |
| Module 4: اختبارات sandbox والصلاحيات | ✅ 3 اختبارات ناجحة |
| Tool name collision | ✅ اختبار آلي |
| Agent tool selection (scripted model) | ✅ اختبار آلي |
| القائمة التفاعلية | ✅ اختيارات 10 و8 و7 و4 و2 و0 |
| Agent reasoning حي — Scenario 1 (Ollama) | ✅ اختار الأداتين وأجاب |
| Agent reasoning متعدد الخوادم — Scenario 4 (Ollama) | ✅ استدعى local ثم Context7 وأجاب |

**تمييز مهم:** كل ما ورد أعلاه نُفّذ فعليًا على هذا الجهاز، بما في ذلك
Context7 وGitMCP واستدلال الوكيل عبر LLM محلي (Ollama `qwen2.5:7b`).
لم يُستخدم أي API مدفوع. مزوّدو LLM آخرون/موديلات أخرى لم تُختبر هنا،
لكن الواجهة تدعم أي مزوّد متوافق مع OpenAI عبر `LLM_BASE_URL`.

---

## 14. استكشاف الأخطاء وإصلاحها

| المشكلة | السبب المحتمل | الحل |
|---|---|---|
| `python` غير معروف | Python غير مثبت/PATH | ثبّت Python أو استخدم `py` |
| `Activate.ps1 cannot be loaded` | Execution Policy | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` |
| `ModuleNotFoundError: mcp` | venv غير مفعّل | فعّل `.venv` ثم أعد تثبيت المتطلبات |
| `HTTP connection failed ... ConnectError` | الخادم متوقف | شغّل الخادم أولًا |
| `address already in use` | المنفذ مشغول | غيّر `MCP_HTTP_PORT` |
| `npx was not found` | Node.js غير مثبت | ثبّت Node.js LTS (Context7 STDIO فقط) |
| Context7 `401` | مفتاح خاطئ/منتهٍ | صحح `CONTEXT7_API_KEY` |
| Context7 `429` | rate limit | انتظر أو استخدم مفتاحًا |
| GitMCP لا يتصل | المستودع/الخدمة/الإنترنت | تحقق من `GITMCP_URL` والاتصال |
| `No LLM credentials configured` | لا موديل مضبوط | اضبط `LLM_MODEL` + مفتاح أو `LLM_BASE_URL` |
| `GRAPH_RECURSION_LIMIT` | دورات أدوات كثيرة | بسّط الطلب أو ارفع `recursion_limit` |
| `ExceptionGroup(...)` | خطأ داخل anyio | اقرأ الرسالة الداخلية مثل `Connection closed` |
| رموز مشوهة في الطرفية | ترميز Windows | الكود يضبط UTF-8 تلقائيًا |
| `create_react_agent` deprecated | LangGraph 1.x | المشروع يستخدم `StateGraph` + `ToolNode` |

---

## 15. الأمان

- لا مفاتيح في الكود؛ `.env` فقط وهو مستبعد من Git.
- `.env.example` يحتوي أسماء المتغيرات دون قيم.
- خوادم MCP المحلية تستمع على `localhost` فقط، وتُرفض العناوين الأخرى.
- لا تنفيذ أوامر shell من مدخلات المستخدم.
- لا وصول غير مقيد إلى الملفات: Module 4 يحصر الوصول في `MCP_WORKSPACE`
  ويرفض المسارات المطلقة و`..` والهروب عبر symlinks.
- الكتابة والحذف معطّلان افتراضيًا، ويتطلبان `MCP_ALLOW_WRITES=1` وموافقة
  المستخدم عبر Elicitation.
- وسائط الأدوات تُتحقق بـ JSON Schema في العميل وبـ Pydantic في الخادم.
- `SecretFilter` يخفي المفاتيح من السجلات.
- لا قواعد بيانات إنتاجية ولا خدمات عامة مكشوفة.
- Context7 وGitMCP خدمات خارجية: لا ترسل إليهما أسرارًا.

---

## 16. الحدود وما لم يتم التحقق منه

- استدلال الوكيل اختُبر محليًا عبر Ollama `qwen2.5:7b` (Scenario 1 وScenario 4
  متعدد الخوادم). مزوّدون أو موديلات أخرى لم تُختبر، لكن الواجهة عامة
  ومتوافقة مع OpenAI.
- الموديلات الصغيرة قد تختار أداة غير مناسبة أو تكرر الاستدعاء؛ هذا سلوك
  الموديل وليس خطأً في MCP. استخدم موديلًا يدعم tool calling.
- Context7 وGitMCP خدمات خارجية قد تتغير أدواتها أو إصداراتها.
- Roots وSampling أصبحتا deprecated في بروتوكول `2026-07-28` (SEP-2577)،
  لكنهما مدعومتان في `2025-11-25` المستخدم هنا. Elicitation هي المسار الحالي
  لطلب الموافقة.
- المختبر اختُبر على Windows/Python 3.15.1؛ الهدف 3.12+ لكن إصدارات أخرى
  لم تُختبر هنا.
- لا يهدف المشروع للإنتاج أو للنشر أو للتعامل مع قواعد بيانات حقيقية.

---

## 17. ما تعلمناه

- **MCP:** بروتوكول موحّد بين hosts وclients وservers.
- **Transports:** STDIO للعمليات المحلية، Streamable HTTP للشبكة.
- **Tools:** discovery ثم execution بعقد واضح.
- **Resources وPrompts:** قدرات إضافية للبيانات والقوالب، لا مجرد دوال.
- **Roots وSampling:** طلبات يبدأها الخادم نحو العميل ضمن حدود معلنة.
- **Elicitation:** موافقة صريحة من المستخدم قبل العمليات الحساسة.
- **Sandbox:** تقييد الملفات بجذر واحد والتحقق من المسارات قبل أي وصول.
- **Async:** كل I/O عبر `async/await` وcontext managers.
- **LangGraph:** حالة وعقد وحواف شرطية.
- **ReAct:** تفكير → أداة → ملاحظة → تفكير → إجابة.
- **Multi-server:** namespacing يحافظ على هوية كل أداة وخادمها.
- **Orchestrator:** هذا هو الأساس لبناء منسّق يجمع قدرات عدة خوادم.

---

## 18. مراجع

- MCP Specification: <https://modelcontextprotocol.io>
- MCP Python SDK: <https://py.sdk.modelcontextprotocol.io>
- LangGraph: <https://docs.langchain.com/oss/python/langgraph/overview>
- LangChain: <https://docs.langchain.com>
- Context7: <https://context7.com/docs/resources/all-clients>
- GitMCP: <https://gitmcp.io/docs>
- Node.js: <https://nodejs.org>
