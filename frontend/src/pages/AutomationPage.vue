<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { api, ApiError } from "@/api/client";
import FactoryDiagram, { type BoardCard as Card } from "@/components/FactoryDiagram.vue";

interface Board {
  received_at: string | null;
  board: { stages: string[]; cards: Card[]; pulse: { text: string; warn: boolean } } | null;
}

const REFRESH_MS = 10_000;
// المشغّل يرسل كل 5 دقائق على الأقل؛ ما تجاوز هذا يعني أن الجهاز مطفأ أو الإرسال متعطل.
const STALE_MS = 12 * 60_000;
const GROUPS: [string, string][] = [
  ["running", "تعمل الآن"],
  ["approval", "تنتظر اعتمادك"],
  ["queued", "في الطابور"],
  ["stuck", "عالقة وتحتاج نظرًا"],
  ["done", "انتهت خلال 48 ساعة"],
  ["backlog", "لم تُجهَّز بعد"],
];
const LIVE = ["running", "approval", "queued", "stuck"];
const FOLDED = ["done", "backlog"]; // لا تزاحم العمل الحي
const FLOW_DONE_LIMIT = 5;

const data = ref<Board | null>(null);
const error = ref("");
const now = ref(Date.now());
let timer: number | undefined;

async function load() {
  if (document.hidden) return;
  try {
    data.value = await api.get<Board>("/automation/board");
    error.value = "";
  } catch (failure) {
    const forbidden = failure instanceof ApiError && failure.status === 403;
    if (forbidden) data.value = null;
    error.value = forbidden ? "هذه الصفحة للمشرف العام فقط." : "تعذّر التحديث؛ تُعاد المحاولة تلقائيًا.";
  }
  now.value = Date.now();
}

onMounted(() => {
  void load();
  timer = window.setInterval(load, REFRESH_MS);
  document.addEventListener("visibilitychange", load);
});
onBeforeUnmount(() => {
  window.clearInterval(timer);
  document.removeEventListener("visibilitychange", load);
});

const received = computed(() => (data.value?.received_at ? new Date(data.value.received_at) : null));
const stale = computed(() => !!received.value && now.value - received.value.getTime() > STALE_MS);
const cards = computed(() => data.value?.board?.cards ?? []);
const inGroup = (id: string) => cards.value.filter((c) => c.group === id);
const sections = computed(() =>
  GROUPS.map(([id, name]) => ({ id, name, cards: inGroup(id), folded: FOLDED.includes(id) })),
);
const stages = computed(() => data.value?.board?.stages ?? []);
// كاللوحة المحلية (render_flow): الحية والعالقة في مرحلتها، والأخيرة للمدموجة؛ اللقطة ترسلها الأحدث أولًا.
const columns = computed(() => {
  const live = LIVE.flatMap(inGroup);
  const done = inGroup("done");
  return stages.value.map((name, i) => {
    const last = i === stages.value.length - 1;
    const rows = last ? done.slice(0, FLOW_DONE_LIMIT) : live.filter((c) => c.at_stage === i);
    return { name, rows, total: last ? done.length : rows.length, busy: rows.some((c) => c.group === "running") };
  });
});
// غير المجهَّزة لم تدخل المراحل، والمنتهية دون دمج (طلب أُغلق) لا يُعرف أين وقفت.
const hasSteps = (card: Card) =>
  card.group !== "backlog" && (card.group !== "done" || card.at_stage === stages.value.length - 1);
</script>

<template>
  <header class="page-head">
    <span class="eyebrow">المشغّل</span>
    <h1>البث الحي للأتمتة</h1>
    <p v-if="received" class="lead">آخر وصول من الجهاز: <bdi>{{ received.toLocaleString("ar-QA-u-nu-latn") }}</bdi></p>
  </header>

  <p v-if="error" class="alert alert-error" role="alert">{{ error }}</p>
  <p v-if="data && !data.board" class="alert alert-info" role="status">لم تصل لقطة من الجهاز بعد.</p>

  <template v-if="data?.board">
    <p v-if="stale" class="alert alert-error" role="alert">انقطع البث: ما يظهر هو آخر لقطة وصلت.</p>
    <FactoryDiagram :cards="cards" :pulse="data.board.pulse" />

    <ol class="stages" aria-label="مخطط المراحل">
      <li v-for="column in columns" :key="column.name" class="stage" :class="{ busy: column.busy }">
        <div class="stage-name">{{ column.name }} <b>{{ column.total }}</b></div>
        <div v-for="card in column.rows" :key="card.id" class="chip" :class="card.group" :title="card.title">
          <code dir="ltr">{{ card.id.slice(-6) }}</code>
          <small><bdi>{{ card.age }}</bdi><template v-if="card.note === 'منشورة'"> ✓ منشورة</template></small>
          <span>{{ card.title }}</span>
        </div>
      </li>
    </ol>

    <component
      :is="section.folded ? 'details' : 'section'"
      v-for="section in sections"
      :key="section.id"
      class="panel group"
      :class="section.id"
      :aria-label="section.name"
    >
      <component :is="section.folded ? 'summary' : 'h2'">
        {{ section.name }} <span class="badge">{{ section.cards.length }}</span>
      </component>
      <p v-if="!section.cards.length" class="empty">لا شيء</p>
      <ul v-else class="rows">
        <li v-for="card in section.cards" :key="card.id">
          <code dir="ltr">{{ card.id }}</code>
          <bdi>{{ card.title }}</bdi>
          <small>{{ card.age }}<template v-if="card.note"> · {{ card.note }}</template></small>
          <a v-if="card.url" :href="card.url" target="_blank" rel="noopener noreferrer">الطلب</a>
          <ol v-if="hasSteps(card)" class="steps" aria-label="مراحل البطاقة">
            <li
              v-for="(name, i) in stages"
              :key="name"
              :class="{ past: i < card.at_stage, now: i === card.at_stage }"
              :aria-current="i === card.at_stage ? 'step' : undefined"
            >
              {{ name }}
            </li>
          </ol>
        </li>
      </ul>
    </component>
  </template>
</template>

<style scoped>
.stages,
.steps,
.rows {
  list-style: none;
  padding: 0;
}
.stages {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: var(--space-5);
  align-items: start;
  margin-block: var(--space-5);
}
.stage {
  position: relative;
  min-inline-size: 0;
}
.stage + .stage::before {
  content: "←";
  position: absolute;
  inset-inline-start: calc(-1 * var(--space-4));
  inset-block-start: var(--space-2);
  color: var(--color-ink-soft);
}
.stage-name {
  border: 2px solid var(--color-line-strong);
  border-radius: var(--radius-sm);
  background: var(--color-surface);
  text-align: center;
  padding: var(--space-2) var(--space-1);
  margin-block-end: var(--space-2);
  font-weight: var(--weight-bold);
}
.busy .stage-name {
  border-color: var(--color-info);
  background: var(--color-info-soft);
  color: var(--color-info);
  animation: stage-pulse 1.6s ease-in-out infinite;
}
.chip {
  border: var(--border);
  border-inline-start: 4px solid var(--color-line-strong);
  border-radius: var(--radius-sm);
  background: var(--color-surface);
  padding: var(--space-1) var(--space-2);
  margin-block-end: var(--space-2);
  font-size: var(--text-xs);
  overflow-wrap: anywhere;
}
.chip span {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.chip.running {
  border-color: var(--color-info);
}
.chip.approval {
  border-color: var(--color-brand);
}
.chip.stuck {
  border-color: var(--color-danger);
}
.chip.done {
  border-color: var(--color-success);
}
.group {
  margin-block-end: var(--space-4);
}
summary {
  cursor: pointer;
  font-weight: var(--weight-bold);
}
.empty {
  color: var(--color-ink-soft);
}
.rows > li {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  padding-block: var(--space-2);
  border-block-end: 1px solid var(--color-line);
  overflow-wrap: anywhere;
}
.steps {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-1);
  flex-basis: 100%;
  margin: 0;
}
.steps li {
  border: var(--border);
  border-radius: var(--radius-pill);
  padding-inline: var(--space-2);
  font-size: var(--text-xs);
  color: var(--color-ink-soft);
}
.steps li.past {
  background: var(--color-success-soft);
  color: var(--color-success);
}
.steps li.now {
  background: var(--color-brand);
  border-color: var(--color-brand);
  color: var(--color-on-brand);
}
@keyframes stage-pulse {
  50% {
    opacity: 0.55;
  }
}
@media (max-width: 760px) {
  .stages {
    grid-template-columns: minmax(0, 1fr);
    gap: var(--space-2);
  }
  .stage + .stage::before {
    content: none;
  }
}
@media (prefers-reduced-motion: reduce) {
  .busy .stage-name {
    animation: none;
  }
}
</style>
