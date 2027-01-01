<div align="right" dir="rtl">
  <img src="https://raw.githubusercontent.com/m3taz-ahmed/aizee/main/logo.png" width="160" alt="شعار aiZee">
  <h1>aiZee — نظام التشغيل العالمي للذكاء الاصطناعي</h1>
  <p><strong>حول أي مساعد ذكاء اصطناعي إلى مهندسك الرئيسي — سيادة كاملة، جودة صفرية العيوب.</strong></p>

  <p>
    <a href="https://github.com/m3taz-ahmed/aizee/actions/workflows/validate.yml"><img src="https://img.shields.io/github/actions/workflow/status/m3taz-ahmed/aizee/validate.yml?branch=main&style=for-the-badge&logo=githubactions&logoColor=white&label=CI&labelColor=1a1a2e" alt="حالة CI"></a>
    <img src="https://img.shields.io/badge/%D8%A5%D8%B5%D8%AF%D8%A7%D8%B1-6.28.0-6C63FF?style=for-the-badge&logo=buffer&logoColor=white&labelColor=1a1a2e" alt="الإصدار 6.28.0">
    <img src="https://img.shields.io/badge/%D8%A7%D8%AE%D8%AA%D8%A8%D8%A7%D8%B1%D8%A7%D8%AA-10135%20%D9%86%D8%A7%D8%AC%D8%AD-00C896?style=for-the-badge&logo=pytest&logoColor=white&labelColor=1a1a2e" alt="10135 اختبار ناجح">
    <a href="https://codecov.io/gh/m3taz-ahmed/aizee"><img src="https://img.shields.io/codecov/c/github/m3taz-ahmed/aizee?style=for-the-badge&logo=codecov&logoColor=white&labelColor=1a1a2e" alt="Coverage"></a>
    <img src="https://img.shields.io/badge/%D8%A7%D9%84%D8%B1%D8%AE%D8%B5%D8%A9-MIT-3B82F6?style=for-the-badge&logo=opensourceinitiative&logoColor=white&labelColor=1a1a2e" alt="الرخصة: MIT">
  </p>
  <p>
    <img src="https://img.shields.io/badge/%D8%B4%D8%AE%D8%B5%D9%8A%D8%A7%D8%AA-29-EC4899?style=for-the-badge&logo=buffer&logoColor=white&labelColor=1a1a2e" alt="29 شخصية">
    <img src="https://img.shields.io/badge/%D9%85%D9%87%D8%A7%D8%B1%D8%A7%D8%AA-384-10B981?style=for-the-badge&logo=checkmarx&logoColor=white&labelColor=1a1a2e" alt="384 مهارة">
    <img src="https://img.shields.io/badge/%D8%B3%D9%8A%D8%B1_%D8%A7%D9%84%D8%B9%D9%85%D9%84-77-0EA5E9?style=for-the-badge&logo=checkmarx&logoColor=white&labelColor=1a1a2e" alt="77 سير عمل">
    <img src="https://img.shields.io/badge/%D9%85%D8%B1%D8%A7%D8%AC%D8%B9_%D8%AA%D9%82%D9%86%D9%8A%D8%A9-292-F59E0B?style=for-the-badge&logo=sparkles&logoColor=white&labelColor=1a1a2e" alt="292 مرجع تقنية">
  </p>
  <p>
    <a href="https://www.producthunt.com/products/aizee?embed=true&utm_source=badge-featured&utm_medium=badge&utm_source=badge-aizee" target="_blank"><img src="https://api.producthunt.com/widgets/embed-image/v1/featured.svg?post_id=1328676&theme=light" alt="aizee - The policy layer that governs what AI coding agents may do | Product Hunt" style="width: 250px; height: 54px;" width="250" height="54" /></a>
    <a href="https://glama.ai/mcp/servers/m3taz-ahmed/aizee"><img src="https://glama.ai/mcp/servers/m3taz-ahmed/aizee/badges/score.svg" alt="m3taz-ahmed/aizee MCP server"></a>
  </p>
</div>

---

<div dir="rtl">

[اقرأ النسخة الإنجليزية](https://github.com/m3taz-ahmed/aizee/blob/main/README.md) · [سجل التغييرات](https://github.com/m3taz-ahmed/aizee/blob/main/CHANGELOG.md) · [دليل التثبيت](#التثبيت)

---

## شوفه يمنع حاجة

<div align="center">
  <img src="https://raw.githubusercontent.com/m3taz-ahmed/aizee/main/docs/media/demo.gif" width="780" alt="aiZee يرفض إجراءً يحاول commit لملف secrets ثم يبلغ عن جاهزية doctor">
</div>

```console
$ aizee check 'Bash' --args '{"command":"git add .env && git commit -m keys"}'
{
  "ok": false,
  "decision": "deny",
  "reason": "guardian: commits secrets file .env"
}

$ aizee doctor --json | jq .verdict
"ready"
```

كل استدعاء أداة، طلب LLM، كتابة ذاكرة، أو تغيير ملف بيمر عبر `Kernel.act()` — **Probity → Guardian → Policy → LoopDetector → Budget → Audit** — فالرفض جدار مش مجرد اقتراح.

## ما هو aiZee؟

**نظام تشغيل محكم الإصدار** يجلس بينك وبين كل مساعد ذكاء اصطناعي — Cursor، Claude، Copilot، Windsurf، Cline، Aider، Devin — ويفرض معايير الهندسة وسياسات الأمان والانضباط المعماري على كل سطر كود مولّد.

**المشكلة التي يحلها:** المساعدات الذكية تهلوس APIs، تنسى الاتفاقيات، تتجاهل الأمان، وتشحن ديونًا تقنية صامتة. aiZee يجبرها على القراءة من مصدر حقيقة مركزي *قبل* كتابة سطر واحد — وفي v6 يتحقق من كل إجراء *أثناء* تنفيذه، لا مجرد توثيق بعده.

| بدون aiZee | مع aiZee |
| :--- | :--- |
| انحراف السياق بعد عدة prompts | القواعد والشخصيات تُحمّل كل جلسة |
| حزم قديمة وديون تقنية صامتة | تثبيت إصدار دقيق عبر MCP حي |
| SQL خام، XSS مفقود، أسرار ضعيفة | OWASP و zero-trust و RBAC مفروضة |
| إعادة هيكلة عشوائية | تغييرات جراحية عبر بوابات policy + budget + audit |
| حواجز حماية موجودة لكن خارج المسار | **v6: الإنفاذ مربوط بـ `Kernel.act()` وكل استدعاء MCP** |

---

## الجديد في v6.26.0 — انضباط تشغيل الوكيل (استخلاص decepticon)

دراسة كاملة لريبو `bittersecurity/decepticon` — وكيل مستقل production — اتحولت لتمن آلات runtime حتمية زائد تعميق لمعيار الإنهاء، كلها منفصلة عن الدومين الأمني بتاعه:

- **معيار wired end-to-end للإنهاء** — `aizee proof` بقى يرفض "خلصت" إلا لو في try ناجحة متعلّم عليها `--wired` (اتنفذت عبر سطح التشغيل الحقيقي — الترجمة مش شغل، ونجاح الاختبارات مش wiring) ومسار الفشل متصرّح عنه: `--failure-path` بيقول إيه اللي بيكسر وإزاي اتفرجنا عليه وهو بيكسر، ومخارج الهروب مسجلة في الإيصال.
- **كشف AI-slop** (`aizee slop scan`) — كتالوج معيار الجودة متطبّق آليًا على الكود والنثر: استثناءات مبلوعة، أسماء اختبارات غامضة، موكات tautological، كلمات الديكور، docstrings بتعيد التوقيع. مخالفات الـfloor بتسقط البوابة ومش قابلة للتنازل أبدًا.
- **قواعد الحراسة + بوابة harness** (`aizee guard scan`) — الأنماط الممنوعة متنفَّذ آليًا: `shell=True` بره المسارات المصرّح بها، type-ignore شامل، هاشات ضعيفة، `verify=False`، asserts في الإنتاج. بقت بوابة harness بتمسح 354 ملف إنتاج — خط الأساس نضيف وكل تنازل مسجَّل.
- **قيود المخرجات** (`aizee outbounds cap`) — مخرجات الأدوات الضخمة بتتسكب لمساحة العمل مع معاينة رأس/ذيل؛ نتيجة ضخمة واحدة مش هتفجر نافذة السياق. متحصّنة ضد تصادم بادئة الـspill في الأصل.
- **ميزانية الخطوات** (`aizee stepbudget status`) — الميزانية مرئية للموديل نفسه: تحذير قرب الحد، وإيقاف نهائي نظيف بإجابة أخيرة بدل موت الرن وضياع الزخم، وواعي بالـrunway.
- **fallback للموديلات** (`aizee fallback`) — سلسلة مرتبة بقاعدة حرجة: أخطاء config/policy/budget القاتلة مبتعدّيش على السلسلة أبدًا؛ الأحداث مرصودة والسلاسل محدودة بـ8 موديلات فريدة.
- **توجيه المشغّل** (`aizee steer`) — صندوق توجيه أثناء الرن (إعادة أولويات/استثناء/تلميح/إجهاض هدف)؛ التفريغ بيؤرشف الأول فمش بيضيع أي إدخال من المشغّل.
- **موافقات HITL** (`aizee hitl`) — بوابات موافقة لكل نمط-أداة مع timeout يقفل-عند-الفشل، وسائط سرية محجوبة، قرارات redirect، ووضع audit-only للتظليل؛ موافقة المشغّل مبتتجاوزش البوابات الأعمق.
- **DAG الخطة** (`aizee plandag`) — رسم أهداف مُرقَّم بنتائج مُنوَّعة (`no-finding` إتمام شرعي)، تلات صيغ متطلبات، commits مفحوصة المراجعة، وإبطال facts بيعيد فتح الشغل المعتمد عليها بشكل transitively عبر سلسلة نقطة-ثابتة.
- سير العمل: `workflows/76-agent-runtime-discipline.md`. الباكدجات التمانية كلها بتغطية فروع 100%؛ وطبقة النقل بتستخدم انتظارًا مُشارًا بالـcondition مش بيتحول لدوران تحت محاكاة الـsleep في الاختبارات.

## الجديد في v6.25.0 — الإنهاء المُثبت بالأدلة (استخلاص 100x)

دراسة كاملة لمنهجية 100x-engineer-skill اتحولت لست آلات منفَّذة:

- **إيصالات الإثبات** (`aizee proof`) — الإصلاح مثبت بس لما نفس الخطوات المرئية للمالك تفشل على الشجرة القديمة وتنجح على الجديدة؛ `finish` بيرفض بدون دليل وملفات متغيرة ونظرة تانية واعتراف إجباري باللي مش متفحص. الإيصالات مختومة ضد التعديل اليدوي.
- **سجل التحقق + اختبار طفرات AST** (`aizee verify`) — خاصية مافشلتش أبدًا مش بتثبت حاجة: `mutate` بيزرع عيبًا واحدًا في المرة وبيحتفظ بأول قتل كرن أحمر؛ `gate` بيمنع الإنهاء على صفوف غير مثبتة أو قديمة.
- **جولات القاضي المستقل** (`aizee review`) — البنّاء مش بيصحح شغل نفسه: جولات بعدسات (كود/منتج/شحن)، نتائج موسومة بالخطورة، triage منفَّذ البلاكر فيه مش بيتأجل، وكشف تعديل ما بعد الإغلاق.
- **هاندأوف إعادة ضبط السياق** (`aizee handoff`) — تحقق مبوَّب من الملاحظة مع إثبات حدود-الكوميت، كشف تقادم، ورفض تحت المراقبة.
- **التحقق البصري للويب** (`aizee visual`) — مصفوفات 15 viewport بفحوصات داخل-الصفحة؛ الاسكرينشوت المعطوب أو أحادي اللون مش إثبات.
- **التقييم الأعمى** (`aizee blindeval`) — مفاتيح مختومة، قلّبات ترتيب الأذرع، مسح تسريب؛ الأحكام اللي بتستشهد بختم غلط باطلة.
- سير العمل: `workflows/75-evidence-driven-finish.md`. أول صيد واقعي: اختبار الطفرات لقى ناجيين شرعيين من أول تشغيل، وبوابة الإنهاء رفضت اختبارات الاستخلاص نفسها لاستخدامها أمرين مختلفين قبل/بعد.

## الجديد في v6.24.0 — نظافة توجيه مكتبة المهارات وصفر تصادمات في اللينت

تنظيف شامل للدين التقني القديم في مكتبة المهارات، بيقفل فشل `skill lint` المزمن وبيخلي توجيه التريجرز حتمي عبر كل الـ 382 مهارة:

- **إعادة هيكلة progressive disclosure للمهارات الثلاث الضخمة** — `ai-seo` (‏522←471 سطر)، `copy-editing` (‏513←436)، و`seo-audit` (‏518←448) — كلها رجعت تحت حد الـ 500 سطر؛ الأقسام الطرفية اتنقلت حرفيًا لـ `references/` مع ملخصات وموشرات مختصرة في SKILL.md (وقسم الـ SEO الدولي اندمج في مرجع الأدلة بتاعه كوثيقة واحدة مكتملة).
- **تصادمات التريجرز 233 ← 0** — اتحللت من الجذر مش اتخفّت: معظم أزواج تطابق الأسماء كانت عائلات منتجات namespaced (`bmad-*`، `oneirloom-*`، `spritecook-*`…) رمزها البادئ المشترك تنظيمي مش وظيفي. اللينت دلوقتي بيكشف بادئات الأنظمة ديناميكيًا (رمز بادئ مشترك بين 4+ مهارات مقطّعة بشرطات) وبيستبعدها قبل حساب التطابق — والتطابقات الحقيقية داخل العائلة زي `bmad-code-review`/`bmad-review` لسه بتظهر.
- **إزالة غموض على مستوى المكتبة** — الـ 117 تصادم الحقيقيين الباقيين (75 تريجر مشترك، 42 تطابق أسماء) اتحلّوا بعقد التوجيه نفسه: negative triggers (‎«Do not use for X — use … instead»‎) اتضافت لـ ~60 وصف مهارة، بالإضافة لنظافة قوائم التريجرز حيث التريجر ليه مالك واحد شرعي (تريجرز عربية متوزعة غلط، سجلات bmod اللي «ممنوع استدعاؤها» وبتتنافس على `bmad`، و`تذكرة` — اللي معناها الحرفي تذكرة فعالية — على مهارات التسعير).
- **التوجيه الحتمي كبوابة** — `skill lint` بيبلّغ عن 0 مشاكل و0 تصادمات لأول مرة؛ skill validate والتقييمات السلوكية وفحص روابط الوثائق ومجموعة الاختبارات الكاملة (9327 اختبار، تغطية 100%) كلها خضرا.

## الجديد في v6.23.0 — توسعة منظومة مهارات هندسة الموبايل

دراسة عميقة للـ corpus المرجعي بتاع الموبايل (أمثلة Apple/SwiftUI وAndroid nowinandroid/Compose وFlutter وExpo/React Native وعينات إنتاج Kotlin Multiplatform وطبقات الداتا offline-first وأنظمة التصميم والنشر/الأمان على المتاجر) اتحوّلت لقدرات محكومة دائمة بدل ملاحظات عابرة:

- **سبع مهارات متخصصة جديدة** — `swiftui-expert` و`compose-expert` و`react-native-expo-expert` و`kmp-mobile-expert` و`mobile-design-systems` و`mobile-data-offline` و`mobile-release-security` — بتغطي معمارية وحالة الـ native، وdesign tokens وanti-slop والحركة والإتاحة، ومزامنة offline-first والترحيلات والتخزين الآمن، وحدود مشاركة KMP والتشغيل البيني مع Swift، وتحكم النشر EAS/المتاجر/OTA/التوقيع/OWASP.
- **`mobile-architect` كراوتر cross-platform** — اتعادت كتابته عشان يوصّل للمتخصص الصح (native ضد cross-platform ضد KMP «شارك المنطق مش الواجهة»)، وبقى المهارة الأساسية لبيرسونا MOBILE؛ و`mobile-game-producer` اتحصّر تاني في الألعاب بس مع negative-trigger routing عشان شغل الموبايل العام ميروحلوش.
- **ترقية توجيه البيرسونات** — MOBILE اتسمت Principal Mobile Architect & Cross-Platform Innovator مع توسعة الكلمات المفتاحية (SwiftUI وLiquid Glass وKMP وCompose Multiplatform وSQLDelight وWatermelonDB وMASVS وEAS/OTA) وتسجيل كلمات الـ lord لكل المتخصصين التسعة بتاع الموبايل؛ وبيرسونا UX بقى عندها تغطية تصميم الموبايل.
- **اكتشاف بدون تصادمات** — صفر تصادم triggers في مجموعة مهارات الموبايل؛ و`aizee find` بيوصّل استعلامات KMP وتصميم SwiftUI ومعمارية الموبايل للمتخصص الصح.

## الجديد في v6.22.0 — ابتلاع مستندات محكوم وموجة تحصين محلية

- **ابتلاع المستندات أخيرًا** — aiZee بقى يقرا PDF وDOCX وPPTX وXLSX وCSV وHTML وEPUB لأول مرة. `aizee docs convert <file>` أو أداة MCP `convert_document` بيشغّلوا microsoft/markitdown جوه venv معزول لكل جهاز (`aizee deps install markitdown`) ورا غلاف zero-trust: ملفات محلية بس، whitelist امتدادات، حدود حجم/وقت/مخرجات، حدود تمدد الأرشيف والـ PDF، plugins مقفولة، وتدقيق بـ sha256 بس (مفيش مسارات أو محتوى). ملفات PDF الممسوحة ضوئيًا بتقول `needs_ocr` صراحة بدل النجاح الفاضي الصامت — وده بيقفل فجوة الاستخراج في workflow 30.
- **موجة التحصين المحلية** — تحليل hostname محلي لـ `aizee`، بورت dashboard قانوني محجوز-آمن 29265، كل مفاتيح إعدادات الـ dashboard اتربطت بإنفاذ runtime حي، حدود ميزانية غير محدودة صريحة، وعقود MCP machine-JSON اتحافظ عليها عبر دمج الإنفاذ.
- **مهارة pixel-grid-recover** — استرجاع حتمي لشبكات البكسل-آرت من لقطات مكبرة أو مقصوصة: تحسين دورة مستمر، كبت توافقيات صحيحة، أسطر حواف جزئية كسرية، ومخرجات مجمعة لا تكتب فوق بعضها أبدًا.
- **مهارة bridge-anything + تنضيف سلسلة الإمداد** — منهجية ربط البرمجيات القديمة المقيدة بالدليل، مع معالجة CVEs في الأصول المضمنة (Pillow 13، fast-uri 3.1.9، sharp 0.35.6).
- **MCP stdio UTF-8 + RustXNG** — مخرجات أبناء MCP بتتفك كـ UTF-8 بدل صفحة ترميز Windows ANSI، فالمخرجات غير اللاتينية مبقتش تكسّر العميل؛ ومحرك البحث RustXNG المستضاف ذاتيًا اتسجل كسيرفر MCP على loopback.
- **أقفال مهارات محمولة** — هاشات مجلدات المهارات بتوحّد نهايات الأسطر و`skills-lock.json` بيتكتب LF-only، فـ `aizee skill lock-check` قابل للتكرار عبر أشجار Windows CRLF والنسخ LF؛ وكاشات البايتكود المولدة مبقتش تبوّظ الهاش.
- **تحصين المزامنة/التثبيت** — فحص انحراف الحزمة المثبتة بقى على ملفات الـ wheel بس، وegg-info محفوظ في مرايا النشر، واعتماديات تغطية CI متقسمة حسب المفسر (7.16.x على Python 3.10 و7.17.x على 3.11+).

## الجديد في v6.20.0 — ترقية التسويق والحركة وفلاتر وسير العمل

هذا الإصدار يقفل أكبر الفجوات التي ظهرت في جرد شامل لمكتبة المهارات:

- **قياس Google الحي** — أدوات SEO في MCP أصبحت تنفذ APIs الرسمية بدل الاكتفاء بتعليمات الإعداد: Search Analytics عبر seo_get_gsc_data، وفحص URL عبر seo_inspect_url، وحالة sitemaps عبر seo_list_sitemaps، وبيانات CrUX الحقيقية لـ Core Web Vitals عبر seo_check_crux. بيانات الاعتماد تبقى في متغيرات البيئة/الملفات ولا تُسجل في logs.
- **تسويق وSEO/AEO في حلقة مغلقة** — سير العمل 73-marketing-seo-aeo-launch-monitor.md يربط الإطلاق والتحقق والفهرسة والقياس والمراقبة والتحسين لأي موقع.
- **Flutter 3.50 وShorebird** — المرجع الأساسي أصبح Flutter 3.50.0/Dart 3.14 مع إرشاد ترحيل material_ui وcupertino_ui؛ وسير العمل 72-flutter-shorebird-ota.md يضيف بروتوكول patchability وتوقيع وrollout تدريجي وrollback محكم.
- **إرشاد أنيميشن حديث** — Motion for React باسم الحزمة motion واستيراد motion/react، وGSAP 3.15.x، وView Transitions، وCSS scroll-driven animations، وانضباط reduced-motion، وإصدارات Rive، مع triggers عربية/إنجليزية أوسع.
- **وضع إنتاج AI-video** — توثيق AI Video Factory v0.7.8 كنظام إنتاج خارجي متخصص مع بقاء approvals والميزانية والأدلة والهوية والامتثال تحت حوكمة aiZee.
- **اتساق نظام التصميم** — تجميع التوصيات أصبح يحافظ على توافق style وpalette وtypography وlanding system بدل خلط اتجاهات غير متسقة.
- **جرد شامل للمكتبة** — دراسات durable توثق 396 ملف مهارة و87 ملف workflow/reference، بما في ذلك تغطية triggers وانحراف executable/advisory ومؤشرات القدم وbacklog العلاج.
- **صدق تنفيذ workflows** — الـ runner لم يعد يبلغ نجاحًا فارغًا لملفات markdown الاستشارية، وscripts/validate-workflows.py أصبح يحمي الترقيم وtriggers والعناوين والمراجع وبنية executable/advisory داخل CI.

## الجديد في v6.19.0 — حضانة Laravel Rust

أصبح Laravel Rust مسار incubation محكومًا بدل تخمين غير مثبت أو توصية production سابقة لأوانها:

- **معرفة مثبتة بالإصدار** — `tech-stack/rust-1-99.md` و`tech-stack/laravel-rust-0-1.md`، مع قراءة `Cargo.lock` و`rust-toolchain.toml` بدقة قبل أي تنفيذ.
- **مهارة `laravel-rust-lord`** — انضباط beta، تحميل relations صريح، typed input، idempotency للـ queues/workflows، تحذيرات Windows للتثبيت والبناء، أمانة في الأرقام والـbenchmarks، وبوابات واضحة قبل أي production.
- **workflow للتبنّي** — `workflows/71-laravel-rust-adoption.md` ينظم spike ← benchmark ← تقييم الوكيل ← قرار صريح Adopt/Trial/Hold/Avoid.
- **مستويات جودة Rust** — `cargo test` targeted أثناء العمل؛ وقبل الانتهاء `cargo test --workspace` و`cargo fmt --check` و`cargo clippy --all-targets -- -D warnings`.
- **توجيه وتقييمات** — تغطية في manifest وpersonas وtrigger routing، مع تسعة سيناريوهات ثابتة تتحقق من الإصدار الدقيق، واقعية beta، قواعد قاعدة البيانات، العلاقات، الـworkflows، Windows، الأداء، production realism، والاختبارات.
- **تحذيرات مثبتة بـspike** — مختبر Laravel Rust 0.1.5 تحقق من slice فيه typed validation وeager loading وqueue job، لكنه كشف قيودًا حقيقية: فشل SQLite test isolation على Windows، الحاجة إلى request guard في الـAPI stateless، احتكاك pinning في rustup، وحجم artifacts كبير. لذلك القرار يبقى Trial/incubation وليس migration إلى production.

## الجديد في v6.18.0 — تبنّي موجة التوزيع من ECC

ست تبنّيات clean-room من توزيعة Everything-Claude-Code (affaan-m/ecc)، مركّزة على الفجوة اللي ECC كان أحسن فيها: توزيع المهارات ودورة حياة المحتوى (aiZee فاضل متفوق في الإنفاذ — kernel gates وMCP firewall وdurable exec):

- **بروفايلات السياق** (`runtime/context_profiles.py`) — مانيفستات بنسخ تحت `manifests/context-profiles/` بتتجمّع لخطط `aizee.context-plan.v1` حتمية read-only (دايمًا `proposed`، مفيش تفعيل صامت) مع سلسلة provenance بـ SHA-256 وبوابة ميزانية توكن للميتاداتا. `aizee profile show|preview|explain`.
- **قواعد Hookify** (`runtime/hookify.py`) — حواجز بيكتبها المستخدم كـ markdown+frontmatter (`event`/`action`/`pattern`/`conditions` ← warn|block، خروج 2 عند block)؛ بتدور في `.aizee/hookify/*.md` و`.claude/hookify.*.local.md` المتوافقة مع ECC و`~/.aizee/hookify/`. `aizee hookify list|eval`.
- **فحص توافق الـ harness** (`runtime/skill_host_compat.py`) — `aizee skill compat` بيعلّم على البنى الخاصة بـ harness خارجي في المهارات المنشورة (مفاتيح frontmatter = أخطاء، علامات في المتن = تحذيرات).
- **سجل التثبيت** (`runtime/install_state.py`) — `state/harness-installs.json` بيسجّل كل `skill install` (الوجهة/الملفات/الهاش)؛ `aizee skill install --dry-run` بيعمل preflight، و`aizee skill install-status` بيكشف الانحراف، و`aizee skill uninstall` بيمسح الملفات المسجّلة بس.
- **مانيفست gitagent** (`runtime/gitagent.py`) — `aizee agent manifest [--write]` بيطلّع `agent.yaml` بـ spec_version `0.1.0` مبني من نفس فهرس الاكتشاف بتاع `skill-index.json`.
- **نقل محتوى** — `agentic-code-review` (مراجعة ببوابة ثقة: فلتر ≥80%، سلم severity، شرط الدليل الحرفي) + ست حزم جديدة كليًا: `network-diagnostics` و`defi-evm-security` و`e2e-testing-playwright` و`fsharp-patterns` و`perl-patterns` و`rails-patterns`.

## الجديد في v6.28.0 — درايفرات متكيفة مع الجهاز وضمان الإصدار

موجة تبنّي من تقرير الدراسة (`docs/studies/study-stickman-apkstart-2026-11-18.md`):

- **باتشات الدرايفر** (`runtime/drivers.py`) — ملفات `aizee-driver/1` JSON بتتطابق مع بصمة الجهاز وتطبّق تأثيرات whitelist (`embedder`، `xdist_workers`، `gpu_enabled`)؛ المفاتيح المجهولة بتفشل closed. موصولة فعليًا بـ vector backend و `aizee test`. أمر `aizee drivers` بيعرض اللي بينطبق.
- **تنبيه-مرة لنتائج doctor** (`runtime/doctor_findings.py`) — `aizee doctor` بيحفظ الفحوصات الفاشلة، بينبّه عند أول ظهور بس، وبيعلّم التحسّن resolved؛ والفرق بيطلع في `--json` لحلقات المراقبة.
- **تصدير OpenAI** — `aizee skill emit-openai <name>` بيكتب `agents/openai.yaml` جوه مجلدات المهارات.
- **بوابة تطابق الـ README المترجم** — `aizee check-docs` بقى يتحقق إن تسلسل العناوين والشارات والجداول والـ fences متطابقة عبر كل `README*.md`.
- **مهارة `directing-stickman-videos`** vendored بنسخة media-light؛ واتصلّح bypass في فحص ذيل المدخلات بـ injection-detector تحت ضغط الـ deadline.

## الجديد في v6.12.0 — بوابات مقاسة وحوكمة الصرف المدفوع

الموجة الثانية من تبنّي النظام البيئي (التقرير: `docs/studies/study-animate-skill-ecosystem-2026-11-15.md`):

- **8 قواعد حاكمة متبناة** — `BEH-05` إعادة التحقق، `DET-01` حتمية، `EVAL-01` مقارنات على نفس المنصة، `MONEY-01` عرض سعر ← موافقة ← تقرير صرف، وأربع قواعد إضافية.
- **`SpendLedger`** (`runtime/budget.py`) — كل استدعاء مدفوع يحتاج عرض سعر مكرر-الفحص بالمحتوى، وموافقة تُستخدم مرة واحدة، ثم سجل خصم موقّع. الصرف غير المعتمد يرفع `PolicyDeniedError`.
- **بوابات مقاسة** (`runtime/measured_gate.py`) — فحوص التسليم ترجع مقاييس حقيقية (cut-error وSSIM والتغطية) مع بصمات منصة للمقارنات المتماثلة.
- **تصنيف الاستدعاء** — المهارات تعلن `invoke: user|auto`؛ الفهرس يصنفها منفصلة فالمهارات المستدعاة يدويًا لا تعمل تلقائيًا أبدًا.
- **فهرس مهارات عنون-بالمحتوى** — `aizee skill index` يطلع هويات إصدار sha256 (نمط vercel للإصدارات غير القابلة للتغيير)؛ هدف harness جديد `windsurf`.

## الجديد في v6.11.0 — موجة النظام البيئي الوكيلي

- **جداول روتينية تصريحية** — واجهة `schedule:` (`manual | every:<n> | cron:<5-field> | at:<ISO>`) مع `aizee routine due`.
- **احتياطي fastembed** — `Embedder` يتحول إلى ONNX fastembed عند غياب sentence-transformers (بدون torch، يناسب VRAM بسعة 6 جيجا)؛ `AIZEE_EMBEDDER` يفرض باك إند.
- **هدف `devin`** — `aizee skill install --harness devin` ← `./.devin/skills`.

## الجديد في v6.10.x — روتينات متكررة

- **الروتينات** (`runtime/routines.py`) — سير عمل شخصي مسمّى قابل للاستدعاء مع حالة دائمة عبر الجلسات: ملف تعريفي markdown + حالة JSON (كتابة ذرّية، استئذان-قبل-البدء، إلغاء تكرار run-id). `aizee routine list|match|begin|done|seen`.
- **استعلامات `find`/`goal` عربية** — تجزئة أحرف يونيكود، فـ `aizee find "وظايف"` يطابق.
- **تصليب CI/الإصدار** — مهلات لكل فحص في `aizee ci`، وإصلاح `NameError` في بوابة الإصدار، وإصلاح حافة المسافات في مفاتيح HMAC.

## الجديد في v6.9.0 — تبنّي أدوات الإبداع

عشرة أنماط معمارية متبنّاة (إعادة تنفيذ نظيفة) من دراسة عشر أدوات إبداعية
مفتوحة المصدر — OpenToonz وFriction وFreeMoCap وSynfig وEffekseer و
Theatre.js وPencil2D وOpenVDB وSVG.js وNatron — للمبرمجين *و* المصممين
(التقرير: `docs/studies/study-creative-animation-tools-2026-11.md`):

- **ناقل أحداث** (FreeMoCap) — pub/sub مُنمّط داخل الكيرنل؛ الداشبورد
  يسحب الأحداث لايف، و`aizee events tail` من الـCLI.
- **تخزين الخطوات** (Natron) — كل استدعاء يتخزّن ببصمة محتواه؛
  `aizee plan run --memo` يعيد النتيجة بدل إعادة الشغل.
- **باني خطط سلس** (SVG.js) — `runtime/plan_builder.py` يكتب الخطة بسلسلة
  استدعاءات بدل تحرير JSON يدويًا — نفس الصيغة الآمنة المتحققة.
- **تحميل استباقي** (OpenToonz) — `--lookahead N` يجهّز موارد الخطوات
  الجاية على خيط خلفي (قراءة فقط ومحدود).
- **واجهة من المخطط** (Theatre.js) — `aizee ui --spec '{...}'` يولّد أدوات
  تحكم (سلايدر/قوائم/حقول) تلقائيًا من الأنواع.
- **إعادة تشغيل زمنية** (Theatre.js) — `aizee replay` يعرض سجل التدقيق
  كشريط زمني تتحرك فيه (قراءة فقط).
- **مزرعة مهام** (OpenToonz) — `aizee farm` توزّع الشغل على عمال بعقود
  إيجار ونبضات قلب وإعادة جدولة عند السقوط.
- **قيم مترابطة** (Synfig/Friction) — `$step.s0` و`$mem.<key>` تتحلّل
  داخل تعبيرات الخطة (لسة بدون `eval`).
- **لقطات ذاكرة** (OpenVDB) — `aizee memory snapshot` يصدّر نسخة
  read-only مضغوطة ومفضوطة بالشيكسوم.
- **عرض الظل** (Pencil2D) — `aizee plan ghost` يوريك الخطة هتعمل إيه
  قبل ما تنفّذ؛ و`WorkingSet` يحصر الذاكرة المؤقتة في كل الأنظمة الجديدة.
- **تحليل أثر التغيير** (Understand-Anything) — `aizee impact` بيربط
  الملفات المتغيرة بجراف الاعتماديات ويحسب الـblast radius: الملفات
  المتأثرة والاختبارات اللي لازم تتعاد والطبقات المعمارية.
- **جولة معمارية** (Understand-Anything) — `aizee tour` يمشيك في
  الكود من الأساس للواجهة: المجتمعات مترتبة بوزن الاعتماد عليها مع
  أهم الملفات وطبقة كل محطة.

## الجديد — مكتبة مهارات موحدة + بيئة BMAD (v6.8.0+)

سطح المهارات كبر من 155 لـ**248 مهارة** — منظومة agent-skills كاملة بقت مدمجة جوه الريبو، مربوطة بالشخصيات، والتريجرز مترجمة (EN+AR)، والنزاهة مقفولة بالـlock:

- **BMAD-METHOD مدمج بالكامل** — كل مهارات BMAD (~34: `bmad-*`، `bmod-*`) عايشة في `skills/` مع بيئة `_bmad/` المحلية (config + scripts + شجرة التذاكر). الوكلاء: **Mary** (محللة)، **John** (PM)، **Winston** (مهندس معماري)، **Sally** (UX)، **Sofia** (PO)، **Amelia** (مطورة) — بيناديهم بلغة طبيعية، من غير تثبيت global.
- **حزمة تسويق/نمو** — ~55 مهارة (seo-audit، ai-seo، cro، ads، cold-email، launch، pricing، paywalls، onboarding، referrals، revops…) بتريجرز ثنائية اللغة.
- **توجيه شخصيات واعٍ بدورة الحياة** — `runtime/lifecycle.py` بيقرا الـinitiative النشطة في BMAD (`_bmad/config.toml` + artifacts في `_bmad-output/`) وبيميل اختيار الشخصية للمرحلة الحالية (discovery → PRD → breakdown → architecture → UX → implementation → review → retro). المشاريع بدون BMAD مش بتتأثر.
- **تلميحات التسليم** — `detect_multiple` بيرجّع `next_persona_hint`: أقوى شخصية خارج المختارين، بتتحقن في السياق عشان المهام متعددة المجالات تنتقل بسلاسة.
- **توزيع المهارات لكل مشروع** — `scripts/distribute-agent-skills.py` بيعمل junctions/hardlinks لكل الـ248 مهارة في `.agents/skills` (كل agent harness: Devin، Claude، Cursor، Codex…) + `.claude/skills` + `.devin/skills` — مفيش حاجة بتفضل global فالجلسات التانية تفضل خفيفة.
- **إثراء التريجرز + lint** — المهارات المستوردة خدّت تريجرز عربية؛ السكريبتات `enrich-imported-triggers.py` / `enrich-bmad-triggers.py` قابلة لإعادة التشغيل بعد تحديثات upstream.
- **شخصية FINOPS اتصلحت** — مهارة `finops` مخصصة جديدة بدل الربط الغلط بـ`performance-engineer`.
- **مانيفست الاعتماديات الخارجية** — `deps.yaml` بيعلن كل أداة محتاجاها aiZee (binaries، pip، git-repos، docker، env)؛ `aizee deps check|install` بيتحقق ويوفّرها (شوف [الأدوات الخارجية](#الأدوات-الخارجية--التوفير-التلقائي)).

التحليل الكامل: `tech-stack/persona-bmad-review.md`.

## الجديد في v6.7.0 — تبنّي vercel-labs

من مسح 396 مستودعًا في vercel-labs (28 بدراسة عميقة؛ التقرير في `vercel-labs-study-2026-11.md`):

- **محرك خطط خاملة** — `aizee plan validate|run|resume`: خطط JSON بأسلوب callscript — بلا eval، تحقق شامل، حدود على fan-out والاستدعاءات، إيقاف/استئناف قابل للتسلسل دون إعادة تنفيذ الخطوات المنجزة، وبصمة `plan_hash` للتدقيق.
- **قفل المهارات** — `skills-lock.json` يثبّت كل مهارة ببصمة مجلدها؛ `aizee skill lock-check` يكشف التعديل/الحذف/غير المقفل، و`lock-update` يعيد البناء.
- **lint مواصفات SKILL.md** — أسماء kebab-case، ملف `SKILL.md` بالضبط، حد 500 سطر (progressive disclosure) داخل `aizee skill lint`.
- **تجميد سطح أدوات MCP** — `aizee mcp freeze <server> [--check]` يقفل تعريفات الأدوات ويكشف أي أداة مضافة/محذوفة/متغيّرة.
- **بوابة انحراف الدوكس** — `aizee check-docs` يتحقق من روابط `wiki path#symbol refs` (أسلوب lat.md).
- **كتالوج models.dev أوفلاين** — `aizee models --catalog [--query]`: 886 نموذجًا/12 مزوّدًا من نسخة مثبّتة.
- **عقد الأخطاء** — `AizeeError.scope`/`public` + `to_public_dict()` لتنقية أخطاء MCP/CLI.
- **طبقة التفعيل** — كل قدرة موصولة للاستخدام التلقائي مش مجرد مثبّتة: قسم `Command Surface & Auto-Triggers` في `AGENTS.md` (ينتشر لكل محوّلات الوكلاء) + 4 مهارات trigger (`inert-plan-runner`، `mcp-surface-integrity`، `docs-drift-check`، `skill-lock-integrity`) عشان كشف الشخصيات يقترح الأمر الصح في الوقت الصح، وقواعد أحداث تشغّل البوابات (بعد التثبيت → lock-check، تغيير MCP → freeze --check، تعديل دوكس → check-docs) بدون ما تسأل.

## الجديد في v6.6.0 — موجة تبنّي Repo-Study

اتبنّت من دراسة منظمة لـgoogle/elephant-goldfish-model وwotschofsky/domain-digger وgodotengine/godot (التقرير الكامل في `repo-study-2026-11.md`):

- **مراجعة مواصفات Goldfish** — `aizee spec review <spec_id|--file> [--preset]` بيخطّط pipeline مراجع بسياق صفري جديد (منقولة من EGM): فصل دلالي spec/plan، 5 شخصيات مراجع على مراحل، فرز شدة + تجميع تتبع. المعايير والشخصيات المرخّصة Apache-2.0 تحت `resources/`؛ الوركفلو: `workflows/65-goldfish-review.md`.
- **تغليف مهارات متعدد المحفّزات** — `aizee skill link --pack <dir>` بيطلّع حزمة محمولة بأسلوب EGM: `plugin.json` قانوني + manifests لـ`.claude-plugin/` و`.codex-plugin/` و`.cursor-plugin/` و`.agents/` + `skills/` و`agents/` و`resources/` vendored. الاستبدال fail-closed على وجهات مش حزم.
- **عدّة استخبارات نطاق** — `aizee intel <domain>` + 7 أدوات MCP (`runtime/dns_wire.py` + `runtime/domain_intel.py`، إعادة كتابة بايثون لمفاهيم domain-digger): codec بصيغة DNS wire، UDP→TCP fallback، مشي authoritative تكراري، DoH، WHOIS، تاريخ شهادات، وتعداد subdomains — كلها محدودة وfail-closed.
- **تقييم سيناريوهات المهارات** — `eval/skill_scenarios.py` بيشغّل فحوص سلوكية static/live (`eval/scenarios/goldfish-review.yaml`) ويدخلها في الـharness كبوابة `skill-scenarios`.
- **مرجع Godot** — سورس المحرك الكامل مثبّت تحت `refs/godot` (محلي فقط) + `tech-stack/godot-4.md` بيسجّل التثبيت المحمول الموثّق (`4.7.2.stable.official`) لخط GAME.

## الجديد في v6.1.0 — سطح أخف وأصدق

التغيير الجوهري: **السطح الافتراضي صغير وصادق**. أسطول MCP انخفض لما يُستخدم فعلًا، وحدات أدوات التسويق معطّلة لا محذوفة، الكود الميت أُزيل، والمثبّتات تحذف الملفات المتقاعدة عند الترقية.

### افتراضيات أخف

- **3 خوادم MCP افتراضيًا** — `aizee` (الحوكمة)، `graphify`، `context7`. خوادم التسويق/السوشيال/الفريلانس اختفت من كل الإعدادات المشحونة.
- **53 أداة MCP مفعّلة** — 7 وحدات أدوات تسويقية (ads, analytics, CRO, email, freelance, SEO, social) لا تزال مشحونة لكنها معطّلة عبر `disabledToolModules` في `aizee_mcp/config.json`. أزل الاسم لإعادة تفعيلها.
- **31 إضافة معطّلة** — `plugins.yaml` يشحنها `enabled: false`؛ والصندوق الرملي يحجب الباقي. `code2video` و`graphify` و`context7` يبقون.
- **كود ميت أُزيل** — وحدات runtime غير مستخدمة (`a2a_server`, `semantic_search`, `provider_registry`, `sql_injection_guard`, `plugin_system`, …) وتيستاتها حُذفت.

### نظافة الترقية

- **تنظيف الملفات المتقاعدة** — `scripts/stale_files.txt` يسرد المسارات المتقاعدة؛ `install.ps1` و`install.sh` و`scripts/update.py` يحذفونها من التثبيتات القائمة مع الحفاظ على `state/` و`brain/` و`.env`.
- **شجرة تيست موحّدة** — كل التيستات تحت `tests/{runtime,memory,eval,aizee_mcp,…}`.
- **مكتبة تصميم مزروعة** — `design-library/` تشحن الآن بذور `DESIGN.md` حقيقية (editorial, midnight, minimal) فلا يعود `DesignLibrary` يحل كتالوجًا فارغًا.
- **ضغط تلقائي لـ Memory.md** — تُحفظ تحت سقف 500 سطر عبر `aizee memory compact` (الأرشيف في `memory/archive/`).

### خلاصة v6.0.0 — Runtime محكوم فعليًا

انتقل الإنفاذ إلى مسار التنفيذ في v6.0.0:

- **`runtime/enforcement.py`** — مكوّن إنفاذ موحّد: جدار MCP → فحص AgentGateway للطلب → التنفيذ → فحص الاستجابة → التدقيق. مشترك بين كل مسارات الاستدعاء.
- **`Kernel.act()`** — أحكام AgentGateway (ALLOW / REDACT / BLOCK) تحكم الإجراءات الحقيقية؛ فحوص الحقن وتسريب الأسرار تطبّق على حقول الشكل النصي دون حظر كتابة الملفات العادية.
- **MCP الصادر** — `McpClient` (متزامن + غير متزامن) و`McpAgent` يشغّلان الجدار والبوابة حول كل استدعاء خارجي.
- **MCP الوارد** — أدوات خادم aiZee تحتفظ بـ RBAC *وتُغلّف* بفحوص البوابة.

### عمق الكشف

- **كاشف الحقن L1→L3** — 13 تقنية بأنماط + طبقة تشابه دلالي (embeddings) + خيار LLM-judge. حتمي بدون نماذج افتراضيًا.
- **Dual-LLM مقوّى** — مخرجات العامل المعزول مُقيدة بمخطط Pydantic؛ فشل التحليل آمن (fail-safe).
- **MCP 2026-07-28 عديم الحالة** — تفاوض `protocolVersion` لكل طلب + توجيه بترويسات `Mcp-Method`/`Mcp-Name`.

### عمق الحوكمة

- **أحكام APL** — يمكن للسياسات الآن `modify` (إعادة كتابة الحمولة، مدقّقة) و`observe` (سماح + تسجيل) بجانب allow/ask/deny.
- **خطافات دورة الحياة** — طورا `output.pre_send` و`memory.pre_write`؛ الخطافات تستطيع النقض أو التعديل.
- **`aizee heal`** — منسّق إصلاح آمن (dry-run افتراضيًا، `--apply` بتأكيد، تدقيق في `state/heal.log`).
- **ميزانيات لكل PR** — حدود إنفاق تراكمية بمفتاح PR (`AIZEE_PR_ID`) فوق نوافذ الجلسة/الساعة/اليوم.
- **بوابة الإصدار** — `eval/release_gate.py` يشغّل سلم الأولويات للموثوقية على rollouts المسجلة؛ مربوط بـ `aizee ci`.
- **جناح الفوضى** — `eval/chaos.py` سيناريوهات حقن أعطال + حساب موازنات الأخطاء.

### الذاكرة وأسطح البروتوكول

- **ذاكرة ثنائية الزمن** — `store.as_of(as_of=..., valid_at=...)` تفرّق بين "ماذا عرفنا وقتها" و"ما الذي كان صحيحًا وقتها"؛ تثبيت، حذف ناعم بختم زمني، علاقات تناقض.
- **`aizee memory compact`** — ضغط تلقائي لـ Memory.md (سقف 500 سطر، إنقاذ `[PINNED]`، أرشفة في `memory/archive/`).
- **Code Mode** — `aizee codemode` ينفّذ مقاطع Python معزولة تستدعي أدوات MCP مباشرة (فحص AST + builtins مقيّدة + جسر محكوم + مهلة).
- **`aizee bootstrap`** — يبني جذر OS أدنى بعد `pip install aizee` (idempotent، dry-run افتراضيًا).
- **تدقيقات استشارية** — `aizee task overcheck` (إشارات الهندسة الزائدة من الخطة + الرسم)، `aizee task curriculum` (خطة تعلّم مرحلية من مراجع tech-stack).
- **تسليم عبر الوكلاء** — `aizee memory handoff --to-harness` يختم وثيقة `aizee.handoff.v1` محمولة في خزنة النطاق (`brain/handoffs/`، حارس gitignore مُحكم الإغلاق) فيكمل الوكيل الآخر من حيث توقف هذا.
- **الغرائز المكتسبة** — `aizee memory instinct-*` يسجّل سلوكيات ذرية trigger→action بثقة 0.3→0.9؛ ملاحظتها في ≥2 مشروع ترقّيها تلقائيًا لنطاق المستخدم.
- **تدقيق سلسلة إمداد MCP** — `aizee security mcp` يفحص إعدادات MCP المكتشفة (متسامح مع JSONC) عن أسرار بنص صريح في `env` و`args`، حزم `npx`/`uvx` غير مثبّتة، مسارات أوامر قابلة للكتابة، وانجراف rug-pull مقابل الخطوط المرجعية.
- **حارس فرض الحقائق** — الأوامر الهدامة القابلة للاسترداد (force-push، hard reset) تمرّ فقط بحقائق صريحة `{target, rollback}`؛ الكارثية تبقى محظورة دائمًا.
- **خط دفاع ضد الحقن** — كل ملف قواعد مُصدَّر يحمل قسمًا ثابتًا مضادًا للحقن (قفل الهوية، عدم إفصاح الأسرار، محتوى خارجي غير موثوق، اشتباه بحيل unicode).

التفاصيل الكاملة: [CHANGELOG.md](https://github.com/m3taz-ahmed/aizee/blob/main/CHANGELOG.md)

---

## البدء السريع

### المتطلبات

| المتطلب | الحد الأدنى | الموصى به |
| :--- | :--- | :--- |
| Python | 3.10 | 3.12 |
| Git | 2.30+ | الأحدث |
| النظام | Windows 10 / macOS 12 / Ubuntu 22.04 | الأحدث |

### التثبيت

```bash
git clone https://github.com/m3taz-ahmed/aizee.git .ai
cd .ai
```

**Windows — واجهة رسومية** (double-click على `install.bat` أو):
```powershell
.\install.ps1 -Gui
```

**Windows — سطر أوامر:**
```powershell
.\install.ps1
```

**macOS / Linux:**
```bash
bash install.sh
```

**PyPI:**
```bash
pip install aizee
aizee bootstrap --yes   # بناء جذر OS — يُحفظ في ملف root pointer
                        # فلا حاجة لمتغيّر بيئة
# اختياري: aizee bootstrap --target DIR  /  export AIZEE_ROOT=DIR يتغلّب
```

**pip (من GitHub، أحدث نسخة):**
```bash
pip install "git+https://github.com/m3taz-ahmed/aizee.git"
```

> إضافات اختيارية: `[dev]` (أدوات اختبار/فحص)، `[graphify]` (رسم بياني للكود)،
> `[vector]` (تضمينات sentence-transformers — تتطلب torch)، `[vector-lite]`
> (تضمينات fastembed/ONNX — بدون torch، تناسب VRAM بسعة 6 جيجا أو CPU فقط)،
> `[visual]` (playwright — مصفوفة التحقق البصري للويب؛ شغّل
> `python -m playwright install chromium` مرة واحدة بعد التثبيت).

**خريطة المثبّتات** — ملفات `.bat` مجرد مشغّلات رفيعة، مش مثبّتات منفصلة:

| نقطة الدخول | التنفيذ الحقيقي | بيحافظ على `state/`/`brain/` |
| :--- | :--- | :--- |
| `install.ps1` / `install.sh` | المثبّتات الفعلية (وضعا النسخ وin-place) | أيوه |
| `install.bat` | ← `installer/gui_installer.ps1` | أيوه |
| `update.bat` | ← `scripts/update.py` (git pull + post-install) | أيوه |
| `uninstall.bat` | ← `runtime/uninstaller_gui.py` (احتياطي: `aizee uninstall`) | مش منطبق |
| `backup.bat` / `restore.bat` | ← `scripts/backup_brain.py` / `restore_brain.py` | مش منطبق |

التثبيت والتحديث بيشغّلوا قائمة التقاعد `scripts/stale_files.txt`، فالملفات اللي اتشالت من الريبو بتتمسح من التثبيتات الموجودة كمان.

### التحقق

```bash
aizee doctor    # فحص صحة (90 فحصًا)
aizee heal      # تشخيص + إصلاح آمن (dry-run؛ --apply للتنفيذ)
aizee status    # الشخصية، المهارات، الميزانية
aizee deps install   # توفير الأدوات الخارجية المعلنة في deps.yaml
```

### التحديث

للنسخة **الموجودة أصلًا** (مش تثبيت جديد) — ملف واحد بيعمل كل حاجة:

- **ويندوز:** دبل-كليك على `update.bat`
- **أي نظام:** `python scripts/update.py --yes`

اللي بيحصل: `git fetch` → حفظ أي تعديلات محلية (استرجاعها بـ `git stash pop`) → `git pull --rebase` → خطوات ما بعد التثبيت + تنبيه `aizee deps check`. بياناتك المتعلمة (`memory/`، `state/`، `brain/`، `.env`) متجاهلة في git ومحفوظة دائمًا. للمعاينة أولًا: `python scripts/update.py --dry-run`.

للانتقال مباشرة لإصدار معيّن: `git checkout vX.Y.Z` ثم `python scripts/update.py --post-install-only`.

---

## الأدوات الخارجية والتوفير التلقائي

بعض مميزات aiZee محتاجة سوفتوير **خارج** الريبو ده — أدوات CLI، حزم pip، عدّة ميديا، صور docker، مفاتيح API. كلها معلنة في **`deps.yaml`** (44 مدخل) فمفيش متطلب صامت:

```bash
aizee deps check            # تقرير كل اعتمادية: ok / missing / wrong version
aizee deps check --tag video # فلترة بالمجموعة (video, devx, agent, media…)
aizee deps install           # توفير كل غير المُرضى (أوامر لكل OS)
aizee deps install --dry-run # معاينة الأوامر بدون تنفيذ
aizee doctor                 # حكم deps داخل تقرير الصحة
```

`install.ps1` / `install.sh` / `scripts/update.py` بيشغّلوا `aizee deps check` كـpost-install hook وبياخدوا موافقتك على تثبيت الناقص — يعني clone جديد بيوصل للقدرة الكاملة بأمر واحد.

| الفئة | أمثلة | مطلوبة لـ |
| :--- | :--- | :--- |
| **الأساسية (مضمّنة)** | Python 3.10+، SQLite، pyyaml، pydantic | كل حاجة — صفر تثبيتات إضافية |
| **DevX CLIs** | repomix، code2prompt، oxlint، agent-browser | تجميع السياق، ريبو→برومبت، lint للـJS، تصفح للـagents |
| **Spec/SDD** | specify (spec-kit)، openspec، spec-kitty، spec-workflow-mcp | سير عمل التطوير الموجّه بالمواصفات |
| **الأتمتة** | n8n، super-productivity، gitbutler | أتمتة workflows، إدارة مشاريع، فروع git |
| **عدّة الميديا** | cinecode، bang-motion، motion-graphics (`~/.aizee/media`) | إنتاج فيديو/موشن (اختياري) |
| **ComfyUI** | `~/.aizee/media/apps/ComfyUI` + custom nodes | توليد صور/فيديو محلي (اختياري، GPU) |
| **Docker** | Docker Desktop + صورة `code2video` | رندر بلجن code2video (اختياري) |

**اختيارية بالتصميم:** اعتماديات الميديا/الفيديو بـ`severity: optional` — الحوكمة الأساسية والشخصيات والمهارات والذاكرة وMCP شغالين كامل بدونها. `aizee deps check` بيقولك بالظبط كل ميزة ناقصها إيه والأمر الواحد اللي بيصلحها.

---

## المعمارية الأساسية

```
.ai/                         # الجذر السيادي (يُكتشف عبر AIZEE_ROOT)
├── AGENTS.md                # البوتلودر المرجعي لكل الأدوات
├── global-roles.md          # 29 شخصية + قواعد تشغيلية
├── global-workflow.md       # بروتوكول التحميل المعرفي والتنفيذ
├── runtime/                 # النواة: policy، budget، audit، 139 وحدة حوكمة
│   ├── kernel.py            # الواجهة — Probity → Guardian → Policy → Loop → Budget → Audit
│   ├── enforcement.py       # مكوّن إنفاذ موحّد (firewall + gateway)
│   ├── agent_gateway.py     # حواجز طلب/استجابة (ALLOW/REDACT/BLOCK)
│   ├── injection_detector.py# L1 أنماط + L2 دلالي + L3 حكم LLM
│   ├── lifecycle.py         # كشف مرحلة BMAD → انحياز توجيه الشخصيات
│   ├── codemode/            # تنفيذ code-mode معزول فوق أدوات MCP
│   └── policies/            # YAMLs: default/guardian/probity/mcp_firewall
├── memory/                  # SQLite + FTS5 + vector، استعلامات ثنائية الزمن
├── aizee_mcp/               # خادم MCP (53 أداة مفعّلة، 3 موارد)
├── eval/                    # معايير، فوضى، موثوقية، بوابة إصدار
├── skills/                  # 248 مهارة (شخصيات + lords + BMAD + تسويق)
├── _bmad/                   # بيئة BMAD التشغيلية (config/scripts — gitignored)
├── .agents/skills           # توزيع junctions لمحفّزات الوكلاء
├── deps.yaml                # ماني فيست الاعتماديات الخارجية (check/install)
├── workflows/               # 66 بروتوكول تنفيذ بالمحفزات
├── rules/                   # قواعد سلوكية مضغوطة
├── tech-stack/              # 271 مرجعًا مثبتًا بالإصدار
├── dashboard/               # لوحة ويب (Python stdlib HTTP)
├── scripts/                 # مثبتات، مدققون، أغلفة MCP
├── install.ps1 / install.sh # مثبّت نظام التشغيل idempotent
└── pyproject.toml           # بيانات الحزمة + إعدادات الجودة
```

---

## الأعمدة الستة

### 1. تركيب الشخصية + المهارة
29 شخصية (`ARCH`، `QA`، `SEC`، `DEV`، `SRE`، `DATA`، `ML`، `MLOPS`، `FINOPS`، `DEVOPS`، `API`، `FREELANCE`، `MARKETING`، `GROWTH`، `BRAND`، `EMAIL`، `SOCIAL`، `CRO`، `SALES`…) مع مهارات lord للمجالات. تُكتشف تلقائيًا لكل مهمة — بلا اختيار يدوي.

طبقتا توجيه فوق الـkeyword scoring:

- **انحياز مرحلة دورة الحياة** — لما يكون فيه BMAD initiative نشط، الـartifacts في `_bmad-output/` بتكشف المرحلة الحالية (PRD → architecture → stories → review) و`runtime/lifecycle.py` بيميل الاختيار للـpersona المطابقة (مثلاً منتصف التنفيذ → `DEV`، منتصف المراجعة → `QA`+`ARCH`).
- **تلميحات التسليم** — النتيجة بتحمل `next_persona_hint`: أقوى شخصية خارج المجموعة المختارة، عشان المهام متعددة المجالات ("راجع التصميم وبعدين نفّذ") تنتقل بسلاسة.

```bash
aizee persona detect --multi "build a secure docker API with postgres"
# → Primary: ARCH + Secondary: SEC, DEVOPS + Lords: security-lord, cloud-platforms-lord
# + lifecycle_phase / next_persona_hint لما يكون فيه BMAD initiative نشط
```

### 2. حوكمة وقت التشغيل
كل إجراء يمر بخط البوابات قبل التنفيذ:

```
Probity → Guardian → Policy → Loop Detector → Budget → Audit
        └─ AgentGateway: أحكام حقن + تسريب أسرار (v6)
```

- **محرك السياسات** — قواعد YAML `allow/ask/deny/modify/observe` بتقييم آمن
- **جدار MCP** — بوابة قائمة على القواعد لاستدعاءات الأدوات الصادرة
- **AgentGateway** — حواجز طلب/استجابة على كل مسار مُنفَّذ
- **مدير الميزانية** — حدود tokens/cost/calls لكل جلسة/ساعة/يوم/أسبوع/شهر **ولكل PR**
- **سجل التدقيق** — مربوط بتجزئة SHA-256 وموقّع Ed25519، كاشف للعبث
- **منفّذ سير العمل** — تنفيذ durable مدعوم بـ SQLite مع تعويض saga

### 3. حقيقة أرضية حية
Context7 MCP يجلب وثائق المكتبات الحالية قبل التنفيذ. رسم المعرفة graphify يحل محل `grep` الأعمى للتنقل في الكود.

### 4. ذاكرة هجينة
SQLite + FTS5 بحث نصي كامل + فهرس vector اختياري (SentenceTransformers). طبقات episodic وsemantic وfactual وprocedural — الآن مع تثبيت، حذف ناعم، روابط تناقض، سلامة HMAC، واستعلامات `as_of` ثنائية الزمن.

```bash
aizee memory ingest                # إعادة بناء الفهرس بعد التغييرات
aizee memory search "docker"       # بحث نصي + دلالي
aizee memory compact               # إبقاء Memory.md ضمن سقف الأسطر
```

### 5. بوابات الجودة (صفر عيوب)
```bash
ruff check .                 # 0 تحذيرات
mypy                         # كتابة صارمة
aizee test --full            # المجموعة الكاملة + التغطية (fail-under=100)
python eval/harness.py       # تقييم E2E: ruff + mypy + pytest + validate-globals
```

### 6. كفاءة الرموز
كشف الشخصيات محلي (Python خالص، صفر tokens LLM). Code Mode يستبدل ذهاب-إياب JSON لاستدعاء الأدوات بمقاطع معزولة تستدعي الأدوات مباشرة — tokens تنسيقية أقل بشكل ملموس في مهام الأدوات المتعددة.

---

## خريطة الإنفاذ في وقت التشغيل

| المسار | البوابات المطبقة |
| :--- | :--- |
| `Kernel.act()` | Probity → Guardian → Policy → Loop → Budget → Audit + فحوص prompt لـ AgentGateway |
| MCP الصادر (`McpClient`، `McpAgent`، `aizee mcp call`) | mcp_firewall → طلب البوابة → تنفيذ → استجابة البوابة |
| MCP الوارد (أدوات `aizee_mcp`) | RBAC + تغليف طلب/استجابة بالبوابة |
| الدردشة (`kernel.chat_message`) | prompt_gate → … → خطافات `output.pre_send` |
| كتابات الذاكرة | خطافات `memory.pre_write` (نقض/تعديل) + سلامة HMAC |
| Code Mode (`aizee codemode`) | فحص AST + builtins مقيّدة + `call_tool` محكوم |

---

## لوحة القيادة

```bash
python dashboard/server.py
# → aiZee dashboard: http://127.0.0.1:29265
```

عنوان المتصفح القياسي: `http://aizee:29265/`. يعمل عند تفعيل ربط اسم المضيف الاختياري في المثبّت (`127.0.0.1 aizee`)؛ وبدونه استخدم عنوان loopback المطبوع `http://127.0.0.1:29265/`. هذا الربط تكامل اختياري تمامًا في المثبّت، ولا يدير سوى كتلة hosts المحددة بعلامات aiZee، ويتطلب موافقة صريحة على صلاحيات المسؤول/sudo. لا تستطيع مدخلات hosts ترميز رقم منفذ، لذلك يتضمن العنوان القياسي `:29265` صراحة؛ وHTTP مقصود لهذا الاسم المستعار العامل على loopback فقط.

واجهة مركز قيادة داكنة أولًا: لوحة أوامر (`Ctrl+K`)، مقاييس bento، حبوب حالة، ألواح زجاجية. مصادقة Bearer اختيارية عبر `AIZEE_DASHBOARD_TOKEN`.

**التبويبات:** نظرة عامة · مستكشف الذاكرة · رمل السياسات · سير العمل · Sagas · دردشة · Tech Stack · قياسات · صحة النظام · سجلات التدقيق · **الإعدادات**

> **مهم — عطّل خوادم MCP التي لا تستخدمها.** كل خادم مفعّل يستهلك ذاكرة وقد يولّد عملية فرعية عند أول استدعاء. بعد التثبيت، افتح **Settings → MCP Servers**، ألغِ ما لا تحتاجه (**Uncheck All** ثم أعد تحديد المطلوب)، واضغط **Save Changes**. النواة تعيد التحميل تلقائيًا عند الحفظ.

الإعدادات تُحفظ في `state/settings.json` (gitignored، تنجو من التحديثات). ترحيلات المخطط تعمل تلقائيًا — النسخ القديمة تُحفظ كنسخة احتياطية.

---

## الأوامر الرئيسية

| الأمر | الوظيفة |
| :--- | :--- |
| `aizee doctor [--json]` | حكم الصحة + خطوات إصلاح مرتبة Run:/Guidance: |
| `aizee heal [--apply] [-y]` | تشخيص + إصلاحات آمنة تلقائية (dry-run افتراضيًا) |
| `aizee check <action>` | حكم السياسة على إجراء |
| `aizee find "<need>"` | بحث بلغة طبيعية على skills/workflows/tech-stack/routines |
| `aizee goal "<objective>"` | ربط هدف بأفضل workflow + خطوات |
| `aizee routine list\|match\|begin\|done\|seen` | روتينات دورية: دوسييهات مُسمّاة + حالة ثابتة عبر الجلسات |
| `aizee config show` | لقطة إعدادات مقنّعة |
| `aizee config apply <file> --check` | التحقق من ملف إعدادات (بدون كتابة) |
| `aizee spec propose\|changes\|archive` | مجلدات تغييرات بأسلوب OpenSpec |
| `aizee gateway init\|serve` | بروكسي LLM محكوم (failover + إنفاذ) |
| `aizee models` | كتالوج توجيه النماذج (مستويات + تكلفة) |
| `aizee work poll` | قضايا GitHub المفتوحة عبر `gh` (نموذج السحب) |
| `aizee skill link` | تثبيت SKILL.md في محفّزات الوكلاء |
| `aizee skill lint [--write-index]` | lint الأوصاف + كشف تصادم التريجرز |
| `aizee skill scan` | فحص حقن برومبت / exfiltration للمهارات |
| `aizee hooks install\|status` | ربط خطافات aiZee بمحفّزات الوكلاء |
| `aizee abstract [--force]` | توليد ملخصات هرمية L0 `.abstract.md` |
| `aizee session from-curl\|from-har` | فحص حزمة مصادقة API ملتقطة |
| `aizee memory compact [--apply]` | ضغط Memory.md إلى سقف أسطره |
| `aizee codemode --code/--file` | مقطع معزول يستدعي أدوات MCP |
| `aizee task overcheck` | تدقيق over-engineering للخطة النشطة |
| `aizee task curriculum --stack …` | خطة تعلم مرحلية من مراجع tech-stack |
| `aizee bootstrap --target DIR` | بناء جذر OS (بعد `pip install`) |
| `aizee ci` | بوابات CI كاملة تشمل بوابة موثوقية الإصدار |
| `aizee security scan <path>` | SAST + تنسيق الماسحات الخارجية |
| `aizee deps check\|install [ids]` | التحقق/توفير الاعتماديات الخارجية (deps.yaml) |
| `aizee skill lock-check\|lock-update` | نزاهة المهارات: كشف الانحراف / إعادة القفل |
| `aizee mcp freeze <srv> [--check]` | قفل لقطة سطح أدوات MCP |
| `aizee check-docs` | التحقق من مراجع `[[file#symbol]]` في الدوكس + تطابق الـ README المترجم |
| `aizee drivers [--json]` | بصمة الجهاز + أي باتشات driver بتتطبق |
| `aizee skill emit-openai <name>` | كتابة manifest `agents/openai.yaml` جوه مجلد المهارة |
| `aizee spec review <spec>` | خطة pipeline مراجع Goldfish |
| `aizee intel <domain>` | استطلاع DNS/WHOIS/certs/subdomains |
| `aizee eval` | فحوص سلوكية لسيناريوهات المهارات |
| `aizee persona detect --multi` | شخصيات متعددة + مرحلة دورة حياة + تلميحات |
| `aizee plan ghost <file>` | معاينة "ظل": الخطة هتعمل إيه قبل التنفيذ |
| `aizee plan run --memo --lookahead N` | خطوات مخزّنة + تحميل استباقي |
| `aizee replay [--tail N]` | سجل التدقيق كشريط زمني |
| `aizee events tail\|stats` | سجل ناقل الأحداث |
| `aizee farm submit\|work\|reap` | مزرعة مهام بعقود إيجار ونبضات |
| `aizee ui --file <md>\|--spec '{json}'` | أدوات تحكم من المخطط |
| `aizee memory snapshot [--out DIR]` | تصدير ذاكرة مضغوط ثابت |
| `aizee impact [--base ref]` | نصف قطر تأثير التغييرات فوق جراف الكود |
| `aizee tour [--stops N]` | جولة معمارية مرتبة بالاعتماديات |

---

## بوابات الجودة

| البوابة | الأمر | الحالة |
| :--- | :--- | :--- |
| Lint | `ruff check .` | 0 تحذيرات |
| Types | `mypy` | 0 أخطاء (صارم) |
| Tests (سريعة) | `aizee test` | طبقة سريعة بدون تغطية |
| Tests (كاملة) | `aizee test --full` | المجموعة الكاملة، تغطية بحد أدنى 100% |
| السلامة | `scripts/validate-globals.py` | 1242 ملفًا، 0 أخطاء |
| مزامنة الوثائق | `scripts/sync_docs.py --check` | متزامنة |
| E2E | `python eval/harness.py` | كل البوابات تنجح |
| الإصدار | `python eval/release_gate.py` | سلم موثوقية على أدلة rollouts |

---

## حزمة التقنيات

- **النواة:** Python خالص 3.10+ (لا حاجة لـ Node.js لنواة OS)
- **الذاكرة:** SQLite + FTS5 + vectors اختيارية بـ SentenceTransformers
- **MCP:** خادم FastMCP — 53 أداة مفعّلة افتراضيًا (7 وحدات تسويقية مشحونة لكن معطّلة عبر `disabledToolModules`)
- **لوحة القيادة:** خادم HTTP من stdlib + SQLite
- **رسم المعرفة:** graphify (اختياري)
- **التبعيات:** pyyaml، pydantic، rich، cryptography، numpy، turbovec

---

## إزاي aiZee بيقارن

aiZee مش مكتبة مهارات ولا إطار عملية — هو **طبقة السياسة** اللي بتحكم في إيه اللي أي واحد فيهم ممكن يعمله. الفئات بتتكامل:

| | aiZee | BMAD-METHOD | spec-kit | claude-skills |
| :--- | :--- | :--- | :--- | :--- |
| **الفئة** | حوكمة + نظام تشغيل وكلاء | عملية agile-ai | عدّة spec-driven | مكتبة مهارات |
| **الإنفاذ** | بوابات runtime على كل إجراء | اتفاقيات عملية | قوالب مواصفات | مفيش (محتوى بس) |
| **المهارات** | 248 مدمجة ومقفولة بالبصمة | ~34 `bmad-*` | قوالب | 410+ |
| **الشخصيات** | 29 تلقائية + واعية بدورة الحياة | 6 وكلاء مسمّين | — | — |
| **الذاكرة** | SQLite + vectors هجين، ثنائية الزمن | ملفات `persistent_facts` | — | — |
| **MCP** | خادم (53 أداة) + جدار للعميل | — | — | — |
| **التثبيت** | `pip install aizee` | `npx skills add` | `uvx specify` | `npx skills add` |
| **الأنسب لـ** | الحكم على إيه اللي الوكلاء *يقدروا* يعملوه | إدارة دورة حياة agile-ai | سير عمل موجّه بالمواصفات | مهارات plug-and-play |

**بتتكامل مش بتتنافس:** aiZee يقدر يحكم على سير عمل BMAD بالكامل (بيئة `_bmad/` بتتكشف عبر `runtime/lifecycle.py`)، ويدمج مهارات من أي ريبو agent-skills في مكتبته المقفولة، ويفرض سياسة على تطوير موجّه بـspec-kit.

---

## المساهمة

1. Fork ← فرع feature (`feature/*`)
2. اكتب الاختبارات أولًا (نمط AAA، سلوك واحد لكل اختبار)
3. شغّل `ruff check . && mypy && pytest -q && python eval/harness.py`
4. كل البوابات يجب أن تنجح — لا PR بدون أخضر
5. Commits اتفاقية: `type(scope): subject`
6. PR ≤ 400 سطر، اختبارات مستهدفة فقط

---

## النظام البيئي والتوزيع

aiZee بيشحن خادم MCP خاص بيه ومهارة agent-facing. الأسطح دي بتخليه قابل للاكتشاف للوكلاء والبشر — بعضها محتاج حسابات maintainer:

| السطح | اللي بيفتحه | الحالة |
|---|---|---|
| **PyPI** (`aizee`) | `pip install aizee` — مسار التثبيت في الـREADME | ✅ شغال على v6.9.0 |
| **سجل MCP** (`io.github.m3taz-ahmed/aizee`) | اكتشاف MCP الرسمي — سطح التثبيت الأساسي | ✅ شغال على v6.9.0 |
| **قائمة modelcontextprotocol/servers** | قائمة منتقاة في ريبو MCP الرسمي | ⏳ PR اختياري — السجل بيغطي الاكتشاف |
| **mcpservers.org / Smithery / Glama** | أدلة MCP بتثبيت بنقرة | ⏳ تقديم مطلوب |
| **awesome-claude-code / awesome-mcp** | قوائم منتقاة بتقود معظم النجوم الأولى | ⏳ PR مطلوب |
| **معاينة GitHub الاجتماعية** | الصورة اللي بتظهر لما الريبو يتشارك على X/LinkedIn/Discord | 🟡 الأصل جاهز في `docs/media/social-preview.png` — رفع يدوي من إعدادات الريبو |
| **GIF تجريبي** | اللقطة الأساسية: agent متمنوع في نص commit | ✅ `docs/media/demo.gif` مضمّن فوق |
| **Show HN · r/ClaudeAI · r/cursor** | ترافيك الإطلاق | ⏳ بعد ما اللي فوق يخلص |
| **مقال Dev.to / Hashnode** | تغطية إطلاق قابلة للبحث | ⏳ اختياري |

كل حاجة تانية (topics، الوصف، releases، GitHub Discussions، `llms.txt`، `SKILL.md` في الجذر، `aizee skill link` لمحفّزات الوكلاء) متشحّنة فعلاً.

---

## الرخصة

MIT — انظر [LICENSE](https://github.com/m3taz-ahmed/aizee/blob/main/LICENSE).

---

<div align="center" dir="ltr">
  <p><strong>aiZee</strong> — The policy layer for AI coding.</p>
  <p>Built by <a href="https://linkedin.com/in/m3taz-ahmed">Moataz Ahmed</a></p>
</div>
