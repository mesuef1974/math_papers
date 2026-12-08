// أرقام محوري الرسم في GraphPlot.vue: مقاس الخط وبُعد سطر أرقام x تحت المحور وبُعد أرقام y يسار المحور ببكسل CSS،
// كـ TICK_LAYOUT في apps/papers/word/graph_png.py (يحرس تطابقهما GraphPlot.test.ts). المصغّر أصغر وأقرب إلى المحورين
// (قرار المالك 2026-12-05 «أرقام أصغر»): 10px يقابل ارتفاع الرقم 7.2 في صورة Word كما يقابل 12px ارتفاعه 8.6، فلا تقص
// هالة −1 على محور y الرقم −1 على محور x ولا تقطع خط الشبكة عند x = −1. الكبير كما كان.
export interface TickLayout {
  size: number;
  below: number;
  beside: number;
}

export const TICKS: { normal: TickLayout; compact: TickLayout } = {
  normal: { size: 12, below: 15, beside: 6 },
  compact: { size: 10, below: 11.5, beside: 3.5 },
};

// تسمية محور الدوران (قرار المالك 2026-12-08، متابعة #348): خارج الشبكة عند طرف خطها والصورة تتسع لها، بالقاعدة نفسها في
// rotation_layout في apps/papers/word/graph_png.py (يحرس تطابق الثوابت GraphPlot.test.ts). ببكسل CSS: فجوة الصندوق، وهامش
// حافة الصورة، وصندوق اسم المحور الإحداثي (العرض وما فوق الخط الأساسي وما تحته)، وارتفاع الرقم الذي يبني الصندوق
// (TICK_LAYOUT) وتقدّم الحرف (GLYPH_ADVANCE في graphs.py): عرض الصندوق حدٌّ أعلى لنص Word والشاشة معًا.
export const ROTATION_LABEL = {
  gap: 4,
  margin: 4,
  nameWidth: 12,
  nameAbove: 12,
  nameBelow: 4,
  advance: 5.6,
  digit: { normal: 8.6, compact: 7.2 },
};

export interface LabelBox {
  left: number;
  top: number;
  right: number;
  bottom: number;
}
export interface RotationLabel {
  text: string;
  x: number;
  baseline: number;
  anchor: "start" | "middle";
  box: LabelBox;
}
export interface RotationLayout {
  width: number;
  height: number;
  shift: [number, number];
  labels: RotationLabel[];
}

const meets = (a: LabelBox, b: LabelBox, gap: number) =>
  a.left < b.right + gap && b.left < a.right + gap && a.top < b.bottom + gap && b.top < a.bottom + gap;

export function rotationLayout(
  window: [number, number, number, number],
  axes: [string, number, string][],
  compact: boolean,
  unit: number,
  pad: number,
): RotationLayout {
  const [xMin, xMax, yMin, yMax] = window;
  const width = (xMax - xMin) * unit + pad * 2;
  const height = (yMax - yMin) * unit + pad * 2;
  const ox = (v: number) => pad + (v - xMin) * unit;
  const oy = (v: number) => pad + (yMax - v) * unit;
  const { gap, margin, nameWidth, nameAbove, nameBelow, advance } = ROTATION_LABEL;
  const digit = compact ? ROTATION_LABEL.digit.compact : ROTATION_LABEL.digit.normal;
  const cell = digit / 6;
  const rect = (left: number, top: number, right: number, bottom: number): LabelBox => ({ left, top, right, bottom });
  const obstacles = [
    rect(ox(xMax), oy(0) - 4.5, ox(xMax) + 10, oy(0) + 4.5),
    rect(ox(xMax) + 6, oy(0) - 8 - nameAbove, ox(xMax) + 6 + nameWidth, oy(0) - 8 + nameBelow),
    rect(ox(0) - 4.5, oy(yMax) - 10, ox(0) + 4.5, oy(yMax)),
    rect(ox(0) + 8, oy(yMax) - 4 - nameAbove, ox(0) + 8 + nameWidth, oy(yMax) - 4 + nameBelow),
  ];
  const labels: RotationLabel[] = [];
  for (const [kind, at, text] of axes) {
    if (!text) continue;
    const w = text.length * advance * cell + 2 * cell;
    const h = digit + 6 * cell;
    let box: LabelBox;
    if (kind === "y") {
      box = rect(ox(xMax) + gap, oy(at) - h / 2, ox(xMax) + gap + w, oy(at) + h / 2);
      for (let pass = 0; pass < obstacles.length; pass++)
        for (const o of obstacles) if (meets(box, o, gap)) box = rect(o.right + gap, box.top, o.right + gap + w, box.bottom);
    } else {
      box = rect(ox(at) - w / 2, oy(yMax) - gap - h, ox(at) + w / 2, oy(yMax) - gap);
      for (let pass = 0; pass < obstacles.length; pass++)
        for (const o of obstacles) if (meets(box, o, gap)) box = rect(box.left, o.top - gap - h, box.right, o.top - gap);
    }
    labels.push({
      text,
      x: kind === "y" ? box.left + cell : (box.left + box.right) / 2,
      baseline: box.top + digit + 3 * cell,
      anchor: kind === "y" ? "start" : "middle",
      box,
    });
  }
  const grow = (values: number[]) => Math.max(0, ...values.map((v) => Math.ceil(v + margin)));
  const left = grow(labels.filter((l) => l.box.left < 0).map((l) => -l.box.left));
  const top = grow(labels.filter((l) => l.box.top < 0).map((l) => -l.box.top));
  const right = grow(labels.filter((l) => l.box.right > width).map((l) => l.box.right - width));
  const bottom = grow(labels.filter((l) => l.box.bottom > height).map((l) => l.box.bottom - height));
  return {
    width: width + left + right,
    height: height + top + bottom,
    shift: [left, top],
    labels: labels.map((l) => ({
      ...l,
      x: l.x + left,
      baseline: l.baseline + top,
      box: rect(l.box.left + left, l.box.top + top, l.box.right + left, l.box.bottom + top),
    })),
  };
}

// محور الدوران (قرار المالك 2026-12-08): شرطة ونقطة بالحبر في كل المخرجات، بسماكة ونمط (شرطة، فجوة، نقطة، فجوة)
// ببكسل CSS كـ ROTATION_AXIS وROTATION_DASH في apps/papers/word/graph_png.py (يحرس تطابقهما GraphPlot.test.ts).
// يُعطيان خاصيتين على الخط في GraphPlot.vue، فلا قاعدة CSS تغلبهما.
export const ROTATION_AXIS: { width: number; dash: readonly number[] } = {
  width: 1.8,
  dash: [12, 4.5, 1, 4.5],
};
