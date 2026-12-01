import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import GraphPlot from "@/components/GraphPlot.vue";
import LessonPackageSheets from "@/components/LessonPackageSheets.vue";
import type { Graph } from "@/stores/papers";
import type { PrintProfile } from "@/stores/print";
import type { LessonPackage, PackageEntry } from "@/types/lessonPackage";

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

function render(entries: PackageEntry[]) {
  const pack: LessonPackage = {
    lesson: "1.3",
    lesson_title: "درس",
    grade: "العاشر",
    k: 1,
    sheets: [{ kind: "advanced", title: "ورقة", per_page: 1, objectives: [], entries }],
  };
  const profile = { school: "", teacher_name: "", subject: "" } as unknown as PrintProfile;
  return mount(LessonPackageSheets, { props: { pack, profile, date: "", section: "" } });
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
});
