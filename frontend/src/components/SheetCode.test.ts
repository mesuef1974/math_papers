import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import SheetCode from "@/components/SheetCode.vue";
import { QR_QUIET } from "@/utils/qrPath";

describe("SheetCode", () => {
  it("يرسم مصفوفة الخادم مسارًا بمنطقتها الهادئة، وتحته نص الرمز لاتينيًّا كما هو", () => {
    const code = "1/X/g10-s1/3.1/2/3/123456/987/a1b2c3d4e5f6/v:HFbMGz5ElAQexjeXfNOrk7";
    const wrapper = mount(SheetCode, { props: { code, qr: ["11", "01"] } });
    const size = 2 + 2 * QR_QUIET;
    expect(wrapper.get("svg").attributes("viewBox")).toBe(`0 0 ${size} ${size}`);
    expect(wrapper.get("path").attributes("d")).toBe(`M4 4h2v1h-2zM5 5h1v1h-1z`);
    const caption = wrapper.get("figcaption");
    expect(caption.text()).toBe(code);
    expect(caption.attributes("dir")).toBe("ltr");
    expect(wrapper.html()).not.toContain("<img");
  });
});
