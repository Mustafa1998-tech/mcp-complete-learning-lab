# Module 06 — MCP Security: Permissions & Elicitation

هذه هي المرحلة الأمنية المتقدمة: لا نبني عميلًا ينفّذ الأدوات فقط، بل عميلًا
**يفحص الصلاحيات والسياسات قبل التنفيذ**، مع واجهة GUI وسجل تدقيق، ومضيف
ذكي يقيّم المخاطر ويطلب موافقة المستخدم.

> **قاعدة أساسية:** الـ LLM لا يمنح صلاحيات ولا يتجاوز `DENY`.
> محرك السياسات هو صاحب القرار الوحيد.

## 1. البنية

```text
module_06_mcp_security/
│
├── base_client/
│   ├── client.py              ← PermissionAwareClient (STDIO)
│   ├── permission_manager.py  ← بوابة القرار + سجل التدقيق
│   ├── policy_engine.py       ← ALLOW / DENY / REQUIRE_APPROVAL
│   ├── risk_assessor.py       ← تصنيف مخاطر حتمي
│   └── approval_manager.py    ← موافقات أحادية الاستخدام
│
├── gui_client/
│   ├── app.py                 ← نافذة Tkinter الرئيسية
│   ├── permissions_view.py    ← عرض/تعديل السياسات
│   ├── approvals_view.py      ← مراجعة طلبات الموافقة
│   └── audit_view.py          ← سجل القرارات
│
├── ai_host/
│   ├── host.py                ← AI-powered host عبر HTTP
│   ├── agent.py               ← تحويل أدوات MCP إلى أدوات LangChain
│   ├── risk_assessment.py     ← رأي LLM استشاري فقط
│   └── elicitation_handler.py ← form وURL mode
│
├── servers/
│   ├── secure_demo_server.py  ← خادم MCP آمن
│   └── workspace/             ← المساحة الوحيدة المسموحة
│
├── policies/
│   └── default_policy.json    ← سياسة قابلة للتعديل
│
└── tests/
    ├── test_policy_engine.py
    ├── test_approvals.py
    ├── test_permissions.py
    ├── test_elicitation.py
    └── test_security.py
```

## 2. المكوّنات

### 2.1 Base Permission-Aware Client

`PermissionAwareClient` يتصل بالخادم عبر STDIO، ويوفر قراءة الأدوات
والموارد والقوالب، لكن **تنفيذ الأدوات له مسار عام واحد فقط**:
`call_tool()`، وهو يمر إلزاميًا عبر `PermissionManager`.

- لا يوجد API عام للجلسة أو لمدير الأدوات الخام.
- كل استدعاء يسجّل قرارًا في `AuditLog`.
- Python لا تمنع المبرمج العنيد من لمس الخصائص الخاصة، لكن التصميم لا يوفر
  مسارًا عامًا يتجاوز السياسة.

### 2.2 Policy Engine

سياسة JSON بسيطة:

```json
{
  "default_decision": "DENY",
  "workspace_roots": ["module_06_mcp_security/servers/workspace"],
  "rules": [
    {"tool": "read_file", "operation": "read", "risk": "LOW", "decision": "ALLOW", "workspace_only": true},
    {"tool": "update_file", "operation": "modify", "risk": "HIGH", "decision": "REQUIRE_APPROVAL"},
    {"tool": "delete_file", "operation": "delete", "risk": "CRITICAL", "decision": "REQUIRE_APPROVAL"},
    {"tool": "run_shell", "operation": "execute", "risk": "CRITICAL", "decision": "DENY"}
  ]
}
```

- أداة غير معروفة → `DENY` افتراضيًا.
- مسار خارج `workspace_roots` → `DENY`.
- أي خطأ في التقييم → `DENY` (fail closed).
- يمكن تعديل السياسة من الـ GUI ثم حفظها.

### 2.3 Risk Assessor

تصنيف حتمي (بدون LLM) يعتمد على:

- هوية الأداة.
- نوع العملية.
- المسار والوسائط.
- حدود الـ workspace.
- أسماء الملفات الحساسة (config/secret/key/...).

المستويات: `LOW` و`MEDIUM` و`HIGH` و`CRITICAL`.

قد يرفع المخاطرة الحتمية قرار `ALLOW` إلى `REQUIRE_APPROVAL`، لكنه
**لا يخفض** `DENY` أبدًا.

### 2.4 Approval Manager

- كل طلب موافقة له `id` و`digest` (SHA-256 للوسائط).
- الموافقة مرتبطة بالأداة والوسائط نفسها.
- تُستهلك مرة واحدة قبل التنفيذ (single-use).
- إعادة الاستخدام أو تغيير الوسائط → `ApprovalError`.
- انتهاء صلاحية افتراضي: 300 ثانية.

### 2.5 Elicitation

- **Form mode:** حقول مطلوبة واختيارية، تحقق من الأنواع، قبول/رفض/إلغاء.
- **URL mode:** مدعوم في SDK (`ctx.elicit_url`)، ويعرض الـ Host الرابط
  ويطلب من المستخدم إتمامه بنفسه.
- لا نجمع كلمات المرور أو الـ tokens في نموذج عادي؛ أسماء الحقول الحساسة
  تُرفض.
- Elicitation ليست بديلًا عن التفويض.

### 2.6 GUI Client

أربع تبويبات:

| التبويب | الوظيفة |
|---|---|
| Tools | عرض الأدوات والـ schema واستدعاء أداة |
| Permissions | عرض/تعديل قرارات السياسة وحفظها |
| Approvals | طلبات الموافقة المعلقة مع التفاصيل وApprove/Reject |
| Audit | سجل القرارات والنتائج |

- منطق MCP في `PermissionAwareClient`، والواجهة مجرد عرض.
- طلبات الموافقة تُعرض في تبويب Approvals أثناء انتظار تنفيذ الأداة.
- التعديل على `default_policy.json` من الواجهة يعدّل الملف الحقيقي.

### 2.7 AI-Powered Host

- يتصل بالخادم عبر Streamable HTTP.
- الـ LLM يختار الأدوات، لكن كل استدعاء يمر عبر `PermissionManager`.
- عند الحاجة لموافقة، يعرض الـ Host:

  - الأداة والوسائط (منقحة).
  - المخاطرة الحتمية وأسبابها.
  - رأي LLM استشاريًا فقط.
  - ثم يطلب `y/N`.

- فشل مزوّد LLM أثناء رأي المخاطرة لا يوقف التدفق؛ يسقط الرأي للتصنيف الحتمي.
- Elicitation من الخادم تُوجَّه إلى `ElicitationHandler`.

### 2.8 Secure Demo MCP Server

| القدرة | العناصر |
|---|---|
| Tools | `list_workspace_files`, `read_file`, `create_file`, `update_file`, `delete_file` |
| Resources | `workspace://info`, `workspace://files`, `workspace://files/{path}` |
| Prompts | `security_review`, `safe_delete_checklist` |
| Elicitation | `update_file` يسأل عن المحتوى الناقص، و`delete_file` يطلب تأكيدًا |

- يرفض المسارات المطلقة و`..` وnull bytes والهروب عبر symlinks.
- حد أقصى لحجم الملف.
- لا shell ولا وصول لملفات المستخدم.

## 3. التدفق الكامل

```text
Agent / User request
        ↓
Tool call (name + arguments)
        ↓
Policy Engine  ── DENY ─────────────→ رفض (لا تنفيذ)
        ↓ ALLOW / REQUIRE_APPROVAL
Risk Assessor (حتمي)
        ↓
Approval Manager (إن لزم)
        ↓ موافقة المستخدم
Revalidation فوري للسياسة
        ↓
Consume approval (مرة واحدة)
        ↓
Execute MCP tool → Server-side validation
        ↓
Audit Log (منقّح من الأسرار)
```

## 4. المسؤوليات

| الطرف | المسؤولة |
|---|---|
| Host | السياسة، الموافقة، الـ LLM، عرض التفاصيل |
| Client | جلسة MCP، تمرير Elicitation، تنفيذ الأدوات بعد البوابة |
| Server | تحقق المسارات، حدود workspace، طلب Elicitation، تنفيذ العملية |

Client-side policy ليست بديلًا عن server-side security؛ الاثنان مطبّقان هنا.

## 5. التشغيل (PowerShell)

من جذر المشروع:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### 5.1 اختبارات الأمان

```powershell
python -m pytest module_06_mcp_security\tests -q
```

### 5.2 Secure server يدويًا

```powershell
# STDIO (يستخدمه العميل تلقائيًا)
python module_06_mcp_security\servers\secure_demo_server.py

# Streamable HTTP (للمضيف)
python module_06_mcp_security\servers\secure_demo_server.py --transport streamable-http --port 8040
```

### 5.3 GUI

```powershell
python module_06_mcp_security\gui_client\app.py
# أو: python main.py → option 14
```

### 5.4 AI Host

```powershell
# الطرفية الأولى
python module_06_mcp_security\servers\secure_demo_server.py --transport streamable-http --port 8040

# الطرفية الثانية
python module_06_mcp_security\ai_host\host.py `
  --url http://127.0.0.1:8040/mcp `
  --request "Read notes.txt and update it with a short security note."
```

أو تلقائيًا:

```powershell
python module_06_mcp_security\ai_host\host.py --auto-approve --request "..."
```

أو من القائمة: `python main.py` → option 15.

## 6. نتائج التحقق الفعلية

| الاختبار | النتيجة |
|---|---|
| Policy loading/evaluation/workspace/fail-closed | ✅ |
| Approval single-use + digest + expiry + redaction | ✅ |
| Allow/Deny/Require approval + replay + fail-closed | ✅ |
| Elicitation form accept/reject/cancel | ✅ |
| Path traversal / absolute path / symlink | ✅ (symlink skipped إن لم تسمح Windows بإنشائه) |
| Audit secret redaction | ✅ |
| Permission-aware client end-to-end | ✅ |
| GUI smoke test | ✅ |
| AI Host عبر HTTP + Ollama | ✅ مع موافقة على `update_file` |
| مجموع اختبارات Module 06 | **35 passed, 1 skipped** |

## 7. حدود الأمان

- هذا مختبر تعليمي وليس نظام تفويض إنتاجيًا.
- `DENY` تحمي من مسار الكود العادي، لكن مستخدمًا يملك الجهاز يستطيع تعديل الملفات.
- الموافقات في الذاكرة وتنتهي بولادة العملية؛ لا توجد قاعدة بيانات.
- GUI: اختُبر إنشاؤها وإغلاقها آليًا؛ التفاعل اليدوي الكامل لم يُختبر آليًا.
- Elicitation URL mode مدعوم في المعالج، لكن لا توجد أداة خادم تستخدمه في هذا المختبر.
- لا تُستخدم أسرار حقيقية؛ `.env` مستبعد من Git.

## 8. استكشاف الأخطاء

| المشكلة | الحل |
|---|---|
| `Approval required` ولا تظهر نافذة | استخدم GUI أو مرر `approval_callback`؛ في الطرفية وافق على الطلب |
| `PermissionDenied` | راجع السياسة والمسار؛ هذا سلوك مقصود |
| `Arguments changed after approval` | أعد طلب الموافقة بالوسائط الجديدة |
| Elicitation مرفوضة | تحقق من الحقول المطلوبة أو ألغِ العملية |
| فشل اتصال HTTP | شغّل الخادم على المنفذ الصحيح أولًا |
| الخادم يرفض المسار | تأكد أن الملف داخل `MCP_SECURE_WORKSPACE` |
