# Module 2 — Build an MCP Application

هدف هذه الوحدة: تحويل أدوات MCP المكتشفة من عدة خوادم إلى أدوات يفهمها
**LangGraph ReAct agent**، ثم تشغيل دورة:

```text
User Request → Reasoning → Tool Selection → Tool Execution → Observation → Final Answer
```

## الملفات والمسؤوليات

| الملف | المسؤولية |
|---|---|
| `config.py` | إعداد الخوادم ومزوّد الـ LLM من متغيرات البيئة |
| `mcp_manager.py` | فتح/إغلاق جلسات MCP متعددة، اكتشاف الأدوات، وتنفيذها |
| `tool_adapter.py` | تحويل تعريف MCP tool إلى `StructuredTool` |
| `graph.py` | تعريف LangGraph ReAct workflow |
| `agent.py` | ربط المدير والأدوات والموديل وتشغيل الطلب |

لا توجد طبقات إضافية بلا داعٍ.

## 1) MCP Manager

`MCPManager` يدير عدة جلسات في نفس الوقت باستخدام `AsyncExitStack`:

- `stdio`: يشغّل الخادم كعملية فرعية.
- `streamable_http`: يتصل بنقطة `/mcp`.
- `connect_all()`: يتصل بكل خادم، ويفصل فشل خادم عن الباقي.
- `refresh_tools()`: ينفّذ `list_tools()` على كل جلسة.
- `call_tool()`: يتحقق من الوسائط بـ JSON Schema ثم ينفّذ الأداة.
- `close()`: يغلق الجلسات والنقل بترتيب عكسي.

### Namespacing ومنع التصادم

إذا كان لدينا خادمان اسمهما `alpha` و`beta` وكلاهما يعرض `calculate_sum`،
فإن الأدوات تصبح:

```text
alpha__calculate_sum
beta__calculate_sum
```

نحتفظ أيضًا بالاسم الأصلي واسم الخادم في `ManagedTool`، لذلك لا تضيع هوية
الأداة الأصلية. وإذا تكرر الاسم الناتج لأي سبب يُضاف لاحقة رقمية.

## 2) Tool Adapter

```python
StructuredTool(
    name="alpha__calculate_sum",
    description="[server: alpha] Add two finite numbers.",
    args_schema=<MCP inputSchema>,
    coroutine=call_mcp_tool,
)
```

- الاسم المنسّق يمنع التصادم.
- الوصف يذكر الخادم الأصلي.
- `args_schema` هو JSON Schema القادم من MCP مباشرة.
- عند الاستدعاء يمر الطلب عبر `MCPManager.call_tool()`.

## 3) LangGraph ReAct Graph

```text
START → agent → tools_condition ─┬─→ tools → agent → ...
                                 └─→ END
```

- عقدة `agent`: تستدعي الموديل مع الأدوات (`bind_tools`).
- `tools_condition`: تفحص آخر رسالة؛ إن طلبت أداة تنتقل إلى `tools`، وإلا تنتهي.
- عقدة `tools`: `ToolNode` ينفّذ tool calls ويعيد `ToolMessage` كملاحظات.

### ملاحظة عن API الحالي

في **LangGraph 1.x** أصبح `create_react_agent` من `langgraph.prebuilt`
مُهملًا (deprecated) وسيُزال في 2.0. لذلك نبني الرسم صراحة باستخدام:

- `StateGraph`
- `MessagesState`
- `ToolNode`
- `tools_condition`

وهذا أوضح تعليميًا ويعتمد APIs أساسية غير مُهملة. البديل عالي المستوى
الحالي في LangChain هو `langchain.agents.create_agent`، لكنه يخفي الرسم
الذي نريد تعلمه.

## 4) إعداد الـ LLM

لا يوجد اشتراط لـ GPT-5 ولا لأي API مدفوع لإكمال تمارين MCP.
إذا لم تُضبط أي بيانات اعتماد:

- كل تمارين MCP client/server تعمل.
- السيناريوهات تعمل في **direct mode** (استدعاء الأدوات مباشرة).
- الاستدلال الحقيقي للوكيل يحتاج موديلًا.

### مزوّد متوافق مع OpenAI

```powershell
$env:LLM_PROVIDER = "openai-compatible"
$env:LLM_MODEL = "<model-you-can-access>"
$env:LLM_API_KEY = "<key>"
```

### موديل محلي (Ollama / LM Studio / vLLM)

```powershell
$env:LLM_MODEL = "llama3.1"
$env:LLM_BASE_URL = "http://localhost:11434/v1"
# لا تحتاج مفتاحًا حقيقيًا مع endpoint محلي
```

## التشغيل

من جذر المشروع:

```powershell
# قائمة تفاعلية (الخيار 4 أو 5)
python main.py

# أو تشغيل السيناريوهات مباشرة
python module_03_integration\scenarios.py --scenario 4
```

## التحقق

- `tests\test_mcp_manager.py`: جلسات متعددة، تصادم أسماء، أخطاء.
- `tests\test_agent.py`: بناء الـ graph، اختيار أداة عبر موديل scripted،
  والوصول إلى Final Answer.
- `tests\test_stdio.py` و`tests\test_http.py`: النقلان.

```powershell
python -m pytest -q
```

## استكشاف الأخطاء

| المشكلة | الحل |
|---|---|
| `No MCP tools are available` | اتصل بخادم واحد على الأقل |
| `No LLM credentials configured` | اضبط `LLM_MODEL` مع `LLM_API_KEY` أو `LLM_BASE_URL` |
| `Unsupported LLM_PROVIDER` | استخدم `openai-compatible` أو `none` |
| أداة لا تُستدعى | تحقق من الـ namespacing في قائمة الأدوات |
| فشل خادم واحد | الباقي يستمر؛ راجع `connection_errors` والسجل |
