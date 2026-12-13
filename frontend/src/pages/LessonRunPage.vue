<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import GraphPlot from "@/components/GraphPlot.vue";
import LetteredGraph from "@/components/LetteredGraph.vue";
import MathText from "@/components/MathText.vue";
import OptionValue from "@/components/OptionValue.vue";
import { QUESTION_KIND_LABELS, useLessonRunStore, type RunQuestion } from "@/stores/lessonRun";
import { ITEM_LETTERS } from "@/utils/options";

// وضع الحصة (قرار المالك 2026-12-11): صفحة بملء النافذة يشغّل بها المعلم حصة الدرس لشعبته. لكل مرحلة مؤقتها ومؤقت
// الحصة، وما يُفعل وما يوزَّع، وأسئلتها بزر يكشف الإجابة للمعلم (الإجابة لا تدخل الصفحة قبل كشفها فالشاشة قد يراها
// الصف). المؤقت أحمر حين تتجاوز المرحلة دقائقها فيُطلب اقتراح دقائق الباقي مرة، والمعلم يقرّر الانتقال أو التخطي.
// عند إغلاق آخر مرحلة يُحفظ تقرير المخطط مقابل الفعلي ويُعرض ملخصه.
const run = useLessonRunStore();
const route = useRoute();

const now = ref(Date.now());
let timer: ReturnType<typeof setInterval> | undefined;
const revealed = ref(new Set<string>());
const fullscreen = ref(false);
const fullscreenRefused = ref(false);

const text = (value: unknown) => (typeof value === "string" ? value : "");
const query = computed(() => ({
  course: text(route.query.course),
  lesson: text(route.query.lesson),
  k: Number(text(route.query.k)) || 0,
  section: text(route.query.section),
}));
const backTo = computed(() => ({
  name: "preps",
  query: { course: query.value.course, lesson: query.value.lesson, k: String(query.value.k) },
}));

const plan = computed(() => run.plan);
const current = computed(() => run.current);
const red = computed(() => run.overrun(now.value));
const isLast = computed(() => run.closed.length === run.stages.length - 1);

// دقائق وثوانٍ بأرقام لاتينية؛ السالب يُعرض بإشارته. المصدر الواحد لكل زمن في الصفحة: المؤقتان والمراحل المغلقة
// والتقرير (ملاحظة تجربة 2026-12-12: الدقائق المنقضية كانت بكسور عشرية «2.3 من 5 د»).
function clock(seconds: number): string {
  const sign = seconds < 0 ? "−" : "";
  const total = Math.floor(Math.abs(seconds));
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${sign}${m}:${String(s).padStart(2, "0")}`;
}
// دقائق التقرير من الخادم كسرية: تُقرَّب إلى الثانية قبل العرض فلا تُعرض 137.99 ثانية «2:17»
const spent = (minutes: number) => clock(Math.round(minutes * 60));

const phaseClock = computed(() => clock(run.phaseSeconds(now.value)));
const phaseLeft = computed(() =>
  current.value ? clock(run.target(current.value) * 60 - run.phaseSeconds(now.value)) : "",
);
const periodClock = computed(() => clock(run.periodSeconds(now.value)));
const periodLeft = computed(() =>
  plan.value ? clock(plan.value.period_minutes * 60 - run.periodSeconds(now.value)) : "",
);
const labels = computed(() => Object.fromEntries(run.stages.map((s) => [s.name, s.label])));

const questionKey = (stage: string, index: number) => `${stage}/${index}`;
function toggle(key: string) {
  const next = new Set(revealed.value);
  if (next.has(key)) next.delete(key);
  else next.add(key);
  revealed.value = next;
}
const options = (q: RunQuestion) =>
  q.options.length ? q.options : (q.option_graphs ?? []).map(() => "");

function tick() {
  now.value = Date.now();
}

function begin() {
  tick();
  run.start(now.value);
}
function advance() {
  tick();
  run.advance(now.value);
  revealed.value = new Set();
}
function skip() {
  tick();
  run.skip(now.value);
  revealed.value = new Set();
}
function suggest() {
  tick();
  void run.suggest(now.value);
}
// الحصة الملغاة لا تترك أثرًا في التالية: ما كُشف من إجابات (فلا تظهر على الشاشة المعروضة عند البدء من جديد) والمرحلة
// التي طُلب اقتراحها (فيُطلب الاقتراح التلقائي في الحصة الجديدة).
function cancel(message: string) {
  if (!window.confirm(message)) return;
  run.abandon();
  revealed.value = new Set();
  asked.value = "";
}
function abandon() {
  cancel("تُلغى الحصة الجارية بلا تقرير. أتريد ذلك؟");
}
// التقرير الذي يرفضه الخادم دائمًا (حصة تُركت ساعات) لا يحبس الشعبة: يُهمل فتبدأ الحصة من جديد.
function discard() {
  cancel("تُهمل هذه الحصة بلا تقرير. أتريد ذلك؟");
}

// الاقتراح يُطلب مرة حين تتحول المرحلة إلى الأحمر، لا استطلاعًا.
const asked = ref("");
watch(red, (isRed) => {
  const stage = current.value?.name ?? "";
  if (isRed && stage && asked.value !== stage) {
    asked.value = stage;
    suggest();
  }
});

// ملء الشاشة إضافة اختيارية: المتصفح الذي يرفضه (أو لا يتيحه، كاللوحة المضمّنة) تبقى الصفحة فيه بملء النافذة،
// ويُقال للمعلم ذلك بدل زر لا يفعل شيئًا.
async function toggleFullscreen() {
  fullscreenRefused.value = false;
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else if (!document.fullscreenEnabled || !document.documentElement.requestFullscreen) throw new Error();
    else await document.documentElement.requestFullscreen();
  } catch {
    fullscreenRefused.value = true;
  }
}
// رمز الدرس بعزل اتجاهه (LRM)، وعنوان حصة غير الدرس بفاصلة؛ نص واحد فلا يضيع الفراغ بين قالبين
const periodName = computed(() =>
  !plan.value ? "" : plan.value.kind === "lesson" ? `\u2066${plan.value.lesson}\u2069` : `${plan.value.title}،`,
);
const syncFullscreen = () => (fullscreen.value = !!document.fullscreenElement);

onMounted(() => {
  void run.open(query.value.course, query.value.lesson, query.value.k, query.value.section);
  timer = setInterval(tick, 1000);
  document.addEventListener("fullscreenchange", syncFullscreen);
  syncFullscreen();
});
onBeforeUnmount(() => {
  clearInterval(timer);
  document.removeEventListener("fullscreenchange", syncFullscreen);
  if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
});
</script>

<template>
  <div class="run" :aria-busy="run.loading">
    <header class="run-head">
      <div class="run-title">
        <h1>
          وضع الحصة<template v-if="plan">:
            {{ periodName }} الحصة {{ plan.k }}<template v-if="plan.section">
              للشعبة <bdi>{{ plan.section }}</bdi></template
            ></template
          >
        </h1>
        <p v-if="plan && run.started && !run.finished" class="period-clock" data-test="period-clock">
          الحصة <bdi dir="ltr">{{ periodClock }}</bdi> من {{ plan.period_minutes }} دقيقة، والباقي
          <bdi dir="ltr">{{ periodLeft }}</bdi>
        </p>
      </div>
      <div class="run-tools">
        <button type="button" class="btn btn-secondary btn-small" @click="toggleFullscreen">
          {{ fullscreen ? "اخرج من ملء الشاشة" : "ملء الشاشة" }}
        </button>
        <RouterLink class="btn btn-secondary btn-small" :to="backTo">عودة إلى التحضير</RouterLink>
      </div>
      <p v-if="fullscreenRefused" class="hint fullscreen-note" role="status" data-test="fullscreen-refused">
        لم يسمح المتصفح بملء الشاشة من الزر؛ اضغط F11 لملئها، والصفحة تعمل بملء النافذة كما هي.
      </p>
    </header>

    <p v-if="run.error" class="alert alert-error" role="alert">{{ run.error }}</p>
    <p v-else-if="run.loading || !plan" class="hint" role="status">تُقرأ خطة الحصة…</p>

    <template v-else>
      <ol class="stages" aria-label="مراحل الحصة">
        <li
          v-for="(stage, i) in run.stages"
          :key="stage.name"
          :class="{
            done: i < run.closed.length,
            now: run.started && i === run.closed.length,
          }"
        >
          <strong>{{ stage.label }}</strong>
          <span v-if="i < run.closed.length">
            <bdi dir="ltr">{{ clock(run.closed[i].seconds) }}</bdi> من {{ stage.minutes }} د<template
              v-if="run.closed[i].skipped"
              >، متخطّاة</template
            >
          </span>
          <span v-else>
            {{ run.target(stage) }} د<template v-if="run.target(stage) !== stage.minutes">
              (المخطط {{ stage.minutes }})</template
            >
          </span>
        </li>
      </ol>

      <ul v-if="plan.notes.length" class="notes">
        <li v-for="note in plan.notes" :key="note">{{ note }}</li>
      </ul>

      <section v-if="!run.started" class="panel start">
        <p>
          {{ run.stages.length }} مراحل في {{ plan.period_minutes }} دقيقة بدقائق تحضيرك. يبدأ المؤقت حين
          تضغط، وتنتقل بين المراحل بنفسك.
        </p>
        <button type="button" class="btn btn-primary" data-test="run-start" @click="begin">
          ابدأ المؤقت
        </button>
      </section>

      <section v-else-if="current" class="panel stage" :class="{ over: red }">
        <header class="stage-head">
          <h2>{{ current.label }}</h2>
          <p class="stage-clock" data-test="stage-clock" :class="{ over: red }">
            <bdi dir="ltr">{{ phaseClock }}</bdi>
            <small>من {{ run.target(current) }} د، والباقي <bdi dir="ltr">{{ phaseLeft }}</bdi></small>
          </p>
          <p v-if="red" class="over-note" role="status" data-test="overrun">
            تجاوزت المرحلة دقائقها: انتقل أو تخطَّ، أو انظر اقتراح دقائق الباقي.
          </p>
        </header>

        <div v-if="current.objectives?.length" class="block objectives" data-test="run-objectives">
          <h3>{{ current.objectives.length === 2 ? "الهدفان" : "هدف الحصة" }}</h3>
          <ol>
            <li v-for="(objective, i) in current.objectives" :key="i"><MathText :text="objective" /></li>
          </ol>
        </div>
        <div v-if="current.tasks.length" class="block">
          <h3>ما يُفعل</h3>
          <ul>
            <li v-for="(task, i) in current.tasks" :key="i">{{ task }}</li>
          </ul>
        </div>
        <div v-if="current.hand_outs.length" class="block">
          <h3>ما يوزَّع</h3>
          <ul>
            <li v-for="(hand, i) in current.hand_outs" :key="i">{{ hand }}</li>
          </ul>
        </div>
        <div v-if="current.graphs.length" class="graphs">
          <LetteredGraph v-for="(graph, i) in current.graphs" :key="i" :graph="graph" />
        </div>

        <ol v-if="current.questions.length" class="questions" data-test="run-questions">
          <li v-for="(q, i) in current.questions" :key="questionKey(current.name, i)" class="question">
            <h3>{{ QUESTION_KIND_LABELS[q.kind] }}</h3>
            <p class="stem"><MathText :text="q.stem" /></p>
            <GraphPlot v-if="q.graph" :graph="q.graph" />
            <ol v-if="options(q).length" class="options">
              <li v-for="(option, j) in options(q)" :key="j">
                <span class="option-key">{{ ITEM_LETTERS[j] }})</span>
                <OptionValue :text="option" :graph="q.option_graphs?.[j]" />
              </li>
            </ol>
            <button
              type="button"
              class="btn btn-secondary btn-small"
              data-test="reveal"
              :aria-expanded="revealed.has(questionKey(current.name, i))"
              @click="toggle(questionKey(current.name, i))"
            >
              {{ revealed.has(questionKey(current.name, i)) ? "أخفِ الإجابة" : "اكشف الإجابة" }}
            </button>
            <div v-if="revealed.has(questionKey(current.name, i))" class="answer" data-test="answer">
              <!-- خيارات الرسوم إجابتها حرفها من الخادم («الخيار (ب)»)، والنصية نص خيارها فيسبقه حرفه. والفراغان
                   صريحان: Vue يحذف الفراغ بين عنصرين بينهما سطر جديد -->
              <strong>الإجابة:</strong>{{ " " }}<template
                v-if="q.options.length && q.answer_index !== null && q.answer_index !== undefined"
                >{{ ITEM_LETTERS[q.answer_index] }}){{ " " }}</template
              ><MathText :text="q.answer" />
              <GraphPlot v-if="q.answer_graph" :graph="q.answer_graph" />
            </div>
          </li>
        </ol>

        <div class="actions">
          <button type="button" class="btn btn-primary" data-test="run-advance" @click="advance">
            {{ isLast ? "أنهِ الحصة" : "المرحلة التالية" }}
          </button>
          <button type="button" class="btn btn-secondary" data-test="run-skip" @click="skip">
            تخطَّ المرحلة
          </button>
          <button
            type="button"
            class="btn btn-secondary"
            data-test="run-suggest"
            :disabled="run.suggesting"
            @click="suggest"
          >
            اقترح دقائق الباقي
          </button>
          <button type="button" class="btn btn-secondary" data-test="run-abandon" @click="abandon">
            ألغِ الحصة
          </button>
        </div>

        <p v-if="run.suggestError" class="alert alert-error" role="alert">{{ run.suggestError }}</p>
        <div v-if="run.suggestion" class="suggestion" data-test="suggestion" role="status" aria-live="polite">
          <template v-if="run.suggestion.minutes">
            <p>في الحصة {{ run.suggestion.left }} دقيقة باقية، توزيعها المقترح:</p>
            <ul>
              <li v-for="(value, name) in run.suggestion.minutes" :key="name">
                {{ labels[name] ?? name }}: {{ value }} د
              </li>
            </ul>
            <div class="actions">
              <button type="button" class="btn btn-primary btn-small" data-test="adopt" @click="run.adopt()">
                اعتمد التوزيع
              </button>
              <button type="button" class="btn btn-secondary btn-small" @click="run.dismissSuggestion()">
                أغلق
              </button>
            </div>
          </template>
          <template v-else>
            <p v-if="run.suggestion.shortfall" data-test="shortfall">
              لا يتسع الباقي ({{ run.suggestion.left }} دقيقة) للمراحل الباقية بأدنى دقائقها: ينقصها
              {{ run.suggestion.shortfall }} دقيقة. قرّر ما تتخطاه.
            </p>
            <p v-else data-test="surplus">
              الباقي ({{ run.suggestion.left }} دقيقة) أكثر مما تحتمله المراحل الباقية بأقصى دقائقها بـ
              {{ run.suggestion.surplus }} دقيقة.
            </p>
            <button type="button" class="btn btn-secondary btn-small" @click="run.dismissSuggestion()">
              أغلق
            </button>
          </template>
        </div>
      </section>

      <section v-else class="panel report" aria-live="polite">
        <h2>تقرير الحصة</h2>
        <p v-if="run.reporting" role="status">{{ run.section ? "يُحفظ التقرير…" : "يُعَدّ الملخص…" }}</p>
        <template v-if="run.reportError">
          <p class="alert alert-error" role="alert">{{ run.reportError }}</p>
          <div class="actions">
            <button type="button" class="btn btn-primary" data-test="report-retry" @click="run.sendReport()">
              {{ run.section ? "أعد حفظ التقرير" : "أعد المحاولة" }}
            </button>
            <button type="button" class="btn btn-secondary" data-test="report-discard" @click="discard">
              أهمل الحصة
            </button>
          </div>
        </template>
        <template v-if="run.report">
          <p data-test="report-summary">
            استغرقت الحصة <bdi dir="ltr">{{ spent(run.report.actual_minutes) }}</bdi> من
            {{ run.report.planned_minutes }} دقيقة مخططة{{
              run.report.saved ? "، وحُفظ تقريرها للشعبة." : "، ولا يُحفظ تقرير لحصة بلا شعبة."
            }}
          </p>
          <table class="report-table">
            <thead>
              <tr>
                <th scope="col">المرحلة</th>
                <th scope="col">المخطط (د)</th>
                <th scope="col">الفعلي (د:ث)</th>
                <th scope="col">الحال</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="phase in run.report.phases" :key="phase.phase">
                <th scope="row">{{ phase.label }}</th>
                <td>{{ phase.planned }}</td>
                <td><bdi dir="ltr">{{ spent(phase.actual) }}</bdi></td>
                <td>{{ phase.skipped ? "متخطّاة" : "أُنجزت" }}</td>
              </tr>
            </tbody>
          </table>
        </template>
        <RouterLink class="btn btn-secondary" :to="backTo">عودة إلى التحضير</RouterLink>
      </section>
    </template>
  </div>
</template>

<style scoped>
.run {
  display: grid;
  gap: var(--space-4);
  padding: var(--space-6);
  max-inline-size: 1400px;
  margin-inline: auto;
}
.run-head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-4);
}
.run-head h1 {
  margin: 0;
  font-size: var(--text-xl);
}
.period-clock {
  margin: 0;
  color: var(--color-ink-soft);
  font-size: var(--text-lg);
}
.run-tools,
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
.stages {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  padding: 0;
  margin: 0;
  list-style: none;
}
.stages li {
  display: grid;
  padding-block: var(--space-2);
  padding-inline: var(--space-3);
  border: var(--border);
  border-radius: var(--radius-sm);
  background: var(--color-surface);
  font-size: var(--text-sm);
}
.stages li.done {
  color: var(--color-ink-soft);
  background: var(--color-surface-sunken);
}
.stages li.now {
  border-color: var(--color-brand);
  background: var(--color-brand-soft);
}
.notes {
  margin: 0;
  color: var(--color-ink-soft);
  font-size: var(--text-sm);
}
.stage {
  display: grid;
  gap: var(--space-4);
}
.stage.over {
  border-color: var(--color-danger);
}
.stage-head h2 {
  margin: 0;
  font-size: var(--text-2xl);
}
.stage-clock {
  margin: 0;
  font-size: var(--text-2xl);
  font-weight: 800;
  color: var(--color-brand-strong);
}
.stage-clock small {
  display: block;
  font-size: var(--text-sm);
  font-weight: 400;
  color: var(--color-ink-soft);
}
.stage-clock.over {
  color: var(--color-danger);
}
.over-note {
  margin: 0;
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-sm);
  background: var(--color-danger-soft);
  color: var(--color-danger);
  font-weight: 700;
}
.block h3,
.question h3 {
  margin-block: 0 var(--space-2);
  font-size: var(--text-lg);
}
.block ul,
.block ol {
  margin: 0;
  font-size: var(--text-lg);
}
.objectives ol {
  font-size: var(--text-xl);
}
.fullscreen-note {
  flex-basis: 100%;
  margin: 0;
}
.graphs {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-4);
}
.questions {
  display: grid;
  gap: var(--space-4);
  padding: 0;
  margin: 0;
  list-style: none;
}
.question {
  display: grid;
  gap: var(--space-2);
  justify-items: start;
  padding: var(--space-4);
  border: var(--border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
}
.stem {
  margin: 0;
  font-size: var(--text-xl);
}
.options {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: var(--space-2);
  justify-self: stretch;
  padding: 0;
  margin: 0;
  list-style: none;
  font-size: var(--text-lg);
}
.option-key {
  margin-inline-end: var(--space-1);
  font-weight: 700;
}
.answer {
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-sm);
  background: var(--color-success-soft);
  color: var(--color-success);
  font-size: var(--text-lg);
}
.suggestion {
  display: grid;
  gap: var(--space-2);
  padding: var(--space-3);
  border: var(--border);
  border-radius: var(--radius-sm);
  background: var(--color-sand-soft);
}
.suggestion p,
.suggestion ul {
  margin: 0;
}
.report {
  display: grid;
  gap: var(--space-3);
  justify-items: start;
}
.report-table {
  border-collapse: collapse;
}
.report-table th,
.report-table td {
  padding: var(--space-2) var(--space-3);
  border: var(--border);
  text-align: center;
  vertical-align: middle;
}
.hint {
  color: var(--color-ink-soft);
}
</style>
