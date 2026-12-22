# local_servers — الخادم التعليمي المحلي

`demo_server.py` هو خادم MCP محلي بسيط يستخدمه المختبر كله.

## الأدوات

| الأداة | الوظيفة |
|---|---|
| `get_server_info` | معلومات عن الخادم والنقل |
| `get_current_datetime` | التاريخ والوقت الحاليان |
| `calculate_sum` | جمع رقمين مع التحقق من أنهما finite |
| `get_learning_message` | رسالة تعليمية عن موضوع |

## التشغيل

### عبر STDIO

```powershell
python local_servers\demo_server.py --transport stdio
```

يُشغَّل عادة كعملية فرعية من العميل، وليس يدويًا. مهم: stdout مخصص لرسائل
MCP، وكل الرسائل البشرية تذهب إلى stderr.

### عبر Streamable HTTP

```powershell
python local_servers\demo_server.py --transport streamable-http --port 8000
```

ثم:

```text
http://127.0.0.1:8000/mcp
```

أو استخدم الغلاف:

```powershell
python module_01_existing_servers\http\server.py
```

## ملاحظات

- الخادم يرفض الاستماع على عنوان خارج localhost.
- الأدوات لا تنفّذ أوامر shell ولا تصل إلى الملفات.
- `get_server_info` يعرض النقل الحالي عندما يُشغَّل الخادم مباشرة.
