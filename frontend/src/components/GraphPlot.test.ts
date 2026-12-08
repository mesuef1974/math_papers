import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import { CUT_FIGURES, type CutName } from "@/utils/cutShapes.fixture";
import { ROTATION_AXIS, TICKS } from "@/utils/graphTicks";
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
    axes: [
      ["y", 2, "y = 2"],
      ["x", -1, "x = −1"],
    ] as [string, number, string][],
  };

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

  it("يرسم المحورين الأفقي والرأسي عند قيمتيهما شرطة ونقطة بتسميتيهما", () => {
    const wrapper = mount(GraphPlot, { props: { graph: shaded } });
    const [h, v] = wrapper.findAll("g.rotation-axes line");
    expect([h.attributes("y1"), h.attributes("y2")]).toEqual([String(sy(2)), String(sy(2))]);
    expect([h.attributes("x1"), h.attributes("x2")]).toEqual([String(sx(-5)), String(sx(5))]);
    expect([v.attributes("x1"), v.attributes("x2")]).toEqual([String(sx(-1)), String(sx(-1))]);
    expect([v.attributes("y1"), v.attributes("y2")]).toEqual([String(sy(-4)), String(sy(4))]);
    for (const line of [h, v]) {
      expect(line.attributes("stroke-dasharray")).toBe(ROTATION_AXIS.dash.join(" "));
      expect(line.attributes("stroke-width")).toBe(String(ROTATION_AXIS.width));
    }
    expect(wrapper.findAll("g.rotation-labels text").map((t) => t.text())).toEqual(["y = 2", "x = −1"]);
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
