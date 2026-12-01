import { readFileSync } from "node:fs";
import { join } from "node:path";
import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { Part } from "@/stores/papers";
import PaperPart from "./PaperPart.vue";

// بدائل الاختيار تُصفّ A ثم B من اليسار (‎.options‎ بـ direction: ltr)، ونص كل بديل يأخذ اتجاهه من محتواه:
// الجملة العربية RTL فيقع رمزها الأخير في آخرها، والرياضي الخالص يبقى LTR. كان النص يرث LTR من الحاوي
// فيُعرض «أضيق من التمثيل البياني للدالة $g$» والرمز g في أقصى اليمين كأنه أول الجملة.
const SENTENCE = "يفتح إلى الأعلى، وهو أضيق من التمثيل البياني للدالة $g$";

function part(options: string[]): Part {
  return {
    label: "",
    lesson: "1.1",
    lesson_title: "المميزات الأساسية للدالة التربيعية",
    marks: 1,
    level: "K",
    stem: "صف اتجاه فتحة التمثيل البياني للدالة $f(x)=2x^2$.",
    options,
    answer: options[0],
    answer_index: 0,
    steps: [],
    graph: null,
    option_graphs: [],
    variant: "parabola_opening_and_width",
    fingerprint: "fp-options",
    slot: { kind: "mcq", level: "K", needs_graph: false },
  };
}

function directions(options: string[], booklet = false) {
  const wrapper = mount(PaperPart, { props: { part: part(options), number: 1, booklet } });
  return wrapper.findAll(".options li .math-text").map((text) => text.attributes("dir"));
}

describe("اتجاه نص البديل", () => {
  it.each([false, true])("الجملة العربية التي فيها رياضيات RTL من محتواها (كراسة: %s)", (booklet) => {
    expect(directions([SENTENCE, "$4$ ساعات", "غير موجودة", "تطابق زاويتين (AA)"], booklet)).toEqual([
      "rtl",
      "rtl",
      "rtl",
      "rtl",
    ]);
  });

  it("الرمز آخر الجملة في ترتيب المستند: مقطع LTR معزول داخل نص RTL", () => {
    const wrapper = mount(PaperPart, { props: { part: part([SENTENCE, "$1$", "$2$", "$3$"]), number: 1, booklet: false } });
    const text = wrapper.find(".options li .math-text");
    // المعادلة السطرية داخل وحدتها (`.math-unit`)، والوحدة آخر عنصر في الجملة
    const unit = text.element.lastElementChild;
    expect(unit?.className).toBe("math-unit");
    const last = unit?.lastElementChild;
    expect(last?.tagName).toBe("BDI");
    expect(last?.getAttribute("dir")).toBe("ltr");
    expect(text.text().startsWith("يفتح إلى الأعلى")).toBe(true);
  });

  it("البديل الرياضي الخالص بلا اتجاه خاص: يبقى على LTR الحاوي", () => {
    expect(directions(["$x=-3\\pm\\sqrt{3}$", "$]4,8[$", "$-\\dfrac{1}{2}$", "$x<0$"])).toEqual([
      undefined,
      undefined,
      undefined,
      undefined,
    ]);
  });

  it("الحروف A ثم B من اليسار: الحاوي LTR والحرف معزول LTR بترتيبه", () => {
    const wrapper = mount(PaperPart, { props: { part: part([SENTENCE, "$1$", "$2$", "$3$"]), number: 1, booklet: false } });
    const labels = wrapper.findAll(".options li .option-label");
    expect(labels.map((label) => label.text())).toEqual(["A.", "B.", "C.", "D."]);
    expect(labels.every((label) => label.attributes("dir") === "ltr")).toBe(true);
    // jsdom لا يطبّق أنماط المكوّن، فاتجاه الحاوي يُحرس من مصدره
    const source = readFileSync(join(process.cwd(), "src", "components", "PaperPart.vue"), "utf-8");
    const rule = source.slice(source.indexOf("\n.options {"), source.indexOf("}", source.indexOf("\n.options {")));
    expect(rule).toMatch(/direction:\s*ltr/);
  });
});
