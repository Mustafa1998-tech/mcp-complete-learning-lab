# Module 04 (Lab B) — Custom MCP Client with Python

هدف هذه الوحدة: بناء **MCP Client** مخصص ومنظم يتصل بخادم MCP محلي عبر
**STDIO** ويتعامل مع القدرات الثلاث: **Tools وResources وPrompts**.

## ما هو MCP Client؟

المكوّن الذي:

1. يفتح transport إلى خادم MCP.
2. يهيّئ الجلسة (`initialize`).
3. يكتشف القدرات (`list_tools`, `list_resources`, `list_prompts`).
4. ينفّذ الطلبات (`call_tool`, `read_resource`, `get_prompt`).
5. يغلق الجلسة والعملية بشكل نظيف.

## STDIO Transport

- العميل يشغّل الخادم كعملية فرعية.
- الرسائل تنتقل عبر stdin/stdout بصيغة JSON-RPC 2.0.
- لا شبكة ولا منفذ.
- stdout للبروتوكول فقط، والسجلات إلى stderr.

## دورة حياة الاتصال

```text
Client: python enhanced_server.py --transport stdio
   ↓ (subprocess)
initialize  → server info + capabilities
initialized
   ↓
list_tools / list_resources / list_prompts
call_tool / read_resource / get_prompt
   ↓
close session  → terminate subprocess
```

## الأدوات والموارد والقوالب

| القدرة | المعنى | طريقتا MCP |
|---|---|---|
| Tools | أفعال | `list_tools`, `call_tool` |
| Resources | بيانات عبر URI | `list_resources`, `read_resource` |
| Prompts | قوالب جاهزة | `list_prompts`, `get_prompt` |

## البنية

| الملف | الدور |
|---|---|
| `config.py` | مسار الخادم والـ workspace والـ timeouts |
| `connection_manager.py` | تشغيل الخادم وفتح/إغلاق الجلسة |
| `tool_manager.py` | اكتشاف الأدوات والتحقق من الوسائط واستدعاؤها |
| `resource_manager.py` | اكتشاف الموارد وقراءتها |
| `prompt_manager.py` | اكتشاف القوالب وجلبها |
| `client.py` | واجهة تجمع المديرين |
| `cli.py` | قائمة طرفية تفاعلية |

الخادم المستخدم هو `module_04_enhanced_server/enhanced_server.py`:
7 أدوات، موردان + template، وقالبان.

## التثبيت والتشغيل

من جذر المشروع:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python module_04_custom_mcp_client\cli.py
```

القائمة:

```text
1 Connect
2 List Tools
3 Call Tool
4 List Resources
5 Read Resource
6 List Prompts
7 Get Prompt
8 Server Information
0 Exit
```

مثال جلسة:

```text
1        # اتصال
2        # عرض الأدوات
3 → رقم read_file → path = README.md
4        # الموارد
5 → workspace://info
6        # القوالب
7 → review_file → path = README.md
8        # معلومات الخادم
0        # خروج
```

يمكن كذلك تشغيلها من القائمة الرئيسية:

```powershell
python main.py   # option 11
```

## الاختبارات

```powershell
python -m pytest tests\test_custom_client.py -q
```

تغطي:

- اتصال ناجح.
- فشل اتصال وتنظيف الحالة.
- اكتشاف الأدوات/الموارد/القوالب.
- استدعاء أداة وقراءة مورد وجلب قالب.
- وسائط غير صالحة وأداة غير موجودة.
- CLI smoke test عبر stdin.

## الأمان

- لا shell ولا وصول إلا داخل `MCP_WORKSPACE`.
- التحقق من الوسائط بـ JSON Schema قبل الإرسال.
- الكتابة معطلة افتراضيًا وتحتاج موافقة.
- لا أسرار في الكود أو السجلات.
