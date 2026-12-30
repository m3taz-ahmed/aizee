# دراسة: فحص الريبوهات الخارجية واستخلاص الأنماط القابلة للنقل إلى aiZee

**التاريخ:** 2026-12-30
**النطاق:** 3 ريبوهات محددة من المستخدم + 16 ريبو خارجي في مجالات aiZee
**الحالة:** تقرير للاتفاق — لا حذف ولا تنفيذ قبل موافقة المستخدم
**قاعدة التمييز:** `D:\.ai` = source/dev root (مكان التطوير الوحيد) · `D:\aizee` = deployment mirror للقراءة فقط (sync عبر `scripts/update_aizee.bat`)

---

## 1. الملخص التنفيذي

- فحصنا **19 ريبو** بعمق معماري (لا مجرد READMEs): أنماط داخلية، آليات، اختبارات، تراخيص.
- **كل الريبوهات الخارجية الـ 16 تراخيصها permissive** (MIT أو Apache-2.0) — النقل المباشر ممكن قانونيًا مع attribution.
- من الريبوهات الثلاثة الأصلية: **gocker فقط** صالح للنقل المباشر (Apache-2.0)؛ tinydroid أفكار فقط (PolyForm Noncommercial)؛ Argus مرجع تصميم فقط (AGPL-3.0).
- **النتيجة الأهم:** aiZee أغنى مما يبدو للوهلة الأولى — عنده بالفعل checkpointing بنمط LangGraph، وpolicy بخمسة verdicts، وذاكرة hybrid FTS5+vector+entity، وbi-temporal facts، وRBAC في MCP. القيمة الحقيقية من الريبوهات الخارجية هي **أنماط محصّنة محددة** تنقصنا، مش إعادة بناء.
- **اكتشاف أمني عاجل (P0):** مطابقة المسارات في guardian/policy **لا تراعي case-insensitivity على Windows** — قاعدة `src/**` يمكن تخطيها بكتابة `SRC\...` على NTFS. opencode يعالج هذا صراحة؛ نحن لا.
- خطة الـ adoption مقسمة P0/P1/P2/P3 في قسم 5.

---

## 2. منهجية العمل

1. قراءة aiZee نفسه أولًا (baseline صادق قبل أي مقارنة): kernel، policy، guardian، memory/*، durable، checkpoint، spec_engine، eval/، aizee_mcp.
2. لكل ريبو خارجي: الترخيص أولًا، ثم المعمارية الداخلية، ثم استخلاص «نمط قابل للنقل + سطح التكامل في aiZee + قيد الترخيص + مخاطر التطبيق».
3. لا نقل كود قبل الاتفاق. التقرير يفصل لكل فكرة: أين تنفع في aiZee (kernel/CLI/MCP/memory/workflows/personas/dashboard) وهل أثرها development-only أم runtime-operational.

---

## 3. الريبوهات الثلاثة الأصلية — الحكم

### 3.1 tinydroid — `PolyForm Noncommercial 1.0.0` ⛔ نقل ممنوع
- **ما هو:** بيئة Android داخل containers مع انضباط هندسي واختباري عالٍ.
- **الحكم:** الترخيص noncommercial — **ممنوع نسخ أي كود أو إعادة تنفيذ حرفية** داخل aiZee (MIT). يُستخدم كمرجع أفكار فقط وبعناية (الأفكار العامة غير المحمية: انضباط الاختبار، صدق الإخراج).
- **ما يستحق الاستلهام (فكرة لا كود):** صرامة «الإخراج الصادق» — الأداة تقول ما لا تستطيع فعله بدل التظاهر.

### 3.2 gocker — `Apache-2.0` ✅ أولوية adoption عالية
- **ما هو:** containers في Go مع فلسفة قريبة جدًا من aiZee.
- **الأنماط المنقولة:** honest output، RBAC، **MCP scoped keys** (مفاتيح محددة الصلاحية لكل server)، **signed updates**، **secret sealing** (ختم الأسرار بحيث لا تظهر إلا في السياق المصرّح).
- **التكامل في aiZee:** `aizee_mcp/rbac.py` موجود لكن scoped-keys-per-server وsecret sealing إضافتان مباشرتان.

### 3.3 Argus — `AGPL-3.0-or-later` ⚠️ مرجع تصميم فقط
- **ما هو:** نظام مراقبة/تشغيل بنمط AI-access عبر MCP.
- **الحكم:** AGPL — **لا نقل كود إطلاقًا**. لكن تصميم واجهة AI/MCP عنده مرجعي: read-only بشكل افتراضي، local pipe مقيد بـ same-user/session، minimization صارم للبيانات المكشوفة، **protocol versioning مع اختبارات protocol** (fixtures تكسر عند تغيير الشكل).
- **ما نستلهمه كتصميم لا كود:** فكرة «protocol contract tests» لخادم MCP الخاص بنا.

---

## 4. مصفوفة المقارنة — aiZee الحالي مقابل أفضل نمط خارجي لكل مجال

### 4.1 العزل والـ Sandboxing

| البند | aiZee الآن | أفضل نمط خارجي | الفجوة |
|---|---|---|---|
| عزل العمليات | لا يوجد عزل حقيقي — حكم على مستوى السياسة فقط (guardian/blast_radius/enforcement) | microsandbox: microVM عبر **WHP على Windows**، إقلاع <100ms، OCI-compatible | كاملة — لا عزل hardware-level |
| الأسرار في التنفيذ غير الموثوق | تمرير env عادي | microsandbox/gocker: **الأسرار لا تدخل بيئة التنفيذ إطلاقًا** — broker يحقن عند الحاجة من المضيف | عالية |
| حماية مسارات المضيف | غير موثقة | microsandbox: guest-state منفصل، **رفض symlinks/reparse points** في قراءات المضيف | متوسطة-عالية على Windows (reparse points) |
| معمارية snapshot/resume | لا يوجد | e2b: sandbox = snapshot مُستأنف + lazy page loading + فصل control/data plane | مرجعية (Linux-only، لكن المبادئ تنقل) |

**سطح التكامل المقترح في aiZee:** `runtime/` — وحدة secrets-broker + تشدد path-handling. أثر runtime-operational.

### 4.2 السياسات والحُكم (Policy / Guardian)

| البند | aiZee الآن | أفضل نمط خارجي | الفجوة |
|---|---|---|---|
| نموذج القرار | 5 verdicts: allow/ask/deny/**modify**/**observe** — أغنى من ثلاثية gemini | gemini-cli: ALLOW/DENY/ASK_USER | ✅ aiZee متقدم هنا |
| تصنيف الأفعال | read/write/destructive/paid مع حماية monetary | — | ✅ aiZee متقدم |
| **مطابقة المسارات على Windows** | **لا normcase/casefold — ثغرة مؤكدة** | opencode: نمذجة case-insensitivity لكل نظام ملفات/منصة بما فيه UNC وprefixed paths | ⛔ **P0 — فجوة أمنية** |
| حماية ReDoS | حدود طول + cache، لكن **timeout POSIX-only — على Windows بلا حماية زمنية** | gemini-cli: `SafeRegExp` — محرك regex **خطّي الزمن** لا يحتاج timeout | عالية |
| نطاق القواعد | عام | gemini-cli: قواعد scoped per `mcpName` وper-`subagent` + metadata hints (readOnlyHint) | متوسطة |
| ثبات أنماط الموافقة | لا يوجد مفهوم modes | gemini-cli: ترتيب monotonic PLAN<DEFAULT<AUTO_EDIT<YOLO — المسموح في الأقل يبقى مسموحًا في الأعلى (invariant) | متوسطة |
| فصل PDP | داخلي في kernel | cerbos: PDP stateless منفصل + derived roles + PlanResources («أي الموارد يحق له» مش بس «هل يحق») | معمارية — adoption جزئي كمفاهيم |

**سطح التكامل:** `runtime/guardian.py` + `runtime/policy.py`. إصلاح case-insensitivity أثره runtime-operational فوري.

### 4.3 الذاكرة

| البند | aiZee الآن | أفضل نمط خارجي | الفجوة |
|---|---|---|---|
| الاسترجاع الهجين | FTS5+vector+entity boost مدموج بالفعل | mem0: semantic+BM25+entity fused + reranker | ✅ متقارب — aiZee قوي |
| الحقائق الزمنية | bi-temporal (valid_from/valid_to) موجود في `temporal.py` | graphiti: valid_at/invalid_at + **provenance لكل fact بمصدره (episode)** | provenance ناقصة |
| استخراج الكيانات | regex-based (hybrid.py) | mem0: LLM-based extraction + entity linking بالـ embeddings | نوعية الاستخراج |
| قياس جودة الذاكرة | لا يوجد benchmark | mem0: LoCoMo/LongMemEval/BEAM بأرقام معلنة وإطار تقييم مفتوح | عالية — لا نستطيع قياس regression |
| SQLite resilience | **لا busy_timeout ولا WAL مضبوطة في memory/store.py** | DBOS/PyRIT: `busy_timeout=30s` + IMMEDIATE + إدارة cursor/cancellation | فجوة موثقة |
| تاريخ كل ذاكرة | جزئي | mem0: `history(memory_id)` كامل | صغيرة |

**سطح التكامل:** `memory/store.py` (pragmas), `memory/ingest.py` (provenance), `eval/` (memory benchmark).

### 4.4 التنفيذ المعمّر والـ Checkpointing

| البند | aiZee الآن | أفضل نمط خارجي | الفجوة |
|---|---|---|---|
| checkpointing | `memory/checkpoint.py` — channels+reducers+versions بنمط LangGraph | langgraph: + pending writes، interrupt/resume protocol، fork metadata | interrupt/resume ناقص |
| التنفيذ المعمّر | `runtime/durable.py` — JSON saga + compensation | DBOS: **exactly-once عبر idempotency keys**، operation-result keyed بـ (workflow, function_id) | عالية |
| إعادة تشغيل الأخطاء | error كنص | DBOS: **exception serialization** — الـ replay يعيد رمي نفس نوع الخطأ الذي يمسكه الكود | متوسطة |
| الطوابير | لا يوجد | DBOS: durable queues بـ dedup/priority/rate-limit/concurrency لكل queue | عالية |
| fork من خطوة | لا يوجد | DBOS: `fork_workflow(id, step_n)` — استئناف آلاف الـ workflows الفاشلة من خطوة محددة | متوسطة |
| SQLite كقاعدة durable | JSON files | DBOS `_sys_db_sqlite`: BEGIN IMMEDIATE + busy_timeout — إثبات أن SQLite كافٍ محليًا | الجدوى مثبتة خارجيًا |

**سطح التكامل:** `runtime/durable.py` توسعة أو وحدة جديدة. أثر runtime-operational.

### 4.5 Spec-Driven Development

| البند | aiZee الآن | أفضل نمط خارجي (spec-kit, MIT) | الفجوة |
|---|---|---|---|
| خط المراحل | 4 مراحل + deltas + manifest + scaffold + analysis | specify→plan→tasks بنفس الروح | ✅ aiZee متطور فعلًا |
| الالتزام الدستوري | غير موجود كأثر مستقل | **constitution.md** — مبادئ المشروع تُفحص كبوابة في كل plan | صغيرة-متوسطة |
| علامات عدم اليقين | غير موثقة | `[NEEDS CLARIFICATION]` markers + scan قبل الانتقال | صغيرة عالية القيمة |
| التوازي | غير موسوم | tasks موسومة `[P]` للتنفيذ المتوازي الآمن | صغيرة |
| أتمتة الفروع | لا | ترقيم تلقائي للـ specs + إنشاء branch دلالي | صغيرة |
| قيود القوالب | جزئية | منع HOW المبكر في spec (WHAT/WHY فقط) — قيد في القالب نفسه | صغيرة |

**سطح التكامل:** `runtime/spec/` + `tech-stack/spec-driven-templates/`. أثر development-only في الغالب.

### 4.6 الأمن وسلسلة الإمداد

| البند | aiZee الآن | أفضل نمط خارجي | الفجوة |
|---|---|---|---|
| فحص الكود/الأسرار | security_scanner + injection_detector + mcp_auditor — قوي | — | ✅ قوي |
| فحص CI workflows | supply_chain_guard موجود | zizmor: **~40 audit module** بنمط uniform (template_injection، unpinned_uses، cache_poisoning، impostor_commit...) | تغطية الـ audits |
| اكتشاف مكوّنات الـ agent على الجهاز | جزئي | agent-scan: inventory للـ harnesses/MCP servers/skills + فحص injection فيها — **بتحذير صريح: الفحص نفسه ينفّذ خوادم، لازم sandbox** | نمط الاكتشاف |
| صلابة SQLite تحت الإلغاء | غير موثقة | PyRIT: إنهاء cursors الحية قبل قطع الاتصال، قفل cleanup ضد cancellation متكرر | متوسطة — bug class حقيقي |

### 4.7 الملاحظة (Observability)

| البند | aiZee الآن | أفضل نمط خارجي | الفجوة |
|---|---|---|---|
| audit | append-only log + metrics | — | ✅ أساس سليم |
| نظافة telemetry | غير موثقة كقواعد | e2b: **route templates لا paths في السجلات، لا query strings، حقول credentials موسومة `format: password`، جسم الطلب المرفوض لا يُسجَّل أبدًا** | قواعد صريحة ناقصة |
| semantic conventions للـ LLM | لا يوجد | openinference: namespace موحد (`llm.token_count.prompt`)، span kinds (LLM/AGENT/TOOL/RETRIEVER)، masking per-field، registry YAML آلي | عند إضافة tracing |

### 4.8 الاختبار

| البند | aiZee الآن | أفضل نمط خارجي | الفجوة |
|---|---|---|---|
| البنية | pytest two-tier + eval (chaos/redteam/reliability/release_gate) | — | ✅ قوي |
| إعادة إنتاج الفشل | لا يوجد replay store | hypothesis: **example database — الفشل يُحفظ ويُعاد أولًا في كل تشغيلة** + `@reproduce_failure` blob للمشاركة | متوسطة عالية القيمة |
| تقليص الحالات | لا | hypothesis: shrinking لأصغر حالة فاشلة | متوسطة |
| اختبار stateful | لا | hypothesis: RuleBasedStateMachine — توليد تسلسلات عمليات ومقارنة implementation بـ model | عالية القيمة لـ memory store |
| نتائج جزئية للـ batch | غير موثق | PyRIT: result container يفصل completed/incomplete **مع input_indices لربط كل نتيجة بمدخلها** | صغيرة عملية |

### 4.9 معمارية الـ Agent Runtime وممارسات عرضانية

| النمط | المصدر | القيمة لـ aiZee |
|---|---|---|
| **انضباط additive-only migrations الصارم** — ممنوع DROP/RENAME في SQLite حتى لا ينكسر downgrade | opencode AGENTS.md | aiZee عنده migration واحد فيه `DROP TABLE memory_decay_legacy` — يخالف القاعدة؛ اعتماد السياسة موثقة + منع تكرار |
| search index يعيد بناء نفسه عند فقدان triggers | opencode | self-healing للـ FTS5 triggers في memory |
| **استقلالية التحقق عن التنفيذ** — implementor لا يعدّل مواصفات الـ verifier أبدًا، maintenance في PR منفصل | OpenHands AGENTS.md | مبدأ مباشر لـ eval/ redteam عندنا: من يبني الميزة لا يحرّر معايير نجاحها |
| ARCHITECTURE.md يُحدَّث في نفس PR الذي يغيّر المعمارية | e2b AGENTS.md | قاعدة توثيق حية |
| protocol freeze hard rule + COMPATIBILITY.md + migration guide لكل إصدار | microsandbox | نضج compatibility للـ MCP contract |
| dependency release-age ≥ 7 أيام مع verification من registry timestamps | OpenHands | عندنا supply_chain_guard — يستوعبها كقاعدة |
| conversation event-sourcing + canonical REST/WS contract + typed clients | software-agent-sdk | إن فتحنا agent-server API خارجيًا مستقبلًا |

---

## 5. خطة الـ Adoption المقترحة (للاتفاق — لا تنفيذ قبل الموافقة)

### P0 — إصلاح أمني عاجل (لا adoption بل fix مستوحى)
1. **مطابقة المسارات case-insensitive على Windows** في `guardian.py`/`policy.py`/`blast_radius.py`: normcase + معالجة UNC/extended paths، مستوحاة من تحليل opencode. — *runtime-operational، خطر منخفض، اختبارات Windows-path إلزامية.*

### P1 — قيمة عالية/جهد صغير-متوسط
2. **SQLite resilience:** `busy_timeout=30000` + WAL + BEGIN IMMEDIATE حيث يلزم في `memory/store.py` ووحدات SQLite الأخرى (نمط DBOS/PyRIT). 
3. **Idempotency keys + exactly-once** في `runtime/durable.py` (نمط DBOS).
4. **سياسة additive-only migrations موثقة** + self-healing FTS triggers (نمط opencode) — ومراجعة migration `memory_decay_legacy` كسابقة لا تتكرر.
5. **إضافات spec_engine:** constitution.md كأثر أول، `[NEEDS CLARIFICATION]` scan، `[P]` parallel markers (spec-kit MIT).
6. **قواعد telemetry hygiene من e2b** في `audit.py`/`metrics.py`: لا قيم حساسة في السجلات، route templates، حقول credentials موسومة.
7. **قواعد scoped per-MCP-server** في policy (gemini-cli `mcpName`) + monotonic approval invariant.

### P2 — قيمة عالية/جهد متوسط-كبير
8. **Regex خطّي الزمن** (بديل SafeRegExp — مكتبة `regex` بـ timeout حقيقي أو pyre2) بدل حماية POSIX-only.
9. **Secrets broker** — الأسرار لا تدخل سياق التنفيذ غير الموثوق (microsandbox/gocker patterns) + scoped MCP keys في `aizee_mcp`.
10. **Durable queues + fork-from-step + exception-serialization replay** في durable execution (DBOS).
11. **Interrupt/resume protocol** في checkpointing (langgraph).
12. **Provenance للحقائق في الذاكرة** + `history()` لكل memory item (graphiti/mem0).
13. **Failure-replay database + stateful testing** لـ memory store وredteam (hypothesis patterns — MIT).
14. **توسعة audits على نمط zizmor** في supply_chain_guard لواجهات CI.
15. **Memory benchmark harness** في eval/ (معيار داخلي مستوحى من LoCoMo لا نسخ بياناته).

### P3 — استراتيجي/تقييمي (لا التزام الآن)
16. **microsandbox كأداة تنفيذ غير موثوق اختيارية** على Windows (WHP) — تقييم تجريبي أولًا؛ بديل أخف: تبني انضباط guest-state/reparse-protection فقط.
17. **openinference conventions** عند إضافة distributed tracing.
18. **PDP separation أو derived roles** من cerbos — فقط لو تعقّدت السياسات فعلًا.
19. **protocol contract tests** لـ MCP server (إلهام Argus التصميمي — بلا كود).

### ما لا نأخذه — ولماذا
- **أي كود من tinydroid** (PolyForm Noncommercial) أو **Argus** (AGPL) — أفكار عامة فقط.
- **mem0's LLM-extraction كاستبدال** — استرجاعنا الهجين قوي بالفعل؛ LLM-extraction طبقة اختيارية P2+ وليست أولوية.
- **معمارية e2b الكاملة** — Linux/Firecracker-centric؛ نأخذ مبادئ لا بنية.
- **إعادة بناء الذاكرة على graph stores** — لا مبرر؛ bi-temporal موجود.

---

## 6. سجل الريبوهات والتراخيص

| الريبو | الترخيص | المجال | الحكم |
|---|---|---|---|
| tinydroid | PolyForm Noncommercial ⛔ | Android containers | أفكار فقط — لا نقل |
| gocker | Apache-2.0 ✅ | containers/secrets/RBAC | adoption P1-P2 |
| Argus | AGPL-3.0 ⚠️ | MCP access design | مرجع تصميم فقط |
| microsandbox | Apache-2.0 ✅ | microVM sandboxing | P1 انضباط / P3 تقييم الأداة |
| e2b-runtime | Apache-2.0 ✅ | sandbox infra | مبادئ P1-P2 |
| sandbox-runtime | Apache-2.0 ✅ | sandbox honesty | مرجع فجوات |
| dbos-transact-py | MIT ✅ | durable execution | P1-P2 |
| langgraph | MIT ✅ | checkpointing/agent runtime | P2 |
| mem0 | Apache-2.0 ✅ | memory | P2 انتقائي |
| graphiti | Apache-2.0 ✅ | temporal knowledge graph | P2 provenance |
| cerbos | Apache-2.0 ✅ | authorization PDP | P3 مفاهيم |
| gemini-cli | Apache-2.0 ✅ | policy engine/shell safety | P0-P1-P2 |
| opencode | MIT ✅ | permissions/SQLite discipline | P0-P1 |
| software-agent-sdk | MIT ✅ | agent runtime contract | P3 |
| OpenHands | MIT ✅ | agent canvas/ops practices | P1 ممارسات |
| promptfoo | MIT ✅ | LLM eval/redteam | P2 مرجع eval |
| PyRIT | MIT ✅ | AI redteam | P2 أنماط محددة |
| hypothesis | MPL-2.0 ✅* | property testing | P2 أنماط (*file-level copyleft — أنماط لا كود) |
| zizmor | MIT ✅ | CI supply-chain audits | P2 |
| openinference | Apache-2.0 ✅ | AI observability | P3 |
| agent-scan | Apache-2.0 ✅ | agent component scanning | P2 نمط اكتشاف |
| spec-kit | MIT ✅ | spec-driven dev | P1 |

---

## 7. الخطوة التالية

**المطلوب من المستخدم:** مراجعة خطة P0/P1/P2/P3 — ما نوافق عليه يدخل خطة تطوير `.ai` بالترتيب، وبعد الاتفاق النهائي فقط يُحذف `D:\.ai\temp\repo-scan-2026-12-30` (الريبوهات ~حجم كبير، shallow clones). لا حذف ولا تعديل على aiZee قبل ذلك.
