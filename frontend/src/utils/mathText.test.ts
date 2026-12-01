import { describe, expect, it } from "vitest";
import { attachPunctuation, splitMath } from "./mathText";

describe("splitMath", () => {
  it("يفصل الرياضيات السطرية عن النص", () => {
    expect(splitMath("أوجد $x^2$ الآن")).toEqual([
      { math: false, display: false, value: "أوجد " },
      { math: true, display: false, value: "x^2" },
      { math: false, display: false, value: " الآن" },
    ]);
  });

  it("يميّز الرياضيات المعروضة بعلامتين", () => {
    expect(splitMath("حل $$\\int x\\,dx$$ ثم")).toEqual([
      { math: false, display: false, value: "حل " },
      { math: true, display: true, value: "\\int x\\,dx" },
      { math: false, display: false, value: " ثم" },
    ]);
  });

  it("يعامل \\$ علامة دولار حرفية", () => {
    expect(splitMath("السعر \\$5 و $x$")).toEqual([
      { math: false, display: false, value: "السعر $5 و " },
      { math: true, display: false, value: "x" },
    ]);
  });

  it("علامة غير مغلقة تبقى نصًا", () => {
    expect(splitMath("نص $ناقص")).toEqual([{ math: false, display: false, value: "نص $ناقص" }]);
  });
});

describe("attachPunctuation", () => {
  const units = (text: string) =>
    attachPunctuation(splitMath(text)).map((unit) => (unit.math ? `${unit.lead}[${unit.value}]${unit.tail}` : unit.value));

  it("يضمّ علامة الترقيم الملاصقة إلى المعادلة التي قبلها", () => {
    expect(units("للدالة $f$. ثم")).toEqual(["للدالة ", "[f].", " ثم"]);
    expect(units("$a$، $b$؛ $c$؟")).toEqual(["[a]،", " ", "[b]؛", " ", "[c]؟"]);
    expect(units("أوجد $x$:")).toEqual(["أوجد ", "[x]:"]);
  });

  it("يضمّ القوس المفتوح قبلها والمغلق بعدها، وسلسلة العلامات كلها", () => {
    expect(units("النقطة ($x$).")).toEqual(["النقطة ", "([x])."]);
    expect(units("«$y$»، ثم")).toEqual(["«[y]»،", " ثم"]);
    expect(units("$a$)($b$")).toEqual(["[a])", "([b]"]);
  });

  it("ما يفصله فراغ أو حرف عن المعادلة يبقى في النص", () => {
    expect(units("قيمة $x$ . ثم")).toEqual(["قيمة ", "[x]", " . ثم"]);
    expect(units("( $x$ )")).toEqual(["( ", "[x]", " )"]);
    expect(units("$x$و$y$")).toEqual(["[x]", "و", "[y]"]);
  });

  it("المعروضة لا تأخذ علامة، والنص الذي فرغ يُحذف، ولا يضيع حرف", () => {
    expect(units("حل $$x$$. ثم")).toEqual(["حل ", "[x]", ". ثم"]);
    expect(units("$x$.")).toEqual(["[x]."]);
    for (const text of ["للدالة ($f$)، ثم $g$. و$$h$$؟", "$a$)($b$", "بلا رياضيات."]) {
      const joined = attachPunctuation(splitMath(text))
        .map((unit) => (unit.math ? `${unit.lead}${unit.display ? "$$" : "$"}${unit.value}${unit.display ? "$$" : "$"}${unit.tail}` : unit.value))
        .join("");
      expect(joined).toBe(text);
    }
  });
});
