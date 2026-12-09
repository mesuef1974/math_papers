<script setup lang="ts">
import { computed, useId } from "vue";
import type { Graph } from "@/stores/papers";
import { arcPoints, arrowHead as segmentHead, labelParts, ROTATION_AXIS, rotationLayout, SEGMENTS, SUBSCRIPT, TICKS } from "@/utils/graphTicks";
import { TRIANGLE_SIDE, TRIANGLE_SIDE_COMPACT, triangleLayout } from "@/utils/triangleLayout";

// رسم متجه بأسلوب الكتاب: شبكة على الأعداد الصحيحة، محوران بسهمين، نقاط مفتوحة ومغلقة.
// الإحداثيات رياضية (y للأعلى) وتُحوَّل هنا. الرسم دائمًا من اليسار لليمين مهما كان اتجاه الصفحة.
const props = withDefaults(defineProps<{ graph: Graph; compact?: boolean }>(), { compact: false });

const PAD = 22;
const LINE_HEIGHT = 48; // ارتفاع رسم خط الأعداد
const LINE_AXIS = 18; // موضع الخط من أعلى الرسم؛ الأعداد تحته
const isLine = computed(() => props.graph.kind === "number_line");
// معرّف السهم فريد لكل رسم؛ الصفحة تحمل رسومًا كثيرة والمعرّف المكرر HTML غير صالح.
const arrowId = `axis-arrow-${useId()}`;

// اسم الدالة مائل وعلامات الاشتقاق قائمة: الخط المائل المضمَّن لا يحمل العلامة، فكان المتصفح يرسمها بخط من الجهاز.
const label = computed(() => {
  const text = props.graph.label.replace(/″/g, "′′");
  const cut = text.search(/′/);
  return cut < 0 ? { name: text, primes: "" } : { name: text.slice(0, cut), primes: text.slice(cut) };
});

const view = computed(() => {
  const [xMin, xMax, yMin, yMax] = props.graph.window;
  const UNIT = props.compact ? 17 : 26; // خيارات الرسوم أصغر حتى يتسع خياران في السطر
  // تتسع الصورة لتسمية محور الدوران خارج الشبكة (rotationLayout)، وكل الإحداثيات تُزاح بما زاد يسارًا وأعلى
  const layout = rotationLayout(props.graph.window, props.graph.axes ?? [], props.compact, UNIT, PAD, props.graph.axis_names, props.graph);
  const [dx, dy] = layout.shift;
  const sx = (v: number) => PAD + dx + (v - xMin) * UNIT;
  const sy = (v: number) => PAD + dy + (yMax - v) * UNIT;
  const step = Math.max(xMax - xMin, yMax - yMin) > 12 ? 2 : 1;
  const range = (a: number, b: number) => Array.from({ length: b - a + 1 }, (_, i) => a + i);
  const path = (points: number[][]) => points.map(([px, py], i) => `${i ? "L" : "M"}${sx(px).toFixed(1)},${sy(py).toFixed(1)}`).join("");
  return {
    width: layout.width,
    height: layout.height,
    xs: range(xMin, xMax),
    ys: range(yMin, yMax),
    xTicks: range(xMin, xMax).filter((v) => v !== 0 && v % step === 0 && v !== xMax && v !== xMin),
    yTicks: range(yMin, yMax).filter((v) => v !== 0 && v % step === 0 && v !== yMax && v !== yMin),
    tick: props.compact ? TICKS.compact : TICKS.normal,
    sx,
    sy,
    xMin,
    xMax,
    yMin,
    yMax,
    curves: props.graph.curves.map(path),
    lines: props.graph.lines.map(path),
    // مضلع مغلق: آخر نقطة هي الأولى، فيُغلق المسار بـ z
    regions: (props.graph.regions ?? []).map((region) => `${path(region)}z`),
    // محور الدوران: خط شرطة ونقطة على عرض النافذة أو ارتفاعها (كما في graph_png.py)، وتسمياته خارج الشبكة من التخطيط
    axes: (props.graph.axes ?? []).map(([kind, at]) =>
      kind === "y"
        ? { x1: sx(xMin), x2: sx(xMax), y1: sy(at), y2: sy(at) }
        : { x1: sx(at), x2: sx(at), y1: sy(yMin), y2: sy(yMax) },
    ),
    labels: layout.labels,
    names: layout.names,
    // قطع الرسم: الخط يقف قبل رأس السهم، والرأس مثلث طرفه عند النهاية (نظير graph_png.py)
    segments: (props.graph.segments ?? []).map(([x0, y0, x1, y1, arrow, dashed]) => {
      const from: [number, number] = [sx(x0), sy(y0)];
      const tip: [number, number] = [sx(x1), sy(y1)];
      const head = arrow ? segmentHead(from, tip) : null;
      const end = head ? head.stop : tip;
      return {
        x1: from[0],
        y1: from[1],
        x2: end[0],
        y2: end[1],
        dashed,
        head: head ? `M${head.corners.map(([x, y]) => `${x.toFixed(2)},${y.toFixed(2)}`).join("L")}z` : null,
      };
    }),
    arcs: (props.graph.angles ?? []).map(([vx, vy, start, end, , radius]) => path(arcPoints(vx, vy, radius, start, end))),
    dotLabels: layout.dotLabels,
    angleLabels: layout.angleLabels,
  };
});

// خط الأعداد: الفترة شريط من طرف إلى طرف، وغير المحدود يبلغ رأس الخط بسهم. الموجب يمينًا دائمًا (dir="ltr").
const line = computed(() => {
  const [low, high] = props.graph.window;
  const UNIT = props.compact ? 17 : 26;
  const sx = (v: number) => PAD + (v - low) * UNIT;
  const left = sx(low) - 14;
  const right = sx(high) + 14;
  const intervals = props.graph.intervals ?? [];
  return {
    width: (high - low) * UNIT + PAD * 2,
    left,
    right,
    ticks: Array.from({ length: high - low + 1 }, (_, i) => ({ value: low + i, x: sx(low + i) })),
    bars: intervals.map(([start, end]) => ({
      x1: start === null ? left + 8 : sx(start),
      x2: end === null ? right - 8 : sx(end),
      rays: [...(start === null ? [{ tip: left, side: -1 }] : []), ...(end === null ? [{ tip: right, side: 1 }] : [])],
    })),
    ends: intervals.flatMap(([start, end, closedStart, closedEnd]) =>
      [
        { value: start, closed: closedStart },
        { value: end, closed: closedEnd },
      ].flatMap(({ value, closed }) => (value === null ? [] : [{ x: sx(value), closed }])),
    ),
  };
});
const arrowHead = (tip: number, side: number, length: number, half: number) =>
  `M${tip},${LINE_AXIS} L${tip - side * length},${LINE_AXIS - half} L${tip - side * length},${LINE_AXIS + half} z`;

// المثلث بلا شبكة ولا محاور، بحجم ثابت ومقياس واحد على المحورين، فلا تتشوّه الزوايا ولا أثر لوحدة إحداثياته.
const isTriangle = computed(() => props.graph.kind === "triangle");
const figure = computed(() => {
  const FONT = 15;
  const side = props.compact ? TRIANGLE_SIDE_COMPACT : TRIANGLE_SIDE;
  return triangleLayout(props.graph.figure?.triangles ?? [], side, FONT * 0.6, props.graph.figure?.cuts);
});
// المتوازيات والقواطع قطع بلا مثلثات، وكذلك المستطيل (وله مركز)
const shapeTitle = computed(() => {
  if (props.graph.figure?.triangles.length) return "رسم مثلث";
  return props.graph.figure?.cuts?.center ? "رسم مستطيل" : "رسم متوازيات وقواطع";
});

// رسم بلا اسم دالة (مستقيم وقطع معًا): لا تسمية تحته
const title = computed(() => (props.graph.label ? `تمثيل بياني للدالة ${props.graph.label}` : "تمثيل بياني"));
</script>

<template>
  <figure class="graph" dir="ltr">
    <svg
      v-if="isLine"
      :viewBox="`0 0 ${line.width} ${LINE_HEIGHT}`"
      :width="line.width"
      :height="LINE_HEIGHT"
      role="img"
      aria-label="خط أعداد"
    >
      <g class="axes">
        <line :x1="line.left + 6" :x2="line.right - 6" :y1="LINE_AXIS" :y2="LINE_AXIS" />
        <path :d="arrowHead(line.left, -1, 9, 4.5)" class="axis-head" />
        <path :d="arrowHead(line.right, 1, 9, 4.5)" class="axis-head" />
        <line v-for="tick in line.ticks" :key="`m${tick.value}`" :x1="tick.x" :x2="tick.x" :y1="LINE_AXIS - 4" :y2="LINE_AXIS + 4" />
      </g>
      <g class="ticks">
        <text v-for="tick in line.ticks" :key="`t${tick.value}`" :x="tick.x" :y="LINE_AXIS + 20" text-anchor="middle">{{ tick.value }}</text>
      </g>
      <g v-for="(bar, i) in line.bars" :key="`b${i}`">
        <line class="interval" :x1="bar.x1" :x2="bar.x2" :y1="LINE_AXIS" :y2="LINE_AXIS" />
        <path v-for="ray in bar.rays" :key="ray.side" class="ray axis-head" :d="arrowHead(ray.tip, ray.side, 13, 8)" />
      </g>
      <circle v-for="(end, i) in line.ends" :key="`e${i}`" :cx="end.x" :cy="LINE_AXIS" r="5" :class="end.closed ? 'dot closed' : 'dot open'" />
    </svg>
    <svg
      v-else-if="isTriangle"
      :viewBox="`0 0 ${figure.width} ${figure.height}`"
      :width="figure.width"
      :height="figure.height"
      role="img"
      :aria-label="shapeTitle"
    >
      <path v-for="(region, j) in figure.cuts.regions" :key="`r${j}`" :d="region.d" class="region" />
      <!-- الأضلاع والعلامات كلها أولًا ثم النصوص فوقها، بالترتيب نفسه في graph_png.py -->
      <g v-for="(shape, i) in figure.shapes" :key="i">
        <path :d="shape.outline" class="shape" />
        <path v-for="square in shape.squares" :key="square.vertex" :d="square.d" class="mark right-angle" :data-vertex="square.vertex" />
        <line
          v-for="(tick, j) in shape.ticks"
          :key="`k${j}`"
          class="mark tick"
          :data-side="tick.side"
          :x1="tick.x1"
          :y1="tick.y1"
          :x2="tick.x2"
          :y2="tick.y2"
        />
        <path v-for="(arc, j) in shape.arcs" :key="`a${j}`" :d="arc.d" class="mark arc" :data-vertex="arc.vertex" />
        <path v-for="(arrow, j) in shape.parallels" :key="`p${j}`" :d="arrow.d" class="mark parallel" :data-side="arrow.side" />
      </g>
      <g class="cuts">
        <line v-for="(l, j) in figure.cuts.lines" :key="`l${j}`" class="shape cut" :x1="l.x1" :y1="l.y1" :x2="l.x2" :y2="l.y2" />
        <path v-for="(square, j) in figure.cuts.squares" :key="`q${j}`" :d="square.d" class="mark right-angle" :data-vertex="square.vertex" />
        <line
          v-for="(tick, j) in figure.cuts.ticks"
          :key="`k${j}`"
          class="mark tick"
          :data-side="tick.side"
          :x1="tick.x1"
          :y1="tick.y1"
          :x2="tick.x2"
          :y2="tick.y2"
        />
        <path v-for="(arc, j) in figure.cuts.arcs" :key="`a${j}`" :d="arc.d" class="mark arc" :data-vertex="arc.vertex" />
        <path v-for="(arrow, j) in figure.cuts.parallels" :key="`p${j}`" :d="arrow.d" class="mark parallel" />
      </g>
      <g class="cut-texts">
        <text v-for="v in figure.cuts.names" :key="v.name" class="vertex-name" :x="v.x" :y="v.y" dy="0.35em" text-anchor="middle" direction="ltr">{{ v.name }}</text>
        <text v-for="(part, j) in figure.cuts.labels" :key="`c${j}`" class="side-label" :x="part.x" :y="part.y" dy="0.35em" text-anchor="middle" direction="ltr">{{ part.text }}</text>
        <text v-for="(item, j) in figure.cuts.texts" :key="`t${j}`" class="point-text" :x="item.x" :y="item.y" dy="0.35em" text-anchor="middle" direction="ltr">{{ item.text }}</text>
      </g>
      <g v-for="(shape, i) in figure.shapes" :key="`text${i}`">
        <text v-for="v in shape.names" :key="v.name" class="vertex-name" :x="v.x" :y="v.y" dy="0.35em" text-anchor="middle" direction="ltr">{{ v.name }}</text>
        <text v-for="(side, j) in shape.labels" :key="`s${j}`" class="side-label" :x="side.x" :y="side.y" dy="0.35em" text-anchor="middle" direction="ltr">{{ side.text }}</text>
        <text
          v-for="angle in shape.angleLabels"
          :key="`g${angle.vertex}`"
          class="angle-label"
          :data-vertex="angle.vertex"
          :x="angle.x"
          :y="angle.y"
          dy="0.35em"
          text-anchor="middle"
          direction="ltr"
        >{{ angle.text }}</text>
      </g>
    </svg>
    <svg
      v-else
      :viewBox="`0 0 ${view.width} ${view.height}`"
      :width="view.width"
      :height="view.height"
      role="img"
      :aria-label="title"
    >
      <defs>
        <marker :id="arrowId" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" class="axis-head" />
        </marker>
      </defs>
      <!-- التظليل أولًا: الشبكة والمحوران والأرقام والمنحنى كلها فوقه -->
      <path v-for="(d, i) in view.regions" :key="`rs${i}`" :d="d" class="region-shade" />
      <g class="grid">
        <line v-for="v in view.xs" :key="`gx${v}`" :x1="view.sx(v)" :x2="view.sx(v)" :y1="view.sy(view.yMin)" :y2="view.sy(view.yMax)" />
        <line v-for="v in view.ys" :key="`gy${v}`" :x1="view.sx(view.xMin)" :x2="view.sx(view.xMax)" :y1="view.sy(v)" :y2="view.sy(v)" />
      </g>
      <g class="axes">
        <line :x1="view.sx(view.xMin)" :x2="view.sx(view.xMax) + 10" :y1="view.sy(0)" :y2="view.sy(0)" :marker-start="`url(#${arrowId})`" :marker-end="`url(#${arrowId})`" />
        <line :x1="view.sx(0)" :x2="view.sx(0)" :y1="view.sy(view.yMin)" :y2="view.sy(view.yMax) - 10" :marker-start="`url(#${arrowId})`" :marker-end="`url(#${arrowId})`" />
        <template v-if="view.names.length">
          <!-- اسما المحورين بخط الورقة عند رأسي السهمين: مركز النص مركز صندوقه (rotationLayout)، والمتصفح يشكّل العربي -->
          <text
            v-for="(item, i) in view.names"
            :key="`an${i}`"
            class="axis-name-ar"
            :x="item.x"
            :y="item.baseline"
            :font-size="item.size"
            text-anchor="middle"
            direction="rtl"
            :data-axis="i ? 'y' : 'x'"
          >{{ item.text }}</text>
        </template>
        <template v-else>
          <text :x="view.sx(view.xMax) + 6" :y="view.sy(0) - 8" class="axis-name">x</text>
          <text :x="view.sx(0) + 8" :y="view.sy(view.yMax) - 4" class="axis-name">y</text>
        </template>
      </g>
      <line
        v-for="v in graph.asymptotes"
        :key="`as${v}`"
        class="asymptote"
        :x1="view.sx(v)"
        :x2="view.sx(v)"
        :y1="view.sy(view.yMin)"
        :y2="view.sy(view.yMax)"
      />
      <!-- محور الدوران قبل الأرقام: هالاتها فوقه فلا يشطب الرقم الذي يمر به. السماكة والنمط خاصيتان من ROTATION_AXIS -->
      <g class="rotation-axes">
        <line
          v-for="(axis, i) in view.axes"
          :key="`ra${i}`"
          :x1="axis.x1"
          :x2="axis.x2"
          :y1="axis.y1"
          :y2="axis.y2"
          :stroke-width="ROTATION_AXIS.width"
          :stroke-dasharray="ROTATION_AXIS.dash.join(' ')"
        />
      </g>
      <!-- الأرقام بهالة بلون الخلفية تحت المنحنى؛ المنحنى في المقدمة فوق الشبكة والمحاور والأرقام -->
      <g class="ticks" :font-size="view.tick.size">
        <text v-for="v in view.xTicks" :key="`tx${v}`" :x="view.sx(v)" :y="view.sy(0) + view.tick.below" text-anchor="middle">{{ v }}</text>
        <text v-for="v in view.yTicks" :key="`ty${v}`" :x="view.sx(0) - view.tick.beside" :y="view.sy(v) + 4" text-anchor="end">{{ v }}</text>
      </g>
      <path v-for="(d, i) in view.regions" :key="`re${i}`" :d="d" class="region-edge" />
      <path v-for="(d, i) in view.lines" :key="`l${i}`" :d="d" class="helper" />
      <path v-for="(d, i) in view.curves" :key="`c${i}`" :d="d" class="curve" />
      <!-- قطع الأضلاع والأسهم بحبر المنحنى (متقطعة كالمستقيم المساعد) وأقواس الزوايا؛ السماكة والنمط خاصيتان من SEGMENTS -->
      <g class="segments">
        <template v-for="(seg, i) in view.segments" :key="`sg${i}`">
          <line
            class="segment"
            :x1="seg.x1"
            :y1="seg.y1"
            :x2="seg.x2"
            :y2="seg.y2"
            :stroke-width="seg.dashed ? SEGMENTS.thin : SEGMENTS.width"
            :stroke-dasharray="seg.dashed ? SEGMENTS.dash.join(' ') : undefined"
          />
          <path v-if="seg.head" class="segment-head" :d="seg.head" />
        </template>
        <path v-for="(d, i) in view.arcs" :key="`ar${i}`" class="angle-arc" :d="d" :stroke-width="SEGMENTS.thin" />
      </g>
      <circle
        v-for="([px, py, closed], i) in graph.dots"
        :key="`d${i}`"
        :cx="view.sx(px)"
        :cy="view.sy(py)"
        r="4.2"
        :class="closed ? 'dot closed' : 'dot open'"
      />
      <g class="rotation-labels" :font-size="view.tick.size">
        <text v-for="(item, i) in view.labels" :key="`rl${i}`" :x="item.x" :y="item.baseline" :text-anchor="item.anchor">{{ item.text }}</text>
        <text v-for="(item, i) in view.dotLabels" :key="`dl${i}`" class="dot-label" :x="item.x" :y="item.baseline" :text-anchor="item.anchor"><tspan v-for="(part, k) in labelParts(item.text)" :key="k" :class="part.greek ? 'greek' : undefined" :font-size="part.sub ? view.tick.size * SUBSCRIPT.scale : undefined" :dy="part.dy ? `${part.dy}em` : undefined">{{ part.text }}</tspan></text>
        <text v-for="(item, i) in view.angleLabels" :key="`al${i}`" class="angle-mark" :x="item.x" :y="item.baseline" :text-anchor="item.anchor"><tspan v-for="(part, k) in labelParts(item.text)" :key="k" :class="part.greek ? 'greek' : undefined" :font-size="part.sub ? view.tick.size * SUBSCRIPT.scale : undefined" :dy="part.dy ? `${part.dy}em` : undefined">{{ part.text }}</tspan></text>
      </g>
    </svg>
    <figcaption v-if="!compact && graph.label" class="caption">
      <i>y</i> = <i>{{ label.name }}</i>{{ label.primes }}(<i>x</i>)
    </figcaption>
  </figure>
</template>

<style scoped>
.graph {
  margin-block: 8px;
  margin-inline: 0;
  display: inline-grid;
  justify-items: center;
  gap: 2px;
  max-inline-size: 100%;
}
/* رسم المسألة بارتفاع أقصى 62mm بالنسبة نفسها، فيتسع سؤالان بيانيان في الصفحة ولا يُقصّ شيء */
svg {
  max-inline-size: 100%;
  max-block-size: 62mm;
  inline-size: auto;
  block-size: auto;
  color: var(--color-ink);
  font-family: var(--font-math);
}
.grid line {
  stroke: var(--color-line-strong);
  stroke-width: 1;
}
.axes line {
  stroke: currentColor;
  stroke-width: 1.3;
}
.axis-head {
  fill: currentColor;
}
.axis-name {
  fill: currentColor;
  font-style: italic;
  font-size: 15px;
}
/* اسما المحورين بخط الورقة (--font-print) بوزن 700 كالخط الذي ترسم به صورة Word حدود حروفه، بلا مائل؛ المقاس خاصية
   font-size من AXIS_NAME في utils/graphTicks.ts */
.axis-name-ar {
  fill: currentColor;
  font-family: var(--font-print);
  font-weight: 700;
  font-style: normal;
}
/* المقاس من خاصية font-size على المجموعة (TICKS في utils/graphTicks.ts)، فلا قاعدة هنا تغلبها */
.ticks text {
  fill: var(--color-ink-soft);
  stroke: var(--color-sheet);
  stroke-width: 3.5px;
  stroke-linejoin: round;
  paint-order: stroke;
}
.curve {
  fill: none;
  stroke: currentColor;
  stroke-width: 2.2;
  stroke-linejoin: round;
  stroke-linecap: round;
}
.shape,
.mark {
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linejoin: round;
}
.mark {
  stroke-width: 1.3;
}
.region {
  fill: var(--color-brand-soft);
}
/* المنطقة المظلّلة بين منحنى والمحور أو بين منحنيين: شفافة تحت الشبكة وحدها بالحبر */
.region-shade {
  fill: var(--color-brand-soft);
  fill-opacity: 0.85;
  stroke: none;
}
.region-edge {
  fill: none;
  stroke: currentColor;
  stroke-width: 1.3;
  stroke-linejoin: round;
}
/* محور الدوران بالحبر شرطة ونقطة (قرار المالك 2026-12-08)؛ السماكة والنمط خاصيتان من ROTATION_AXIS فلا تُكتبان هنا */
.rotation-axes line {
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
}
/* القطعة والقوس بالحبر؛ سماكتهما ونمطهما خصائص من SEGMENTS فلا تُكتب هنا. الرأس مصمت */
.segment,
.angle-arc {
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.segment-head {
  fill: currentColor;
}
/* θ في KaTeX_Math المائل (ليست في KaTeX_Main)، من الحزمة المضمَّنة نفسها */
.greek {
  font-family: "KaTeX_Math", var(--font-math);
  font-style: italic;
}
.rotation-labels text {
  fill: currentColor;
  stroke: var(--color-sheet);
  stroke-width: 3.5px;
  stroke-linejoin: round;
  paint-order: stroke;
}
/* بلا هالة: الهندسة تضمن ألا يقطع نص خطًّا */
.vertex-name,
.side-label,
.angle-label,
.point-text {
  fill: currentColor;
  font-size: 15px;
}
.interval {
  stroke: currentColor;
  stroke-width: 5;
}
.asymptote,
.helper {
  fill: none;
  stroke: currentColor;
  stroke-width: 1.3;
  stroke-dasharray: 6 5;
}
.dot {
  stroke: currentColor;
  stroke-width: 1.8;
}
.dot.closed {
  fill: currentColor;
}
.dot.open {
  fill: var(--color-sheet);
}
.caption {
  font-family: var(--font-math);
  font-size: 15px;
}
</style>
