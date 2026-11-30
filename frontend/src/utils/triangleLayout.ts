import type { Triangle } from "@/stores/papers";

type Point = [number, number];

const path = (points: Point[]) => points.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join("");

/**
 * موضع كل عنصر في المثلث بإحداثيات الرسم (بكسل)، كما في triangle_layout بـ graph_png.py.
 * اسم الرأس خارج المثلث على امتداد الخط من مركزه، وتسمية الضلع عند منتصفه خارجه،
 * ومربع القائمة وأقواس الزوايا داخله، وتسمية الزاوية على منصفها بعد القوس، والشرطات عمودية على الضلع
 * حول منتصفه، وأسهم التوازي باتجاهه؛ وإن اجتمعا على ضلع أزيحت الأسهم باتجاهه والشرطات بعكسه.
 */
export function triangleLayout(shape: Triangle, toScreen: (x: number, y: number) => Point, charWidth: number, height: number) {
  const place = new Map<string, Point>(shape.vertices.map((v) => [v.name, toScreen(v.x, v.y)]));
  const points = [...place.values()];
  const cx = points.reduce((sum, p) => sum + p[0], 0) / 3;
  const cy = points.reduce((sum, p) => sum + p[1], 0) / 3;
  const unit = (dx: number, dy: number): Point => [dx / Math.hypot(dx, dy), dy / Math.hypot(dx, dy)];

  // منتصف الضلع واتجاهه وعموده الخارج من المثلث
  const sideFrame = ([a, b]: [string, string]) => {
    const [ax, ay] = place.get(a)!;
    const [bx, by] = place.get(b)!;
    const [mx, my] = [(ax + bx) / 2, (ay + by) / 2];
    const [ux, uy] = unit(bx - ax, by - ay);
    const sign = -uy * (mx - cx) + ux * (my - cy) > 0 ? 1 : -1;
    return { mx, my, ux, uy, nx: -uy * sign, ny: ux * sign };
  };

  // قوس أو أكثر لكل زاوية معلَّمة، وتسميتها
  const angles = (shape.arcs ?? []).map(({ vertex, count, text }) => {
    const [vx, vy] = place.get(vertex)!;
    const legs = [...place].filter(([other]) => other !== vertex).map(([, [x, y]]): Point => [x - vx, y - vy]);
    const [p, q] = legs.map(([dx, dy]) => Math.hypot(dx, dy));
    const [[ax, ay], [bx, by]] = legs.map(([dx, dy]) => unit(dx, dy));
    const start = Math.atan2(ay, ax);
    const sweep = Math.atan2(ax * by - ay * bx, ax * bx + ay * by); // الزاوية الداخلة بإشارتها
    const radius = Math.min(14, p / 4, q / 4);
    const arcs = Array.from({ length: count }, (_, i) => {
      const r = radius + i * 3.5;
      const sampled = Array.from({ length: 17 }, (_, step): Point => {
        const t = start + (sweep * step) / 16;
        return [vx + r * Math.cos(t), vy + r * Math.sin(t)];
      });
      return { vertex, d: path(sampled) };
    });
    if (!text) return { arcs, label: null };
    const [dx, dy] = unit(ax + bx, ay + by);
    const outer = radius + (count - 1) * 3.5;
    const wanted = outer + 4 + (Math.abs(dx) * text.length * charWidth) / 2 + (Math.abs(dy) * height) / 2;
    const toOpposite = (p * q * Math.hypot(ax + bx, ay + by)) / (p + q);
    const reach = Math.min(wanted, toOpposite * 0.8);
    return { arcs, label: { vertex, text, x: vx + dx * reach, y: vy + dy * reach } };
  });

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

  return {
    arcs: angles.flatMap((angle) => angle.arcs),
    angleLabels: angles.flatMap((angle) => (angle.label ? [angle.label] : [])),
    parallels: (shape.parallels ?? []).flatMap(({ side, count }) => {
      const { mx, my, ux, uy, nx, ny } = sideFrame(side);
      const [sx, sy] = shifts.get(sideKey(side)) ?? [0, 0];
      return Array.from({ length: count }, (_, i) => {
        const shift = (i - (count - 1) / 2) * 7;
        const [x, y] = [mx + sx + ux * shift, my + sy + uy * shift];
        const wing = (w: number): Point => [x - ux * 3 + nx * w, y - uy * 3 + ny * w];
        return { side: side.join(""), d: path([wing(4.5), [x + ux * 3, y + uy * 3], wing(-4.5)]) };
      });
    }),
    outline: `${path(points)}Z`,
    names: [...place].map(([name, [x, y]]) => {
      const [ux, uy] = unit(x - cx, y - cy);
      return { name, x: x + ux * 12, y: y + uy * 12 };
    }),
    labels: shape.labels.map(({ side, text }) => {
      const { mx, my, nx, ny } = sideFrame(side);
      const reach = 8 + (Math.abs(nx) * text.length * charWidth) / 2 + (Math.abs(ny) * height) / 2;
      return { text, x: mx + nx * reach, y: my + ny * reach };
    }),
    squares: shape.right_angles.map((vertex) => {
      const [vx, vy] = place.get(vertex)!;
      const legs = [...place].filter(([other]) => other !== vertex).map(([, [x, y]]): Point => [x - vx, y - vy]);
      const size = Math.min(10, ...legs.map(([dx, dy]) => Math.hypot(dx, dy) / 4));
      const [[ax, ay], [bx, by]] = legs.map(([dx, dy]) => unit(dx, dy));
      const d = path([
        [vx + ax * size, vy + ay * size],
        [vx + (ax + bx) * size, vy + (ay + by) * size],
        [vx + bx * size, vy + by * size],
      ]);
      return { vertex, d };
    }),
    ticks: shape.ticks.flatMap(({ side, count }) => {
      const { mx, my, ux, uy, nx, ny } = sideFrame(side);
      const [sx, sy] = shifts.get(sideKey(side)) ?? [0, 0];
      return Array.from({ length: count }, (_, i) => {
        const shift = (i - (count - 1) / 2) * 4;
        const [x, y] = [mx - sx + ux * shift, my - sy + uy * shift];
        return { side: side.join(""), x1: x - nx * 5, y1: y - ny * 5, x2: x + nx * 5, y2: y + ny * 5 };
      });
    }),
  };
}
