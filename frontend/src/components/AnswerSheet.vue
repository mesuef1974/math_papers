<script setup lang="ts">
import { computed } from "vue";
import PaperHeader from "@/components/PaperHeader.vue";
import GRID from "@/data/answerGrid.json";
import type { Paper } from "@/stores/papers";
import type { PaperHeaderData } from "@/stores/print";
import type { SheetCodeData } from "@/types/lessonPackage";
import { qrPath, qrSize } from "@/utils/qrPath";

// ورقة تظليل للأسئلة الموضوعية في صفحة واحدة. answers=true تُظهر مفتاحها: الدائرة الصحيحة مملوءة.
// نسخة الطالب المسمّاة (M7.1 ب3): اسمه في ترويستها المختصرة وشعبته تحتها بلا خانات فارغة ولا رقم قيد.
// الشبكة (M7.2 ب) SVG بالمليمتر من مواصفة واحدة `@/data/answerGrid.json` يكتبها `write_answer_grid` من
// `apps/papers/domain/answer_grid.py`، فترسم PDF ما يرسمه Word صورةً وما تقرؤه الكاميرا: علامات ArUco الأربع في
// الأركان، وخانة لكل سؤال بترتيب الموضوعيات (العمود الأول ثم الثاني) برقمه ودوائره، ورمز ورقة الطالب في صندوقه
// بمنطقته الهادئة ونصه تحته. الخانات ثابتة بالسعة، والزائد عنها رسالة صريحة لا قصّ (الخادم يرفضه 422).
const props = withDefaults(
  defineProps<{ paper: Paper; header: PaperHeaderData; answers?: boolean; code?: SheetCodeData }>(),
  { answers: false, code: undefined },
);
const DOTS = "....................";
// النص بخط الورقة (Noto Naskh Arabic) على خط أساسه، وحجمه وموضعه من مقاييس الخط في المواصفة `fonts` كما يرسمه Word
// (`number_place` وأخواتها في answer_grid.py): الأرقام وحروف الأعمدة بارتفاع `number_height` متمركزة على صفّها،
// ونص الرمز بأكبر حجم يسعه صندوقه بتقدّم حروفه الحقيقي. النص للقارئ البشري؛ الكاميرا تقرأ العلامات والدوائر والرمز.
const FONTS = GRID.fonts;

const rows = computed(() =>
  props.paper.questions
    .filter((q) => q.kind === "mcq")
    .map((q) => ({ number: q.number, correct: q.parts[0]?.answer_index ?? -1 })),
);
const over = computed(() => rows.value.length > GRID.capacity);
const placed = computed(() => rows.value.map((row, index) => ({ ...row, slot: GRID.slots[index] })));
const headers = computed(() => {
  if (GRID.label_style !== "above") return [];
  const used = new Set(placed.value.map((row) => row.slot.column));
  return GRID.headers.filter((h) => used.has(h.column));
});
const title = computed(() => `${props.answers ? "مفتاح ورقة الإجابة" : "ورقة الإجابة"}: ${props.header.title}`);

const center = (box: { x0: number; y0: number; x1: number; y1: number }) => ({
  x: (box.x0 + box.x1) / 2,
  y: (box.y0 + box.y1) / 2,
});
const numberFont = GRID.number_height / FONTS.number.digit_top;
const headerFont = GRID.number_height / FONTS.number.letter_top;
const numberBaseline = (cy: number) => cy + GRID.number_height / 2;
const labelHeight = Math.min(GRID.label_height, 2 * (GRID.bubble_radius - GRID.label_inset));
const labelFont = labelHeight / FONTS.label.letter_top;
const labelFill = `rgb(${GRID.label_gray} ${GRID.label_gray} ${GRID.label_gray})`; // رمادي Word نفسه
const openRadius = GRID.bubble_radius - GRID.stroke / 2; // الحافة الخارجية عند نصف القطر كما في الصورة
const marker = (m: (typeof GRID.markers)[number]) => ({
  d: qrPath(m.cells, 0),
  transform: `translate(${m.x} ${m.y}) scale(${m.size / m.cells.length})`,
});
const advances: Record<string, number> = FONTS.code.advances;
const codeText = computed(() => {
  const box = GRID.code_text;
  const [bottom, top] = FONTS.code.ink;
  const advance = [...(props.code?.code ?? "")].reduce((sum, ch) => sum + (advances[ch] ?? 1), 0) || 1;
  const size = Math.min((box.y1 - box.y0) / (top - bottom), (box.x1 - box.x0) / advance);
  const { x, y } = center(box);
  return { x, y: y + ((top + bottom) / 2) * size, size, length: advance * size };
});
const qrTransform = computed(() =>
  props.code ? `translate(${GRID.code.x} ${GRID.code.y}) scale(${GRID.code.size / qrSize(props.code.qr)})` : "",
);
</script>

<template>
  <article v-if="rows.length" class="sheet answer-sheet" :class="{ key: answers }">
    <PaperHeader :header="{ ...header, title, instructions: '' }" compact />
    <div v-if="!answers && header.student" class="student" data-test="answer-sheet-named">
      <span>الشعبة: {{ header.section }}</span>
    </div>
    <div v-else-if="!answers" class="student">
      <span class="grow">اسم الطالب: {{ DOTS }}{{ DOTS }}</span>
      <span>الشعبة: {{ header.section || DOTS }}</span>
      <span>الرقم: {{ DOTS }}</span>
    </div>
    <p class="note">
      {{
        answers
          ? "الدوائر المظلَّلة هي الإجابات الصحيحة لهذا النموذج."
          : "ظلّل دائرة واحدة فقط لكل سؤال بقلم أزرق أو أسود. التظليل في أكثر من دائرة يُلغي الإجابة."
      }}
    </p>
    <p v-if="over" class="note over" role="alert" data-test="answer-grid-over">
      ورقة التظليل تسع {{ GRID.capacity }} سؤالًا موضوعيًا على الأكثر، وفي هذه الورقة {{ rows.length }}.
    </p>
    <svg
      v-else
      class="grid"
      data-test="answer-grid"
      :viewBox="`0 0 ${GRID.width} ${GRID.height}`"
      :width="`${GRID.width}${GRID.unit}`"
      :height="`${GRID.height}${GRID.unit}`"
      direction="ltr"
      role="img"
      :aria-label="title"
    >
      <path
        v-for="m in GRID.markers"
        :key="m.id"
        class="ink"
        data-test="marker"
        :data-marker="m.id"
        :d="marker(m).d"
        :transform="marker(m).transform"
        shape-rendering="crispEdges"
      />
      <g v-for="row in placed" :key="row.slot.slot" class="row" :data-slot="row.slot.slot">
        <text
          class="num"
          :x="center(row.slot.number).x"
          :y="numberBaseline(center(row.slot.number).y)"
          :font-size="numberFont"
          text-anchor="middle"
        >
          {{ row.number }}
        </text>
        <template v-for="(bubble, option) in row.slot.bubbles" :key="bubble.option">
          <circle
            v-if="answers && option === row.correct"
            class="bubble filled"
            :data-option="bubble.option"
            :cx="bubble.cx"
            :cy="bubble.cy"
            :r="GRID.bubble_radius"
          />
          <template v-else>
            <circle
              class="bubble"
              :data-option="bubble.option"
              :cx="bubble.cx"
              :cy="bubble.cy"
              :r="openRadius"
              :stroke-width="GRID.stroke"
            />
            <text
              v-if="GRID.label_style === 'inside'"
              class="label"
              :x="bubble.cx"
              :y="bubble.cy + labelHeight / 2"
              :font-size="labelFont"
              :fill="labelFill"
              text-anchor="middle"
            >
              {{ bubble.option }}
            </text>
          </template>
        </template>
      </g>
      <text
        v-for="h in headers"
        :key="`${h.column}${h.option}`"
        class="num"
        data-test="answer-grid-header"
        :data-column="h.column"
        :x="h.cx"
        :y="numberBaseline(center(h.box).y)"
        :font-size="headerFont"
        text-anchor="middle"
      >
        {{ h.option }}
      </text>
      <g v-if="code && !answers" data-test="answer-grid-code">
        <path class="ink" :d="qrPath(code.qr)" :transform="qrTransform" shape-rendering="crispEdges" />
        <text
          class="code-text ink"
          :x="codeText.x"
          :y="codeText.y"
          :font-size="codeText.size"
          :textLength="codeText.length"
          lengthAdjust="spacingAndGlyphs"
          text-anchor="middle"
        >
          {{ code.code }}
        </text>
      </g>
    </svg>
    <footer class="sheet-foot">
      <span>{{ rows.length }} سؤالًا موضوعيًا</span>
      <span>رقم النموذج {{ paper.seed }}</span>
    </footer>
  </article>
</template>

<style scoped>
.student {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2) var(--space-6);
  margin-block-end: var(--space-3);
}
.grow {
  flex: 1 1 auto;
}
.note {
  margin: 0 0 var(--space-4);
  font-size: var(--text-sm);
  color: var(--color-ink-soft);
}
.over {
  color: var(--color-ink);
  font-weight: var(--weight-bold);
}
/* الإطار بمقاسه بالمليمتر بالضبط، لا يُصغَّر ولا يُمدّ: مواضعه ما تقرؤه الكاميرا */
.grid {
  display: block;
  margin-inline: auto;
  margin-block-end: var(--space-3);
  overflow: visible;
}
.ink {
  fill: var(--color-ink);
}
/* أرقام الأسئلة وحروف الأعمدة بعنابي الهوية الغامق وخط الورقة العريض، كصورة Word (`number_color`) */
.num {
  fill: var(--color-brand-strong);
  font-family: var(--font-print);
  font-weight: var(--weight-bold);
}
.label,
.code-text {
  font-family: var(--font-print);
  font-weight: var(--weight-regular);
}
.bubble {
  fill: none;
  stroke: var(--color-ink);
}
.bubble.filled {
  fill: var(--color-ink);
  stroke: none;
}
/* نص الرمز لاتيني معزول يُقرأ كما هو، كنصه في بطاقة الطالب */
.code-text {
  direction: ltr;
  unicode-bidi: isolate;
}
@media print {
  .sheet {
    break-before: page;
  }
  .grid {
    break-inside: avoid;
  }
}
</style>
