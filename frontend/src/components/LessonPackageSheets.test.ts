import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import GraphPlot from "@/components/GraphPlot.vue";
import LessonPackageSheets from "@/components/LessonPackageSheets.vue";
import type { Graph } from "@/stores/papers";
import type { PrintProfile } from "@/stores/print";
import SheetCode from "@/components/SheetCode.vue";
import type { LessonPackage, PackageEntry, PackageSheet } from "@/types/lessonPackage";

const graph = (label: string) => ({ window: [-4, 4, -4, 4], curves: [], lines: [], dots: [], label }) as unknown as Graph;
const entry = (extra: Partial<PackageEntry>): PackageEntry => ({
  source: "generated",
  example: 1,
  number: null,
  page: null,
  dok: null,
  stem: "سؤال",
  graph: null,
  answer_graph: null,
  options: [],
  answer: "جواب",
  answer_index: -1,
  steps: [],
  ...extra,
});

function render(entries: PackageEntry[], sheet: Partial<PackageSheet> = {}, section = "") {
  const pack: LessonPackage = {
    lesson: "1.3",
    lesson_title: "درس",
    grade: "العاشر",
    k: 1,
    sheets: [{ kind: "advanced", title: "ورقة", per_page: 1, objectives: [], entries, ...sheet }],
  };
  const profile = { school: "", teacher_name: "", subject: "" } as unknown as PrintProfile;
  return mount(LessonPackageSheets, { props: { pack, profile, date: "", section } });
}

const graphs = (wrapper: ReturnType<typeof render>, selector: string) =>
  wrapper
    .findAll(selector)
    .flatMap((sheet) => sheet.findAllComponents(GraphPlot))
    .map((plot) => plot.props("graph"));

describe("LessonPackageSheets", () => {
  it("يعرض رسم الإجابة في المفتاح وحده، وفي ورقة الطالب الشبكة المعطاة", () => {
    const [grid, answer] = [graph("grid"), graph("answer")];
    const wrapper = render([entry({ graph: grid, answer_graph: answer })]);
    expect(graphs(wrapper, "[data-kind='advanced']")).toEqual([grid]);
    expect(graphs(wrapper, ".pack-key")).toEqual([answer]);
    expect(wrapper.get(".pack-key").findAll(".answer-graph")).toHaveLength(1);
  });

  it("يرسم الرسم المعطى في ورقة الطالب للمولَّد وبند التحضير", () => {
    const given = graph("given");
    const wrapper = render([
      entry({ graph: given }),
      entry({ source: "item", graph: given, options: ["1", "2"], answer: "", answer_index: 0 }),
    ]);
    expect(graphs(wrapper, "[data-kind='advanced']")).toEqual([given, given]);
    expect(graphs(wrapper, ".pack-key")).toEqual([]);
  });

  it("بطاقة لكل طالب باسمه ورمزه بدل النسخ بلا أسماء، والرمز نصه كما أرسله الخادم", () => {
    const item = entry({ source: "item", options: ["1", "2", "3", "4"], answer: "", answer_index: 0 });
    const cards = [
      { student: "سالم المري", code: "1/X/c/1.3/1/2/3/41/a1b2c3d4e5f6/v:AAAAAAAAAAAAAAAAAAAAAA", qr: ["101", "010", "101"] },
      { student: "مريم الكواري", code: "1/X/c/1.3/1/2/3/42/a1b2c3d4e5f6/v:BBBBBBBBBBBBBBBBBBBBBB", qr: ["111", "000", "111"] },
    ];
    const wrapper = render([item], { kind: "exit", title: "بطاقة الخروج", per_page: 4, cards }, "10/3");
    const copies = wrapper.findAll("[data-kind='exit'] .copy");
    expect(copies).toHaveLength(2);
    expect(copies.map((c) => c.get(".card-head").text())).toEqual([
      expect.stringContaining("الاسم: سالم المري الشعبة: 10/3"),
      expect.stringContaining("الاسم: مريم الكواري الشعبة: 10/3"),
    ]);
    const codes = wrapper.findAllComponents(SheetCode);
    expect(codes.map((c) => [c.props("code"), c.props("qr")])).toEqual(cards.map((c) => [c.code, c.qr]));
    expect(codes[0].get("figcaption").text()).toBe(cards[0].code);
    expect(copies.every((c) => c.classes("coded"))).toBe(true);
  });

  it("بلا بطاقات تبقى نسخ بطاقة الخروج بعددها بلا أسماء ولا رموز", () => {
    const item = entry({ source: "item", options: ["1", "2"], answer: "", answer_index: 0 });
    const wrapper = render([item], { kind: "exit", title: "بطاقة الخروج", per_page: 4 });
    expect(wrapper.findAll("[data-kind='exit'] .copy")).toHaveLength(4);
    expect(wrapper.findAllComponents(SheetCode)).toHaveLength(0);
    expect(wrapper.get(".card-head").text()).toContain("الاسم: ....");
  });
});
