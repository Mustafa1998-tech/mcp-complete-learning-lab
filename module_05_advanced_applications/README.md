# Module 05 — Advanced MCP Applications

هدف هذه الوحدة: بناء ثلاث طبقات فوق **Streamable HTTP** مع إظهار
**Roots** و**Sampling** بطريقة صحيحة وآمنة:

1. **Base HTTP Client** — طبقة اتصال قابلة لإعادة الاستخدام.
2. **GUI Client** — تطبيق Tkinter للتفاعل اليدوي.
3. **AI-Powered MCP Host** — مضيف يستخدم LLM ويوجّه طلبات Sampling.

## الملفات

| الملف | المسؤولية |
|---|---|
| `http_client.py` | النقل HTTP، الجلسة، Roots، تمرير Sampling/Elicitation |
| `config.py` | إعدادات الـ Host والمسار الافتراضي |
| `host_app.py` | المضيف الذكي: LLM + موافقة على Sampling |
| `gui_app.py` | واجهة Tkinter + AsyncWorker |
| `README.md` | هذا الملف |

## المسؤوليات: Host وClient وServer

```text
MCP Host (host_app.py / gui_app.py)
  └── MCP Client (MCPHttpClient)
        └── MCP Server (enhanced_server.py)
              └── Workspace files
```

- **Host**: يملك السياسة والـ LLM والموافقة.
- **Client**: يدير جلسة MCP والـ transport.
- **Server**: يعرض الأدوات/الموارد/القوالب ويطلب Sampling عند الحاجة.

## Streamable HTTP

- نقطة واحدة: `/mcp`.
- POST لرسائل JSON-RPC، وردود قد تكون JSON أو SSE.
- جلسة عبر `Mcp-Session-Id`، وإغلاق عبر DELETE.
- ليس HTTP+SSE القديم.

## Roots

Roots إعلان من العميل للجذور التي يسمح بها:

```text
Client → list_roots → [file:///.../workspace]
Server → يستخدمها لتقييد عمليات الملفات
```

- تُمرَّر في `HttpConfig.roots`.
- `set_roots()` يحدّثها ويرسل `roots/list_changed`.
- **مهم:** Roots ليست آلية تفويض كاملة؛ الخادم يجب أن يتحقق من المسارات بنفسه
  (يفعل ذلك `read_root_file` في `enhanced_server.py`).

> ملاحظة موثقة: Roots أصبحت deprecated في بروتوكول `2026-07-28`
> (SEP-2577)، لكنها مدعومة في `2025-11-25` المستخدم هنا.

## Sampling

التدفق الصحيح:

```text
MCP Server  → sampling/createMessage
MCP Client  → يمرر الطلب إلى Host
MCP Host    → فحص السياسة + موافقة المستخدم
MCP Host    → يستدعي LLM (المفاتيح تبقى في الـ Host)
MCP Host    → يعيد النص إلى Client
MCP Client  → يعيد النتيجة إلى Server
```

- الخادم **لا يملك** وصولًا مباشرًا إلى LLM أو مفاتيحه.
- `host_app.py` يطبّق الموافقة (`--auto-approve` للتجارب).
- رفض الطلب أو فشل المزوّد يعود كخطأ منظم، والخادم يعرضه.
- Sampling أيضًا deprecated في `2026-07-28`، ومدعومة هنا في `2025-11-25`.

## Elicitation

قبل الكتابة/الحذف، الخادم يطلب موافقة. في الـ Host تُطرح الموافقة في الطرفية،
وفي الـ GUI تُعرض نافذة `askyesno`.

## التشغيل

### 1) الخادم المتقدم (Enhanced Server)

```powershell
$env:MCP_ALLOW_WRITES = "1"
python module_04_enhanced_server\enhanced_server.py --transport streamable-http --port 8020
```

### 2) AI Host

```powershell
python module_05_advanced_applications\host_app.py `
  --url http://127.0.0.1:8020/mcp `
  --request "List files, then summarize README.md using sampling."
```

مع موافقة تلقائية للتجارب:

```powershell
python module_05_advanced_applications\host_app.py --auto-approve --request "..."
```

### 3) GUI

```powershell
python module_05_advanced_applications\gui_app.py --url http://127.0.0.1:8020/mcp
```

أو من القائمة:

```powershell
python main.py   # options 12 و13
```

## الإعدادات

`.env`:

```dotenv
MCP_ADVANCED_HTTP_URL=http://127.0.0.1:8020/mcp
MCP_ALLOW_WRITES=0
MCP_REQUIRE_APPROVAL=1
MCP_AUTO_APPROVE=0

# LLM (اختياري لكن مطلوب لاستدلال الـ Host)
LLM_MODEL=qwen2.5:7b
LLM_BASE_URL=http://localhost:11434/v1
```

## الاختبارات

```powershell
python -m pytest tests\test_advanced_applications.py -q
```

تغطي:

- دورة حياة HTTP والقدرات.
- Tools/Resources/Templates/Prompts.
- Roots وتحديثها.
- Sampling مقبولة، مرفوضة، وفشل المزوّد.
- Elicitation: موافقة ورفض.
- فشل الاتصال وتنظيف الحالة.
- GUI smoke test (إنشاء النافذة وإغلاقها).

## نتائج التحقق

- 9 اختبارات ناجحة.
- الـ Host شُغّل فعليًا عبر HTTP مع Ollama `qwen2.5:7b`: اكتشاف أدوات،
  استدعاء أدوات، وطلب Sampling تمت الموافقة عليه وتوليد الملخص.
- GUI: تم إنشاء النافذة وإغلاقها بنجاح؛ التفاعل اليدوي الكامل بالنقر لم يُختبر آليًا.

## حدود الأمان

- الخادم محلي على `127.0.0.1` فقط.
- لا shell ولا وصول خارج workspace/roots.
- الكتابة تتطلب صلاحية وموافقة.
- لا أسرار تُرسل إلى الخوادم؛ مفاتيح الـ LLM تبقى في الـ Host.
