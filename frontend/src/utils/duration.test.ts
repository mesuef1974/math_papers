import { describe, expect, it } from "vitest";
import { dayLabel, durationLabel, todayLabel } from "./duration";

describe("dayLabel", () => {
  it("يوم التقويم كما هو بلا إزاحة منطقة زمنية", () => {
    expect(dayLabel("2026-12-31")).toBe("31/12/2026");
    expect(dayLabel("غير صالح")).toBe("غير صالح");
  });
});

describe("durationLabel", () => {
  it("يسمّي الأزمنة الشائعة كما في أغلفة الوزارة", () => {
    expect(durationLabel(150)).toBe("ساعتان ونصف");
    expect(durationLabel(120)).toBe("ساعتان");
    expect(durationLabel(90)).toBe("ساعة ونصف");
    expect(durationLabel(75)).toBe("75 دقيقة");
    expect(durationLabel(null)).toBe("");
  });
});

describe("todayLabel", () => {
  it("يوم/شهر/سنة بأرقام لاتينية", () => {
    expect(todayLabel(new Date(2026, 10, 8))).toBe("08/11/2026");
  });
});
