# مولّد أوراق الرياضيات

Django 5 + Django Ninja (API تحت `/api/`) + Vue 3 (Vite، Pinia، TypeScript) تُحقن عبر django-vite في `templates/spa.html`.
PostgreSQL + Redis. النشر على Railway (`.railway/railway.ts`).

## البنية
- `config/` إعدادات (base/development/production/testing)، `apps/<app>/` كل تطبيق: `models.py` نحيل، `services.py` كتابة،
  `selectors.py` قراءة، `api.py` مسارات Ninja، `tests/`.
- `frontend/src/`: `pages/` (lazy)، `components/`، `stores/` (Pinia)، `api/client.ts` (جلسة + CSRF، لا توكنات في localStorage).
- المهام الخلفية Celery في `apps/<app>/tasks.py` وتُكتب idempotent؛ التفصيل (الوسيط والعامل على Railway وPDF) في `.claude/rules/background-jobs.md`.
- `scripts/` بوابات، `automation/` دفتر البطاقات والمشغّل ومزامنة الدفتر مع GitHub (`sync.py`)، `security/sensitive_paths.json` المسارات الحسّاسة.
- `tools/extraction/` خط استخراج أدلة المعلم (شيفرة واختبارات فقط؛ النصوص والمقاطع خارج المستودع بإعداد `book.yaml` لكل كتاب): انظر `README.md` فيه.

## قواعد
- DDD + Clean Architecture + SOLID. ORM فقط. Skinny Models / Fat Services. idempotent. > 300ms → مهمة خلفية.
- RTL-first بخصائص منطقية. Lazy loading. لا `**`/`###` مبالَغ في الوثائق.
- أمن: جلسات HttpOnly+Secure+SameSite، RBAC، Audit Trail (`apps.core.models.AuditLog`)، لا أسرار في الشيفرة.
- كل تغيير نماذج يرافقه `makemigrations`؛ هجرات expand/contract لا هدم.
- قبل أي دفع: `python scripts/prepush_check.py`.

## ما لا تفعله
- لا `git push` ولا `gh pr merge` ولا `railway` من الجلسة؛ المشغّل والبوابات يفعلان ذلك. الحارس `.claude/hooks/guard_git.py` يحجب كل `git push` (القاعدة `push-any`، عدا `--dry-run`) إلا بإذن المالك الصريح مكتوبًا في `GUARD_GIT_ALLOW='<الإذن وتاريخه>'`، و`.claude/settings.json` يحجب `gh pr merge` و`railway` في Bash وPowerShell (`tests/test_guard_git.py`).
- الدمج بعد اعتماد المالك وحده: حين يقول «اعتمد N» وتخضرّ الفحوص يُكتب سطر الاعتماد، ثم `python scripts/merge_gate.py N --repo <المستودع> --enable` يفعّل الدمج التلقائي وGitHub يدمج؛ وإن كان الطلب أخضر كله فلا ينتظر GitHub شيئًا (حالة CLEAN، وعندها يرفض الدمج التلقائي) دمجته البوابة نفسها مربوطًا بالرأس الذي فحصته. ما ترفضه البوابة (مسارات محظورة، فحص فاشل) يبقى دمجًا يدويًا للمالك، ولا التفاف عليها.
- لا تعديل على `.github/`، `scripts/*gate*`, `security/`, lockfiles, `Dockerfile`, `.railway/` داخل بطاقة عادية. الحرّاس أنفسهم (`merge_gate.ALWAYS_FORBIDDEN`: ومنها `.claude/hooks/` و`automation/*.py` وسكربتات الفحص) لا يدفعها المشغّل ولا تُدمج آليًا.

## نطاق المحتوى
- المسائل تُولَّد أصليًا في `apps/papers/domain/generators.py`، ولا يدخل هنا نص من كتاب Savvas أو من الاختبارات أو الخطة الفصلية.
- كل مولّد جديد يحتاج نوع فحص عددي مستقل في `apps/papers/tests/test_generators.py`.
- تفصيل المولّدات ومصدر الجزء وأرقام الكتاب والمقررات وجداول المواصفات والفهرس المشتق ومقاطع العروض في `.claude/rules/content-scope.md` (يُحمَّل عند لمس `apps/papers` و`knowledge` و`curriculum` و`planning` و`assets` و`tools/extraction`).
- خطة توحيد المناهج (المقرر والمحمِّل الواحد والأصول وخط الاستخراج) بمراحلها وشروط انتهائها: `docs/curriculum_platform_plan.md`.
- الاختبارات بلا Postgres محلي: `DATABASE_URL=sqlite:///test.db python -m pytest --create-db`.

## الدخول والصلاحيات
- كل مسارات `apps/papers/api.py` خلف `TeacherAuth`: جلسة (401 دونها) وصلاحية `curriculum.generate_paper` (403 دونها).
- المعلم = عضو مجموعة `teachers`: `python manage.py create_teacher <اسم>` (idempotent). المشرف العام يملك الصلاحية ضمنًا.
- الدخول `POST /api/auth/login` يفحص CSRF صراحة ويبدّل الجلسة ويُسجَّل في AuditLog؛ axes يقفل بعد 5 محاولات.
- بيانات الطالب الفردية (قرار المالك 2026-11-25) في `planning.SectionStudent` و`ItemResult` وحدهما: رقم قيد واسم أول واسم عائلة، ونوع الخطأ يُشتق من بنك البنود لا من العميل. `/api/v1/results/<مقرر>/<درس>` للمعلم في شعبه فقط (403 لغيرها)، وسجل التدقيق أعداد بلا أسماء ولا أرقام قيد. الإدخال من `ResultsEntryPage.vue` (`/results/entry`) ببنود بطاقات الخروج (الصف يحفظ اسم صيغة بنده `ItemResult.variant`، يشتقه الخادم من `period_items` عند أول إدخال ويبقى عليه عند التعديل؛ الفارغ الصيغة الأولى القديمة) من `GET /api/v1/results/<مقرر>/<درس>/items` (المثال والبذرة من `check_items.period_items` نفسه الذي يبني العرض، بلا كشف الصحيح)، والأسماء في ذاكرة الصفحة وحدها. ملف الحزمة العلاجية في تخزين الأصول يحمل اسم كل طالب ورقم قيده في ترويسة ورقته ومفتاحها (لا في اسم الملف ولا السجل)، ملف واحد للشعبة في الدرس ويُحذف مع النتائج. تُطلب من لوحة سوء الفهم (`/api/v1/remedial-packs/<مقرر>/<درس>`، متجر `remedial.ts`) لشعب المعلم وحده وتُنزَّل من التطبيق؛ خارج التطوير والاختبار بلا وسيط Redis (أو بتنفيذ فوري) يعيد الطلب 503 والزر معطّل. الاحتفاظ حتى نهاية العام: `python manage.py purge_student_results` (idempotent، `--dry-run`). والصف يحفظ مستوى بنده `ItemResult.level` (K/A/R من المولّد، يشتقه الخادم كالصحة؛ القديم يملؤه `python manage.py fill_result_levels`، idempotent، `--dry-run`)، ومنه خريطة الجاهزية `selectors.readiness_map(<المعلم>, <جدول المواصفات>)`: خانة × شعبة من شعب المعلم التي لها نتيجة في مقرر الجدول (`course_sections`) بدرس الخانة ومستواها، والخانة بلا نتيجة «لم تُقَس» (`apps/planning/domain/readiness.py`). وخطة المراجعة `selectors.review_plan(<المعلم>, <الجدول>, <الشعبة>, <اليوم>)` (`domain/review_plan.py`، قرار المالك 2026-12-05): آخر N أيام تدريس قبل الاختبار من التقويم بلا إغلاق ولا يوم فاقد (N افتراضًا حصص مراجعة نطاقه في الخطة الفصلية)، ووقتها دقائق لكل درس بوزن درجة خاناته × ضعف الشعبة بأكبر الباقي، والخانة التي لم تُقَس بمتوسط ضعف الشعبة. وصفحة الجاهزية `ReadinessPage.vue` (`/readiness`، متجر `readiness.ts`، M4.3) من `GET /api/v1/readiness` (الجداول بجاهزيتها للتوليد) و`/readiness/<جدول>` (الخريطة) و`/readiness/<جدول>/review?section=&periods=` (خطة المراجعة من اليوم بتوقيت الخادم، 403 لشعبة ليست للمعلم)، وكل قراءة في سجل التدقيق أعداد بلا أسماء؛ وفئة الخانة بعتبتي `feedback.mastery_level` من الخادم، والاختبار التجريبي من `/papers/exam` نفسه للجدول الجاهز وحده، وطلب ملفه من `pdf.paperRequest` المشترك مع صفحة التوليد. والتهيئة المتكيّفة `selectors.adaptive_warmup(<المعلم>, <المقرر>, <الدرس>, <الحصة>, <الشعبة>)` (`domain/adaptive_prep.py`، M5.1، قرار المالك 2026-12-05): نتائج الشعبة في أمثلة حصص الدرس قبل الحصة (ولأول حصة الدرس السابق)، والمثال الضعيف دون عتبة الإتقان، فالسؤال الأول للأضعف والثاني لثانيها إن كان ضعيفًا وإلا الاسترجاع الافتراضي (والموضع الذي سؤاله الافتراضي سؤال المثال نفسه بصيغته يبقى، `covered`)، بصيغة فيها نوع الخطأ الأشيع وبأعداد لم يرها الطلاب، حتميًا ببذرة الحصة والشعبة؛ أعداد بلا أسماء ولا يغيّر `period_items`. واعتماده (M5.2 أ) قرار واحد نهائي لكل معلم وشعبة ودرس وحصة في `planning.WarmupDecision` (المعتمد لقطة أهدافه، والمرفوض يغلق الحصة للشعبة) من `GET`/`POST /api/v1/preps/<مقرر>/<درس>/<k>/warmup` (`?section=`؛ 409 لعكسه أو لاعتماد بلا اقتراح أو ببصمة `digest` تغيّر اقتراحها بعد عرضه، و403 لشعبة ليست للمعلم، ويحذفه `purge_student_results` مع نتائج سنته)، والمعتمد يدخل عرض الشعبة (`section` في `decks/` بمفتاح لاحقته `-w`، و`DeckBuild.section`) وWord (`.../word?section=`) وباقة الحصة (`.../package?section=`، مجلدها بمكوّن من بصمة الأهداف المعتمدة، `package_build.scope_of`) من `adaptive_prep.effective_warmup` وحده، وبلا شعبة أو بلا اعتماد كما كان بالمفتاح نفسه. ويختار المعلم الشعبة (M5.2 ب) في صفحة التحضير لـ Word والباقة ولوحة `WarmupPanel.vue` (متجر `warmup.ts`: الاقتراح بأعداده واعتماده أو رفضه كله بضغطة، و409 برسالته ثم إعادة القراءة)، وفي صفحة العروض.
- `TRUSTED_PROXY_COUNT` (الإنتاج 1 لـ Railway) يحدد عنوان العميل الحقيقي للقفل؛ لا تجعله صفرًا خلف وكيل.
- حزمة المعلم البديل (M6.1، قرار المالك 2026-12-05) `apps/planning/cover_pack.py`: ملف مضغوط واحد لحصة المعلم فيه صفحة سير الحصة Word (`domain/run_sheet.py` و`run_sheet_word.py`: الهدفان والمراحل بدقائقها وما يُفعل وما يوزَّع ومتى) والعرض إن بُني والورقة الصفية وبطاقة الخروج ومفتاحهما PDF من لقطة باقة الحصة نفسها، ولحصة غير الدرس أوراقها. مفتاحه مشتق من مدخلاته (بصمة الباقة وصفحة السير والمعلم والحصة) فإعادة الطلب تعيد الملف نفسه، ومؤشر الحصة قائمة مفاتيحها يُسجَّل فيها المفتاح قبل كتابة ملفه ويُحذف ما سوى الحالي بعدها. وما يذكره سير الحصة باسمه وليس في الحزمة (اختبار الدرس في آخر حصة الدرس) سطر «ليس في الحزمة» في الصفحة والفهرس، وخطأ التخزين العابر في العرض يُفشل بناء الحزمة والباقة فلا يُحفظ ملف بلا عرض جاهزًا، و«لا ملف بالمفتاح» (`StorageNotFoundError`) سبب دائم يبقى ملاحظة في الفهرس. `/api/v1/preps/<مقرر>/<درس>/<حصة>/cover-pack` (حالة وطلب وتنزيل) للمعلم بنسخته من التحضير، و503 بلا وسيط كالباقة، والتدقيق `cover.*` أعداد وزمن البناء. البناء والقفل والحالة من `package_build` نفسه. ومع `?section=` (M6.2، قرار المالك 2026-12-05) نطاقها من `package_build.scope_of` كالباقة: لشعبة اعتمد تهيئتها عرضها وسير حصتها بتهيئتها المعتمدة ومجلدها ببصمة أهدافها، وبلا شعبة أو بلا اعتماد كما كانت، و403 لشعبة ليست للمعلم (`cover.denied`). لوحتها `CoverPackPanel.vue` (متجر `coverPack.ts`) مستقلة تحت باقة الحصة في صفحة التحضير، واللوحتان والمتجران من `PeriodFilePanel.vue` و`stores/periodFile.ts` بحالة مستقلة لكل متجر.
- رمز الورقة (M7.1 أ، قرار المالك 2026-12-05) `apps/papers/sheet_code.py`: وصفة الورقة (النوع والمقرر والدرس والحصة والمثال والبذرة ورقم صف `SectionStudent` الداخلي وبصمة المولّد واسم الصيغة) بلا اسم ولا رقم قيد، موقَّعة بـ `signing.Signer` بملح خاص بلا ختم زمني ومقصوصة إلى 22 محرفًا، وQR من segno وتحته نصه نفسه. بطاقات الخروج بأسماء الشعبة (`apps/planning/exit_cards.py`): بطاقة لكل طالب من قائمة شعبة المعلم ببند خروج الباقة ورمزه في PDF (`SheetCode.vue` في `LessonPackageSheets.vue`) وWord (`apps/papers/word/exit_cards.py`)، من `POST /api/v1/preps/<مقرر>/<درس>/<k>/exit-cards` (`{section, format}`؛ 403 لشعبة ليست له و503 بلا وسيط) مهمة ملف يبنيها العامل (`pdf.register_job` ثم `complete_job`) وتُستطلع بمسارات `/pdf` نفسها؛ الأسماء في الكاش مدة المهمة وحدها لا في لقطة ولا تخزين ولا سجل. `selectors.read_sheet_code(<المعلم>, <الرمز>)` يرفض رمز طالب معلم آخر كالمختلق. اللوحة `ExitCardsPanel.vue` في صفحة التحضير مع الشعبة. الورقة العلاجية والاختبار القصير والتجريبي (M7.1 ب) تضيف أنواعها إلى `KIND_CODES`.

## الهوية البصرية
- هوية «أوراق» من أداة سِمة: ملفاتها المولَّدة لا تُعدَّل يدويًا. الألوان والخطوط من `frontend/src/styles/tokens.css` وحده، والتباين 4.5:1 للنص و3:1 للحدود في الوضعين (`designTokens.test.ts` و`contrast.test.ts`).
- الورقة بألوان الهوية النهارية وخطها في الشاشة والطباعة وPDF وWord. التفصيل (التذييل والسمة والخطوط والمعاينة المطابقة والتقليب والحارس البصري وقالب المدرسة) في `.claude/rules/brand-ui.md` (يُحمَّل عند لمس `frontend` و`brand` و`templates` و`apps/papers/word`).

## أوامر
```bash
python manage.py runserver            # 8000
npm --prefix frontend run dev          # 5173 (HMR عبر django-vite)
python scripts/prepush_check.py --frontend
python automation/ledger.py list
.venv\Scripts\pythonw.exe scripts\board.py --open   # لوحة البطاقات الحية (محلية، للقراءة)
```
