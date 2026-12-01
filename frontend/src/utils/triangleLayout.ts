import type { Cuts, Triangle } from "@/stores/papers";

type Point = [number, number];
export type Box = [number, number, number, number]; // يسار، أعلى، يمين، أسفل

// توأم apps/papers/domain/figure_layout.py: الثوابت والخطوات نفسها، ويثبت التطابق اختبار المخططات المثبتة.
// طول أطول ضلع (بكسل) مهما كانت وحدة الإحداثيات؛ نظيراهما في apps/papers/domain/graphs.py
export const TRIANGLE_SIDE = 180;
export const TRIANGLE_SIDE_COMPACT = 120;

const BOX_HEIGHT = 18; // يتسع للحرف ذي الذيل حول مركزه
const BOX_PAD = 2; // هامش أفقي من كل جهة داخل الصندوق
const GAP = 2; // أقل فراغ بين صندوق النص وما حوله
const EDGE = 4; // هامش الرسم حول أبعد عنصر
const TOLERANCE = 1e-3; // كما في graphs.py

const unit = (dx: number, dy: number): Point => [dx / Math.hypot(dx, dy), dy / Math.hypot(dx, dy)];
const round3 = (v: number) => Math.round(v * 1000) / 1000;

const boxAt = ([x, y]: Point, text: string, charWidth: number): Box => {
  const halfW = (text.length * charWidth) / 2 + BOX_PAD;
  return [x - halfW, y - BOX_HEIGHT / 2, x + halfW, y + BOX_HEIGHT / 2];
};
const grow = ([x0, y0, x1, y1]: Box, by: number): Box => [x0 - by, y0 - by, x1 + by, y1 + by];
export const boxesOverlap = (a: Box, b: Box) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];

/** هل تمر القطعة داخل المستطيل (قص Liang-Barsky). */
export function segmentHitsBox(start: Point, end: Point, box: Box): boolean {
  const [dx, dy] = [end[0] - start[0], end[1] - start[1]];
  let [low, high] = [0, 1];
  const edges = [
    [-dx, start[0] - box[0]],
    [dx, box[2] - start[0]],
    [-dy, start[1] - box[1]],
    [dy, box[3] - start[1]],
  ];
  for (const [p, q] of edges) {
    if (p === 0) {
      if (q < 0) return false;
    } else if (p < 0) low = Math.max(low, q / p);
    else high = Math.min(high, q / p);
  }
  return low <= high;
}

const inside = ([x, y]: Point, corners: Point[]) => {
  const turns = corners.map(([ax, ay], i) => {
    const [bx, by] = corners[(i + 1) % corners.length];
    return (bx - ax) * (y - ay) - (by - ay) * (x - ax);
  });
  return turns.every((t) => t >= 0) || turns.every((t) => t <= 0);
};

/** هل القطعة part كلها فوق side، بالسماحية نفسها في الباني. */
function covers([[ax, ay], [bx, by]]: [Point, Point], part: Point[]): boolean {
  const [dx, dy] = [bx - ax, by - ay];
  const square = dx * dx + dy * dy;
  return part.every(([px, py]) => {
    const t = ((px - ax) * dx + (py - ay) * dy) / square;
    return Math.abs(dx * (py - ay) - dy * (px - ax)) <= TOLERANCE * square && t >= -TOLERANCE && t <= 1 + TOLERANCE;
  });
}

/** عمود الضلع الخارج من المثلث ذي الرؤوس corners. */
function away([ax, ay]: Point, [bx, by]: Point, corners: Point[]): Point {
  const [nx, ny] = unit(ay - by, bx - ax);
  const cx = corners.reduce((sum, p) => sum + p[0], 0) / 3;
  const cy = corners.reduce((sum, p) => sum + p[1], 0) / 3;
  const sign = nx * (ax - cx) + ny * (ay - cy) > 0 ? 1 : -1;
  return [nx * sign, ny * sign];
}

const NAME_REACH = 12; // أول بُعد لمركز اسم النقطة عنها
const SLIDE_LIMIT = 10; // أبعد ما ينزلق النص على شعاعه عن أول موضع؛ بعده يُجرَّب شعاع مائل
const NAME_TURNS = [15, 30, 45, 60, 75, 90].map((degrees) => (degrees * Math.PI) / 180); // الاسم يدور حول نقطته
const LABEL_TURNS = NAME_TURNS.slice(0, 2); // والتسمية تبقى بمحاذاة قطعتها، خارجها ثم على جانبها الآخر
const ON_LINE = 0.01; // طرف أقرب من ذلك إلى القطعة واقع عليها: الإحداثيات مقرّبة إلى ثلاث منازل

type Free = (box: Box) => boolean;
type Slid = { center: Point; box: Box; reach: number };
type Settled = Slid & { way: Point };

/** أقرب موضع على الشعاع من start يكون صندوق النص فيه خاليًا، ولا شيء إن لم يوجد قبل start + limit. */
function slide(
  origin: Point,
  way: Point,
  start: number,
  text: string,
  charWidth: number,
  free: Free,
  limit = Infinity,
): Slid | null {
  for (let reach = start; reach <= start + limit; reach += 0.5) {
    const center: Point = [origin[0] + way[0] * reach, origin[1] + way[1] * reach];
    const box = boxAt(center, text, charWidth);
    if (free(box)) return { center, box, reach };
  }
  return null;
}

const turned = ([x, y]: Point, angle: number): Point => [
  x * Math.cos(angle) - y * Math.sin(angle),
  x * Math.sin(angle) + y * Math.cos(angle),
];

/** هل تقطع القطعة ab القطعة cd في نقطة داخل كلتيهما؛ طرف واقع على الأخرى ليس قطعًا. */
function crosses(a: Point, b: Point, c: Point, d: Point): boolean {
  // r وs على جانبين مختلفين من المستقيم pq
  const apart = (p: Point, q: Point, r: Point, s: Point) => {
    const length = Math.hypot(q[0] - p[0], q[1] - p[1]);
    const [one, two] = [r, s].map((t) => ((q[0] - p[0]) * (t[1] - p[1]) - (q[1] - p[1]) * (t[0] - p[0])) / length);
    return Math.min(Math.abs(one), Math.abs(two)) > ON_LINE && one * two < 0;
  };
  return apart(a, b, c, d) && apart(c, d, a, b);
}

/**
 * موضع النص قرب origin واتجاهه: على أحد الاتجاهات ways، وإن ضاقت فعلى أقل ميل عنها (من turns) يتسع له.
 *
 * first يعطي أول بُعد على الاتجاه، والنص لا ينزلق بعده أكثر من limit، فلا يعبر شكلًا مجاورًا إلى ما وراءه حيث
 * يُنسب إلى غير قطعته. near شرط تسمية القطعة فوق خلوّ صندوقها (free)، ومعه يُجرَّب عكس الاتجاهات بالميل نفسه:
 * التسمية على الجانب الآخر من قطعتها. وما لا يتسع له موضع (شكل يرفضه المولّد قبل أن يُرسم) يأخذ أقرب موضع خالٍ
 * على اتجاهاته الأولى مهما بعُد. نظيرها _settle في apps/papers/domain/figure_layout.py.
 */
function settle(
  origin: Point,
  ways: Point[],
  first: (way: Point) => number,
  text: string,
  charWidth: number,
  free: Free,
  turns: number[],
  limit: number,
  near?: Free,
): Settled {
  const sides = near ? [ways, ways.map(([x, y]): Point => [-x, -y])] : [ways];
  const nearest = (found: Settled[]) => found.reduce((a, b) => (b.reach < a.reach ? b : a));
  for (const side of sides) {
    for (const turn of [0, ...turns]) {
      const tilted = side.flatMap((way) => (turn ? [turned(way, turn), turned(way, -turn)] : [way]));
      const found = tilted.flatMap((way) => {
        const slid = slide(origin, way, first(way), text, charWidth, near ?? free, limit);
        return slid ? [{ ...slid, way }] : [];
      });
      if (found.length) return nearest(found);
    }
  }
  return nearest(ways.map((way) => ({ ...slide(origin, way, first(way), text, charWidth, free)!, way })));
}

/** ما يقطعه صندوق text على الشعاع way ليتجاوز صندوق الاسم name المتمركز على الشعاع نفسه. */
const past = ([wx, wy]: Point, name: string, text: string, charWidth: number) =>
  Math.min(
    wx ? (((name.length + text.length) * charWidth) / 2 + 2 * BOX_PAD + GAP) / Math.abs(wx) : Infinity,
    wy ? (BOX_HEIGHT + GAP) / Math.abs(wy) : Infinity,
  );

/** مربع القائمة بين ذراعين اتجاهاهما a وb وطولاهما p وq. */
function squareAt([vx, vy]: Point, [ax, ay]: Point, [bx, by]: Point, p: number, q: number): Point[] {
  const size = Math.min(10, p / 4, q / 4);
  return [
    [vx + ax * size, vy + ay * size],
    [vx + (ax + bx) * size, vy + (ay + by) * size],
    [vx + bx * size, vy + by * size],
  ];
}

/** نصف قطر أول قوس، والأقواس داخل الزاوية بين الذراعين. */
function arcsAt([vx, vy]: Point, [ax, ay]: Point, [bx, by]: Point, p: number, q: number, count: number) {
  const start = Math.atan2(ay, ax);
  const sweep = Math.atan2(ax * by - ay * bx, ax * bx + ay * by); // الزاوية الداخلة بإشارتها
  const radius = Math.min(14, p / 4, q / 4);
  const paths = Array.from({ length: count }, (_, i) => {
    const r = radius + i * 3.5;
    return Array.from({ length: 17 }, (_, step): Point => {
      const t = start + (sweep * step) / 16;
      return [vx + r * Math.cos(t), vy + r * Math.sin(t)];
    });
  });
  return { radius, paths };
}

/** شرطات التطابق حول base، عمودية على الاتجاه along. */
function ticksAt([mx, my]: Point, [ux, uy]: Point, [nx, ny]: Point, count: number): [Point, Point][] {
  return Array.from({ length: count }, (_, i) => {
    const shift = (i - (count - 1) / 2) * 4;
    const [x, y] = [mx + ux * shift, my + uy * shift];
    return [
      [x - nx * 5, y - ny * 5],
      [x + nx * 5, y + ny * 5],
    ];
  });
}

/** أسهم التوازي حول base باتجاه along. */
function arrowsAt([mx, my]: Point, [ux, uy]: Point, [nx, ny]: Point, count: number): Point[][] {
  return Array.from({ length: count }, (_, i) => {
    const shift = (i - (count - 1) / 2) * 7;
    const [x, y] = [mx + ux * shift, my + uy * shift];
    const wing = (w: number): Point => [x - ux * 3 + nx * w, y - uy * 3 + ny * w];
    return [wing(4.5), [x + ux * 3, y + uy * 3], wing(-4.5)];
  });
}

/** منتصف القطعة واتجاهها. */
const between = ([ax, ay]: Point, [bx, by]: Point) => ({
  middle: [(ax + bx) / 2, (ay + by) / 2] as Point,
  along: unit(bx - ax, by - ay),
});

/** عمود الاتجاه along عند point مبتعدًا عن center. */
function outward([x, y]: Point, [ux, uy]: Point, [cx, cy]: Point): Point {
  const sign = -uy * (x - cx) + ux * (y - cy) > 0 ? 1 : -1;
  return [-uy * sign, ux * sign];
}

/**
 * موضع كل عنصر بإحداثيات الرسم (بكسل) وأبعاده، كما في triangle_layout بـ graph_png.py.
 * مقياس واحد للمحورين يجعل أطول ضلع longest بكسلًا، فلا أثر لوحدة الإحداثيات. اسم الرأس خارج المثلث على امتداد
 * منصف زاويته، وتسمية الضلع عند منتصفه خارجه، ومربع القائمة وأقواس الزوايا داخله، والشرطات عمودية على الضلع
 * حول منتصفه، وأسهم التوازي باتجاهه؛ وإن اجتمعا على ضلع أزيحت الأسهم باتجاهه والشرطات بعكسه.
 * تسمية الزاوية على منصفها داخل المثلث في أقرب موضع يتسع لصندوقها بعد القوس، وإلا فخارجه بعد اسم الرأس.
 * صناديق النصوص لا تتقاطع ولا يقطعها خط مرسوم، والرسم يحيط بكل العناصر.
 * في المثلثين: اسم الرأس المشترك مرة واحدة (وفي المتقاطعين بين الضلعين خارج المثلثين)، وضلع المثلث الثاني
 * الواقع فوق ضلع الأول لا يُرسم ثانية، وتسمية جزء من ضلع عند منتصف الجزء.
 * cuts قطع بين نقاط مسماة (figure.cuts): قطع المثلث الداخلية، أو المتوازيات والقواطع بلا مثلثات. اسم النقطة على
 * ضلع المثلث خارجه على عمود الضلع، وعند تقاطع قاطع مع متوازٍ في الزاوية الخارجة عن القاطعين. تسمية الجزء عند
 * منتصفه: خارج المثلث أو خارج القاطعين، وللقطعة الداخلية على أقرب جانبيها.
 * المستطيل قطع بلا مثلثات: anchors نقاط لا يُرسم اسمها، وvertices رؤوس يُرسم اسمها بعيدًا عن center، وتسمياته
 * خارجه (وتسمية القطر فوقه)، وregions مضلعات مظللة تُرسم تحت كل شيء، وtexts نصوص مثبتة عند نقاطها لا تنزلق.
 */
export function triangleLayout(triangles: Triangle[], longest: number, charWidth: number, cuts?: Cuts) {
  const cutPoints = cuts?.points ?? [];
  const cutSegments = cuts?.segments ?? [];
  const extent: Point[] = [
    ...triangles.flatMap((shape) => shape.vertices.map((v): Point => [v.x, v.y])),
    ...cutSegments.flatMap((segment) => segment.ends),
  ];
  const left = Math.min(...extent.map(([x]) => x));
  const top = Math.max(...extent.map(([, y]) => y));
  const lengths = [
    ...triangles.flatMap((shape) =>
      shape.vertices.flatMap((a) => shape.vertices.map((b) => Math.hypot(a.x - b.x, a.y - b.y))),
    ),
    ...cutSegments.map(({ ends: [a, b] }) => Math.hypot(a[0] - b[0], a[1] - b[1])),
  ];
  const scale = longest / Math.max(...lengths);
  const pixel = (x: number, y: number): Point => [round3((x - left) * scale), round3((top - y) * scale)];
  const segments: [Point, Point][] = []; // كل خط مرسوم
  const strokes = (points: Point[]) => points.slice(1).forEach((point, i) => segments.push([points[i], point]));

  const points = new Map<string, Point>(); // مواضع رؤوس المثلثين معًا
  const earlier: [Point, Point][] = []; // أضلاع ما رُسم قبل المثلث
  const borders: [Point, Point][] = []; // الأضلاع والقطع بلا علاماتها

  const drawn = triangles.map((shape) => {
    const place = new Map<string, Point>(shape.vertices.map((v) => [v.name, pixel(v.x, v.y)]));
    const corners = [...place.values()];
    place.forEach((point, name) => points.set(name, point));
    const cx = corners.reduce((sum, p) => sum + p[0], 0) / 3;
    const cy = corners.reduce((sum, p) => sum + p[1], 0) / 3;

    // منتصف الضلع (أو جزئه) واتجاهه وعموده الخارج من المثلث
    const sideFrame = ([a, b]: [string, string], at: Map<string, Point> = place) => {
      const [ax, ay] = at.get(a)!;
      const [bx, by] = at.get(b)!;
      const [mx, my] = [(ax + bx) / 2, (ay + by) / 2];
      const [ux, uy] = unit(bx - ax, by - ay);
      const sign = -uy * (mx - cx) + ux * (my - cy) > 0 ? 1 : -1;
      return { mx, my, ux, uy, nx: -uy * sign, ny: ux * sign };
    };

    // الرأس وطولا ضلعيه واتجاهاهما ومنصف زاويته الداخلة
    const corner = (name: string) => {
      const [vx, vy] = place.get(name)!;
      const legs = [...place].filter(([other]) => other !== name).map(([, [x, y]]): Point => [x - vx, y - vy]);
      const [p, q] = legs.map(([dx, dy]) => Math.hypot(dx, dy));
      const [[ax, ay], [bx, by]] = legs.map(([dx, dy]) => unit(dx, dy));
      return { vx, vy, p, q, ax, ay, bx, by, bisector: unit(ax + bx, ay + by) };
    };

    const squares = shape.right_angles.map((vertex) => {
      const { vx, vy, p, q, ax, ay, bx, by } = corner(vertex);
      return { vertex, points: squareAt([vx, vy], [ax, ay], [bx, by], p, q) };
    });

    // قوس أو أكثر لكل زاوية معلَّمة، وتسميتها المطلوب موضعها
    const angles = (shape.arcs ?? []).map(({ vertex, count, text }) => {
      const { vx, vy, p, q, ax, ay, bx, by, bisector } = corner(vertex);
      const { radius, paths } = arcsAt([vx, vy], [ax, ay], [bx, by], p, q, count);
      const arcs = paths.map((points) => ({ vertex, points }));
      const toOpposite = (p * q * Math.hypot(ax + bx, ay + by)) / (p + q);
      const outer = radius + (count - 1) * 3.5;
      const origin: Point = [vx, vy];
      return { arcs, label: text ? { vertex, text, origin, bisector, outer, toOpposite } : null };
    });
    const arcs = angles.flatMap((angle) => angle.arcs);

    // إزاحة كل ضلع يجمع العلامتين، باتجاه سهمه
    const sideKey = (side: [string, string]) => [...side].sort().join("");
    const marked = new Set(shape.ticks.map(({ side }) => sideKey(side)));
    const shifts = new Map<string, Point>(
      (shape.parallels ?? [])
        .filter(({ side }) => marked.has(sideKey(side)))
        .map(({ side }): [string, Point] => {
          const { ux, uy } = sideFrame(side);
          return [sideKey(side), [ux * 9, uy * 9]];
        }),
    );
    const parallels = (shape.parallels ?? []).flatMap(({ side, count }) => {
      const { mx, my, ux, uy, nx, ny } = sideFrame(side);
      const [sx, sy] = shifts.get(sideKey(side)) ?? [0, 0];
      return arrowsAt([mx + sx, my + sy], [ux, uy], [nx, ny], count).map((points) => ({ side: side.join(""), points }));
    });
    const ticks = shape.ticks.flatMap(({ side, count }) => {
      const { mx, my, ux, uy, nx, ny } = sideFrame(side);
      const [sx, sy] = shifts.get(sideKey(side)) ?? [0, 0];
      return ticksAt([mx - sx, my - sy], [ux, uy], [nx, ny], count).map((points) => ({ side: side.join(""), points }));
    });

    const sides = corners.map((p, i): [Point, Point] => [p, corners[(i + 1) % corners.length]]);
    const uncovered = sides.filter((side) => !earlier.some((prev) => covers(prev, side)));
    const outline: Point[][] = uncovered.length === 3 ? [[...corners, corners[0]]] : uncovered;
    earlier.push(...sides);
    borders.push(...sides);

    outline.forEach(strokes);
    [...squares, ...arcs, ...parallels, ...ticks].forEach(({ points }) => strokes(points));
    const wanted = angles.flatMap((angle) => (angle.label ? [angle.label] : []));
    return { shape, place, corners, outline, sideFrame, corner, squares, arcs, parallels, ticks, wanted };
  });

  // القطع: نقاطها المسماة وخطوطها وعلاماتها
  const added = cutPoints.map((p) => pixel(p.x, p.y));
  const vertices = cuts?.vertices ?? [];
  const spots = new Map<string, Point>([
    ...points,
    ...cutPoints.map((p, i): [string, Point] => [p.name, added[i]]),
    ...[...(cuts?.anchors ?? []), ...vertices].map((p): [string, Point] => [p.name, pixel(p.x, p.y)]),
  ]);
  const middleOfShape = cuts?.center ? pixel(...cuts.center) : null;
  const center: Point = middleOfShape ?? [
    added.reduce((sum, p) => sum + p[0], 0) / added.length,
    added.reduce((sum, p) => sum + p[1], 0) / added.length,
  ];
  const lines = cutSegments.map(({ ends: [a, b] }): [Point, Point] => [pixel(...a), pixel(...b)]);
  borders.push(...lines);
  const angleAt = ({ vertex, arms }: { vertex: string; arms: [string, string] }) => {
    const [vx, vy] = spots.get(vertex)!;
    const [first, second] = arms.map((name) => {
      const [x, y] = spots.get(name)!;
      return { length: Math.hypot(x - vx, y - vy), way: unit(x - vx, y - vy) };
    });
    return [[vx, vy] as Point, first.way, second.way, first.length, second.length] as const;
  };
  const sideOf = (side: [string, string]) => [spots.get(side[0])!, spots.get(side[1])!] as const;
  const cutSquares = (cuts?.squares ?? []).map((item) => ({ vertex: item.vertex, points: squareAt(...angleAt(item)) }));
  const cutArcs = (cuts?.arcs ?? []).flatMap((item) =>
    arcsAt(...angleAt(item), item.count).paths.map((points) => ({ vertex: item.vertex, points })),
  );
  const cutTicks = (cuts?.ticks ?? []).flatMap(({ side, count }) => {
    const { middle, along } = between(...sideOf(side));
    return ticksAt(middle, along, [-along[1], along[0]], count).map((points) => ({ side: side.join(""), points }));
  });
  const cutArrows = cutSegments.flatMap(({ arrows }, i) => {
    const { middle, along } = between(...lines[i]);
    return arrowsAt(middle, along, [-along[1], along[0]], arrows ?? 0);
  });
  [...lines, ...cutArrows, ...[...cutTicks, ...cutSquares, ...cutArcs].map((item) => item.points)].forEach(strokes);

  const boxes: Box[] = [];
  const free = (box: Box) => {
    const grown = grow(box, GAP);
    return !boxes.some((other) => boxesOverlap(grown, other)) && !segments.some(([a, b]) => segmentHitsBox(a, b, grown));
  };
  const keep = <T extends { box: Box }>(item: T) => {
    boxes.push(item.box);
    return item;
  };
  // اسم نقطة (أو تسمية زاويتها خارج المثلث) حولها
  const nameAt = (point: Point, ways: Point[], text: string, start = NAME_REACH, limit = SLIDE_LIMIT) =>
    settle(point, ways, () => start, text, charWidth, free, NAME_TURNS, limit);
  // تسمية قطعة عند منتصفها، لا يفصلها عنها ضلع ولا قطعة
  const labelAt = (middle: Point, ways: Point[], text: string) => {
    const first = ([wx, wy]: Point) =>
      8 + (Math.abs(wx) * text.length * charWidth) / 2 + (Math.abs(wy) * BOX_HEIGHT) / 2;
    const beside = (box: Box) => {
      const center: Point = [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2];
      return free(box) && !borders.some(([a, b]) => crosses(middle, center, a, b));
    };
    return settle(middle, ways, first, text, charWidth, free, LABEL_TURNS, SLIDE_LIMIT, beside);
  };

  // عمود الخارج إن كانت القطعة على ضلع مثلث
  const outside = (start: Point, end: Point): Point | null => {
    for (const { corners } of drawn) {
      for (let i = 0; i < corners.length; i++) {
        const [a, b] = [corners[i], corners[(i + 1) % corners.length]];
        if (covers([a, b], [start, end])) return away(a, b, corners);
      }
    }
    return null;
  };

  // النصوص المثبتة عند نقاطها قبل غيرها، فيتجنبها ما بعدها
  const cutTexts = (cuts?.texts ?? []).map(({ x, y, text }) => {
    const spot = pixel(x, y);
    return keep({ text, center: spot, box: boxAt(spot, text, charWidth) });
  });

  // أسماء نقاط القطع أولًا فتلاصق نقاطها
  const cutNames = cutPoints.map(({ name }) => {
    const point = spots.get(name)!;
    const way = outside(point, point);
    let ways: Point[] = way ? [way] : [];
    if (!way) {
      // تقاطع متوازٍ (ذي الأسهم) مع قاطع
      const [[px, py], [tx, ty]] = cutSegments
        .map(({ arrows }, i) => ({ arrows, line: lines[i] }))
        .filter(({ line }) => covers(line, [point, point]))
        .sort((a, b) => Number(!a.arrows) - Number(!b.arrows))
        .map(({ line }) => between(...line).along);
      const [nx, ny] = outward(point, [tx, ty], center);
      const sign = px * nx + py * ny < 0 ? -1 : 1;
      ways = [unit(sign * px + tx, sign * py + ty), unit(sign * px - tx, sign * py - ty)];
    }
    const { center: at, box } = nameAt(point, ways, name);
    return keep({ name, center: at, box });
  });

  // تسميات الأضلاع ثم أسماء الرؤوس ثم تسميات الزوايا: كلٌّ يتجنب ما سبقه
  const cutLabels = (cuts?.labels ?? []).map(({ side, text }) => {
    const [start, end] = sideOf(side);
    const { middle, along } = between(start, end);
    const [ux, uy] = along;
    const way = outside(start, end);
    // قطعة داخلية: أقرب الجانبين
    // القطر (منتصفه مركز المستطيل): فوقه أولًا
    const diagonal = middleOfShape && Math.hypot(middle[0] - center[0], middle[1] - center[1]) < 0.5;
    const apart: Point[] = diagonal ? [ux < 0 ? [-uy, ux] : [uy, -ux]] : [outward(middle, along, center)];
    const ways: Point[] = way ? [way] : triangles.length ? [[-uy, ux], [uy, -ux]] : apart;
    const { center: at, box } = labelAt(middle, ways, text);
    return keep({ text, center: at, box });
  });
  const vertexNames = vertices.map(({ name }) => {
    const [x, y] = spots.get(name)!;
    const { center: at, box } = nameAt([x, y], [unit(x - center[0], y - center[1])], name);
    return keep({ name, center: at, box });
  });
  const sideLabels = drawn.map(({ shape, place, sideFrame }) =>
    [...shape.labels, ...(shape.part_labels ?? [])].map(({ side, text }) => {
      const { mx, my, nx, ny } = sideFrame(side, new Map([...points, ...place]));
      const { center, box } = labelAt([mx, my], [[nx, ny]], text);
      return keep({ text, center, box });
    }),
  );
  const named = new Map<string, { way: Point; reach: number }>(); // اتجاه اسم الرأس وبُعده
  const names = drawn.map(({ place, corner }, index) =>
    [...place.keys()]
      .filter((name) => !named.has(name))
      .map((name) => {
        const { vx, vy, ax, ay, bx, by, bisector } = corner(name);
        // متقابلتان بالرأس: الاسم بين الضلعين خارج المثلثين
        const opposite = drawn.slice(index + 1).some((other) => {
          if (!other.place.has(name)) return false;
          const [ox, oy] = other.corner(name).bisector;
          return bisector[0] * ox + bisector[1] * oy < -0.99;
        });
        let ways: Point[] = opposite
          ? [unit(ax - bx, ay - by), unit(bx - ax, by - ay)]
          : [[-bisector[0], -bisector[1]]];
        // رأس على ضلع المثلث الأول: اسمه على عمود ذلك الضلع خارجًا، لصيقًا بنقطته
        for (const other of drawn.slice(0, index).filter((o) => !o.place.has(name))) {
          other.corners.forEach((start, i) => {
            const end = other.corners[(i + 1) % 3];
            if (covers([start, end], [[vx, vy]])) ways = [away(start, end, other.corners)];
          });
        }
        const best = nameAt([vx, vy], ways, name);
        named.set(name, best);
        return keep({ name, center: best.center, box: best.box });
      }),
  );
  const angleLabels = drawn.map(({ corners, wanted }) =>
    wanted.map(({ vertex, text, origin, bisector: [dx, dy], outer, toOpposite }) => {
      for (let step = 0; step < Math.floor((toOpposite - outer) * 2); step++) {
        const reach = outer + step / 2;
        const center: Point = [origin[0] + dx * reach, origin[1] + dy * reach];
        const box = boxAt(center, text, charWidth);
        const [x0, y0, x1, y1] = grow(box, GAP);
        const around: Point[] = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]];
        if (around.every((p) => inside(p, corners)) && free(box)) return keep({ vertex, text, center, box });
      }
      // يبدأ من موضع الاسم نفسه، فيتجاوز صندوقه أولًا
      const { way, reach: after } = named.get(vertex)!;
      const limit = SLIDE_LIMIT + past(way, vertex, text, charWidth);
      const { center, box } = nameAt(origin, [way], text, after, limit);
      return keep({ vertex, text, center, box });
    }),
  );

  // الإزاحة بعدد صحيح من البكسلات، كما في صورة Word
  const xs = [...segments.flatMap(([a, b]) => [a[0], b[0]]), ...boxes.flatMap((b) => [b[0], b[2]])];
  const ys = [...segments.flatMap(([a, b]) => [a[1], b[1]]), ...boxes.flatMap((b) => [b[1], b[3]])];
  const [ox, oy] = [Math.ceil(EDGE - Math.min(...xs)), Math.ceil(EDGE - Math.min(...ys))];
  const at = ([x, y]: Point): Point => [x + ox, y + oy];
  const placed = (center: Point, box: Box) => {
    const [x, y] = at(center);
    return { x, y, box: [box[0] + ox, box[1] + oy, box[2] + ox, box[3] + oy] as Box };
  };
  const path = (points: Point[]) =>
    points
      .map(at)
      .map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`)
      .join("");

  return {
    width: Math.ceil(Math.max(...xs) + ox + EDGE),
    height: Math.ceil(Math.max(...ys) + oy + EDGE),
    cuts: {
      lines: lines.map(([a, b]) => {
        const [[x1, y1], [x2, y2]] = [at(a), at(b)];
        return { x1, y1, x2, y2 };
      }),
      squares: cutSquares.map(({ vertex, points }) => ({ vertex, d: path(points) })),
      arcs: cutArcs.map(({ vertex, points }) => ({ vertex, d: path(points) })),
      parallels: cutArrows.map((points) => ({ d: path(points) })),
      ticks: cutTicks.map(({ side, points }) => {
        const [[x1, y1], [x2, y2]] = [at(points[0]), at(points[1])];
        return { side, x1, y1, x2, y2 };
      }),
      names: [...cutNames, ...vertexNames].map(({ name, center, box }) => ({ name, ...placed(center, box) })),
      texts: cutTexts.map(({ text, center, box }) => ({ text, ...placed(center, box) })),
      regions: (cuts?.regions ?? []).map((region) => ({ d: `${path(region.map((p) => pixel(...p)))}Z` })),
      labels: cutLabels.map(({ text, center, box }) => ({ text, ...placed(center, box) })),
    },
    shapes: drawn.map(({ corners, outline, squares, arcs, parallels, ticks }, i) => ({
      corners: corners.map(at),
      // مغلق حين تُرسم أضلاعه الثلاثة، وإلا فالأضلاع غير المغطاة وحدها
      outline: outline[0].length === 4 ? `${path(corners)}Z` : outline.map(path).join(""),
      squares: squares.map(({ vertex, points }) => ({ vertex, d: path(points) })),
      arcs: arcs.map(({ vertex, points }) => ({ vertex, d: path(points) })),
      parallels: parallels.map(({ side, points }) => ({ side, d: path(points) })),
      ticks: ticks.map(({ side, points }) => {
        const [[x1, y1], [x2, y2]] = [at(points[0]), at(points[1])];
        return { side, x1, y1, x2, y2 };
      }),
      names: names[i].map(({ name, center, box }) => ({ name, ...placed(center, box) })),
      labels: sideLabels[i].map(({ text, center, box }) => ({ text, ...placed(center, box) })),
      angleLabels: angleLabels[i].map(({ vertex, text, center, box }) => ({ vertex, text, ...placed(center, box) })),
    })),
  };
}
