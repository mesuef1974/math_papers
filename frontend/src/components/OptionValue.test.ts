import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import GraphPlot from "./GraphPlot.vue";
import LessonPackageSheets from "./LessonPackageSheets.vue";
import type { Graph } from "@/stores/papers";
import type { PackageEntry } from "@/types/lessonPackage";

// «اختر الرسم الصحيح» في باقة الحصة: أربعة رسوم بحروفها كما في الورقة العادية، واللقطة القديمة بلا الحقل كما كانت.
const graph: Graph = {
  window: [-5, 5, -5, 5],
  label: "f",
  curves: [[[-1, 1], [1, 1]]],
  dots: [],
  asymptotes: [],
  lines: [],
};

function render(extra: Partial<PackageEntry>) {
  const entry: PackageEntry = {
    source: "item",
    example: 1,
    number: null,
    page: null,
    dok: null,
    stem: "سؤال",
    graph: null,
    answer_graph: null,
    options: ["", "", "", ""],
    answer: "",
    answer_index: 1,
    steps: [],
    ...extra,
  };
  return mount(LessonPackageSheets, {
    props: {
      pack: {
        lesson: "1.2",
        lesson_title: "درس",
        grade: "العاشر",
        k: 1,
        part: "sheets",
        sheets: [{ kind: "formative", title: "بطاقة", per_page: 1, objectives: [], entries: [entry] }],
      },
      profile: { school: "", teacher_name: "", subject: "رياضيات" } as never,
      date: "",
      section: "",
    },
  });
}

describe("خيارات الرسوم في باقة الحصة", () => {
  it("ترسم رسمًا لكل خيار", () => {
    const wrapper = render({ option_graphs: [graph, graph, graph, graph] });
    expect(wrapper.findAll(".options li.graph-option")).toHaveLength(4);
    expect(wrapper.findAllComponents(GraphPlot)).toHaveLength(4);
  });

  it("اللقطة بلا option_graphs تعرض نصوص خياراتها", () => {
    const wrapper = render({ options: ["أول", "ثان", "ثالث", "رابع"] });
    expect(wrapper.findAllComponents(GraphPlot)).toHaveLength(0);
    expect(wrapper.find(".options").text()).toContain("ثالث");
  });
});
