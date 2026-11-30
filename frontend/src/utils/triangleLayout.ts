import type { Triangle } from "@/stores/papers";

type Point = [number, number];

const path = (points: Point[]) => points.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join("");

/**
 * موضع كل عنصر في المثلث بإحداثيات الرسم (بكسل)، كما في triangle_layout بـ graph_png.py.
 * اسم الرأس خارج المثلث على امتداد الخط من مركزه، وتسمية الضلع عند منتصفه خارجه،
 * ومربع القائمة داخله، والشرطات عمودية على الضلع حول منتصفه.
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

  return {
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
      return Array.from({ length: count }, (_, i) => {
        const shift = (i - (count - 1) / 2) * 4;
        const [x, y] = [mx + ux * shift, my + uy * shift];
        return { side: side.join(""), x1: x - nx * 5, y1: y - ny * 5, x2: x + nx * 5, y2: y + ny * 5 };
      });
    }),
  };
}
