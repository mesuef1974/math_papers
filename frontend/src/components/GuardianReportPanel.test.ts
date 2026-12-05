import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "@/api/client";
import GuardianReportPanel from "./GuardianReportPanel.vue";

const out = (status: string, extra: Record<string, unknown> = {}) => ({
  status,
  detail: "",
  week_start: "2026-11-29",
  week_end: "2026-12-03",
  consented: 3,
  reports: 2,
  ...extra,
});
const props = { course: "g10-s1", section: "10/3", students: 5, consented: 3 };
const status = (week: string) => `/guardian-reports/g10-s1?section=10%2F3&week=${week}`;

beforeEach(() => {
  setActivePinia(createPinia());
  // الجمعة 2026-12-04 بتوقيت الجهاز: الأسبوع الجاري أحده 2026-11-29
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date(2026, 11, 4, 10, 0));
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("GuardianReportPanel", () => {
  it("الأسبوع الجاري افتراضًا بالتاريخ المحلي، ويُعرض الأحد إلى الخميس بتاريخيه", async () => {
    const get = vi.spyOn(api, "get").mockResolvedValue(out("idle") as never);
    const wrapper = mount(GuardianReportPanel, { props });
    await flushPromises();
    const week = wrapper.find<HTMLInputElement>('[data-test="guardian-week"]');
    expect(week.element.value).toBe("2026-11-29");
    expect(week.attributes("max")).toBe("2026-12-04");
    expect(wrapper.find('[data-test="guardian-range"]').text()).toBe(
      "من الأحد 2026-11-29 إلى الخميس 2026-12-03",
    );
    expect(get).toHaveBeenCalledWith(status("2026-11-29"));
  });

  it("يعرض من يُبنى لهم ومن لا تقرير لهم لغياب الموافقة، والملاحظة الثابتة", async () => {
    vi.spyOn(api, "get").mockResolvedValue(out("idle") as never);
    const wrapper = mount(GuardianReportPanel, { props });
    await flushPromises();
    expect(wrapper.find('[data-test="guardian-reports"]').text()).toContain("يُبنى تقرير لـ 2 من 3");
    expect(wrapper.find('[data-test="guardian-without"]').text()).toBe("لا تقرير لـ 2 لغياب الموافقة.");
    const note = wrapper.find('[data-test="guardian-note"]').text();
    expect(note).toContain("لا يُرسل من المنصة");
    expect(note).toContain("آمن للطباعة على الوجهين");
    expect(note).toContain("بلا موافقة");
  });

  it("يبني ثم يعطي رابط التنزيل بالأسبوع، واختيار يوم آخر يصير أحد أسبوعه", async () => {
    const get = vi.spyOn(api, "get").mockResolvedValue(out("idle") as never);
    const post = vi.spyOn(api, "post").mockResolvedValue(out("ready") as never);
    const wrapper = mount(GuardianReportPanel, { props });
    await flushPromises();
    expect(wrapper.find("a[download]").exists()).toBe(false);
    await wrapper.find('[data-test="guardian-build"]').trigger("click");
    await flushPromises();
    expect(post).toHaveBeenCalledWith("/guardian-reports/g10-s1", { section: "10/3", week: "2026-11-29" });
    expect(wrapper.find("a[download]").attributes("href")).toBe(
      "/api/v1/guardian-reports/g10-s1/download?section=10%2F3&week=2026-11-29",
    );
    expect(wrapper.find("a[download]").text()).toBe("تنزيل التقارير");

    const week = wrapper.find<HTMLInputElement>('[data-test="guardian-week"]');
    await week.setValue("2026-11-25"); // الأربعاء
    await flushPromises();
    expect(week.element.value).toBe("2026-11-22");
    expect(get).toHaveBeenLastCalledWith(status("2026-11-22"));
    expect(wrapper.find("a[download]").exists()).toBe(false); // ملف أسبوع آخر لا يُقدَّم

    await week.setValue("2026-12-20"); // بعد الأسبوع الجاري: يبقى الجاري
    await flushPromises();
    expect(week.element.value).toBe("2026-11-29");
  });

  it("الزر معطّل بسببه بلا موافقات، وبلا نتائج للأسبوع", async () => {
    const get = vi
      .spyOn(api, "get")
      .mockResolvedValue(out("idle", { consented: 0, reports: 0 }) as never);
    const wrapper = mount(GuardianReportPanel, { props: { ...props, consented: 0 } });
    await flushPromises();
    const button = wrapper.find('[data-test="guardian-build"]');
    expect(button.attributes("disabled")).toBeDefined();
    expect(button.attributes("aria-describedby")).toBe("guardian-reason");
    expect(wrapper.find("#guardian-reason").text()).toContain("لا موافقة سارية");

    get.mockResolvedValue(out("idle", { reports: 0 }) as never);
    await wrapper.setProps({ consented: 3, version: {} });
    await flushPromises();
    expect(button.attributes("disabled")).toBeDefined();
    expect(wrapper.find("#guardian-reason").text()).toContain("لا نتائج في هذا الأسبوع");
  });

  it("القديم يطلب إعادة البناء ولا رابط له", async () => {
    vi.spyOn(api, "get").mockResolvedValue(out("stale") as never);
    const wrapper = mount(GuardianReportPanel, { props });
    await flushPromises();
    expect(wrapper.find('[data-test="guardian-build"]').text()).toBe("إعادة بناء التقارير");
    expect(wrapper.find("a[download]").exists()).toBe(false);
    expect(wrapper.text()).toContain("التقارير المبنية قديمة");
  });

  it("503 يعطّل الزر برسالة الخادم، والأعداد من قراءة الشعبة", async () => {
    vi.spyOn(api, "get").mockRejectedValue(new ApiError(503, "تقارير الأسبوع غير متاحة الآن"));
    const wrapper = mount(GuardianReportPanel, { props });
    await flushPromises();
    expect(wrapper.find('[data-test="guardian-build"]').attributes("disabled")).toBeDefined();
    expect(wrapper.find("#guardian-reason").text()).toBe("تقارير الأسبوع غير متاحة الآن");
    expect(wrapper.find('[data-test="guardian-consented"]').text()).toBe("لهم موافقة سارية: 3.");
    expect(wrapper.find('[data-test="guardian-without"]').text()).toBe("لا تقرير لـ 2 لغياب الموافقة.");
  });

  it("إعادة قراءة الشعبة (بعد تسجيل موافقة أو سحبها) تعيد قراءة حالة الملف", async () => {
    const get = vi.spyOn(api, "get").mockResolvedValue(out("ready") as never);
    const wrapper = mount(GuardianReportPanel, { props: { ...props, version: {} } });
    await flushPromises();
    expect(wrapper.find("a[download]").exists()).toBe(true);
    get.mockClear();
    get.mockResolvedValue(out("idle", { consented: 2 }) as never); // السحب حذف الملف
    await wrapper.setProps({ version: {}, consented: 2 });
    await flushPromises();
    expect(get).toHaveBeenCalledTimes(1);
    expect(wrapper.find("a[download]").exists()).toBe(false);
  });
});
