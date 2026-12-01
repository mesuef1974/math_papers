import { readFileSync } from "node:fs";
import { join } from "node:path";
import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import MathText from "./MathText.vue";

describe("MathText", () => {
  it("يعرض النص العربي ويحول ما بين علامتي الدولار إلى رياضيات باتجاه LTR", () => {
    const wrapper = mount(MathText, { props: { text: "أوجد $x^2$ الآن" } });
    expect(wrapper.text()).toContain("أوجد");
    expect(wrapper.text()).toContain("الآن");
    const math = wrapper.find("bdi.math");
    expect(math.attributes("dir")).toBe("ltr");
    expect(math.find(".katex").exists()).toBe(true);
  });

  it("الجملة التي فيها كلام عربي RTL من محتواها أيًّا كان موضع الرياضيات فيها، والرياضي الخالص بلا اتجاه", () => {
    const dir = (text: string) => mount(MathText, { props: { text } }).find(".math-text").attributes("dir");
    expect(dir("أضيق من التمثيل البياني للدالة $g$")).toBe("rtl");
    expect(dir("$4$ ساعات")).toBe("rtl");
    expect(dir("غير موجودة")).toBe("rtl");
    expect(dir("$x^2$")).toBeUndefined();
    expect(dir("$x=2$, $x=3$")).toBeUndefined();
    // فاصلة عربية بين معادلتين ليست كلامًا: ترتيب المعادلتين يبقى على اتجاه الحاوي
    expect(dir("$a=1$، $b=2$")).toBeUndefined();
    // حرف عربي داخل المعادلة ليس كلامًا: الاتجاه من النص خارجها
    expect(dir("$5\\text{ سم}$")).toBeUndefined();
  });

  it("لا يفسر الوسوم داخل النص العربي", () => {
    const wrapper = mount(MathText, { props: { text: "<b>نص</b>" } });
    expect(wrapper.find("b").exists()).toBe(false);
  });

  it("يعرض $$ كصيغة معروضة و\\$ كدولار حرفي", () => {
    const wrapper = mount(MathText, { props: { text: "ثمنه \\$3 و $$x$$" } });
    expect(wrapper.text()).toContain("ثمنه $3");
    expect(wrapper.find("bdi.math.display .katex-display").exists()).toBe(true);
  });

  it("الصيغة الخاطئة تُلوَّن بمتغير الخطر لا بلون خام", () => {
    const wrapper = mount(MathText, { props: { text: "$\\frac{$" } });
    expect(wrapper.html()).toContain("var(--color-danger)");
    expect(wrapper.html()).not.toContain("#cc0000");
  });

  it("السطري يُعرض بحجم كامل: الكسر بارتفاع displaystyle لا textstyle", () => {
    const strut = (text: string) => /katex-strut" style="height:([\d.]+)em/.exec(mount(MathText, { props: { text } }).html())?.[1];
    const inline = strut("قيمة $\\frac{3}{4}$ هنا");
    const display = strut("$$\\frac{3}{4}$$");
    expect(Number(inline)).toBeGreaterThan(1.9); // textstyle ≈ 1.3
    expect(inline).toBe(display);
  });

  // jsdom لا يرسم، فالحارس على القاعدة نفسها: صندوق سطري للمعادلة السطرية وحدها، وبلا nowrap الذي يُخرج الأعرض
  // من السطر عن الهامش. السلوك المرسوم (لا انكسار عند «=»، والأعرض من السطر تنكسر) يقيسه المتصفح الحقيقي.
  it("المعادلة السطرية صندوق سطري لا ينكسر بين سطرين، والمعروضة كتلة كما هي", () => {
    const style = readFileSync(join(process.cwd(), "src", "components", "MathText.vue"), "utf-8").split("<style")[1];
    const block = (selector: string) => new RegExp(`\\n${selector.replace(/[.()]/g, "\\$&")} \\{([^}]*)\\}`).exec(style)?.[1] ?? "";
    expect(block(".math:not(.display)")).toContain("display: inline-block;");
    expect(block(".math.display")).toContain("display: block;");
    expect(style.replace(/\/\*[\s\S]*?\*\//g, "")).not.toContain("nowrap");

    const wrapper = mount(MathText, { props: { text: "للدالة $f(x) = 2x^2 + 3x - 5$ ثم $$x$$" } });
    const [inline, display] = wrapper.findAll("bdi.math");
    expect(inline.classes()).not.toContain("display");
    expect(display.classes()).toContain("display");
    // KaTeX يقسم السطرية إلى قواعد عند «=» و«+»: الكسر بينها هو ما يمنعه الصندوق
    expect(inline.findAll(".katex-base").length).toBeGreaterThan(1);
  });

  it("المعروض لا يُكرَّر فيه displaystyle", () => {
    const html = mount(MathText, { props: { text: "$$\\frac{3}{4}$$" } }).html();
    expect(html).not.toContain("displaystyle");
  });
});
