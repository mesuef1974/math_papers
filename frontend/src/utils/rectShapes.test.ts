import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import GraphPlot from "@/components/GraphPlot.vue";
import type { Cuts, Graph } from "@/stores/papers";
import { boxesOverlap, segmentHitsBox, TRIANGLE_SIDE, TRIANGLE_SIDE_COMPACT, triangleLayout } from "./triangleLayout";

// أشكال المستطيل المثبتة ومخططاتها: الملف نفسه الذي يقرؤه apps/papers/tests/test_graphs.py ويطابقه بالباني
type Pinned = { cuts: Cuts; size: [number, number]; texts: [string, number, number][] };
const FIXTURE: Record<string, Pinned> = JSON.parse(
  readFileSync(join(process.cwd(), "src", "utils", "rectShapes.fixture.json"), "utf-8"),
);

const graph = (cuts: Cuts): Graph => ({
  kind: "triangle",
  window: [-1, 13, -1, 11],
  label: "",
  curves: [],
  dots: [],
  asymptotes: [],
  lines: [],
  figure: { triangles: [], cuts },
});

const textsOf = (layout: ReturnType<typeof triangleLayout>) => [
  ...layout.cuts.names.map((n) => ({ ...n, text: n.name })),
  ...layout.cuts.labels,
  ...layout.cuts.texts,
];

describe("المستطيل", () => {
  it("الأشكال الخمسة", () => {
    expect(Object.keys(FIXTURE)).toEqual(["dims", "diagonal", "frame", "area2", "area3"]);
  });

  for (const [name, { cuts, size, texts }] of Object.entries(FIXTURE)) {
    it(`${name}: الناتج مطابق لـ triangle_layout في بايثون`, () => {
      const layout = triangleLayout([], TRIANGLE_SIDE, 9, cuts);
      const found = textsOf(layout);
      expect([layout.width, layout.height]).toEqual(size);
      expect(found.map((t) => t.text)).toEqual(texts.map(([text]) => text));
      found.forEach((t, i) => {
        expect(t.x).toBeCloseTo(texts[i][1], 1);
        expect(t.y).toBeCloseTo(texts[i][2], 1);
      });
    });

    for (const side of [TRIANGLE_SIDE, TRIANGLE_SIDE_COMPACT]) {
      it(`${name} بضلع ${side}: أطول قطعة ${side} ولا يتقاطع صندوقان ولا يقطع صندوق خطًّا`, () => {
        const layout = triangleLayout([], side, 9, cuts);
        const lines = layout.cuts.lines.map((l): [[number, number], [number, number]] => [[l.x1, l.y1], [l.x2, l.y2]]);
        expect(Math.max(...lines.map(([a, b]) => Math.hypot(a[0] - b[0], a[1] - b[1])))).toBeCloseTo(side, 2);
        const boxes = textsOf(layout).map((t) => t.box);
        boxes.forEach((a, i) => boxes.slice(i + 1).forEach((b) => expect(boxesOverlap(a, b)).toBe(false)));
        for (const box of boxes) for (const [p, q] of lines) expect(segmentHitsBox(p, q, box)).toBe(false);
      });
    }

    it(`${name}: يُرسم بعناصره، والمظلل قبل الخطوط والنصوص`, () => {
      const wrapper = mount(GraphPlot, { props: { graph: graph(cuts) } });
      expect(wrapper.find("svg").attributes("aria-label")).toBe("رسم مستطيل");
      expect(wrapper.findAll("line.cut")).toHaveLength(cuts.segments.length);
      expect(wrapper.findAll("path.region")).toHaveLength(cuts.regions!.length);
      expect(wrapper.findAll("path.right-angle")).toHaveLength(cuts.squares.length);
      expect(wrapper.findAll("text.vertex-name").map((t) => t.text())).toEqual(cuts.vertices!.map((v) => v.name));
      expect(wrapper.findAll("text.side-label").map((t) => t.text())).toEqual(cuts.labels.map((l) => l.text));
      expect(wrapper.findAll("text.point-text").map((t) => t.text())).toEqual(cuts.texts!.map((t) => t.text));
      const order = wrapper.findAll("svg path, svg line, svg text").map((node) => node.classes());
      const lastRegion = order.map((c) => c.includes("region")).lastIndexOf(true);
      expect(lastRegion).toBe(cuts.regions!.length - 1);
    });
  }

  it("المستطيل المحفوظ بلا مفاتيحه الجديدة فارغةً لا يُسمّى مستطيلًا ولا يتعطل رسمه", () => {
    const { points, segments, labels, ticks, squares, arcs } = FIXTURE.dims.cuts;
    const old: Cuts = { points, segments, labels: [], ticks, squares: [], arcs };
    const wrapper = mount(GraphPlot, { props: { graph: graph(old) } });
    expect(wrapper.findAll("line.cut")).toHaveLength(segments.length);
    expect(wrapper.find("path.region").exists()).toBe(false);
    expect(labels).toHaveLength(2);
  });

  it("التظليل برمز من الهوية", () => {
    const source = readFileSync(join(process.cwd(), "src", "components", "GraphPlot.vue"), "utf-8");
    expect(source).toContain(".region {\n  fill: var(--color-brand-soft);\n}".replace(/\n/g, source.includes("\r\n") ? "\r\n" : "\n"));
  });
});
