import { describe, expect, it } from "vitest";

// حارس: ملف يبنيه العامل ويُستطلع في متجر واحد `fileBuild.ts`؛ متجر جديد يركّب `useFileBuild` ولا ينسخ حلقة الاستطلاع.
// المستثنى نموذجان آخران: مهام PDF بمعرّف (`pdf.ts`) وبناء العروض بمفتاح الحصة (`decks.ts`).
const stores = import.meta.glob(["./*.ts", "!./*.test.ts"], {
  query: "?raw",
  import: "default",
  eager: true,
}) as Record<string, string>;

const OWN_POLLING = ["./fileBuild.ts", "./pdf.ts", "./decks.ts"];

describe("مصدر واحد لملفات العامل", () => {
  it("لا متجر يستطلع بمؤقته إلا المصدر والنموذجان الآخران", () => {
    expect(Object.keys(stores).length).toBeGreaterThan(10);
    const copies = Object.entries(stores)
      .filter(([path, code]) => !OWN_POLLING.includes(path) && /setTimeout\s*\(/.test(code))
      .map(([path]) => path);
    expect(copies).toEqual([]);
  });

  it("متاجر الملفات كلها تركّب `useFileBuild`", () => {
    for (const path of ["./remedial.ts", "./periodFile.ts", "./guardianReport.ts"])
      expect(stores[path]).toMatch(/useFileBuild</);
  });
});
