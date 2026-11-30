// شكل مثبت من كل نوع (عمود، منصف، قواطع بمتوازيين وبثلاثة، وضيّقان يميل نصهما أو ينتقل) وناتجه؛ القيم نفسها في
// apps/papers/tests/test_graphs.py (cut_figure وCUT_LAYOUTS)
import type { Cuts, Triangle } from "@/stores/papers";

type Sided = [string, string, string]; // طرفا الضلع أو الجزء ونصه
type Segment = [number, number, number, number];

const sided = ([a, b, text]: Sided) => ({ side: [a, b] as [string, string], text });
const point = ([name, x, y]: [string, number, number]) => ({ name, x, y });
const cutsOf = (points: [string, number, number][], lines: [Segment, number][], labels: Sided[], extra: Partial<Cuts> = {}): Cuts => ({
  points: points.map(point),
  segments: lines.map(([[a, b, c, d], arrows]) => ({ ends: [[a, b], [c, d]], arrows })),
  labels: labels.map(sided),
  ticks: [],
  squares: [],
  arcs: [],
  ...extra,
});
const triangle = (vertices: [string, number, number][], labels: Sided[], right: string[] = []): Triangle => ({
  vertices: vertices.map(point),
  labels: labels.map(sided),
  right_angles: right,
  ticks: [],
  arcs: [],
  parallels: [],
  part_labels: [],
});

export type CutName = "altitude" | "bisector" | "two" | "three" | "short" | "narrow";

export const CUT_FIGURES: Record<CutName, { triangles: Triangle[]; cuts: Cuts }> = {
  altitude: {
    triangles: [triangle([["C", 0, 0], ["A", 4, 0], ["B", 0, 3]], [["C", "A", "4"]], ["C"])],
    cuts: cutsOf(
      [["D", 1.44, 1.92]],
      [[[0, 0, 1.44, 1.92], 0]],
      [["A", "D", "3.2"], ["D", "B", "1.8"], ["C", "D", "h"]],
      { squares: [{ vertex: "D", arms: ["C", "A"] }] },
    ),
  },
  bisector: {
    triangles: [triangle([["A", 2, 4], ["B", 0, 0], ["C", 7, 0]], [["A", "B", "6"], ["A", "C", "9"]])],
    cuts: cutsOf([["D", 2.8785, 0]], [[[2, 4, 2.8785, 0], 0]], [["B", "D", "4"], ["D", "C", "x"]], {
      arcs: [
        { vertex: "A", arms: ["B", "D"], count: 1 },
        { vertex: "A", arms: ["D", "C"], count: 1 },
      ],
    }),
  },
  two: {
    triangles: [],
    cuts: cutsOf(
      [["A", 1, 3], ["B", 0, 0], ["C", 4, 3], ["D", 6, 0]],
      [
        [[0.1, 3, 4.9, 3], 1],
        [[-0.9, 0, 6.9, 0], 1],
        [[1.15, 3.45, -0.15, -0.45], 0],
        [[3.7, 3.45, 6.3, -0.45], 0],
      ],
      [["A", "B", "4"], ["C", "D", "6"]],
    ),
  },
  three: {
    triangles: [],
    cuts: cutsOf(
      [["A", 1, 5], ["B", 0.6, 3], ["C", 0, 0], ["D", 4, 5], ["E", 4.8, 3], ["F", 6, 0]],
      [
        [[0.1, 5, 4.9, 5], 1],
        [[-0.3, 3, 5.7, 3], 1],
        [[-0.9, 0, 6.9, 0], 1],
        [[1.15, 5.75, -0.15, -0.75], 0],
        [[3.7, 5.75, 6.3, -0.75], 0],
      ],
      [["A", "B", "4"], ["B", "C", "6"], ["D", "E", "x"], ["E", "F", "9"]],
    ),
  },
  // جزء أقصر من تسميته: تميل عن عمود قطعتها
  short: {
    triangles: [triangle([["A", 0, 12], ["B", 0, -75], ["C", 30, 0]], [], ["C"])],
    cuts: cutsOf(
      [["D", 0, 0]],
      [[[30, 0, 0, 0], 0]],
      [["A", "D", "12"], ["D", "B", "75"], ["C", "D", "2x+1"]],
      { squares: [{ vertex: "D", arms: ["C", "B"] }] },
    ),
  },
  // شريط أضيق من تسميته خارج القاطع، فتنتقل إلى جانبه الآخر
  narrow: {
    triangles: [],
    cuts: cutsOf(
      [["A", 1, 5], ["B", 0.72, 3.6], ["C", 0, 0], ["D", 4, 5], ["E", 4.56, 3.6], ["F", 6, 0]],
      [
        [[0.1, 5, 4.9, 5], 1],
        [[-0.18, 3.6, 5.46, 3.6], 1],
        [[-0.9, 0, 6.9, 0], 1],
        [[1.15, 5.75, -0.15, -0.75], 0],
        [[3.7, 5.75, 6.3, -0.75], 0],
      ],
      [["A", "B", "4"], ["B", "C", "6"], ["D", "E", "x"], ["E", "F", "9"]],
    ),
  },
};

// أبعاد الرسم، ثم النصوص بمراكزها: أسماء نقاط القطع وتسمياتها ثم أسماء رؤوس المثلث وتسميات أضلاعه
export const CUT_LAYOUTS: Record<CutName, { size: [number, number]; texts: [string, number, number][] }> = {
  altitude: {
    size: [186, 163],
    texts: [
      ["D", 80.24, 52.68], ["3.2", 131.9, 79.8], ["1.8", 59.9, 25.8], ["h", 59.52, 108.64],
      ["C", 11.16, 141.84], ["A", 175.38, 136.79], ["B", 14.41, 13.82], ["4", 92.0, 150.0],
    ],
  },
  bisector: {
    size: [223, 158],
    texts: [
      ["D", 95.02, 139.86], ["4", 58.01, 144.86], ["x", 148.01, 144.86], ["A", 69.85, 13.28],
      ["B", 10.79, 134.17], ["C", 212.32, 131.83], ["6", 32.36, 69.25], ["9", 147.86, 62.5],
    ],
  },
  two: {
    size: [188, 110],
    texts: [
      ["A", 39.37, 14.62], ["B", 16.29, 83.85], ["C", 124.15, 13.16], ["D", 170.31, 82.39],
      ["4", 21.97, 56.22], ["6", 154.08, 51.72],
    ],
  },
  three: {
    size: [188, 162],
    texts: [
      ["A", 38.65, 14.09], ["B", 29.42, 60.25], ["C", 15.58, 129.48], ["D", 125.21, 13.3],
      ["E", 143.67, 59.46], ["F", 171.36, 128.69], ["4", 26.63, 40.18], ["6", 17.79, 103.3],
      ["x", 149.07, 39.28], ["9", 163.8, 100.31],
    ],
  },
  short: {
    size: [117, 236],
    texts: [
      ["D", 21.0, 55.83], ["12", 15.42, 33.27], ["75", 16.0, 133.41], ["2x+1", 58.38, 76.94],
      ["A", 20.95, 13.2], ["B", 30.73, 222.78], ["C", 106.1, 51.1],
    ],
  },
  narrow: {
    size: [188, 162],
    texts: [
      ["A", 38.65, 14.09], ["B", 32.19, 46.4], ["C", 15.58, 129.48], ["D", 125.21, 13.3],
      ["E", 138.13, 45.61], ["F", 171.36, 128.69], ["4", 58.52, 44.24], ["6", 19.17, 96.37],
      ["x", 110.1, 43.06], ["9", 161.03, 93.39],
    ],
  },
};
