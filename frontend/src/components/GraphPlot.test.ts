import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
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
  });
});
