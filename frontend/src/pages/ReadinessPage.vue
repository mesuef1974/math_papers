<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import EmptyState from "@/components/EmptyState.vue";
import { useAuthStore } from "@/stores/auth";
import { LEVEL_NAMES, type Level } from "@/stores/papers";
import { paperRequest, usePdfStore } from "@/stores/pdf";
import { usePrintStore } from "@/stores/print";
import {
  MASTERY_NAMES,
  useReadinessStore,
  type Mastery,
  type ReadinessBlueprint,
  type ReadinessCell,
  type Reading,
} from "@/stores/readiness";
import { paperRoute } from "@/utils/paperLink";

// صفحة الجاهزية (M4.3): المعلم يختار جدول مواصفات فيرى لكل خانة فيه نسبة الصحيح في كل شعبة من شعبه، ويحسب خطة
// مراجعة شعبة قبل الاختبار، وينزّل اختبارًا تجريبيًا بأوزان الجدول ومستوياته من الصفحة نفسها.
const auth = useAuthStore();
const store = useReadinessStore();
const pdf = usePdfStore();
const print = usePrintStore();
const blueprint = ref("");
const section = ref("");
const periodsText = ref("");

onMounted(async () => {
  if (!auth.canGenerate) return;
  await store.loadBlueprints();
  if (store.blueprints.length === 1) blueprint.value = store.blueprints[0].slug;
});

watch(blueprint, async (slug) => {
  section.value = "";
  await store.select(slug);
  if (store.map?.sections.length === 1) section.value = store.map.sections[0];
});

const periods = computed(() => {
  const text = periodsText.value.trim();
  return /^\d+$/.test(text) ? Number(text) : null;
});
const periodsInvalid = computed(() => periodsText.value.trim() !== "" && periods.value === null);
watch([section, periods], ([s, p]) => {
  if (s && !periodsInvalid.value) void store.loadPlan(s, p);
});

const chosen = computed<ReadinessBlueprint | undefined>(() =>
  store.blueprints.find((b) => b.slug === blueprint.value),
);
const groups = computed(() => {
  const byCourse = new Map<string, { title: string; items: ReadinessBlueprint[] }>();
  for (const b of store.blueprints) {
    const group = byCourse.get(b.course) ?? { title: b.course_title, items: [] };
    group.items.push(b);
    byCourse.set(b.course, group);
  }
  return [...byCourse.values()];
});
const map = computed(() => store.map);
const titleOf = (lesson: string) => map.value?.lesson_titles[lesson] ?? "";
// السؤال ذو الفروع يُعرض كل فرع برقمه: «11، فرع 2»
const partCounts = computed(() => {
  const counts = new Map<number, number>();
  for (const c of map.value?.cells ?? []) counts.set(c.question, (counts.get(c.question) ?? 0) + 1);
  return counts;
});
const questionLabel = (cell: ReadinessCell) =>
  (partCounts.value.get(cell.question) ?? 0) > 1 ? `${cell.question}، فرع ${cell.position}` : `${cell.question}`;
const levelName = (level: string | null) => (level ? LEVEL_NAMES[level as Level] ?? level : "كل المستويات");
const percent = (rate: number) => `${Math.round(rate * 100)}%`;
const masteryClass = (reading: Reading) => `m-${reading.mastery ?? "none"}`;
const legend = Object.entries(MASTERY_NAMES) as [Mastery, string][];
const dayLabel = (iso: string) =>
  new Date(`${iso}T12:00:00`).toLocaleDateString("ar-u-nu-latn", {
    weekday: "long",
    day: "numeric",
    month: "long",
  });

// الاختبار التجريبي: يُولَّد مرة للجدول، فملف PDF وملف Word من النموذج نفسه، و«نموذج آخر» ببذرة جديدة.
// متجر الملفات مشترك مع صفحة التوليد: حالته وخطؤه يظهران هنا لتنزيل طلبته هذه الصفحة لهذا الجدول وحده.
const examBusy = computed(() => store.examLoading || pdf.busy);
const downloadedHere = ref(false);
watch(blueprint, () => (downloadedHere.value = false));
async function downloadExam(format: "pdf" | "docx") {
  await print.load();
  const paper = await store.mockExam();
  if (!paper) return;
  downloadedHere.value = true;
  void pdf.download(paperRequest([paper], print), undefined, format);
}
const fileError = computed(() => (downloadedHere.value ? pdf.error : ""));
const fileStatus = computed(() =>
  downloadedHere.value && (pdf.busy || pdf.status === "done") ? pdf.statusText : "",
);
const generatorLink = computed(() =>
  chosen.value
    ? paperRoute(chosen.value.course, {
        kind: "exam",
        label: "",
        lessons: [],
        level: "",
        blueprint: chosen.value.slug,
      })
    : null,
);
</script>

<template>
  <header class="page-head">
    <span class="eyebrow">الجاهزية للاختبار</span>
    <h1>صفحة الجاهزية</h1>
    <p class="lead">
      اختر جدول مواصفات الاختبار، فترى لكل خانة فيه نسبة الإجابات الصحيحة في كل
      شعبة من شعبك من نتائج بطاقات الخروج بدرس الخانة ومستواها، ثم احسب خطة
      مراجعة الشعبة ونزّل اختبارًا تجريبيًا مطابقًا للجدول.
    </p>
  </header>

  <p v-if="!auth.canGenerate" class="alert alert-error" role="alert">
    حسابك لا يملك صلاحية توليد الأوراق.
  </p>
  <div v-else class="panel" :aria-busy="store.loading">
    <p v-if="store.error" class="alert alert-error" role="alert">{{ store.error }}</p>
    <EmptyState v-if="store.listLoaded && !store.blueprints.length && !store.error">
      لا جداول مواصفات محمَّلة بعد.
    </EmptyState>
    <form v-else-if="store.listLoaded" class="form" @submit.prevent>
      <label class="field">
        <span>جدول المواصفات</span>
        <select v-model="blueprint" class="input" name="blueprint" required>
          <option value="" disabled>اختر الجدول</option>
          <optgroup v-for="g in groups" :key="g.title" :label="g.title">
            <option v-for="b in g.items" :key="b.slug" :value="b.slug">
              {{ b.title }} ({{ b.assessment_label }}، {{ b.total_marks }} درجة)
            </option>
          </optgroup>
        </select>
      </label>
    </form>

    <p v-if="store.loading" class="hint" role="status">تُحمَّل الخريطة…</p>
    <template v-else-if="map && chosen">
      <section class="block" aria-labelledby="map-title">
        <h2 id="map-title">خريطة الجاهزية</h2>
        <EmptyState v-if="!map.sections.length" class="empty" data-test="no-sections">
          لا نتائج لشعبك في مقرر هذا الجدول بعد: تظهر الشعبة هنا بعد إدخال نتائج
          طلابها في بنود درس من دروسه.
          <RouterLink to="/results/entry">أدخل نتائج الطلاب</RouterLink>
        </EmptyState>
        <template v-else>
          <ul class="legend" aria-label="دلالة الألوان">
            <li v-for="[key, label] in legend" :key="key" :class="`m-${key}`">{{ label }}</li>
            <li class="m-none">لم تُقَس</li>
          </ul>
          <div class="table-scroll">
            <table class="grid" data-test="map">
              <thead>
                <tr>
                  <th scope="col">السؤال</th>
                  <th scope="col">الدرس</th>
                  <th scope="col">النوع</th>
                  <th scope="col">المستوى</th>
                  <th scope="col">الدرجة</th>
                  <th v-for="s in map.sections" :key="s" scope="col">الشعبة {{ s }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="cell in map.cells" :key="`${cell.question}-${cell.position}`">
                  <th scope="row">{{ questionLabel(cell) }}</th>
                  <td class="lesson-cell">
                    <span class="lesson">{{ cell.lesson }}</span>
                    <span class="lesson-title">{{ titleOf(cell.lesson) }}</span>
                  </td>
                  <td>{{ cell.kind_label }}</td>
                  <td>
                    <span v-if="cell.level" :class="`badge badge-${cell.level.toLowerCase()}`">{{
                      levelName(cell.level)
                    }}</span>
                    <span v-else class="badge">{{ levelName(null) }}</span>
                  </td>
                  <td>{{ cell.marks }}</td>
                  <td
                    v-for="s in map.sections"
                    :key="s"
                    class="reading"
                    :class="masteryClass(cell.sections[s])"
                    :data-mastery="cell.sections[s].mastery ?? 'none'"
                  >
                    <template v-if="cell.sections[s].rate !== null">
                      <strong>{{ percent(cell.sections[s].rate as number) }}</strong>
                      <span class="count">{{ cell.sections[s].correct }} من {{ cell.sections[s].total }}</span>
                    </template>
                    <span v-else>لم تُقَس</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </section>

      <section class="block" aria-labelledby="exam-title">
        <h2 id="exam-title">اختبار تجريبي مطابق للجدول</h2>
        <p class="hint">
          أسئلة مولَّدة بدرجات خانات الجدول وأنواعها ومستوياتها، بترويسة ملف
          الطباعة الخاص بك.
        </p>
        <p v-if="!chosen.ready" id="exam-reason" class="alert alert-info" role="status">
          هذا الجدول لم تكتمل مولّدات دروسه بعد، فخريطته للقياس وحدها ولا
          يُولَّد منه اختبار.
        </p>
        <div class="actions">
          <label v-if="chosen.ready" class="check">
            <input v-model="print.showKey" type="checkbox" />
            <span>مع مفتاح الحل</span>
          </label>
          <button
            type="button"
            class="btn"
            data-test="exam-pdf"
            :disabled="!chosen.ready || examBusy"
            :aria-describedby="chosen.ready ? undefined : 'exam-reason'"
            @click="downloadExam('pdf')"
          >
            تنزيل PDF
          </button>
          <button
            type="button"
            class="btn btn-secondary"
            data-test="exam-docx"
            :disabled="!chosen.ready || examBusy"
            :aria-describedby="chosen.ready ? undefined : 'exam-reason'"
            @click="downloadExam('docx')"
          >
            تصدير Word (DOCX)
          </button>
          <button
            v-if="store.exam"
            type="button"
            class="btn btn-secondary"
            data-test="exam-fresh"
            :disabled="examBusy"
            @click="store.mockExam(true)"
          >
            نموذج آخر
          </button>
          <RouterLink v-if="chosen.ready && generatorLink" class="btn btn-secondary" :to="generatorLink"
            >افتحه في صفحة التوليد</RouterLink
          >
        </div>
        <p v-if="store.exam" class="hint" data-test="exam-seed">
          النموذج الحالي رقم <bdi>{{ store.exam.seed }}</bdi>: الملفان منه نفسه.
        </p>
        <p v-if="store.examError || fileError" class="alert alert-error" role="alert" data-test="exam-error">
          {{ store.examError || fileError }}
        </p>
        <p v-else-if="store.examLoading" class="hint" role="status">يُولَّد الاختبار…</p>
        <p v-else-if="fileStatus" class="hint" role="status" data-test="exam-status">{{ fileStatus }}.</p>
      </section>

      <section v-if="map.sections.length" class="block" aria-labelledby="review-title">
        <h2 id="review-title">خطة مراجعة الشعبة</h2>
        <p class="hint">
          وقت حصص المراجعة قبل الاختبار موزَّع على دروس الجدول بوزن درجة خاناتها
          وضعف الشعبة فيها، والأضعف أولًا.
        </p>
        <form class="form" @submit.prevent>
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
              v-model.lazy="periodsText"
              class="input"
              name="periods"
              inputmode="numeric"
              placeholder="من الخطة الفصلية"
              :aria-invalid="periodsInvalid"
            />
          </label>
        </form>
        <p v-if="periodsInvalid" class="alert alert-error" role="alert">عدد الحصص رقم صحيح موجب أو فارغ.</p>
        <p v-else-if="store.planError" class="alert alert-error" role="alert">{{ store.planError }}</p>
        <p v-else-if="store.planLoading" class="hint" role="status">تُحسب الخطة…</p>
        <template v-else-if="store.plan">
          <p v-if="store.plan.reason" class="alert alert-info" role="status" data-test="plan-reason">
            {{ store.plan.reason }}.
          </p>
          <p v-if="store.plan.shortfall > 0" class="hint" data-test="plan-shortfall">
            عدد الحصص المطلوبة {{ store.plan.requested }}، والباقي منها قبل
            الاختبار {{ store.plan.days.length }}.
          </p>
          <ol v-if="store.plan.periods.length" class="periods" data-test="plan-periods">
            <li v-for="p in store.plan.periods" :key="p.date">
              <span class="day">{{ dayLabel(p.date) }}</span>
              <ul>
                <li v-for="b in p.blocks" :key="b.lesson">
                  {{ b.lesson }} {{ titleOf(b.lesson) }}: {{ b.minutes }} دقيقة
                </li>
              </ul>
            </li>
          </ol>
          <div v-if="store.plan.lessons.length" class="table-scroll">
            <table class="grid" data-test="plan-lessons">
              <thead>
                <tr>
                  <th scope="col">الدرس</th>
                  <th scope="col">دقائق المراجعة</th>
                  <th scope="col">القياس</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="l in store.plan.lessons" :key="l.lesson">
                  <td>
                    <span class="lesson">{{ l.lesson }}</span>
                    <span class="lesson-title">{{ titleOf(l.lesson) }}</span>
                  </td>
                  <td>{{ l.minutes || "بلا وقت" }}</td>
                  <td>{{ l.measured ? "مقيس" : "لم تُقَس (بمتوسط الشعبة)" }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </section>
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
  flex: 1 1 220px;
}
.hint {
  margin-block: var(--space-3) 0;
  color: var(--color-ink-soft);
}
.empty {
  margin-block-start: var(--space-3);
}
.block {
  margin-block-start: var(--space-6);
}
.block h2 {
  margin: 0 0 var(--space-2);
  font-size: var(--text-lg);
  font-weight: var(--weight-heading);
}
.block > .alert {
  margin-block: var(--space-3) 0;
}
.legend {
  list-style: none;
  margin: 0 0 var(--space-3);
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
.legend li {
  padding-block: var(--space-1);
  padding-inline: var(--space-3);
  border-radius: var(--radius-sm);
  font-size: var(--text-sm);
}
.grid {
  inline-size: 100%;
  border-collapse: collapse;
  font-size: var(--text-sm);
}
.grid th,
.grid td {
  padding: var(--space-2) var(--space-3);
  border: var(--border);
  text-align: center;
  vertical-align: middle;
}
.grid thead th {
  background: var(--color-surface-sunken);
  color: var(--color-ink);
  font-weight: var(--weight-bold);
  white-space: nowrap;
}
/* عنوان الدرس لا ينضغط في عمود ضيق على الجوال: الجدول يُمرَّر داخل إطاره بدلًا من ذلك */
.lesson-cell {
  min-inline-size: 11rem;
}
.lesson {
  display: block;
  font-weight: var(--weight-bold);
}
.lesson-title {
  display: block;
  font-size: var(--text-xs);
  color: var(--color-ink-soft);
}
.reading strong {
  display: block;
}
.reading .count {
  font-size: var(--text-xs);
}
/* فئات الإتقان: اللون مع النص دائمًا (النسبة والأعداد أو «لم تُقَس»)، فلا يحمل اللون المعنى وحده */
.m-mastered {
  background: var(--color-success-soft);
  color: var(--color-ink);
}
.m-developing {
  background: var(--color-sand-soft);
  color: var(--color-ink);
}
.m-not_yet {
  background: var(--color-danger-soft);
  color: var(--color-danger);
}
.m-none {
  background: var(--color-surface-sunken);
  color: var(--color-ink-soft);
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-3);
  align-items: center;
  margin-block-start: var(--space-3);
}
.check {
  display: inline-flex;
  gap: var(--space-2);
  align-items: center;
}
.periods {
  margin-block: var(--space-3);
  padding-inline-start: var(--space-5);
  display: grid;
  gap: var(--space-2);
}
.periods .day {
  font-weight: var(--weight-bold);
}
.periods ul {
  margin: var(--space-1) 0 0;
  padding-inline-start: var(--space-4);
}
</style>
