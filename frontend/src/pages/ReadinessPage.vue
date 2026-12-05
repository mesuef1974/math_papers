<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import EmptyState from "@/components/EmptyState.vue";
import { useAuthStore } from "@/stores/auth";
import { useCoursesStore } from "@/stores/courses";
import { LEVEL_NAMES } from "@/stores/papers";
import { paperRequest, usePdfStore } from "@/stores/pdf";
import { usePrintStore } from "@/stores/print";
import {
  BAND_NAMES,
  MAX_REVIEW_PERIODS,
  readingText,
  useReadinessStore,
  type ReadinessBlueprint,
  type ReadinessCell,
  type Reading,
} from "@/stores/readiness";
import { dayLabel } from "@/utils/duration";

// صفحة الجاهزية (M4.3، قرار المالك 2026-12-05): خريطة خانات جدول المواصفات × شعب المعلم، وخطة مراجعة شعبة يختارها
// بعدد حصص يحدده، وتنزيل اختبار تجريبي بأوزان الجدول ومستوياته (PDF وWord) من الصفحة نفسها.
const auth = useAuthStore();
const courses = useCoursesStore();
const store = useReadinessStore();
const print = usePrintStore();
const pdf = usePdfStore();
const blueprint = ref("");
const section = ref("");
const periods = ref<number | "">(""); // الفارغ: حصص مراجعة النطاق في الخطة الفصلية
const downloading = ref(false); // حالة ملف الخادم تُعرض هنا لما طُلب من هذه الصفحة وحده

onMounted(async () => {
  if (!auth.canGenerate) return;
  void store.loadMap(""); // لا تبقى خريطة زيارة سابقة
  await Promise.all([
    courses.courses.length ? Promise.resolve() : courses.load(),
    store.loadBlueprints(),
    print.load(), // ترويسة المعلم في ملف الاختبار
  ]);
  const ofCourse = store.blueprints.find((row) => row.course === courses.selected && row.ready);
  blueprint.value = ofCourse?.slug ?? store.blueprints.find((row) => row.ready)?.slug ?? store.blueprints[0]?.slug ?? "";
});

watch(blueprint, (slug) => {
  section.value = "";
  downloading.value = false;
  void store.loadMap(slug);
});
watch(
  () => store.map,
  (map) => {
    if (map?.sections.length === 1) section.value = map.sections[0];
  },
);
watch([section, periods], () => store.clearPlan());
onBeforeUnmount(() => store.clearExam());

// الجداول مجمَّعة بمقررها بترتيب ورودها
const groups = computed(() => {
  const titles = new Map(courses.courses.map((course) => [course.slug, course.title]));
  const out = new Map<string, ReadinessBlueprint[]>();
  for (const row of store.blueprints) out.set(row.course, [...(out.get(row.course) ?? []), row]);
  return [...out].map(([course, rows]) => ({ course, title: titles.get(course) ?? course, rows }));
});
const selected = computed(() => store.blueprints.find((row) => row.slug === blueprint.value) ?? null);
const map = computed(() => (store.map?.blueprint === blueprint.value ? store.map : null));
// الفرع يُذكر حين يكون للسؤال أكثر من خانة
const branched = computed(() => {
  const counts = new Map<number, number>();
  for (const cell of map.value?.cells ?? []) counts.set(cell.question, (counts.get(cell.question) ?? 0) + 1);
  return new Set([...counts].filter(([, n]) => n > 1).map(([q]) => q));
});
const periodsInvalid = computed(
  () => periods.value !== "" && (!Number.isInteger(periods.value) || periods.value < 0 || periods.value > MAX_REVIEW_PERIODS),
);

function cellLabel(cell: ReadinessCell): string {
  return branched.value.has(cell.question) ? `${cell.question} (فرع ${cell.position})` : String(cell.question);
}
function levelLabel(cell: ReadinessCell): string {
  return cell.level ? LEVEL_NAMES[cell.level] : "كل المستويات";
}
function readingClass(reading: Reading): string {
  return reading.band ? `band-${reading.band.replace("_", "-")}` : "unmeasured";
}

function loadPlan() {
  if (!blueprint.value || !section.value || periodsInvalid.value) return;
  void store.loadPlan(blueprint.value, section.value, periods.value === "" ? null : periods.value);
}

async function download(format: "pdf" | "docx") {
  const row = selected.value;
  if (!row?.ready || pdf.busy || store.examLoading) return;
  downloading.value = true;
  const exam = await store.ensureExam(row.slug);
  if (exam) await pdf.download(paperRequest([exam], print), undefined, format);
}
function anotherForm() {
  store.clearExam();
  downloading.value = false;
}
</script>

<template>
  <header class="page-head">
    <span class="eyebrow">قبل الاختبار</span>
    <h1>جاهزية الشعب للاختبار</h1>
    <p class="lead">
      اختر جدول المواصفات، فترى لكل خانة فيه نسبة إجابات كل شعبة من شعبك في بنود درسها ومستواها، ثم اطلب خطة
      مراجعة لشعبة، ونزّل اختبارًا تجريبيًا بأوزان الجدول ومستوياته.
    </p>
  </header>

  <p v-if="!auth.canGenerate" class="alert alert-error" role="alert">حسابك لا يملك صلاحية توليد الأوراق.</p>
  <div v-else class="panel" :aria-busy="store.mapLoading">
    <p v-if="store.error || courses.error" class="alert alert-error" role="alert">
      {{ store.error || courses.error }}
    </p>
    <EmptyState v-if="store.blueprintsLoaded && !store.blueprints.length">لا جداول مواصفات بعد.</EmptyState>
    <template v-else-if="store.blueprintsLoaded">
      <form class="form" @submit.prevent>
        <label class="field">
          <span>جدول المواصفات</span>
          <select v-model="blueprint" class="input" name="blueprint" required>
            <option value="" disabled>اختر الجدول</option>
            <optgroup v-for="group in groups" :key="group.course" :label="group.title">
              <option v-for="row in group.rows" :key="row.slug" :value="row.slug">
                {{ row.title }}{{ row.ready ? "" : " (للقياس وحده)" }}
              </option>
            </optgroup>
          </select>
        </label>
      </form>

      <section v-if="selected" class="block" aria-labelledby="exam-title">
        <h2 id="exam-title">الاختبار التجريبي</h2>
        <p v-if="!selected.ready" class="alert alert-info" role="status" data-test="not-ready">
          لم تكتمل مولّدات دروس هذا الجدول بعد: خريطته للقياس، وتنزيل اختباره متاح حين يكتمل.
        </p>
        <div class="actions">
          <label class="check"><input v-model="print.showKey" type="checkbox" name="show-key" /> مع مفتاح الحل</label>
          <button
            type="button"
            class="btn"
            data-test="download-pdf"
            :disabled="!selected.ready || pdf.busy || store.examLoading"
            @click="download('pdf')"
          >
            نزّل PDF
          </button>
          <button
            type="button"
            class="btn btn-secondary"
            data-test="download-docx"
            :disabled="!selected.ready || pdf.busy || store.examLoading"
            @click="download('docx')"
          >
            نزّل Word
          </button>
        </div>
        <p v-if="store.examLoading" class="hint" role="status">يُولَّد الاختبار…</p>
        <p v-else-if="store.exam" class="hint" data-test="exam">
          النموذج رقم <bdi>{{ store.exam.seed }}</bdi> بأوزان الجدول ومستوياته ({{ store.exam.total_marks }} درجة):
          الملفان منه حتى تطلب نموذجًا آخر.
          <button type="button" class="btn btn-secondary btn-small" @click="anotherForm">نموذج آخر</button>
        </p>
        <p v-if="store.examError" class="alert alert-error" role="alert" data-test="exam-error">
          {{ store.examError }}
        </p>
        <template v-else-if="downloading">
          <p v-if="pdf.error" class="alert alert-error" role="alert">{{ pdf.error }}</p>
          <p v-else-if="pdf.statusText" class="hint" role="status">{{ pdf.statusText }}</p>
        </template>
      </section>

      <p v-if="store.mapLoading" class="hint" role="status">تُحمَّل الخريطة…</p>
      <template v-else-if="map">
        <EmptyState v-if="!map.sections.length" class="empty" data-test="no-sections">
          لا نتائج لشعبك في دروس مقرر هذا الجدول بعد: تظهر الخريطة بعد
          <RouterLink to="/results/entry">إدخال نتائج الطلاب</RouterLink>
          في بنود الدروس.
        </EmptyState>
        <template v-else>
          <section class="block" aria-labelledby="map-title">
            <h2 id="map-title">خريطة الجاهزية</h2>
            <p class="legend">
              <span class="reading band-mastered">{{ BAND_NAMES.mastered }}</span>
              <span class="reading band-developing">{{ BAND_NAMES.developing }}</span>
              <span class="reading band-not-yet">{{ BAND_NAMES.not_yet }}</span>
              <span class="reading unmeasured">لم تُقَس: لا نتيجة في بنود درس الخانة ومستواها</span>
            </p>
            <div class="table-scroll">
              <table data-test="map">
                <thead>
                  <tr>
                    <th scope="col">السؤال</th>
                    <th scope="col">الدرس</th>
                    <th scope="col">النوع</th>
                    <th scope="col">الدرجة</th>
                    <th scope="col">المستوى</th>
                    <th v-for="s in map.sections" :key="s" scope="col">
                      <bdi>{{ s }}</bdi>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="cell in map.cells" :key="`${cell.question}-${cell.position}`">
                    <th scope="row">{{ cellLabel(cell) }}</th>
                    <td><bdi>{{ cell.lesson }}</bdi></td>
                    <td>{{ cell.kind === "mcq" ? "موضوعي" : "مقالي" }}</td>
                    <td>{{ cell.marks }}</td>
                    <td>{{ levelLabel(cell) }}</td>
                    <td
                      v-for="s in map.sections"
                      :key="s"
                      :class="readingClass(cell.sections[s])"
                      :data-section="s"
                    >
                      <span class="rate">{{ readingText(cell.sections[s]) }}</span>
                      <span v-if="cell.sections[s].band" class="band">{{ BAND_NAMES[cell.sections[s].band!] }}</span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>

          <section class="block" aria-labelledby="plan-title">
            <h2 id="plan-title">خطة المراجعة</h2>
            <p class="hint">
              آخر أيام التدريس قبل الاختبار من التقويم، ودقائقها لكل درس بوزن درجة خاناته وضعف الشعبة فيها.
            </p>
            <form class="form" @submit.prevent="loadPlan">
              <label class="field">
                <span>الشعبة</span>
                <select v-model="section" class="input" name="section" required>
                  <option value="" disabled>اختر الشعبة</option>
                  <option v-for="s in map.sections" :key="s" :value="s">{{ s }}</option>
                </select>
              </label>
              <label class="field">
                <span>عدد حصص المراجعة</span>
                <input
                  v-model="periods"
                  class="input"
                  type="number"
                  name="periods"
                  min="0"
                  :max="MAX_REVIEW_PERIODS"
                  step="1"
                  inputmode="numeric"
                  placeholder="من الخطة الفصلية"
                  :aria-invalid="periodsInvalid"
                />
              </label>
              <button type="submit" class="btn" :disabled="!section || periodsInvalid || store.planLoading">
                اعرض الخطة
              </button>
            </form>
            <p v-if="periodsInvalid" class="alert alert-error" role="alert">
              عدد الحصص عدد صحيح من 0 إلى {{ MAX_REVIEW_PERIODS }}.
            </p>
            <p v-if="store.planLoading" class="hint" role="status">تُحسب الخطة…</p>
            <p v-else-if="store.planError" class="alert alert-error" role="alert">{{ store.planError }}</p>
            <div v-else-if="store.plan" class="plan" data-test="plan">
              <dl class="summary">
                <div class="stat">
                  <dt>الحصص المطلوبة</dt>
                  <dd data-test="requested">{{ store.plan.requested }}</dd>
                </div>
                <div class="stat">
                  <dt>المتاح منها في التقويم</dt>
                  <dd data-test="available">{{ store.plan.periods.length }}</dd>
                </div>
                <div v-if="store.plan.exam_before" class="stat">
                  <dt>الحصص قبل</dt>
                  <dd><bdi>{{ dayLabel(store.plan.exam_before) }}</bdi></dd>
                </div>
              </dl>
              <p v-if="store.plan.reason" class="alert alert-info" role="status" data-test="reason">
                {{ store.plan.reason }}
              </p>
              <p v-else-if="store.plan.shortfall" class="alert alert-info" role="status" data-test="shortfall">
                لم يتسع التقويم قبل الاختبار إلا لـ{{ store.plan.periods.length }} من {{ store.plan.requested }} حصة.
              </p>
              <div v-if="store.plan.periods.length" class="table-scroll">
                <table data-test="periods">
                  <caption>الحصص بأيامها</caption>
                  <thead>
                    <tr>
                      <th scope="col">اليوم</th>
                      <th scope="col">الدروس ودقائقها</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="p in store.plan.periods" :key="p.date">
                      <th scope="row"><bdi>{{ dayLabel(p.date) }}</bdi></th>
                      <td>
                        <span v-for="b in p.blocks" :key="b.lesson" class="block-item">
                          الدرس <bdi>{{ b.lesson }}</bdi>: {{ b.minutes }} دقيقة
                        </span>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <div v-if="store.plan.lessons.some((l) => l.minutes)" class="table-scroll">
                <table data-test="lessons">
                  <caption>وقت كل درس في المراجعة</caption>
                  <thead>
                    <tr>
                      <th scope="col">الدرس</th>
                      <th scope="col">الدقائق</th>
                      <th scope="col">القياس</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="l in store.plan.lessons.filter((row) => row.minutes)" :key="l.lesson">
                      <th scope="row"><bdi>{{ l.lesson }}</bdi></th>
                      <td>{{ l.minutes }}</td>
                      <td>{{ l.measured ? "مقيس في الشعبة" : "لم تُقَس: بمتوسط ضعف الشعبة" }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </section>
        </template>
      </template>
    </template>
  </div>
</template>

<style scoped>
.form {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-3);
  align-items: end;
}
.form .field {
  flex: 1 1 200px;
}
.hint {
  margin-block: var(--space-3) 0;
  color: var(--color-ink-soft);
}
.empty {
  margin-block-start: var(--space-4);
}
.block {
  margin-block-start: var(--space-5);
}
.block h2 {
  margin: 0 0 var(--space-2);
  font-size: var(--text-md);
  font-weight: var(--weight-bold);
}
.block > .alert {
  margin-block: var(--space-2);
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-3);
  align-items: center;
}
.legend {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  margin: 0;
  font-size: var(--text-sm);
}
.legend .reading {
  padding-inline: var(--space-2);
  border-radius: var(--radius-sm);
}
table {
  inline-size: 100%;
  border-collapse: collapse;
  font-size: var(--text-sm);
  margin-block-start: var(--space-3);
}
caption {
  text-align: start;
  font-weight: var(--weight-bold);
  padding-block-end: var(--space-2);
}
th,
td {
  border: 1px solid var(--color-line);
  padding: var(--space-2);
  text-align: center;
  vertical-align: middle;
}
thead th {
  background: var(--color-brand-soft);
  color: var(--color-brand-strong);
  font-weight: var(--weight-bold);
  white-space: nowrap;
}
.rate,
.band,
.block-item {
  display: block;
  white-space: nowrap;
}
.band {
  font-size: var(--text-xs);
}
/* النطاق نصًّا في الخلية دائمًا، واللون تابع له لا بديل عنه */
.band-mastered {
  color: var(--color-success);
  background: var(--color-success-soft);
}
.band-developing {
  color: var(--color-info);
  background: var(--color-info-soft);
}
.band-not-yet {
  color: var(--color-danger);
  background: var(--color-danger-soft);
}
.unmeasured {
  color: var(--color-ink-soft);
  background: var(--color-surface-sunken);
}
.summary {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-3);
  margin-block: var(--space-4) var(--space-3);
}
.stat {
  flex: 1 1 140px;
  padding: var(--space-3) var(--space-4);
  border: var(--border);
  border-radius: var(--radius-sm);
  background: var(--color-surface-sunken);
}
.stat dt {
  font-size: var(--text-sm);
  color: var(--color-ink-soft);
}
.stat dd {
  margin: 0;
  font-size: var(--text-xl);
  font-weight: var(--weight-heading);
  color: var(--color-ink);
}
</style>
