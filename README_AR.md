# Video Downloader Yemen — Web Service test build

نسخة اختبار خاصة لحساب واحد فقط (`ADMIN_ID`) وتعمل عبر Telegram webhook على Web Service.

## متغيرات Render المطلوبة
- `BOT_TOKEN`: رمز البوت من BotFather (سري).
- `ADMIN_ID`: رقم حساب Telegram الرقمي للمالك.
- `WEBHOOK_SECRET`: قيمة سرية عشوائية من 32 حرفاً على الأقل، لا تشاركها.
- `MAX_FILE_MB`: اختياري، الافتراضي 45.
- `RENDER_EXTERNAL_URL`: يضيفها Render تلقائياً للخدمة.

## إعداد Render
- Runtime: Python 3
- Build Command: `pip install -r requirements.txt`
- Start Command: `uvicorn bot:api --host 0.0.0.0 --port $PORT`
- اختر Free instance إذا كانت متاحة، ولا تختَر أي خطة مدفوعة.

## ملاحظات
- Render Free Web Services قد تدخل في وضع الخمول وتتأخر الاستجابة عند أول طلب؛ لا يوجد ضمان تشغيل دائم 24/7.
- تحويل MP3 يتطلب FFmpeg على الخادم. إذا لم يكن FFmpeg مثبتاً في بيئة الاستضافة، قد يعمل تنزيل الفيديو بينما يفشل تحويل MP3.
- بعض الروابط الخاصة أو المحمية أو التي تتطلب تسجيل دخول قد لا تعمل.
- استخدم فقط المحتوى الذي تملك حق تنزيله، مع احترام شروط المنصات وحقوق النشر.
- لا تضع `BOT_TOKEN` أو `WEBHOOK_SECRET` في GitHub أو في رسائل المحادثة.
