import fontSpec from "@/data/axisNameFont.json";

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

// اسما المحورين (أفقي، رأسي) بدل x وy (قرار المالك 2026-12-08، المستوى المركب «حقيقي» و«تخيلي»): كتابة المتصفح بخط الورقة
// نفسه الذي ترسم به صورة Word حدود حروفه (axis_names.py). المقاس والهوامش ببكسل CSS كما في axis_names.py، وتقدّم الأشكال
// وارتفاع الحبر من المواصفة المولَّدة (axisNameFont.json، يكتبها write_axis_name_font) لأن المتصفح لا يقيس خطًّا قبل الرسم؛
// والتشكيل هنا بجدولها نفسه (arabic_shaping.py). يحرس تطابق الثوابت والقياس GraphPlot.test.ts.
export const AXIS_NAME = {
  size: { normal: 13, compact: 11 },
  pad: 1,
  gap: 3,
  arrow: 10,
};

interface FontSpec {
  unitsPerEm: number;
  ascent: number;
  descent: number;
  forms: Record<string, (string | null)[]>;
  ligatures: Record<string, string[]>;
  advances: Record<string, number>;
}
const FONT = fontSpec as FontSpec;

// الاسم مشكَّلًا بترتيبه المنطقي: كل حرف إلى شكله من أشكال العرض، ولام ألف ربطًا (نظير arabic_shaping.shape)
export function shapeArabic(text: string): string {
  const chars = Array.from(text);
  const joins = (i: number) => {
    const forms = FONT.forms[chars[i]];
    if (!forms || forms[2] == null || i + 1 >= chars.length) return false;
    const next = FONT.forms[chars[i + 1]];
    return !!next && next[1] != null;
  };
  const out: string[] = [];
  for (let i = 0; i < chars.length; i++) {
    const forms = FONT.forms[chars[i]];
    if (!forms) {
      out.push(chars[i]);
      continue;
    }
    const linked = i > 0 && joins(i - 1);
    const ligature = chars[i] === "ل" && i + 1 < chars.length ? FONT.ligatures[chars[i + 1]] : undefined;
    if (ligature) {
      out.push(linked ? ligature[1] : ligature[0]);
      i++;
      continue;
    }
    const [isolated, final, initial, medial] = forms;
    out.push((linked ? (joins(i) ? medial : final) : joins(i) ? initial : isolated) ?? isolated!);
  }
  return out.join("");
}

// (عرض صندوق الاسم، ارتفاعه) بمقاس size: التقدّم كله والحبر الأعلى والأعمق وهامش من كل جهة (نظير axis_names.box_size)
export function axisNameSize(name: string, size: number): [number, number] {
  const advance = Array.from(shapeArabic(name)).reduce((sum, ch) => sum + (FONT.advances[ch] ?? 0), 0);
  return [(advance / FONT.unitsPerEm) * size + 2 * AXIS_NAME.pad, (FONT.ascent + FONT.descent) * size + 2 * AXIS_NAME.pad];
}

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
export interface AxisName {
  text: string;
  x: number;
  baseline: number;
  size: number;
  box: LabelBox;
}
export interface RotationLayout {
  width: number;
  height: number;
  shift: [number, number];
  labels: RotationLabel[];
  names: AxisName[];
}

const meets = (a: LabelBox, b: LabelBox, gap: number) =>
  a.left < b.right + gap && b.left < a.right + gap && a.top < b.bottom + gap && b.top < a.bottom + gap;

export function rotationLayout(
  window: [number, number, number, number],
  axes: [string, number, string][],
  compact: boolean,
  unit: number,
  pad: number,
  axisNames?: string[],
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
  let obstacles = [
    rect(ox(xMax), oy(0) - 4.5, ox(xMax) + 10, oy(0) + 4.5),
    rect(ox(xMax) + 6, oy(0) - 8 - nameAbove, ox(xMax) + 6 + nameWidth, oy(0) - 8 + nameBelow),
    rect(ox(0) - 4.5, oy(yMax) - 10, ox(0) + 4.5, oy(yMax)),
    rect(ox(0) + 8, oy(yMax) - 4 - nameAbove, ox(0) + 8 + nameWidth, oy(yMax) - 4 + nameBelow),
  ];
  // اسما المحورين عند رأسي السهمين (نظير _axis_name_boxes): الأفقي يمين طرف السهم ومنتصفه على الخط، والرأسي فوق طرفه
  const names: AxisName[] = [];
  if (axisNames && axisNames.length === 2) {
    const size = compact ? AXIS_NAME.size.compact : AXIS_NAME.size.normal;
    const [horizontal, vertical] = axisNames;
    const [hw, hh] = axisNameSize(horizontal, size);
    const left = ox(xMax) + AXIS_NAME.arrow + AXIS_NAME.gap;
    const top = oy(0) - hh / 2;
    const [vw, vh] = axisNameSize(vertical, size);
    const bottom = oy(yMax) - AXIS_NAME.arrow - AXIS_NAME.gap;
    for (const [text, box] of [
      [horizontal, rect(left, top, left + hw, top + hh)],
      [vertical, rect(ox(0) - vw / 2, bottom - vh, ox(0) + vw / 2, bottom)],
    ] as [string, LabelBox][])
      names.push({
        text,
        x: (box.left + box.right) / 2,
        baseline: box.top + AXIS_NAME.pad + FONT.ascent * size,
        size,
        box,
      });
    obstacles = [obstacles[0], obstacles[2], ...names.map((n) => n.box)];
  }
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
  const placed = [...labels, ...names]; // الصورة تتسع لكل صندوق يخرج منها: تسميات الدوران واسما المحورين
  const left = grow(placed.filter((l) => l.box.left < 0).map((l) => -l.box.left));
  const top = grow(placed.filter((l) => l.box.top < 0).map((l) => -l.box.top));
  const right = grow(placed.filter((l) => l.box.right > width).map((l) => l.box.right - width));
  const bottom = grow(placed.filter((l) => l.box.bottom > height).map((l) => l.box.bottom - height));
  const moved = <T extends { x: number; baseline: number; box: LabelBox }>(l: T): T => ({
    ...l,
    x: l.x + left,
    baseline: l.baseline + top,
    box: rect(l.box.left + left, l.box.top + top, l.box.right + left, l.box.bottom + top),
  });
  return {
    width: width + left + right,
    height: height + top + bottom,
    shift: [left, top],
    labels: labels.map(moved),
    names: names.map(moved),
  };
}

// محور الدوران (قرار المالك 2026-12-08): شرطة ونقطة بالحبر في كل المخرجات، بسماكة ونمط (شرطة، فجوة، نقطة، فجوة)
// ببكسل CSS كـ ROTATION_AXIS وROTATION_DASH في apps/papers/word/graph_png.py (يحرس تطابقهما GraphPlot.test.ts).
// يُعطيان خاصيتين على الخط في GraphPlot.vue، فلا قاعدة CSS تغلبهما.
export const ROTATION_AXIS: { width: number; dash: readonly number[] } = {
  width: 1.8,
  dash: [12, 4.5, 1, 4.5],
};
