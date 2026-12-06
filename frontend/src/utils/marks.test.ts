import { describe, expect, it } from "vitest";
import { examTotals, marksLabel } from "./marks";

describe("marksLabel", () => {
  it("يجمع «درجة» بالعربية", () => {
    expect([1, 2, 3, 10, 11, 60].map(marksLabel)).toEqual([
      "درجة واحدة",
      "درجتان",
      "3 درجات",
      "10 درجات",
      "11 درجة",
      "60 درجة",
    ]);
  });
});

describe("examTotals", () => {
  it("درجة جدول المقرر كما هي، والمختلفة مرتبة بلا تكرار بينها «أو»، وبلا جدول فارغ", () => {
    expect(examTotals([{ total_marks: 60 }])).toBe("60");
    expect(examTotals([{ total_marks: 50 }, { total_marks: 50 }])).toBe("50");
    expect(examTotals([{ total_marks: 60 }, { total_marks: 40 }])).toBe("40 أو 60");
    expect(examTotals([])).toBe("");
  });

});
