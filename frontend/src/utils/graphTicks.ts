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
  dotLabels: PlacedLabel[];
  angleLabels: PlacedLabel[];
}

const meets = (a: LabelBox, b: LabelBox, gap: number) =>
  a.left < b.right + gap && b.left < a.right + gap && a.top < b.bottom + gap && b.top < a.bottom + gap;

// قطع الرسم وتسميات نقاطه وأقواس زواياه (قرار المالك 2026-12-07): السماكات والنمط والرأس ببكسل CSS كما في graph_png.py
// (SEGMENT_WIDTH وSEGMENT_THIN وSEGMENT_DASH وHEAD_LENGTH وHEAD_HALF وDOT_RADIUS وLABEL_CLEAR وLABEL_GAP وLABEL_RINGS
// وLABEL_DIRECTIONS؛ يحرس تطابقها GraphPlot.test.ts)، بلا لون جديد: حبر الورقة (currentColor).
export const SEGMENTS = {
  width: 2.2,
  thin: 1.3,
  dash: [6, 5] as readonly number[],
  headLength: 9,
  headHalf: 4.5,
  dotRadius: 5.1,
  clear: 2,
  gap: 3,
  rings: [0, 8] as readonly number[],
  angleRings: [0, 8, 16, 24] as readonly number[],
  angleTurns: 6,
  directions: 16,
  arcStep: 5,
};

export type Seg = [number, number, number, number, boolean, boolean];
export type Scene = {
  curves?: number[][][];
  lines?: number[][][];
  asymptotes?: number[];
  dots?: [number, number, boolean][];
  segments?: Seg[];
  dot_labels?: [number, number, string][];
  angles?: [number, number, number, number, string, number][];
};
export interface PlacedLabel {
  text: string;
  x: number;
  baseline: number;
  anchor: "middle";
  box: LabelBox;
  size: number;
}

// الرقمان السفليان ₁ ₂ ليسا في KaTeX_Main (حزمة الخط المضمَّنة)، فيُكتبان رقمين عاديين مصغّرين منزَّلين في tspan بدل خط
// الجهاز؛ وθ ليست في KaTeX_Main بل في KaTeX_Math المائل (من katex.min.css نفسه) فتأخذ صنف greek وخطه. dy بوحدة em يُنزل
// الرقم ثم يعيد ما بعده إلى الخط الأساسي.
const SUBSCRIPTS: Record<string, string> = { "₁": "1", "₂": "2" };
export const SUBSCRIPT = { scale: 0.7, drop: 0.25 };
export interface LabelPart {
  text: string;
  sub: boolean;
  greek: boolean;
  dy: number;
}
export function labelParts(text: string): LabelPart[] {
  const parts: LabelPart[] = [];
  let was = false;
  for (const char of Array.from(text)) {
    const sub = char in SUBSCRIPTS;
    const greek = char === "θ";
    const dy = sub !== was ? (sub ? SUBSCRIPT.drop : -SUBSCRIPT.drop) : 0;
    const last = parts[parts.length - 1];
    const shown = sub ? SUBSCRIPTS[char] : char;
    if (last && !greek && !last.greek && last.sub === sub && dy === 0) last.text += shown;
    else parts.push({ text: shown, sub, greek, dy });
    was = sub;
  }
  return parts;
}

export const angleSpan =(start: number, end: number): number => {
  const span = (((end - start) % 360) + 360) % 360;
  return span < 1e-9 || span > 360 - 1e-9 ? 0 : span;
};

// عيّنات القوس بإحداثيات الرسم، نظير arc_points في graphs.py
export function arcPoints(vx: number, vy: number, radius: number, start: number, end: number): [number, number][] {
  const span = angleSpan(start, end);
  const count = Math.max(2, Math.ceil(span / SEGMENTS.arcStep));
  const round4 = (v: number) => Math.round(v * 1e4) / 1e4;
  return Array.from({ length: count + 1 }, (_, i) => {
    const angle = ((start + (span * i) / count) * Math.PI) / 180;
    return [round4(vx + radius * Math.cos(angle)), round4(vy + radius * Math.sin(angle))];
  });
}

// رأس السهم: مثلث طرفه tip ويشير من from إلى tip، ويقف الخط قبله بـ 0.6 من طوله (نظير رسم graph_png.py)
export function arrowHead(from: [number, number], tip: [number, number]) {
  const length = Math.hypot(tip[0] - from[0], tip[1] - from[1]);
  const ux = (tip[0] - from[0]) / length;
  const uy = (tip[1] - from[1]) / length;
  const { headLength, headHalf } = SEGMENTS;
  const base: [number, number] = [tip[0] - ux * headLength, tip[1] - uy * headLength];
  return {
    stop: [tip[0] - ux * headLength * 0.6, tip[1] - uy * headLength * 0.6] as [number, number],
    corners: [tip, [base[0] - uy * headHalf, base[1] + ux * headHalf], [base[0] + uy * headHalf, base[1] - ux * headHalf]] as [number, number][],
  };
}

// صندوق مثلث رأس السهم كله (الطرف وجناحا القاعدة) عائقًا للتسميات (نظير head_box في graph_png.py)
export function headBox(from: [number, number], tip: [number, number]): LabelBox {
  const xs = arrowHead(from, tip).corners.map((c) => c[0]);
  const ys = arrowHead(from, tip).corners.map((c) => c[1]);
  return { left: Math.min(...xs), top: Math.min(...ys), right: Math.max(...xs), bottom: Math.max(...ys) };
}

// صندوق هالة نص الأرقام (نظير text_box في graph_png.py): الأرقام بلا أحرف تنزل تحت الخط
function textBox(value: string, x: number, baseline: number, size: number, anchor: "middle" | "end"): LabelBox {
  const unit = size / 6;
  const advance = ROTATION_LABEL.advance;
  const width = value.length * advance * unit - (advance - 4) * unit;
  const left = x - (anchor === "middle" ? width / 2 : width);
  return { left: left - unit, top: baseline - size - unit, right: left + width + unit, bottom: baseline + unit };
}

// هل تقطع القطعة pq الصندوق موسَّعًا بـ pad؟ (قص ليانغ–بارسكي، نظير _segment_meets)
function segmentMeets(box: LabelBox, p: [number, number], q: [number, number], pad: number): boolean {
  const left = box.left - pad;
  const top = box.top - pad;
  const right = box.right + pad;
  const bottom = box.bottom + pad;
  const dx = q[0] - p[0];
  const dy = q[1] - p[1];
  let t0 = 0;
  let t1 = 1;
  for (const [direction, room] of [
    [-dx, p[0] - left],
    [dx, right - p[0]],
    [-dy, p[1] - top],
    [dy, bottom - p[1]],
  ]) {
    if (direction === 0) {
      if (room < 0) return false;
      continue;
    }
    const t = room / direction;
    if (direction < 0) {
      if (t > t1) return false;
      t0 = Math.max(t0, t);
    } else {
      if (t < t0) return false;
      t1 = Math.min(t1, t);
    }
  }
  return true;
}

// مواضع تسميات النقاط والأقواس ببكسل CSS قبل الإزاحة، نظير _place_labels في graph_png.py (الخوارزمية نفسها بالترتيب نفسه)؛
// لا موضع خالٍ خطأ صريح.
function placeLabels(
  window: [number, number, number, number],
  scene: Scene,
  compact: boolean,
  unit: number,
  ox: (v: number) => number,
  oy: (v: number) => number,
  fixed: LabelBox[],
  taken: LabelBox[],
  axes: [string, number, string][],
): { dots: PlacedLabel[]; angles: PlacedLabel[] } {
  const [xMin, xMax, yMin, yMax] = window;
  const digit = compact ? ROTATION_LABEL.digit.compact : ROTATION_LABEL.digit.normal;
  const tick = compact ? TICKS.compact : TICKS.normal;
  const { below, beside } = tick;
  const step = Math.max(xMax - xMin, yMax - yMin) > 12 ? 2 : 1;
  const rect = (left: number, top: number, right: number, bottom: number): LabelBox => ({ left, top, right, bottom });
  const boxes: LabelBox[] = [...fixed];
  for (let v = xMin + 1; v < xMax; v++) if (v !== 0 && v % step === 0) boxes.push(textBox(String(v), ox(v), oy(0) + below, digit, "middle"));
  for (let v = yMin + 1; v < yMax; v++) if (v !== 0 && v % step === 0) boxes.push(textBox(String(v), ox(0) - beside, oy(v) + 4, digit, "end"));
  const r = SEGMENTS.dotRadius;
  for (const [px, py] of scene.dots ?? []) boxes.push(rect(ox(px) - r, oy(py) - r, ox(px) + r, oy(py) + r));
  const toPx = (points: number[][]): [number, number][] => points.map(([x, y]) => [ox(x), oy(y)]);
  const lines: [[number, number][], number][] = [
    [[[ox(xMin), oy(0)], [ox(xMax) + 10, oy(0)]], SEGMENTS.thin],
    [[[ox(0), oy(yMin)], [ox(0), oy(yMax) - 10]], SEGMENTS.thin],
  ];
  for (const c of scene.curves ?? []) lines.push([toPx(c), 2.2]);
  for (const c of scene.lines ?? []) lines.push([toPx(c), SEGMENTS.thin]);
  for (const v of scene.asymptotes ?? []) lines.push([toPx([[v, yMin], [v, yMax]]), SEGMENTS.thin]);
  for (const [kind, at] of axes) lines.push([toPx(kind === "y" ? [[xMin, at], [xMax, at]] : [[at, yMin], [at, yMax]]), ROTATION_AXIS.width]);
  const points: [number, number][] = [[ox(0), oy(0)]];
  for (const [x0, y0, x1, y1, arrow, dashed] of scene.segments ?? []) {
    lines.push([toPx([[x0, y0], [x1, y1]]), dashed ? SEGMENTS.thin : SEGMENTS.width]);
    if (arrow) boxes.push(headBox([ox(x0), oy(y0)], [ox(x1), oy(y1)]));
    points.push([ox(x0), oy(y0)], [ox(x1), oy(y1)]);
  }
  const arcs: { radius: number; center: [number, number] }[] = [];
  for (const [vx, vy, start, end, , radius] of scene.angles ?? []) {
    lines.push([toPx(arcPoints(vx, vy, radius, start, end)), SEGMENTS.thin]);
    arcs.push({ radius: radius * unit, center: [ox(vx), oy(vy)] });
  }
  for (const [px, py] of scene.dot_labels ?? []) points.push([ox(px), oy(py)]);
  const placed: LabelBox[] = [...taken];
  const free = (box: LabelBox) =>
    ![...boxes, ...placed].some((other) => meets(box, other, SEGMENTS.clear)) &&
    !lines.some(([path, width]) => path.slice(1).some((b, i) => segmentMeets(box, path[i], b, SEGMENTS.clear + width / 2)));
  const size = (text: string): [number, number] => {
    const cell = digit / 6;
    return [text.length * ROTATION_LABEL.advance * cell + 2 * cell, digit + 6 * cell];
  };
  const item = (text: string, box: LabelBox): PlacedLabel => ({
    text,
    x: (box.left + box.right) / 2,
    baseline: box.top + digit + 3 * (digit / 6),
    anchor: "middle",
    box,
    size: digit,
  });
  const around = (cx: number, cy: number, dx: number, dy: number, distance: number, w: number, h: number): LabelBox => {
    const reach = distance + (Math.abs(dx) * w) / 2 + (Math.abs(dy) * h) / 2;
    const mx = cx + dx * reach;
    const my = cy + dy * reach;
    return rect(mx - w / 2, my - h / 2, mx + w / 2, my + h / 2);
  };
  const dots: PlacedLabel[] = [];
  for (const [dpx, dpy, text] of scene.dot_labels ?? []) {
    const cx = ox(dpx);
    const cy = oy(dpy);
    const others = points.filter((p) => Math.hypot(p[0] - cx, p[1] - cy) > 1e-9);
    let away: [number, number] = [0, -1];
    if (others.length) {
      const mx = others.reduce((s, p) => s + p[0], 0) / others.length;
      const my = others.reduce((s, p) => s + p[1], 0) / others.length;
      const gap = Math.hypot(cx - mx, cy - my);
      if (gap > 1e-9) away = [(cx - mx) / gap, (cy - my) / gap];
    }
    const [w, h] = size(text);
    let found: LabelBox | null = null;
    for (const ring of SEGMENTS.rings) {
      const options = Array.from({ length: SEGMENTS.directions }, (_, k) => {
        const angle = (k * 2 * Math.PI) / SEGMENTS.directions;
        const dx = Math.cos(angle);
        const dy = -Math.sin(angle);
        return { score: -Math.round((dx * away[0] + dy * away[1]) * 1e9) / 1e9, k, dx, dy };
      }).sort((a, b) => a.score - b.score || a.k - b.k);
      for (const { dx, dy } of options) {
        const box = around(cx, cy, dx, dy, r + SEGMENTS.gap + ring, w, h);
        if (free(box)) {
          found = box;
          break;
        }
      }
      if (found) break;
    }
    if (!found) throw new Error(`لا موضع خالٍ لتسمية النقطة ${text}`);
    placed.push(found);
    dots.push(item(text, found));
  }
  const angles: PlacedLabel[] = [];
  (scene.angles ?? []).forEach(([, , start, end, text], index) => {
    const [w, h] = size(text);
    const middle = start + ((((end - start) % 360) + 360) % 360) / 2;
    let found: LabelBox | null = null;
    // الأقرب إلى المنصّف أولًا: حلقاته البعيدة قبل الدوران عنه، بحد angleTurns (نظير ANGLE_TURNS وANGLE_RINGS)
    for (let turn = 0; turn <= SEGMENTS.angleTurns && !found; turn++)
      for (const sign of turn ? [1, -1] : [1]) {
        for (const ring of SEGMENTS.angleRings) {
          const heading = ((middle + sign * turn * 10) * Math.PI) / 180;
          const box = around(arcs[index].center[0], arcs[index].center[1], Math.cos(heading), -Math.sin(heading), arcs[index].radius + SEGMENTS.gap + ring, w, h);
          if (free(box)) {
            found = box;
            break;
          }
        }
        if (found) break;
      }
    if (!found) throw new Error(`لا موضع خالٍ لتسمية الزاوية ${text}`);
    placed.push(found);
    angles.push(item(text, found));
  });
  return { dots, angles };
}

export function rotationLayout(
  window: [number, number, number, number],
  axes: [string, number, string][],
  compact: boolean,
  unit: number,
  pad: number,
  axisNames?: string[],
  scene: Scene = {},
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
  // بعد تسميات الدوران: تتجنبها كما تتجنب الأسهم والأسماء
  const extra =
    scene.dot_labels?.length || scene.angles?.length
      ? placeLabels(window, scene, compact, unit, ox, oy, obstacles, [...labels, ...names].map((l) => l.box), axes)
      : { dots: [] as PlacedLabel[], angles: [] as PlacedLabel[] };
  const placed = [...labels, ...names, ...extra.dots, ...extra.angles]; // الصورة تتسع لكل صندوق يخرج منها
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
    dotLabels: extra.dots.map(moved),
    angleLabels: extra.angles.map(moved),
  };
}

// محور الدوران (قرار المالك 2026-12-08): شرطة ونقطة بالحبر في كل المخرجات، بسماكة ونمط (شرطة، فجوة، نقطة، فجوة)
// ببكسل CSS كـ ROTATION_AXIS وROTATION_DASH في apps/papers/word/graph_png.py (يحرس تطابقهما GraphPlot.test.ts).
// يُعطيان خاصيتين على الخط في GraphPlot.vue، فلا قاعدة CSS تغلبهما.
export const ROTATION_AXIS: { width: number; dash: readonly number[] } = {
  width: 1.8,
  dash: [12, 4.5, 1, 4.5],
};
