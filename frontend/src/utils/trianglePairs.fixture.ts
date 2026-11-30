// شكل مثبت لكل وضع من المثلثين، وناتجه؛ القيم نفسها في apps/papers/tests/test_graphs.py (pair_figure وPAIR_LAYOUTS)
import type { Triangle } from "@/stores/papers";

type Vertex = [string, number, number];
type Sided = [string, string, string]; // طرفا الضلع ونصه

const shape = (vertices: Vertex[], labels: Sided[], arcs: [string, string][] = [], parts: Sided[] = []): Triangle => {
  const sided = ([a, b, text]: Sided) => ({ side: [a, b] as [string, string], text });
  return {
    vertices: vertices.map(([name, x, y]) => ({ name, x, y })),
    labels: labels.map(sided),
    right_angles: [],
    ticks: [],
    arcs: arcs.map(([vertex, text]) => ({ vertex, count: 1, text })),
    parallels: [],
    part_labels: parts.map(sided),
  };
};

export type Mode = "separate" | "crossed" | "nested";

export const PAIRS: Record<Mode, Triangle[]> = {
  separate: [
    shape([["A", 0, 0], ["B", 4, 0], ["C", 1, 3]], [["A", "B", "8"]]),
    shape([["D", 6, 0], ["E", 8, 0], ["F", 6.5, 1.5]], [["D", "E", "4"]]),
  ],
  crossed: [
    shape([["A", -4, 3], ["B", -4, -1], ["C", 0, 0]], [["C", "A", "6"]], [["C", "x"]]),
    shape([["D", 2, -1.5], ["E", 2, 0.5], ["C", 0, 0]], [["C", "D", "3"]], [["C", "x"]]),
  ],
  nested: [
    shape([["A", 2, 5], ["B", 0, 0], ["C", 7, 0]], [["B", "C", "15"]], [["B", ""]], [["D", "B", "4"], ["E", "C", "x"]]),
    shape([["A", 2, 5], ["D", 0.8, 2], ["E", 5, 2]], [["A", "D", "6"], ["D", "E", "9"]], [["D", ""]]),
  ],
};

// أبعاد الرسم، ولكل مثلث: أسماء رؤوسه ثم تسميات أضلاعه ثم زواياه بمراكزها
export const PAIR_LAYOUTS: Record<Mode, { size: [number, number]; shapes: [string, number, number][][] }> = {
  separate: {
    size: [382, 183],
    shapes: [
      [["A", 11.27, 159.3], ["B", 201.79, 156.87], ["C", 60.67, 13.32], ["8", 105.85, 169.28]],
      [["D", 265.82, 159.3], ["E", 371.5, 156.87], ["F", 294.02, 76.96], ["4", 317.98, 169.28]],
    ],
  },
  crossed: {
    size: [256, 212],
    shapes: [
      [["A", 14.41, 13.82], ["B", 11.38, 180.03], ["C", 167.07, 117.81], ["6", 102.74, 64.68], ["x", 132.14, 126.57]],
      [["D", 241.59, 198.18], ["E", 244.62, 103.97], ["3", 189.26, 174.32], ["x", 195.86, 139.43]],
    ],
  },
  nested: {
    size: [221, 183],
    shapes: [
      [
        ["A", 69.5, 13.25],
        ["B", 11.06, 159.01],
        ["C", 210.28, 156.87],
        ["15", 110.1, 169.28],
        ["4", 16.77, 121.06],
        ["x", 186.14, 114.42],
      ],
      [["D", 30.22, 96.91], ["E", 158.18, 91.47], ["6", 42.23, 57.42], ["9", 94.82, 118.37]],
    ],
  },
};
