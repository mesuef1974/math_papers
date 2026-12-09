import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import { CUT_FIGURES, type CutName } from "@/utils/cutShapes.fixture";
import fontSpec from "@/data/axisNameFont.json";
import labelFixture from "@/utils/labelLayout.fixture.json";
import type { Graph } from "@/stores/papers";
import {
  AXIS_NAME,
  arcPoints,
  headBox,
  axisNameSize,
  type LabelBox,
  ROTATION_AXIS,
  ROTATION_LABEL,
  rotationLayout,
  labelParts,
  SEGMENTS,
  SUBSCRIPT,
  shapeArabic,
  TICKS,
} from "@/utils/graphTicks";
import { PAIRS } from "@/utils/trianglePairs.fixture";
import GraphPlot from "./GraphPlot.vue";

const graph = {
  window: [-5, 5, -4, 4] as [number, number, number, number],
  label: "f",
  curves: [
    [
      [-5, -3],
      [0, 2],
    ],
  ],
  dots: [
    [0, 2, false],
    [0, -1, true],
  ] as [number, number, boolean][],
  asymptotes: [3],
  lines: [],
};

describe("GraphPlot", () => {
  it("يرسم المنحنى والنقاط المفتوحة والمغلقة وخط التقارب", () => {
    const wrapper = mount(GraphPlot, { props: { graph } });
    expect(wrapper.findAll("path.curve")).toHaveLength(1);
    expect(wrapper.findAll("circle.open")).toHaveLength(1);
    expect(wrapper.findAll("circle.closed")).toHaveLength(1);
    expect(wrapper.findAll("line.asymptote")).toHaveLength(1);
    expect(wrapper.find("figure").attributes("dir")).toBe("ltr");
  });

  it("يحوّل الإحداثيات بحيث يكون y للأعلى", () => {
    const wrapper = mount(GraphPlot, { props: { graph } });
    const [open, closed] = wrapper.findAll("circle");
    expect(Number(open.attributes("cy"))).toBeLessThan(Number(closed.attributes("cy")));
    expect(open.attributes("cx")).toBe(closed.attributes("cx"));
  });
});

describe("GraphPlot منطقة مظلّلة ومحور دوران", () => {
  // x من 1 إلى 3 تحت y = 2 وفوق المحور السيني؛ النافذة [-5,5]×[-4,4]: sx = 22 + (x+5)·26 و sy = 22 + (4−y)·26
  const sx = (v: number) => 22 + (v + 5) * 26;
  const sy = (v: number) => 22 + (4 - v) * 26;
  const shaded = {
    ...graph,
    regions: [
      [
        [1, 2],
        [3, 2],
        [3, 0],
        [1, 0],
        [1, 2],
      ],
    ],
    axes: [["y", 2, "y = 2"]] as [string, number, string][],
  };
  const vertical = { ...shaded, axes: [["x", -3, "x = −3"]] as [string, number, string][] };

  it("يرسم المضلع بإحداثياته مغلقًا وتحت الشبكة والمحورين والمنحنى", () => {
    const wrapper = mount(GraphPlot, { props: { graph: shaded } });
    const [shade] = wrapper.findAll("path.region-shade");
    expect(shade.attributes("d")).toBe(
      `M${sx(1).toFixed(1)},${sy(2).toFixed(1)}L${sx(3).toFixed(1)},${sy(2).toFixed(1)}L${sx(3).toFixed(1)},${sy(0).toFixed(1)}L${sx(1).toFixed(1)},${sy(0).toFixed(1)}L${sx(1).toFixed(1)},${sy(2).toFixed(1)}z`,
    );
    expect(wrapper.findAll("path.region-edge")).toHaveLength(1);
    const order = [...wrapper.find("svg").element.children].map((el) => el.getAttribute("class") ?? el.tagName);
    expect(order.indexOf("region-shade")).toBeLessThan(order.indexOf("grid"));
    expect(order.indexOf("region-shade")).toBeLessThan(order.indexOf("curve"));
  });

  it("يرسم المحور الأفقي والرأسي عند قيمتيهما شرطة ونقطة بتسميتيهما (كل في رسم)", () => {
    const wrapper = mount(GraphPlot, { props: { graph: shaded } });
    const [h] = wrapper.findAll("g.rotation-axes line");
    expect([h.attributes("y1"), h.attributes("y2")]).toEqual([String(sy(2)), String(sy(2))]);
    expect([h.attributes("x1"), h.attributes("x2")]).toEqual([String(sx(-5)), String(sx(5))]);
    const other = mount(GraphPlot, { props: { graph: vertical } });
    const [v] = other.findAll("g.rotation-axes line");
    expect([v.attributes("x1"), v.attributes("x2")]).toEqual([String(sx(-3)), String(sx(-3))]);
    expect([v.attributes("y1"), v.attributes("y2")]).toEqual([String(sy(-4)), String(sy(4))]);
    for (const line of [h, v]) {
      expect(line.attributes("stroke-dasharray")).toBe(ROTATION_AXIS.dash.join(" "));
      expect(line.attributes("stroke-width")).toBe(String(ROTATION_AXIS.width));
    }
    expect(wrapper.findAll("g.rotation-labels text").map((t) => t.text())).toEqual(["y = 2"]);
    expect(other.findAll("g.rotation-labels text").map((t) => t.text())).toEqual(["x = −3"]);
    // المتقطع المساعد غير محور الدوران
    expect(wrapper.findAll("line.asymptote")).toHaveLength(1);
  });

  it("الخط تحت أرقام المحورين والتسمية في المقدمة فوق المنحنى", () => {
    const wrapper = mount(GraphPlot, { props: { graph: shaded } });
    const order = [...wrapper.find("svg").element.children].map((el) => el.getAttribute("class") ?? el.tagName);
    expect(order.indexOf("rotation-axes")).toBeLessThan(order.indexOf("ticks"));
    expect(order.indexOf("rotation-axes")).toBeGreaterThan(order.indexOf("axes"));
    expect(order.indexOf("rotation-labels")).toBeGreaterThan(order.indexOf("curve"));
  });

  it("السماكة والنمط من ROTATION_AXIS وحده: لا قاعدة CSS تغلب الخاصيتين", () => {
    const source = readFileSync(join(process.cwd(), "src", "components", "GraphPlot.vue"), "utf-8");
    const start = source.indexOf(".rotation-axes line {");
    expect(start).toBeGreaterThan(0);
    const rule = source.slice(start, source.indexOf("}", start));
    expect(rule).not.toContain("stroke-width");
    expect(rule).not.toContain("stroke-dasharray");
    expect(source).not.toContain("color-brand-strong");
  });

  it("نمط محور الدوران يطابق ROTATION_AXIS وROTATION_DASH في صورة Word", () => {
    const python = readFileSync(join(process.cwd(), "..", "apps", "papers", "word", "graph_png.py"), "utf-8");
    const width = python.match(/^ROTATION_AXIS = ([\d.]+)$/m);
    const dash = python.match(/^ROTATION_DASH = \(([\d., ]+)\)$/m);
    expect(width).not.toBeNull();
    expect(dash).not.toBeNull();
    expect(ROTATION_AXIS.width).toBe(Number(width![1]));
    expect([...ROTATION_AXIS.dash]).toEqual(dash![1].split(",").map(Number));
  });

  it("الرسم بلا المفتاحين كما كان: لا مضلع ولا محور", () => {
    const wrapper = mount(GraphPlot, { props: { graph } });
    expect(wrapper.findAll("path.region-shade, path.region-edge, g.rotation-axes line, g.rotation-labels text")).toHaveLength(0);
    const empty = mount(GraphPlot, { props: { graph: { ...graph, regions: [], axes: [] } } });
    expect(empty.html()).toBe(wrapper.html());
  });
});

describe("GraphPlot تسمية محور الدوران خارج الشبكة", () => {
  const read = (name: string) => readFileSync(join(process.cwd(), "..", "apps", "papers", ...name.split("/")), "utf-8");
  const number = (source: string, name: string) => {
    const found = source.match(new RegExp(`^${name} = ([\\d.]+)`, "m"));
    expect(found, name).not.toBeNull();
    return Number(found![1]);
  };

  it("ثوابت التسمية تطابق graph_png.py وgraphs.py", () => {
    const python = read("word/graph_png.py");
    expect(ROTATION_LABEL.gap).toBe(number(python, "ROTATION_LABEL_GAP"));
    expect(ROTATION_LABEL.margin).toBe(number(python, "ROTATION_LABEL_MARGIN"));
    expect(ROTATION_LABEL.nameWidth).toBe(number(python, "AXIS_NAME_WIDTH"));
    expect(ROTATION_LABEL.nameAbove).toBe(number(python, "AXIS_NAME_ABOVE"));
    expect(ROTATION_LABEL.nameBelow).toBe(number(python, "AXIS_NAME_BELOW"));
    expect(ROTATION_LABEL.advance).toBe(number(read("domain/graphs.py"), "GLYPH_ADVANCE"));
    const layout = python.match(/^TICK_LAYOUT = \{False: \(([\d.]+),.*True: \(([\d.]+),/m);
    expect(layout).not.toBeNull();
    expect(ROTATION_LABEL.digit.normal).toBe(Number(layout![1]));
    expect(ROTATION_LABEL.digit.compact).toBe(Number(layout![2]));
  });

  // أبعاد صورة Word (render_graph) لرسوم ثابتة بنافذة [-5,5,-4,4] بلا منحنى: مقيسة من بايثون
  const base = { window: [-5, 5, -4, 4] as [number, number, number, number], label: "", curves: [], dots: [], asymptotes: [], lines: [] };
  it.each([
    ["y", 2, "y = 2", false, 333, 252],
    ["x", -5, "x = −5", false, 312, 252],
    ["y", 0, "y = 0", true, 254, 180],
  ] as [string, number, string, boolean, number, number][])(
    "أبعاد SVG تساوي صورة Word: %s = %s",
    (kind, at, text, compact, width, height) => {
      const wrapper = mount(GraphPlot, { props: { graph: { ...base, axes: [[kind, at, text]] }, compact } });
      const svg = wrapper.find("svg");
      expect([svg.attributes("width"), svg.attributes("height")]).toEqual([String(width), String(height)]);
      expect(svg.attributes("viewBox")).toBe(`0 0 ${width} ${height}`);
    },
  );

  it("بلا محور دوران الأبعاد كما كانت", () => {
    const wrapper = mount(GraphPlot, { props: { graph: base } });
    expect([wrapper.find("svg").attributes("width"), wrapper.find("svg").attributes("height")]).toEqual(["304", "252"]);
  });

  const CASES: [string, number][] = [
    ["y", 2],
    ["x", 2],
    ["y", 4], // y = y_max
    ["x", 5], // x = x_max
    ["y", -4], // y = y_min
    ["x", -5], // x = x_min
    ["y", 0],
    ["x", 0],
    ["y", 1],
    ["x", -1],
  ];
  const box = (left: number, top: number, right: number, bottom: number) => ({ left, top, right, bottom });
  const apart = (a: ReturnType<typeof box>, b: ReturnType<typeof box>, gap: number) =>
    a.right + gap <= b.left + 1e-9 || b.right + gap <= a.left + 1e-9 || a.bottom + gap <= b.top + 1e-9 || b.bottom + gap <= a.top + 1e-9;

  it.each(CASES.flatMap(([kind, at]) => [false, true].map((compact) => [kind, at, compact] as [string, number, boolean])))(
    "صندوق التسمية %s = %s (مصغّر: %s) داخل الصورة وخارج الشبكة وبعيد عن سهمي المحورين واسميهما",
    (kind, at, compact) => {
      const text = `${kind} = ${at}`.replace("-", "−");
      const wrapper = mount(GraphPlot, { props: { graph: { ...base, axes: [[kind, at, text]] }, compact } });
      const svg = wrapper.find("svg");
      const [width, height] = [Number(svg.attributes("width")), Number(svg.attributes("height"))];
      // الشبكة وأصل المحورين من خطوط الشبكة نفسها (فيها إزاحة الاتساع)
      const gx = wrapper.findAll("g.grid line").slice(0, 11);
      const gy = wrapper.findAll("g.grid line").slice(11);
      const sx0 = Number(gx[5].attributes("x1"));
      const sy0 = Number(gy[4].attributes("y1"));
      const grid = box(Number(gx[0].attributes("x1")), Number(gx[0].attributes("y2")), Number(gx[10].attributes("x1")), Number(gx[0].attributes("y1")));
      const gap = ROTATION_LABEL.gap;
      const { nameWidth, nameAbove, nameBelow } = ROTATION_LABEL;
      const obstacles = [
        box(grid.right, sy0 - 4.5, grid.right + 10, sy0 + 4.5),
        box(grid.right + 6, sy0 - 8 - nameAbove, grid.right + 6 + nameWidth, sy0 - 8 + nameBelow),
        box(sx0 - 4.5, grid.top - 10, sx0 + 4.5, grid.top),
        box(sx0 + 8, grid.top - 4 - nameAbove, sx0 + 8 + nameWidth, grid.top - 4 + nameBelow),
      ];
      const [label] = wrapper.findAll("g.rotation-labels text");
      expect(label.text()).toBe(text);
      const digit = compact ? ROTATION_LABEL.digit.compact : ROTATION_LABEL.digit.normal;
      const cell = digit / 6;
      const w = text.length * ROTATION_LABEL.advance * cell + 2 * cell;
      const x = Number(label.attributes("x"));
      const y = Number(label.attributes("y"));
      const anchor = label.attributes("text-anchor");
      expect(anchor).toBe(kind === "y" ? "start" : "middle");
      const left = anchor === "start" ? x - cell : x - w / 2;
      const top = y - digit - 3 * cell;
      const mine = box(left, top, left + w, top + digit + 6 * cell);
      expect(mine.left).toBeGreaterThanOrEqual(0);
      expect(mine.top).toBeGreaterThanOrEqual(0);
      expect(mine.right).toBeLessThanOrEqual(width);
      expect(mine.bottom).toBeLessThanOrEqual(height);
      expect(apart(mine, grid, gap)).toBe(true);
      for (const obstacle of obstacles) expect(apart(mine, obstacle, gap), JSON.stringify([mine, obstacle])).toBe(true);
      // القاعدة قبل أي إزاحة: الأفقي يمين الشبكة بمنتصفه على الخط، والرأسي فوقها بمنتصفه على الخط
      const unit = compact ? 17 : 26;
      if (kind === "y" && at === 2) {
        expect(mine.left).toBeCloseTo(grid.right + gap);
        expect((mine.top + mine.bottom) / 2).toBeCloseTo(sy0 - at * unit);
      }
      if (kind === "x" && at === 2 && !compact) {
        expect(mine.bottom).toBeCloseTo(grid.top - gap);
        expect((mine.left + mine.right) / 2).toBeCloseTo(sx0 + at * unit);
      }
    },
  );
});

describe("GraphPlot اسما المحورين", () => {
  const read = (name: string) => readFileSync(join(process.cwd(), "..", "apps", "papers", ...name.split("/")), "utf-8");
  const base = { window: [-5, 5, -4, 4] as [number, number, number, number], label: "", curves: [], dots: [], asymptotes: [], lines: [] };
  const named = { ...base, axis_names: ["حقيقي", "تخيلي"] as [string, string] };

  it("يكتب الاسمين بدل x وy عند رأسي السهمين ولا x ولا y", () => {
    const wrapper = mount(GraphPlot, { props: { graph: named } });
    const names = wrapper.findAll("text.axis-name-ar");
    expect(names.map((n) => n.text())).toEqual(["حقيقي", "تخيلي"]);
    expect(names.map((n) => n.attributes("data-axis"))).toEqual(["x", "y"]);
    expect(wrapper.findAll("text.axis-name")).toHaveLength(0);
    expect(names[0].attributes("direction")).toBe("rtl");
    expect(names[0].attributes("text-anchor")).toBe("middle");
  });

  it("الرسم بلا المفتاح كما كان: x وy وأبعاده السابقة", () => {
    const wrapper = mount(GraphPlot, { props: { graph: base } });
    expect(wrapper.findAll("text.axis-name").map((n) => n.text())).toEqual(["x", "y"]);
    expect(wrapper.findAll("text.axis-name-ar")).toHaveLength(0);
    expect([wrapper.find("svg").attributes("width"), wrapper.find("svg").attributes("height")]).toEqual(["304", "252"]);
  });

  it("الاسمان بخط الورقة بوزن 700 لا بخط الرياضيات المائل", () => {
    const source = readFileSync(join(process.cwd(), "src", "components", "GraphPlot.vue"), "utf-8");
    const rule = source.match(/\.axis-name-ar \{([^}]*)\}/);
    expect(rule).not.toBeNull();
    expect(rule![1]).toContain("font-family: var(--font-print)");
    expect(rule![1]).toContain("font-weight: 700");
    expect(rule![1]).toContain("font-style: normal");
    expect(rule![1]).not.toMatch(/#|rgb|hsl/);
  });

  it("ثوابت الاسمين تطابق axis_names.py", () => {
    const python = read("domain/axis_names.py");
    const number = (name: string) => Number(python.match(new RegExp(`^${name} = ([\\d.]+)`, "m"))![1]);
    expect(AXIS_NAME.pad).toBe(number("PAD"));
    expect(AXIS_NAME.gap).toBe(number("GAP"));
    expect(AXIS_NAME.arrow).toBe(number("ARROW"));
    const size = python.match(/^NAME_SIZE = \{False: (\d+), True: (\d+)\}/m);
    expect(size).not.toBeNull();
    expect(AXIS_NAME.size.normal).toBe(Number(size![1]));
    expect(AXIS_NAME.size.compact).toBe(Number(size![2]));
    expect(fontSpec.ascent).toBe(number("ASCENT"));
    expect(fontSpec.descent).toBe(number("DESCENT"));
  });

  it("التشكيل بأشكال العرض: حقيقي وتخيلي ولام ألف", () => {
    expect(shapeArabic("حقيقي")).toBe("ﺣﻘﻴﻘﻲ");
    expect(shapeArabic("تخيلي")).toBe("ﺗﺨﻴﻠﻲ");
    expect(shapeArabic("الأول")).toBe("ﺍﻷﻭﻝ");
    expect(shapeArabic("x y")).toBe("x y");
  });

  // أبعاد صورة Word (render_graph) بنافذة [-5,5,-4,4] مقيسة من بايثون: اتساع الاسمين، ومعهما تسمية دوران
  it.each([
    [undefined, false, 334, 267],
    [undefined, true, 239, 193],
    [["y", 2, "y = 2"], false, 334, 267],
    [["x", 0, "x = 0"], false, 334, 289],
    [["x", 0, "x = 0"], true, 239, 211],
  ] as [[string, number, string] | undefined, boolean, number, number][])(
    "أبعاد SVG بالاسمين تساوي صورة Word: %j (مصغّر: %s)",
    (axis, compact, width, height) => {
      const graph = { ...named, ...(axis ? { axes: [axis] } : {}) };
      const svg = mount(GraphPlot, { props: { graph, compact } }).find("svg");
      expect([svg.attributes("width"), svg.attributes("height")]).toEqual([String(width), String(height)]);
    },
  );

  it.each([false, true])("صندوقا الاسمين داخل الصورة وخارج الشبكة ولا يتقاطعان مع سهمي المحورين (مصغّر: %s)", (compact) => {
    const wrapper = mount(GraphPlot, { props: { graph: named, compact } });
    const svg = wrapper.find("svg");
    const [width, height] = [Number(svg.attributes("width")), Number(svg.attributes("height"))];
    const gx = wrapper.findAll("g.grid line").slice(0, 11);
    const gy = wrapper.findAll("g.grid line").slice(11);
    const sx0 = Number(gx[5].attributes("x1"));
    const sy0 = Number(gy[4].attributes("y1"));
    const gridRight = Number(gx[10].attributes("x1"));
    const gridTop = Number(gx[0].attributes("y2"));
    const size = compact ? AXIS_NAME.size.compact : AXIS_NAME.size.normal;
    const boxes = wrapper.findAll("text.axis-name-ar").map((n) => {
      const [w, h] = axisNameSize(n.text(), size);
      const x = Number(n.attributes("x"));
      const top = Number(n.attributes("y")) - AXIS_NAME.pad - fontSpec.ascent * size;
      return { left: x - w / 2, top, right: x + w / 2, bottom: top + h };
    });
    for (const b of boxes) {
      expect(b.left).toBeGreaterThanOrEqual(0);
      expect(b.top).toBeGreaterThanOrEqual(0);
      expect(b.right).toBeLessThanOrEqual(width);
      expect(b.bottom).toBeLessThanOrEqual(height);
    }
    const [horizontal, vertical] = boxes;
    expect(horizontal.left).toBeCloseTo(gridRight + AXIS_NAME.arrow + AXIS_NAME.gap); // يمين طرف السهم بفجوة
    expect((horizontal.top + horizontal.bottom) / 2).toBeCloseTo(sy0); // منتصفه على الخط
    expect(vertical.bottom).toBeCloseTo(gridTop - AXIS_NAME.arrow - AXIS_NAME.gap); // فوق طرف السهم بفجوة
    expect((vertical.left + vertical.right) / 2).toBeCloseTo(sx0);
    expect(horizontal.left).toBeGreaterThan(gridRight + AXIS_NAME.arrow); // لا يمس رأس السهم (يمتد 10 خارج الشبكة)
    expect(vertical.bottom).toBeLessThan(gridTop - AXIS_NAME.arrow);
  });
});

describe("GraphPlot بلا اسم دالة", () => {
  it("لا يكتب تسمية تحت رسم يحمل أكثر من دالة", () => {
    expect(mount(GraphPlot, { props: { graph } }).find("figcaption").exists()).toBe(true);
    const wrapper = mount(GraphPlot, { props: { graph: { ...graph, label: "" } } });
    expect(wrapper.find("figcaption").exists()).toBe(false);
    expect(wrapper.find("svg").attributes("aria-label")).toBe("تمثيل بياني");
  });
});

describe("GraphPlot compact", () => {
  it("يصغّر الرسم ويخفي التسمية في خيارات الرسوم", () => {
    const full = mount(GraphPlot, { props: { graph } });
    const small = mount(GraphPlot, { props: { graph, compact: true } });
    expect(Number(small.find("svg").attributes("width"))).toBeLessThan(Number(full.find("svg").attributes("width")));
    expect(small.find("figcaption").exists()).toBe(false);
  });

  it("أرقام المصغّر أصغر وأقرب إلى المحورين والكبير كما كان (قرار المالك 2026-12-05)", () => {
    // UNIT 17 للمصغّر و26 للكبير و PAD 22: المحور x على sy(0) والمحور y على sx(0)
    for (const [compact, unit, want] of [
      [false, 26, { size: "12", below: 15, beside: 6 }],
      [true, 17, { size: "10", below: 11.5, beside: 3.5 }],
    ] as const) {
      const ticks = mount(GraphPlot, { props: { graph, compact } }).find("g.ticks");
      const axisY = 22 + graph.window[3] * unit;
      const axisX = 22 - graph.window[0] * unit;
      expect(ticks.attributes("font-size")).toBe(want.size);
      const [xs, ys] = [ticks.findAll('text[text-anchor="middle"]'), ticks.findAll('text[text-anchor="end"]')];
      expect(xs.length).toBeGreaterThan(0);
      expect(ys.length).toBeGreaterThan(0);
      for (const t of xs) expect(Number(t.attributes("y"))).toBeCloseTo(axisY + want.below);
      for (const t of ys) expect(Number(t.attributes("x"))).toBeCloseTo(axisX - want.beside);
    }
    // jsdom لا يطبّق الأنماط: لا قاعدة تغلب مقاس المجموعة
    const source = readFileSync(join(process.cwd(), "src", "components", "GraphPlot.vue"), "utf-8");
    const start = source.indexOf(".ticks text {");
    expect(source.slice(start, source.indexOf("}", start))).not.toContain("font-size");
  });

  it("أرقام المحورين تطابق TICK_LAYOUT في صورة Word: البعدان نفسهما والمقاس بنسبة 12px إلى ارتفاع الرقم 8.6", () => {
    const python = readFileSync(join(process.cwd(), "..", "apps", "papers", "word", "graph_png.py"), "utf-8");
    const match = python.match(/^TICK_LAYOUT = \{False: \(([\d.]+), ([\d.]+), ([\d.]+)\), True: \(([\d.]+), ([\d.]+), ([\d.]+)\)\}$/m);
    expect(match).not.toBeNull();
    const [big, small] = [match!.slice(1, 4), match!.slice(4, 7)].map((v) => v.map(Number));
    for (const [png, svg] of [
      [big, TICKS.normal],
      [small, TICKS.compact],
    ] as const) {
      expect(svg.below).toBe(png[1]);
      expect(svg.beside).toBe(png[2]);
      expect((svg.size * big[0]) / TICKS.normal.size).toBeCloseTo(png[0], 1);
    }
  });

  it("علامة الاشتقاق في العنوان قائمة خارج اسم الدالة المائل", () => {
    for (const [name, primes] of [["f′", "′"], ["f′′", "′′"], ["f″", "′′"]]) {
      const caption = mount(GraphPlot, { props: { graph: { ...graph, label: name } } }).find("figcaption");
      expect(caption.findAll("i").map((i) => i.text())).toEqual(["y", "f", "x"]);
      expect(caption.text().replace(/\s/g, "")).toBe(`y=f${primes}(x)`);
    }
    const plain = mount(GraphPlot, { props: { graph } }).find("figcaption");
    expect(plain.text().replace(/\s/g, "")).toBe("y=f(x)");
  });
});

describe("GraphPlot خط الأعداد", () => {
  type Interval = [number | null, number | null, boolean, boolean];
  const line = {
    kind: "number_line" as const,
    window: [-7, 7, -1, 1] as [number, number, number, number],
    label: "",
    curves: [],
    dots: [],
    asymptotes: [],
    lines: [],
    intervals: [[-2, 3, true, false]] as Interval[],
  };

  it("طرف مغلق مصمت وطرف مفتوح مفرغ بلا شبكة المستوى، والموجب يمينًا", () => {
    const wrapper = mount(GraphPlot, { props: { graph: line } });
    expect(wrapper.findAll("line.interval")).toHaveLength(1);
    const closed = wrapper.findAll("circle.closed");
    const open = wrapper.findAll("circle.open");
    expect([closed.length, open.length]).toEqual([1, 1]);
    expect(Number(closed[0].attributes("cx"))).toBeLessThan(Number(open[0].attributes("cx")));
    expect(wrapper.findAll("path.ray")).toHaveLength(0);
    expect(wrapper.find(".grid").exists()).toBe(false);
    expect(wrapper.find("figure").attributes("dir")).toBe("ltr");
    expect(wrapper.findAll(".ticks text")).toHaveLength(15);
  });

  it("الصنف closed يملأ النقطة بلون الحبر والصنف open بلون الورقة فتظهر مفرغة", () => {
    // jsdom لا يطبّق الأنماط، فتُقرأ قاعدتا التعبئة من مصدر المكوّن: مصدر واحد لنقاط المستوى وأطراف خط الأعداد
    const source = readFileSync(join(process.cwd(), "src", "components", "GraphPlot.vue"), "utf-8");
    const rule = (selector: string) => {
      const start = source.indexOf(`${selector} {`);
      expect(start).toBeGreaterThan(-1);
      return source.slice(start, source.indexOf("}", start));
    };
    expect(rule(".dot.closed")).toContain("fill: currentColor;");
    expect(rule(".dot.open")).toContain("fill: var(--color-sheet);");
    const wrapper = mount(GraphPlot, { props: { graph: line } });
    for (const end of wrapper.findAll("circle")) {
      expect(end.classes()).toContain("dot");
      expect(end.attributes("fill")).toBeUndefined(); // لا تعبئة مضمّنة تغلب القاعدة
    }
  });

  it("الطرف غير المحدود سهم بلا دائرة", () => {
    const intervals: Interval[] = [
      [null, -2, false, true],
      [3, null, false, false],
    ];
    const wrapper = mount(GraphPlot, { props: { graph: { ...line, intervals } } });
    expect(wrapper.findAll("path.ray")).toHaveLength(2);
    expect(wrapper.findAll("circle")).toHaveLength(2);
  });

  it("بلا فترات خط فارغ يرسم عليه الطالب", () => {
    const wrapper = mount(GraphPlot, { props: { graph: { ...line, intervals: [] } } });
    expect(wrapper.find("line.interval").exists()).toBe(false);
    expect(wrapper.find("circle").exists()).toBe(false);
    expect(wrapper.findAll(".ticks text")).toHaveLength(15);
    expect(wrapper.find(".shape").exists()).toBe(false);
  });
});

describe("GraphPlot المثلث", () => {
  const triangle = {
    kind: "triangle" as const,
    window: [-2, 6, -2, 5] as [number, number, number, number],
    label: "",
    curves: [],
    dots: [],
    asymptotes: [],
    lines: [],
    figure: {
      triangles: [
        {
          vertices: [
            { name: "A", x: 0, y: 0 },
            { name: "B", x: 4, y: 0 },
            { name: "C", x: 0, y: 3 },
          ],
          labels: [{ side: ["B", "C"] as [string, string], text: "x + 1" }],
          right_angles: ["A"],
          ticks: [{ side: ["A", "B"] as [string, string], count: 2 }],
        },
      ],
    },
  };

  const numbers = (d: string) => d.match(/-?\d+(\.\d+)?/g)!.map(Number);

  it("ثلاثة أضلاع بأسمائها وتسميتها وعلاماتها بلا شبكة ولا خط أعداد", () => {
    const wrapper = mount(GraphPlot, { props: { graph: triangle } });
    const outline = wrapper.find("path.shape").attributes("d")!;
    expect(outline.match(/[ML]/g)).toHaveLength(3);
    expect(outline.endsWith("Z")).toBe(true);
    expect(wrapper.findAll("text.vertex-name").map((t) => t.text())).toEqual(["A", "B", "C"]);
    expect(wrapper.findAll("text.side-label").map((t) => t.text())).toEqual(["x + 1"]);
    expect(wrapper.findAll("path.right-angle").map((p) => p.attributes("data-vertex"))).toEqual(["A"]);
    expect(wrapper.findAll("line.tick").map((t) => t.attributes("data-side"))).toEqual(["AB", "AB"]);
    for (const absent of [".grid", ".axes", ".ticks", "line.interval", "figcaption"]) {
      expect(wrapper.find(absent).exists()).toBe(false);
    }
    expect(wrapper.find("figure").attributes("dir")).toBe("ltr");
  });

  it("مقياس واحد على المحورين، والأسماء خارج المثلث بلا انعكاس", () => {
    const wrapper = mount(GraphPlot, { props: { graph: triangle } });
    const [ax, ay, bx, by, cx, cy] = numbers(wrapper.find("path.shape").attributes("d")!);
    expect([by, cx]).toEqual([ay, ax]);
    expect(bx - ax).toBeCloseTo(144); // أطول ضلع (5 وحدات) 180 بكسلًا
    expect(ay - cy).toBeCloseTo(108);
    const [a, b, c] = wrapper.findAll("text.vertex-name").map((t) => [Number(t.attributes("x")), Number(t.attributes("y"))]);
    expect(a[0]).toBeLessThan(ax);
    expect(a[1]).toBeGreaterThan(ay);
    expect(b[0]).toBeGreaterThan(bx);
    expect(c[1]).toBeLessThan(cy);
  });

  const marked = (extra: object) => {
    const [shape] = triangle.figure.triangles;
    return { ...triangle, figure: { triangles: [{ ...shape, right_angles: [] as string[], ...extra }] } };
  };

  it("القوس عند رأسه وحده بالعدد المطلوب وتسميته تظهر", () => {
    const wrapper = mount(GraphPlot, { props: { graph: marked({ arcs: [{ vertex: "B", count: 2, text: "40°" }] }) } });
    const arcs = wrapper.findAll("path.arc");
    expect(arcs.map((a) => a.attributes("data-vertex"))).toEqual(["B", "B"]);
    const [, , bx, by] = numbers(wrapper.find("path.shape").attributes("d")!);
    for (const arc of arcs) {
      const [x, y] = numbers(arc.attributes("d")!);
      expect(Math.hypot(x - bx, y - by)).toBeLessThan(20);
    }
    const label = wrapper.find("text.angle-label");
    expect([label.text(), label.attributes("direction")]).toEqual(["40°", "ltr"]);
    expect(Number(label.attributes("x"))).toBeLessThan(bx);
    expect(Number(label.attributes("y"))).toBeLessThan(by);
  });

  it("أسهم التوازي بالعدد المطلوب على ضلعها ولا تتراكب مع شرطات التطابق", () => {
    const wrapper = mount(GraphPlot, { props: { graph: marked({ parallels: [{ side: ["A", "B"], count: 2 }] }) } });
    const arrows = wrapper.findAll("path.parallel");
    expect(arrows.map((a) => a.attributes("data-side"))).toEqual(["AB", "AB"]);
    const arrowXs = arrows.flatMap((a) => numbers(a.attributes("d")!).filter((_, i) => i % 2 === 0));
    const tickXs = wrapper.findAll("line.tick").map((t) => Number(t.attributes("x1")));
    const [ax, , bx] = numbers(wrapper.find("path.shape").attributes("d")!);
    expect(Math.max(...tickXs)).toBeLessThan((ax + bx) / 2);
    expect(Math.min(...arrowXs)).toBeGreaterThan((ax + bx) / 2);
  });

  it("النصوص بعد الأضلاع والعلامات في ترتيب DOM", () => {
    const graph = marked({ arcs: [{ vertex: "C", count: 1, text: "x" }], parallels: [{ side: ["A", "C"], count: 1 }] });
    const tags = mount(GraphPlot, { props: { graph } })
      .findAll("path, line, text")
      .map((e) => e.element.tagName.toLowerCase());
    expect(tags.indexOf("text")).toBeGreaterThan(Math.max(tags.lastIndexOf("path"), tags.lastIndexOf("line")));
  });

  it("المثلث المحفوظ بلا أقواس ولا متوازيات يبقى كما كان", () => {
    const wrapper = mount(GraphPlot, { props: { graph: triangle } });
    for (const absent of ["path.arc", "path.parallel", "text.angle-label"]) {
      expect(wrapper.find(absent).exists()).toBe(false);
    }
    const [ax, , bx] = numbers(wrapper.find("path.shape").attributes("d")!);
    const xs = wrapper.findAll("line.tick").map((t) => Number(t.attributes("x1")) - (ax + bx) / 2);
    expect(xs[0]).toBeCloseTo(-2);
    expect(xs[1]).toBeCloseTo(2);
  });

  for (const [mode, triangles] of Object.entries(PAIRS)) {
    it(`${mode}: مثلثان، واسم الرأس المشترك عنصر نص واحد`, () => {
      const wrapper = mount(GraphPlot, { props: { graph: { ...triangle, figure: { triangles } } } });
      expect(wrapper.findAll("path.shape")).toHaveLength(2);
      const names = wrapper.findAll("text.vertex-name").map((t) => t.text());
      expect(names).toHaveLength(mode === "separate" ? 6 : 5);
      expect(new Set(names).size).toBe(names.length);
      const [, small] = wrapper.findAll("path.shape").map((p) => p.attributes("d")!);
      // المتداخلان: لا يُرسم من الصغير إلا ضلعه الثالث
      expect(small.match(/[ML]/g)).toHaveLength(mode === "nested" ? 2 : 3);
      expect(wrapper.findAll("text.side-label")).toHaveLength(mode === "nested" ? 5 : 2);
    });
  }

  const cutPlot = (name: CutName) =>
    mount(GraphPlot, { props: { graph: { ...triangle, figure: CUT_FIGURES[name] } } });

  it("العمود: قطعته ومربع القائمة عند قدمه واسم القدم", () => {
    const wrapper = cutPlot("altitude");
    expect(wrapper.findAll("line.cut")).toHaveLength(1);
    expect(wrapper.findAll("path.right-angle").map((p) => p.attributes("data-vertex")).sort()).toEqual(["C", "D"]);
    expect(wrapper.findAll("text.vertex-name").map((t) => t.text()).sort()).toEqual(["A", "B", "C", "D"]);
    expect(wrapper.findAll("text.side-label")).toHaveLength(4);
  });

  it("المنصف: قطعته وقوساه عند رأسه", () => {
    const wrapper = cutPlot("bisector");
    expect(wrapper.findAll("line.cut")).toHaveLength(1);
    expect(wrapper.findAll("path.arc").map((p) => p.attributes("data-vertex"))).toEqual(["A", "A"]);
    expect(wrapper.find("path.right-angle").exists()).toBe(false);
  });

  for (const [name, count] of [["two", 2], ["three", 3]] as const) {
    it(`${name}: المتوازيات بأسهمها والقاطعان وأسماء النقاط بلا مثلث`, () => {
      const wrapper = cutPlot(name);
      expect(wrapper.find("path.shape").exists()).toBe(false);
      expect(wrapper.findAll("line.cut")).toHaveLength(count + 2);
      expect(wrapper.findAll("path.parallel")).toHaveLength(count);
      expect(wrapper.findAll("text.vertex-name")).toHaveLength(count * 2);
      expect(wrapper.find("svg").attributes("aria-label")).toBe("رسم متوازيات وقواطع");
      const tags = wrapper.findAll("path, line, text").map((e) => e.element.tagName.toLowerCase());
      expect(tags.indexOf("text")).toBeGreaterThan(Math.max(tags.lastIndexOf("path"), tags.lastIndexOf("line")));
    });
  }

  it("رسم المستوى بلا عناصر المثلث", () => {
    const plane = mount(GraphPlot, { props: { graph } });
    expect(plane.find(".grid").exists()).toBe(true);
    expect(plane.find(".shape").exists()).toBe(false);
  });
});

// قطع وتسميات نقاط وأقواس زوايا (قرار المالك 2026-12-07)
type Fixture = Record<
  string,
  Record<"normal" | "compact", { width: number; height: number; shift: [number, number]; labels: { text: string; box: number[] }[] }> & { graph: Graph }
>;
const SCENES = labelFixture as unknown as Fixture;
const SOURCE = readFileSync(join(__dirname, "../../../apps/papers/word/graph_png.py"), "utf8");
const PY = (name: string) => Number(new RegExp(`^${name} = ([0-9.]+)`, "m").exec(SOURCE)?.[1]);

const labelled = {
  window: [-5, 5, -5, 5] as [number, number, number, number],
  label: "",
  curves: [],
  dots: [[3, 1, true]] as [number, number, boolean][],
  asymptotes: [],
  lines: [],
  segments: [
    [0, 0, 3, 1, true, false],
    [3, 1, 4, 4, false, true],
  ] as [number, number, number, number, boolean, boolean][],
  dot_labels: [[3, 1, "z₁"]] as [number, number, string][],
  angles: [[0, 0, 0, 18.43, "θ", 0.9]] as [number, number, number, number, string, number][],
};

describe("GraphPlot قطع وتسميات نقاط وأقواس زوايا", () => {
  it("يرسم القطعة بين طرفيها والسهم عند النهاية والمتقطعة بنمطها والقوس والتسميات", () => {
    const wrapper = mount(GraphPlot, { props: { graph: labelled } });
    const layout = rotationLayout(labelled.window, [], false, 26, 22, undefined, labelled);
    const [dx, dy] = layout.shift;
    const sx = (v: number) => 22 + dx + (v + 5) * 26;
    const sy = (v: number) => 22 + dy + (5 - v) * 26;
    const [solid, dashed] = wrapper.findAll("line.segment");
    expect([solid.attributes("x1"), solid.attributes("y1")].map(Number)).toEqual([sx(0), sy(0)]);
    expect(Number(solid.attributes("stroke-width"))).toBe(SEGMENTS.width);
    expect(solid.attributes("stroke-dasharray")).toBeUndefined();
    // الخط يقف قبل رأس السهم، ورأس السهم طرفه عند نهاية القطعة
    expect(Math.hypot(Number(solid.attributes("x2")) - sx(3), Number(solid.attributes("y2")) - sy(1))).toBeCloseTo(SEGMENTS.headLength * 0.6, 1);
    const head = wrapper.find("path.segment-head").attributes("d")!;
    expect(head.startsWith(`M${sx(3).toFixed(2)},${sy(1).toFixed(2)}L`)).toBe(true);
    expect(wrapper.findAll("path.segment-head")).toHaveLength(1);
    expect(dashed.attributes("stroke-dasharray")).toBe("6 5");
    expect(Number(dashed.attributes("stroke-width"))).toBe(SEGMENTS.thin);
    expect([dashed.attributes("x2"), dashed.attributes("y2")].map(Number)).toEqual([sx(4), sy(4)]);
    expect(wrapper.findAll("path.angle-arc")).toHaveLength(1);
    expect(wrapper.find("path.angle-arc").attributes("d")).toBe(
      arcPoints(0, 0, 0.9, 0, 18.43)
        .map(([px, py], i) => `${i ? "L" : "M"}${sx(px).toFixed(1)},${sy(py).toFixed(1)}`)
        .join(""),
    );
    // الرقم السفلي ₁ ليس في KaTeX_Main: رقم عادي مصغّر منزَّل في tspan
    const sub = wrapper.find("text.dot-label").findAll("tspan");
    expect(sub.map((t) => t.text())).toEqual(["z", "1"]);
    expect(Number(sub[1].attributes("font-size"))).toBeCloseTo(TICKS.normal.size * SUBSCRIPT.scale, 5);
    expect(sub[1].attributes("dy")).toBe(`${SUBSCRIPT.drop}em`);
    expect(wrapper.findAll("text.angle-mark").map((t) => t.text())).toEqual(["θ"]);
    expect(wrapper.findAll("circle.closed")).toHaveLength(1);
  });

  it("الرسم بلا المفاتيح الجديدة كما كان: لا قطعة ولا قوس ولا تسمية وأبعاده السابقة", () => {
    const wrapper = mount(GraphPlot, { props: { graph } });
    expect(wrapper.find(".segment, .segment-head, .angle-arc, .dot-label, .angle-mark").exists()).toBe(false);
    expect(wrapper.find("svg").attributes("width")).toBe(String(10 * 26 + 44));
    expect(wrapper.find("svg").attributes("height")).toBe(String(8 * 26 + 44));
  });

  it("ثوابتها تطابق graph_png.py", () => {
    expect(SEGMENTS.width).toBe(PY("SEGMENT_WIDTH"));
    expect(SEGMENTS.thin).toBe(PY("SEGMENT_THIN"));
    expect(SEGMENTS.headLength).toBe(PY("HEAD_LENGTH"));
    expect(SEGMENTS.headHalf).toBe(PY("HEAD_HALF"));
    expect(SEGMENTS.dotRadius).toBe(PY("DOT_RADIUS"));
    expect(SEGMENTS.clear).toBe(PY("LABEL_CLEAR"));
    expect(SEGMENTS.gap).toBe(PY("LABEL_GAP"));
    expect(SEGMENTS.directions).toBe(PY("LABEL_DIRECTIONS"));
    expect(`SEGMENT_DASH = (${SEGMENTS.dash.join(", ")})`).toContain("SEGMENT_DASH = (6, 5)");
    expect(SOURCE).toContain(`LABEL_RINGS = (${SEGMENTS.rings.join(", ")})`);
  });

  it("كل محرف تسمية يغطيه خط الورقة المضمَّن KaTeX_Main (الرقمان السفليان يُرسمان رقمين عاديين)", () => {
    const metrics = readFileSync(join(__dirname, "../../node_modules/katex/src/fontMetricsData.js"), "utf8");
    const fontBlock = (name: string) => {
      const start = metrics.indexOf(`"${name}": {`);
      return metrics.slice(start, start + 20 + metrics.slice(start + 20).search(/\n {4}"[A-Za-z-]+": \{/));
    };
    const chars = new Set<string>();
    for (const scene of Object.values(SCENES)) {
      for (const [, , text] of scene.graph.dot_labels ?? []) Array.from(text).forEach((c) => chars.add(c));
      for (const angle of scene.graph.angles ?? []) Array.from(angle[4]).forEach((c) => chars.add(c));
    }
    "θ₁₂".split("").forEach((c) => chars.add(c)); // المحارف الجديدة وإن لم يستعملها مشهد
    for (const char of chars) {
      if (char === " ") continue;
      const [part] = labelParts(char); // ₁ ← 1، وθ بصنف greek من KaTeX_Math المائل
      const block = fontBlock(part.greek ? "Math-Italic" : "Main-Regular");
      expect(block.includes(`"${part.text.codePointAt(0)}": [`), `${char} (${part.text.codePointAt(0)})`).toBe(true);
    }
  });

  it("الألوان من الحبر وحده: لا لون خام ولا متغير جديد في القطع والأقواس", () => {
    const source = readFileSync(join(__dirname, "GraphPlot.vue"), "utf8");
    const rules = /\.segment,\s*\.angle-arc \{[^}]*\}\s*\.segment-head \{[^}]*\}/.exec(source)?.[0] ?? "";
    expect(rules).toContain("stroke: currentColor");
    expect(rules).toContain("fill: currentColor");
    expect(rules).not.toMatch(/#[0-9a-f]{3,6}|rgb|var\(/i);
  });

  for (const [name, scene] of Object.entries(SCENES))
    for (const key of ["normal", "compact"] as const) {
      const expected = scene[key];
      const compact = key === "compact";
      const unit = compact ? 17 : 26;
      const g = scene.graph;

      it(`${name} (${key}): تخطيط التسميات مطابق لتخطيط graph_png.py بلا تقاطع بينها وبين رقم أو خط أو اسم`, () => {
        const layout = rotationLayout(g.window, g.axes ?? [], compact, unit, 22, g.axis_names, g);
        expect([layout.width, layout.height]).toEqual([expected.width, expected.height]);
        expect(layout.shift).toEqual(expected.shift);
        const placed = [...layout.dotLabels, ...layout.angleLabels];
        expect(placed.map((l) => l.text)).toEqual(expected.labels.map((l) => l.text));
        placed.forEach((l, i) => {
          const box = expected.labels[i].box;
          [l.box.left, l.box.top, l.box.right, l.box.bottom].forEach((v, j) => expect(Math.abs(v - box[j])).toBeLessThan(0.01));
        });
        // مستقلًّا عن placeLabels: لا تقاطع بين الصناديق ولا مع الأرقام ولا مع عيّنات الخطوط
        const [xMin, xMax, yMin, yMax] = g.window;
        const [dx, dy] = layout.shift;
        const ox = (v: number) => 22 + dx + (v - xMin) * unit;
        const oy = (v: number) => 22 + dy + (yMax - v) * unit;
        const digit = compact ? ROTATION_LABEL.digit.compact : ROTATION_LABEL.digit.normal;
        const tick = compact ? TICKS.compact : TICKS.normal;
        const number = (text: string, cx: number, base: number, end: boolean) => {
          const u = digit / 6;
          const w = text.length * 5.6 * u - 1.6 * u;
          const left = end ? cx - w : cx - w / 2;
          return { left: left - u, top: base - digit - u, right: left + w + u, bottom: base + u };
        };
        const solids = [
          ...Array.from({ length: xMax - xMin - 1 }, (_, i) => xMin + 1 + i).filter((v) => v).map((v) => number(String(v), ox(v), oy(0) + tick.below, false)),
          ...Array.from({ length: yMax - yMin - 1 }, (_, i) => yMin + 1 + i).filter((v) => v).map((v) => number(String(v), ox(0) - tick.beside, oy(v) + 4, true)),
          { left: ox(xMax), top: oy(0) - 4.5, right: ox(xMax) + 10, bottom: oy(0) + 4.5 },
          { left: ox(0) - 4.5, top: oy(yMax) - 10, right: ox(0) + 4.5, bottom: oy(yMax) },
          ...layout.names.map((n) => n.box),
          ...(g.segments ?? []).filter((s) => s[4]).map(([a, b, c, e]) => headBox([ox(a), oy(b)], [ox(c), oy(e)])),
        ];
        const paths: [number, number][][] = [
          [[ox(xMin), oy(0)], [ox(xMax) + 10, oy(0)]],
          [[ox(0), oy(yMin)], [ox(0), oy(yMax) - 10]],
          ...(g.curves ?? []).map((c) => c.map(([a, b]) => [ox(a), oy(b)] as [number, number])),
          ...(g.segments ?? []).map(([a, b, c, e]) => [[ox(a), oy(b)], [ox(c), oy(e)]] as [number, number][]),
          ...(g.angles ?? []).map(([vx, vy, s, e, , r]) => arcPoints(vx, vy, r, s, e).map(([a, b]) => [ox(a), oy(b)] as [number, number])),
        ];
        const inside = (b: LabelBox, px: number, py: number) => b.left < px && px < b.right && b.top < py && py < b.bottom;
        const apart = (a: LabelBox, b: LabelBox) => a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top;
        placed.forEach((l, i) => {
          expect(l.box.left).toBeGreaterThanOrEqual(0);
          expect(l.box.top).toBeGreaterThanOrEqual(0);
          expect(l.box.right).toBeLessThanOrEqual(layout.width);
          expect(l.box.bottom).toBeLessThanOrEqual(layout.height);
          placed.slice(i + 1).forEach((o) => expect(apart(l.box, o.box)).toBe(true));
          solids.forEach((s) => expect(apart(l.box, s)).toBe(true));
          for (const path of paths)
            path.slice(1).forEach(([x1, y1], k) => {
              const [x0, y0] = path[k];
              const steps = Math.max(1, Math.ceil(Math.hypot(x1 - x0, y1 - y0)));
              for (let s = 0; s <= steps; s++) expect(inside(l.box, x0 + ((x1 - x0) * s) / steps, y0 + ((y1 - y0) * s) / steps)).toBe(false);
            });
        });
      });
    }
});
