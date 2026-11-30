import type { Triangle } from "@/stores/papers";

type Point = [number, number];
export type Box = [number, number, number, number]; // يسار، أعلى، يمين، أسفل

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

/** أقرب موضع على الشعاع من start يكون صندوق النص فيه خاليًا. */
function slide(origin: Point, way: Point, start: number, text: string, charWidth: number, free: (box: Box) => boolean) {
  for (let reach = start; ; reach += 0.5) {
    const center: Point = [origin[0] + way[0] * reach, origin[1] + way[1] * reach];
    const box = boxAt(center, text, charWidth);
    if (free(box)) return { center, box, reach };
  }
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
 */
export function triangleLayout(triangles: Triangle[], longest: number, charWidth: number) {
  const vertices = triangles.flatMap((shape) => shape.vertices);
  const left = Math.min(...vertices.map((v) => v.x));
  const top = Math.max(...vertices.map((v) => v.y));
  const lengths = triangles.flatMap((shape) =>
    shape.vertices.flatMap((a) => shape.vertices.map((b) => Math.hypot(a.x - b.x, a.y - b.y))),
  );
  const scale = longest / Math.max(...lengths);
  const segments: [Point, Point][] = []; // كل خط مرسوم
  const strokes = (points: Point[]) => points.slice(1).forEach((point, i) => segments.push([points[i], point]));

  const points = new Map<string, Point>(); // مواضع رؤوس المثلثين معًا
  const earlier: [Point, Point][] = []; // أضلاع ما رُسم قبل المثلث

  const drawn = triangles.map((shape) => {
    const place = new Map<string, Point>(
      shape.vertices.map((v) => [v.name, [round3((v.x - left) * scale), round3((top - v.y) * scale)]]),
    );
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
      const size = Math.min(10, p / 4, q / 4);
      const points: Point[] = [
        [vx + ax * size, vy + ay * size],
        [vx + (ax + bx) * size, vy + (ay + by) * size],
        [vx + bx * size, vy + by * size],
      ];
      return { vertex, points };
    });

    // قوس أو أكثر لكل زاوية معلَّمة، وتسميتها المطلوب موضعها
    const angles = (shape.arcs ?? []).map(({ vertex, count, text }) => {
      const { vx, vy, p, q, ax, ay, bx, by, bisector } = corner(vertex);
      const start = Math.atan2(ay, ax);
      const sweep = Math.atan2(ax * by - ay * bx, ax * bx + ay * by); // الزاوية الداخلة بإشارتها
      const radius = Math.min(14, p / 4, q / 4);
      const arcs = Array.from({ length: count }, (_, i) => {
        const r = radius + i * 3.5;
        const points = Array.from({ length: 17 }, (_, step): Point => {
          const t = start + (sweep * step) / 16;
          return [vx + r * Math.cos(t), vy + r * Math.sin(t)];
        });
        return { vertex, points };
      });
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
      return Array.from({ length: count }, (_, i) => {
        const shift = (i - (count - 1) / 2) * 7;
        const [x, y] = [mx + sx + ux * shift, my + sy + uy * shift];
        const wing = (w: number): Point => [x - ux * 3 + nx * w, y - uy * 3 + ny * w];
        const points: Point[] = [wing(4.5), [x + ux * 3, y + uy * 3], wing(-4.5)];
        return { side: side.join(""), points };
      });
    });
    const ticks = shape.ticks.flatMap(({ side, count }) => {
      const { mx, my, ux, uy, nx, ny } = sideFrame(side);
      const [sx, sy] = shifts.get(sideKey(side)) ?? [0, 0];
      return Array.from({ length: count }, (_, i) => {
        const shift = (i - (count - 1) / 2) * 4;
        const [x, y] = [mx - sx + ux * shift, my - sy + uy * shift];
        const points: [Point, Point] = [
          [x - nx * 5, y - ny * 5],
          [x + nx * 5, y + ny * 5],
        ];
        return { side: side.join(""), points };
      });
    });

    const sides = corners.map((p, i): [Point, Point] => [p, corners[(i + 1) % corners.length]]);
    const uncovered = sides.filter((side) => !earlier.some((prev) => covers(prev, side)));
    const outline: Point[][] = uncovered.length === 3 ? [[...corners, corners[0]]] : uncovered;
    earlier.push(...sides);

    outline.forEach(strokes);
    [...squares, ...arcs, ...parallels, ...ticks].forEach(({ points }) => strokes(points));
    const wanted = angles.flatMap((angle) => (angle.label ? [angle.label] : []));
    return { shape, place, corners, outline, sideFrame, corner, squares, arcs, parallels, ticks, wanted };
  });

  const boxes: Box[] = [];
  const free = (box: Box) => {
    const grown = grow(box, GAP);
    return !boxes.some((other) => boxesOverlap(grown, other)) && !segments.some(([a, b]) => segmentHitsBox(a, b, grown));
  };
  const keep = <T extends { box: Box }>(item: T) => {
    boxes.push(item.box);
    return item;
  };

  // تسميات الأضلاع ثم أسماء الرؤوس ثم تسميات الزوايا: كلٌّ يتجنب ما سبقه
  const sideLabels = drawn.map(({ shape, place, sideFrame }) =>
    [...shape.labels, ...(shape.part_labels ?? [])].map(({ side, text }) => {
      const { mx, my, nx, ny } = sideFrame(side, new Map([...points, ...place]));
      const start = 8 + (Math.abs(nx) * text.length * charWidth) / 2 + (Math.abs(ny) * BOX_HEIGHT) / 2;
      const { center, box } = slide([mx, my], [nx, ny], start, text, charWidth, free);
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
        const best = ways
          .map((way) => ({ way, ...slide([vx, vy], way, 12, name, charWidth, free) }))
          .reduce((a, b) => (b.reach < a.reach ? b : a));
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
      const { way, reach: after } = named.get(vertex)!;
      const { center, box } = slide(origin, way, after, text, charWidth, free);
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
