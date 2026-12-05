import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "@/api/client";
import LessonPackagePanel from "./LessonPackagePanel.vue";

const out = (status: string) => ({
  status,
  detail: "",
  sheets: ["ورقة الواجب"],
  notes: ["بطاقة الخروج: لا بنود لها"],
});
const props = { course: "g10-s1", lesson: "1.1", k: 2 };

beforeEach(() => setActivePinia(createPinia()));
afterEach(() => vi.restoreAllMocks());

describe("LessonPackagePanel", () => {
  it("shows the index, builds, then offers the download", async () => {
    vi.spyOn(api, "get").mockResolvedValue(out("idle") as never);
    const post = vi.spyOn(api, "post").mockResolvedValue(out("ready") as never);
    const wrapper = mount(LessonPackagePanel, { props });
    await flushPromises();
    expect(wrapper.find('[data-test="package-sheets"]').text()).toBe("ورقة الواجب");
    expect(wrapper.find("a[download]").exists()).toBe(false);

    await wrapper.find('[data-test="package-build"]').trigger("click");
    await flushPromises();
    expect(post).toHaveBeenCalledWith("/preps/g10-s1/1.1/2/package", {});
    expect(wrapper.find("a[download]").attributes("href")).toContain("/package/download");
  });

  it("passes the chosen section on status, request and download, and re-reads on a decision", async () => {
    const get = vi.spyOn(api, "get").mockResolvedValue(out("idle") as never);
    const post = vi.spyOn(api, "post").mockResolvedValue(out("ready") as never);
    const wrapper = mount(LessonPackagePanel, { props: { ...props, section: "10/3", decision: null } });
    await flushPromises();
    expect(get).toHaveBeenLastCalledWith("/preps/g10-s1/1.1/2/package?section=10%2F3");
    await wrapper.find('[data-test="package-build"]').trigger("click");
    await flushPromises();
    expect(post).toHaveBeenCalledWith("/preps/g10-s1/1.1/2/package?section=10%2F3", {});
    expect(wrapper.find("a[download]").attributes("href")).toBe(
      "/api/v1/preps/g10-s1/1.1/2/package/download?section=10%2F3",
    );

    get.mockClear();
    await wrapper.setProps({ decision: "approved" }); // الاعتماد يغيّر الباقة فتُقرأ حالتها من جديد
    await flushPromises();
    expect(get).toHaveBeenCalledTimes(1);
    await wrapper.setProps({ section: "", decision: null });
    await flushPromises();
    expect(get).toHaveBeenLastCalledWith("/preps/g10-s1/1.1/2/package");
  });

  it("disables the button when there is no worker", async () => {
    vi.spyOn(api, "get").mockRejectedValue(new ApiError(503, "غير متاحة الآن"));
    const wrapper = mount(LessonPackagePanel, { props });
    await flushPromises();
    expect(wrapper.find('[data-test="package-build"]').attributes("disabled")).toBeDefined();
    expect(wrapper.text()).toContain("غير متاحة الآن");
  });
});
