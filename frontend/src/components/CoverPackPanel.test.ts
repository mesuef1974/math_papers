import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "@/api/client";
import CoverPackPanel from "./CoverPackPanel.vue";
import LessonPackagePanel from "./LessonPackagePanel.vue";
import { POLL_MS } from "@/stores/periodFile";

const out = (status: string, sheets = ["الورقة الصفية", "بطاقة الخروج"]) => ({
  status,
  detail: "",
  sheets,
  notes: ["ليس في الحزمة: اختبار الدرس."],
});
const props = { course: "g10-s1", lesson: "1.1", k: 2 };
const COVER = "/preps/g10-s1/1.1/2/cover-pack";

beforeEach(() => setActivePinia(createPinia()));
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("CoverPackPanel", () => {
  it("shows the index and what is not in the pack, builds, then offers the download", async () => {
    vi.spyOn(api, "get").mockResolvedValue(out("idle") as never);
    const post = vi.spyOn(api, "post").mockResolvedValue(out("ready") as never);
    const wrapper = mount(CoverPackPanel, { props });
    await flushPromises();
    expect(wrapper.find("h3").text()).toBe("حزمة المعلم البديل");
    expect(wrapper.findAll('[data-test="cover-sheets"] li').map((li) => li.text())).toEqual([
      "الورقة الصفية",
      "بطاقة الخروج",
    ]);
    expect(wrapper.find('[data-test="cover-notes"]').text()).toBe("ليس في الحزمة: اختبار الدرس.");
    expect(wrapper.find("a[download]").exists()).toBe(false);

    await wrapper.find('[data-test="cover-build"]').trigger("click");
    await flushPromises();
    expect(post).toHaveBeenCalledWith(COVER, {});
    expect(wrapper.find("a[download]").attributes("href")).toBe(`/api/v1${COVER}/download`);
    expect(wrapper.find("a[download]").text()).toBe("نزّل الحزمة");
  });

  it("follows the chosen section on status, request and download, and re-reads on a decision", async () => {
    const get = vi.spyOn(api, "get").mockResolvedValue(out("idle") as never);
    const post = vi.spyOn(api, "post").mockResolvedValue(out("ready") as never);
    const wrapper = mount(CoverPackPanel, { props: { ...props, section: "10/3", decision: null } });
    await flushPromises();
    expect(get).toHaveBeenLastCalledWith(`${COVER}?section=10%2F3`);
    await wrapper.find('[data-test="cover-build"]').trigger("click");
    await flushPromises();
    expect(post).toHaveBeenCalledWith(`${COVER}?section=10%2F3`, {});
    expect(wrapper.find("a[download]").attributes("href")).toBe(`/api/v1${COVER}/download?section=10%2F3`);

    get.mockClear();
    await wrapper.setProps({ decision: "approved" }); // الاعتماد يغيّر الحزمة فتُقرأ حالتها من جديد
    await flushPromises();
    expect(get).toHaveBeenCalledTimes(1);
    await wrapper.setProps({ section: "", decision: null });
    await flushPromises();
    expect(get).toHaveBeenLastCalledWith(COVER);
  });

  it("disables the button with the server's reason when there is no worker", async () => {
    vi.spyOn(api, "get").mockRejectedValue(new ApiError(503, "حزمة المعلم البديل غير متاحة الآن"));
    const wrapper = mount(CoverPackPanel, { props });
    await flushPromises();
    const button = wrapper.find('[data-test="cover-build"]');
    expect(button.attributes("disabled")).toBeDefined();
    expect(button.attributes("aria-describedby")).toBe("cover-reason");
    expect(wrapper.find("#cover-reason").text()).toBe("حزمة المعلم البديل غير متاحة الآن");
  });

  it("lives beside the lesson package without cancelling its polling or sharing its ids", async () => {
    vi.useFakeTimers();
    const get = vi.spyOn(api, "get").mockImplementation(async (path: string) =>
      (path.includes("cover-pack") ? out("pending") : out("pending", ["ورقة الواجب"])) as never,
    );
    const host = {
      components: { CoverPackPanel, LessonPackagePanel },
      template: '<div><LessonPackagePanel v-bind="p" /><CoverPackPanel v-bind="p" /></div>',
      data: () => ({ p: props }),
    };
    const wrapper = mount(host);
    await flushPromises();
    expect(get).toHaveBeenCalledTimes(2);

    await vi.advanceTimersByTimeAsync(POLL_MS); // كل لوحة تستطلع حالتها: لا تلغي إحداهما مؤقت الأخرى
    const paths = get.mock.calls.map(([path]) => path);
    expect(paths.filter((path) => path.endsWith("/cover-pack"))).toHaveLength(2);
    expect(paths.filter((path) => path.endsWith("/package"))).toHaveLength(2);
    expect(wrapper.find('[data-test="package-sheets"]').text()).toBe("ورقة الواجب");
    expect(wrapper.find('[data-test="cover-sheets"]').text()).toContain("بطاقة الخروج");

    const ids = wrapper.findAll("[id]").map((node) => node.attributes("id"));
    expect(new Set(ids).size).toBe(ids.length);
    expect(ids).toEqual(expect.arrayContaining(["package-title", "cover-title"]));
    wrapper.unmount();
  });
});
