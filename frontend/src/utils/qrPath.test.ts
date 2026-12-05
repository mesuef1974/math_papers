import { describe, expect, it } from "vitest";
import { QR_QUIET, qrPath, qrSize } from "@/utils/qrPath";

describe("qrPath", () => {
  it("يجمع كل سلسلة داكنة في صف مستطيلًا واحدًا بعد المنطقة الهادئة", () => {
    expect(qrPath(["110", "011", "000"], 1)).toBe("M1 1h2v1h-2zM2 2h2v1h-2z");
  });

  it("المصفوفة الفاتحة كلها بلا مسار، والضلع يضيف المنطقة الهادئة من الجانبين", () => {
    expect(qrPath(["000", "000", "000"])).toBe("");
    expect(qrSize(new Array(21).fill("0".repeat(21)))).toBe(21 + 2 * QR_QUIET);
  });

  it("يرسم كل وحدة داكنة مرة واحدة", () => {
    const rows = ["10101", "01110", "11111", "00000", "10001"];
    const dark = rows
      .join("")
      .split("")
      .filter((c) => c === "1").length;
    const widths = [...qrPath(rows).matchAll(/h(\d+)v/g)].map((m) =>
      Number(m[1]),
    );
    expect(widths.reduce((a, b) => a + b, 0)).toBe(dark);
  });
});
