<script setup lang="ts">
import { computed, ref } from "vue";
import { useSnapshot } from "@/composables/useSnapshot";

// حالة خطة المبادرات كما يقيسها scripts/plan_status.py على جهاز المالك (as_view)، وتصل مع لقطة اللوحة.
type Status = "done" | "active" | "blocked" | "todo";
interface Milestone {
  id: string;
  title: string;
  done_when: string;
  status: Status;
  late: boolean;
  probes_ok: number;
  probes_total: number;
  cards: { id: string; state: string }[];
}
interface Kpi {
  key: string;
  title: string;
  unit: string;
  baseline: number | null;
  target: number;
  value: number | null;
  met: boolean | null;
}
interface Initiative {
  id: string;
  title: string;
  wave: string;
  goal: string;
  status: Status;
  ready: boolean;
  waiting_on: string[];
  milestones: Milestone[];
  kpis: Kpi[];
  decisions: { text: string; status: string }[];
  risks: string[];
}
interface Wave {
  id: string;
  title: string;
  due: string;
  initiatives: string[];
  done: number;
  total: number;
}
export interface Plan {
  title: string;
  date: string;
  summary: {
    milestones_done: number;
    milestones_total: number;
    late: string[];
    kpis_met: number;
    kpis_unmeasured: number;
    kpis_total: number;
    open_decisions: number;
  };
  principles: string[];
  waves: Wave[];
  next: string[];
  initiatives: Initiative[];
}

const REFRESH_MS = 60_000; // الخطة تتغير بالدمج والمزامنة، والجهاز يقيسها مرة في الدقيقة على الأكثر
const LABEL: Record<Status, string> = { done: "منجز", active: "جارٍ", blocked: "متعثر", todo: "لم يبدأ" };
const FILTERS: ["all" | Status, string][] = [
  ["all", "الكل"],
  ["active", "جارٍ"],
  ["blocked", "متعثر"],
  ["todo", "لم يبدأ"],
  ["done", "منجز"],
];
const CARD_STATE: Record<string, string> = {
  merged: "مدموجة",
  deployed: "منشورة",
  pr_opened: "طلبها مفتوح",
  blocked: "متعثرة",
  prepush_failed: "فشل فحصها",
  cancelled: "ملغاة",
  missing: "ليست في الدفتر",
};
const VERDICT = {
  true: ["محقق", "done"],
  false: ["دون الهدف", "blocked"],
  null: ["لم يُقَس", "todo"],
} as const;

const { data, error, received, stale } = useSnapshot<{ received_at: string | null; plan: Plan | null }>(
  "/automation/plan",
  REFRESH_MS,
);
const plan = computed(() => data.value?.plan ?? null);
const filter = ref<"all" | Status>("all");
const query = ref("");

const pct = (done: number, total: number) => (total ? Math.round((100 * done) / total) : 0);
const num = (value: number | null) => (value === null ? "لم يُقَس" : String(value));
const verdict = (met: boolean | null) => VERDICT[String(met) as "true" | "false" | "null"];

const DAY = 86_400_000;
const utc = (iso: string) => {
  const [y, m, d] = iso.split("-").map(Number);
  return Date.UTC(y, m - 1, d);
};
function days(n: number): string {
  if (n === 1) return "يوم";
  if (n === 2) return "يومين";
  return n <= 10 ? `${n} أيام` : `${n} يومًا`;
}
function waveState(wave: Wave): string {
  if (wave.total && wave.done === wave.total) return "اكتملت";
  const left = Math.round((utc(wave.due) - utc(plan.value!.date)) / DAY);
  if (left > 0) return `يحين بعد ${days(left)}`;
  return left === 0 ? "يحين اليوم" : `تأخرت ${days(-left)}`;
}

const byMilestone = computed(() => {
  const map = new Map<string, { initiative: Initiative; milestone: Milestone }>();
  for (const initiative of plan.value?.initiatives ?? [])
    for (const milestone of initiative.milestones) map.set(milestone.id, { initiative, milestone });
  return map;
});
const upcoming = computed(() => (plan.value?.next ?? []).flatMap((id) => byMilestone.value.get(id) ?? []));
const openDecisions = computed(() =>
  (plan.value?.initiatives ?? []).flatMap((initiative) =>
    initiative.decisions.filter((d) => d.status === "open").map((d) => ({ initiative, text: d.text })),
  ),
);
const kpis = computed(() =>
  (plan.value?.initiatives ?? []).flatMap((initiative) => initiative.kpis.map((kpi) => ({ initiative, kpi }))),
);
const countOf = (status: "all" | Status) =>
  (plan.value?.initiatives ?? []).filter((i) => status === "all" || i.status === status).length;
const shown = computed(() => {
  const words = query.value.trim();
  return (plan.value?.initiatives ?? []).filter((i) => {
    if (filter.value !== "all" && i.status !== filter.value) return false;
    if (!words) return true;
    const text = [i.id, i.title, i.goal, ...i.milestones.flatMap((m) => [m.id, m.title, m.done_when])].join(" ");
    return text.includes(words);
  });
});
const waveOf = (id: string) => plan.value?.waves.find((w) => w.id === id);
</script>

<template>
  <header class="page-head">
    <span class="eyebrow">خطة المبادرات</span>
    <h1>{{ plan?.title ?? "خطة مبادرات المنصة" }}</h1>
    <p v-if="plan" class="lead">
      الحالة يوم <bdi>{{ plan.date }}</bdi>، مقيسة من main ودفتر البطاقات<template v-if="received"
        >، وآخر وصول من الجهاز <bdi>{{ received.toLocaleString("ar-QA-u-nu-latn") }}</bdi></template
      >.
    </p>
  </header>

  <p v-if="error" class="alert alert-error" role="alert">{{ error }}</p>
  <p v-if="data && !plan" class="alert alert-info" role="status">لم تصل حالة الخطة من الجهاز بعد.</p>

  <template v-if="plan">
    <p v-if="stale" class="alert alert-error" role="alert">انقطع الإرسال: ما يظهر هو آخر حالة وصلت.</p>

    <section class="stats" aria-label="الخلاصة">
      <div class="panel stat">
        <span class="stat-name">المعالم المنجزة</span>
        <strong class="stat-value"
          ><bdi>{{ plan.summary.milestones_done }}</bdi> من <bdi>{{ plan.summary.milestones_total }}</bdi></strong
        >
        <div
          class="bar"
          role="progressbar"
          aria-label="نسبة المعالم المنجزة"
          aria-valuemin="0"
          aria-valuemax="100"
          :aria-valuenow="pct(plan.summary.milestones_done, plan.summary.milestones_total)"
        >
          <span :style="{ inlineSize: `${pct(plan.summary.milestones_done, plan.summary.milestones_total)}%` }" />
        </div>
        <small>{{ pct(plan.summary.milestones_done, plan.summary.milestones_total) }}%</small>
      </div>
      <div class="panel stat" :class="{ warn: plan.summary.late.length }">
        <span class="stat-name">متأخرة عن موعد موجتها</span>
        <strong class="stat-value">{{ plan.summary.late.length }}</strong>
        <small>{{ plan.summary.late.length ? plan.summary.late.join("، ") : "لا معلَم متأخر" }}</small>
      </div>
      <div class="panel stat">
        <span class="stat-name">مؤشرات الأثر المحققة</span>
        <strong class="stat-value"
          ><bdi>{{ plan.summary.kpis_met }}</bdi> من <bdi>{{ plan.summary.kpis_total }}</bdi></strong
        >
        <small>غير المقيسة {{ plan.summary.kpis_unmeasured }}</small>
      </div>
      <a class="panel stat" :class="{ ask: plan.summary.open_decisions }" href="#decisions">
        <span class="stat-name">قرارات تنتظرك</span>
        <strong class="stat-value">{{ plan.summary.open_decisions }}</strong>
        <small>انتقل إليها</small>
      </a>
    </section>

    <section class="panel block" aria-labelledby="waves-title">
      <h2 id="waves-title">الموجات</h2>
      <ol class="waves">
        <li v-for="wave in plan.waves" :key="wave.id" class="wave">
          <div class="wave-head">
            <span class="badge">{{ wave.id }}</span>
            <b>{{ wave.title }}</b>
            <small>موعدها <bdi>{{ wave.due }}</bdi> · {{ waveState(wave) }}</small>
          </div>
          <div
            class="bar"
            role="progressbar"
            :aria-label="`معالم ${wave.title} المنجزة`"
            aria-valuemin="0"
            aria-valuemax="100"
            :aria-valuenow="pct(wave.done, wave.total)"
          >
            <span :style="{ inlineSize: `${pct(wave.done, wave.total)}%` }" />
          </div>
          <small>المعالم <bdi>{{ wave.done }}</bdi> من <bdi>{{ wave.total }}</bdi> · {{ wave.initiatives.join("، ") }}</small>
        </li>
      </ol>
    </section>

    <div class="columns">
      <section id="decisions" class="panel block" aria-labelledby="decisions-title">
        <h2 id="decisions-title">قرارات تنتظرك <span class="badge">{{ openDecisions.length }}</span></h2>
        <p v-if="!openDecisions.length" class="empty">لا شيء.</p>
        <ul v-else class="items">
          <li v-for="(item, n) in openDecisions" :key="n">
            <span class="badge">{{ item.initiative.id }}</span>
            <span><b>{{ item.initiative.title }}:</b> {{ item.text }}</span>
          </li>
        </ul>
      </section>
      <section class="panel block" aria-labelledby="next-title">
        <h2 id="next-title">ما يُفتح له بطاقة الآن <span class="badge">{{ upcoming.length }}</span></h2>
        <p v-if="!upcoming.length" class="empty">لا شيء.</p>
        <ul v-else class="items">
          <li v-for="item in upcoming" :key="item.milestone.id">
            <span class="badge">{{ item.milestone.id }}</span>
            <span>
              <b>{{ item.initiative.title }}:</b> {{ item.milestone.title }}
              <small class="when">ينتهي حين: {{ item.milestone.done_when }}</small>
            </span>
          </li>
        </ul>
      </section>
    </div>

    <section class="block" aria-labelledby="initiatives-title">
      <h2 id="initiatives-title">المبادرات</h2>
      <div class="toolbar">
        <div class="segmented" role="radiogroup" aria-label="تصفية المبادرات بحالتها">
          <label v-for="[id, name] in FILTERS" :key="id">
            <input v-model="filter" type="radio" name="plan-status" :value="id" />
            <span>{{ name }} <b>{{ countOf(id) }}</b></span>
          </label>
        </div>
        <input
          v-model="query"
          class="input search"
          type="search"
          placeholder="ابحث في المبادرات والمعالم"
          aria-label="ابحث في المبادرات والمعالم"
        />
      </div>
      <p v-if="!shown.length" class="empty">لا مبادرة تطابق التصفية.</p>
      <details
        v-for="ini in shown"
        :key="ini.id"
        class="panel initiative"
        :data-initiative="ini.id"
        :open="ini.status === 'active' || ini.status === 'blocked'"
      >
        <summary>
          <span class="badge">{{ ini.id }}</span>
          <b class="ini-title">{{ ini.title }}</b>
          <span class="pill" :class="ini.status">{{ LABEL[ini.status] }}</span>
          <span class="ini-progress">
            <bdi>{{ ini.milestones.filter((m) => m.status === "done").length }}</bdi> من
            <bdi>{{ ini.milestones.length }}</bdi>
          </span>
        </summary>
        <p>{{ ini.goal }}</p>
        <p class="meta">
          الموجة {{ ini.wave }}<template v-if="waveOf(ini.wave)"> (موعدها <bdi>{{ waveOf(ini.wave)!.due }}</bdi>)</template>
          · {{ ini.ready ? "جاهزة للبدء" : `تنتظر ${ini.waiting_on.join("، ")}` }}
        </p>
        <div class="table-scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">المعلَم</th>
                <th scope="col">العمل</th>
                <th scope="col">ينتهي حين</th>
                <th scope="col">الحالة</th>
                <th scope="col">القياس</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="m in ini.milestones" :key="m.id">
                <td>{{ m.id }}</td>
                <td class="text">{{ m.title }}</td>
                <td class="text">{{ m.done_when }}</td>
                <td>
                  <span class="pill" :class="m.status">{{ LABEL[m.status] }}</span>
                  <span v-if="m.late" class="pill blocked">متأخر</span>
                </td>
                <td class="measure">
                  <span v-if="m.probes_total">مجسّات <bdi>{{ m.probes_ok }}/{{ m.probes_total }}</bdi></span>
                  <span v-for="card in m.cards" :key="card.id" :title="card.id">
                    <code dir="ltr">{{ card.id.slice(-6) }}</code> {{ CARD_STATE[card.state] ?? card.state }}
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <template v-if="ini.decisions.length">
          <h3>القرارات</h3>
          <ul class="notes">
            <li v-for="(d, n) in ini.decisions" :key="n">
              <span class="pill" :class="d.status === 'open' ? 'active' : 'done'">{{
                d.status === "open" ? "تنتظرك" : "محسوم"
              }}</span>
              {{ d.text }}
            </li>
          </ul>
        </template>
        <template v-if="ini.risks.length">
          <h3>المخاطر</h3>
          <ul class="notes">
            <li v-for="(risk, n) in ini.risks" :key="n">{{ risk }}</li>
          </ul>
        </template>
      </details>
    </section>

    <section class="panel block" aria-labelledby="kpis-title">
      <h2 id="kpis-title">مؤشرات الأثر</h2>
      <div class="table-scroll">
        <table class="centered">
          <thead>
            <tr>
              <th scope="col">المبادرة</th>
              <th scope="col">المؤشر</th>
              <th scope="col">خط الأساس</th>
              <th scope="col">الهدف</th>
              <th scope="col">الحالي</th>
              <th scope="col">الحكم</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="{ initiative, kpi } in kpis" :key="kpi.key">
              <td>{{ initiative.id }}</td>
              <td class="wide">{{ kpi.title }}</td>
              <td>{{ num(kpi.baseline) }}</td>
              <td><bdi>{{ num(kpi.target) }} {{ kpi.unit }}</bdi></td>
              <td>{{ num(kpi.value) }}</td>
              <td><span class="pill" :class="verdict(kpi.met)[1]">{{ verdict(kpi.met)[0] }}</span></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="panel block" aria-labelledby="principles-title">
      <h2 id="principles-title">المبادئ</h2>
      <ul class="notes">
        <li v-for="(principle, n) in plan.principles" :key="n">{{ principle }}</li>
      </ul>
    </section>

    <p class="foot">
      تتحدث الصفحة وحدها: المشغّل على جهاز المالك يقيس الخطة من main ودفتر البطاقات ويرسلها مع لقطة اللوحة، والصفحة
      تعيد القراءة كل دقيقة. تعديل الخطة (معلَم أو موعد أو قرار) في <code dir="ltr">docs/innovation_plan.yaml</code> وحده،
      ويظهر هنا بعد دمجه.
    </p>
  </template>
</template>

<style scoped>
.stats {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 10rem), 1fr));
  gap: var(--space-4);
  margin-block-end: var(--space-5);
}
.stat {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  padding: var(--space-4);
  color: var(--color-ink);
  text-decoration: none;
}
.stat-name {
  color: var(--color-ink-soft);
  font-size: var(--text-sm);
  font-weight: var(--weight-medium);
}
.stat-value {
  font-size: var(--text-xl);
  white-space: nowrap;
  font-weight: var(--weight-heading);
  color: var(--color-brand);
}
.stat small,
.wave small,
.meta,
.when,
.empty {
  color: var(--color-ink-soft);
  font-size: var(--text-sm);
}
.stat.warn .stat-value {
  color: var(--color-danger);
}
.stat.ask {
  border-inline-start: 4px solid var(--color-brand);
}
a.stat:focus-visible {
  box-shadow: var(--focus-ring);
}
.bar {
  block-size: 8px;
  border-radius: var(--radius-pill);
  background: var(--color-surface-sunken);
  border: var(--border);
  overflow: hidden;
}
.bar span {
  display: block;
  block-size: 100%;
  background: var(--color-brand);
}
.block {
  margin-block-end: var(--space-5);
}
.waves,
.items,
.notes {
  list-style: none;
  padding: 0;
  margin: 0;
}
.waves {
  display: grid;
  gap: var(--space-4);
}
.wave {
  display: grid;
  gap: var(--space-2);
}
.wave-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}
.columns {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 22rem), 1fr));
  gap: var(--space-5);
}
.items li {
  display: flex;
  gap: var(--space-2);
  align-items: baseline;
  padding-block: var(--space-2);
  border-block-end: 1px solid var(--color-line);
}
.items li:last-child {
  border-block-end: 0;
}
.when {
  display: block;
}
.toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-3);
  align-items: center;
  margin-block-end: var(--space-4);
}
.segmented b {
  font-weight: var(--weight-bold);
}
.search {
  flex: 1 1 14rem;
  max-inline-size: 24rem;
}
.initiative {
  margin-block-end: var(--space-4);
}
.initiative summary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
  cursor: pointer;
  font-size: var(--text-lg);
}
.ini-title {
  flex: 1 1 12rem;
}
.ini-progress {
  color: var(--color-ink-soft);
  font-size: var(--text-sm);
}
.initiative h3 {
  font-size: var(--text-md);
  margin-block: var(--space-4) var(--space-2);
}
.notes li {
  padding-block: var(--space-1);
}
.pill {
  display: inline-block;
  border-radius: var(--radius-pill);
  padding-inline: var(--space-2);
  font-size: var(--text-xs);
  font-weight: var(--weight-bold);
  white-space: nowrap;
  color: var(--color-ink-soft);
  background: var(--color-surface-sunken);
}
.pill.done {
  color: var(--color-success);
  background: var(--color-success-soft);
}
.pill.active {
  color: var(--color-info);
  background: var(--color-info-soft);
}
.pill.blocked {
  color: var(--color-danger);
  background: var(--color-danger-soft);
}
table {
  inline-size: 100%;
  border-collapse: collapse;
  font-size: var(--text-sm);
  margin-block-start: var(--space-3);
}
th,
td {
  border: 1px solid var(--color-line);
  padding: var(--space-2);
  text-align: center;
  vertical-align: middle;
}
th {
  background: var(--color-brand-soft);
  color: var(--color-brand-strong);
  font-weight: var(--weight-bold);
  white-space: nowrap;
}
td.text {
  text-align: start;
  min-inline-size: 12rem;
}
td.wide {
  min-inline-size: 10rem;
}
.measure span {
  display: block;
  white-space: nowrap;
}
.foot {
  color: var(--color-ink-soft);
  font-size: var(--text-sm);
  max-inline-size: 80ch;
}
</style>
