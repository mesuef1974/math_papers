import { describe, expect, it } from "vitest";
import type { Triangle } from "@/stores/papers";
import { boxesOverlap, segmentHitsBox, TRIANGLE_SIDE, TRIANGLE_SIDE_COMPACT, triangleLayout } from "./triangleLayout";

type Vertex = [string, number, number];

const shape = (vertices: Vertex[], extra: Partial<Triangle>, k: number): Triangle => ({
  vertices: vertices.map(([name, x, y]) => ({ name, x: x * k, y: y * k })),
  labels: [],
  right_angles: [],
  ticks: [],
  ...extra,
});
const arc = (vertex: string, text: string, count = 1) => ({ vertex, count, text });

// الحالات أ وب وج من معاينة #237، ومثلث عادي
const CASES = {
  small: (k = 1) =>
    shape([["D", 0, 0], ["E", 2, 0], ["F", 0, 1]], { right_angles: ["D"], arcs: [arc("E", "27°"), arc("F", "y", 2)] }, k),
  acute: (k = 1) => shape([["K", 0, 0], ["L", 9, 0], ["M", 8, 1]], { arcs: [arc("K", "6°")] }, k),
  apex: (k = 1) => shape([["P", 0, 0], ["Q", 6, 0], ["R", 3, 5]], { arcs: [arc("R", "2x")] }, k),
  plain: (k = 1) =>
    shape(
      [["A", 0, 0], ["B", 5, 0], ["C", 1, 4]],
      {
        arcs: [arc("B", "40°")],
        labels: [
          { side: ["A", "B"], text: "x + 1" },
          { side: ["A", "C"], text: "12" },
        ],
        parallels: [{ side: ["B", "C"], count: 1 }],
      },
      k,
    ),
};

type Point = [number, number];
const cross = (a: Point, b: Point, p: Point) => (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]);
const inside = (p: Point, [a, b, c]: Point[]) => {
  const turns = [cross(a, b, p), cross(b, c, p), cross(c, a, p)];
  return turns.every((t) => t >= 0) || turns.every((t) => t <= 0);
};

describe("triangleLayout", () => {
  for (const [name, build] of Object.entries(CASES)) {
    for (const side of [TRIANGLE_SIDE, TRIANGLE_SIDE_COMPACT]) {
      it(`${name} بضلع ${side}: لا يتقاطع صندوقان ولا يقطع صندوق ضلعًا`, () => {
        const { shapes, width, height } = triangleLayout([build()], side, 9);
        const [out] = shapes;
        const boxes = [...out.names, ...out.labels, ...out.angleLabels].map((t) => t.box);
        expect(boxes.length).toBeGreaterThanOrEqual(4);
        boxes.forEach((a, i) => boxes.slice(i + 1).forEach((b) => expect(boxesOverlap(a, b)).toBe(false)));
        const [a, b, c] = out.corners;
        for (const box of boxes) {
          for (const [p, q] of [[a, b], [b, c], [c, a]]) expect(segmentHitsBox(p, q, box)).toBe(false);
          expect(box[0] >= 0 && box[1] >= 0 && box[2] <= width && box[3] <= height).toBe(true);
        }
      });
    }

    it(`${name}: مثلثان متشابهان بمقياسين يعطيان الإحداثيات البكسلية نفسها`, () => {
      expect(triangleLayout([build(10)], TRIANGLE_SIDE, 9)).toEqual(triangleLayout([build(1)], TRIANGLE_SIDE, 9));
    });
  }

  it("تسمية 6° خارج المثلث الحاد، وتسمية 40° داخل العادي", () => {
    for (const [build, expected] of [[CASES.acute, false], [CASES.plain, true]] as const) {
      const [out] = triangleLayout([build()], TRIANGLE_SIDE, 9).shapes;
      const [label] = out.angleLabels;
      expect(inside([label.x, label.y], out.corners)).toBe(expected);
    }
  });
});
