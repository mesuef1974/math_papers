import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "@/api/client";
import { REASON_TEXT } from "@/stores/warmup";
import WarmupPanel from "./WarmupPanel.vue";

const target = (position: number) => ({
  position,
  lesson: "1.2",
  example: 1 + position,
  page: position ? null : 12,
  kind: "direction",
  misconception: "عكس اتجاه أو جانب",
  correct: 2,
  total: 5,
  stem: `سؤال ${position + 1}: أوجد رأس القطع`,
  options: ["(1, 2)", "(2, 1)", "(-1, 2)", "(1, -2)"],
  graph: null,
  option_graphs: [],
});

const state = (over: Record<string, unknown> = {}) => ({
  course: "g10-s1",
  lesson: "1.2",
  k: 3,
  section: "10/3",
  decision: null,
  decided_at: null,
  suggested: true,
  reason: null,
  digest: "ab12cd34",
  targets: [target(0), target(1)],
  ...over,
});

const props = { course: "g10-s1", lesson: "1.2", k: 3, section: "10/3" };

beforeEach(() => setActivePinia(createPinia()));
afterEach(() => vi.restoreAllMocks());

describe("WarmupPanel", () => {
  it("shows the suggestion with its reason in counts and both decision buttons", async () => {
    const get = vi.spyOn(api, "get").mockResolvedValue(state() as never);
    const wrapper = mount(WarmupPanel, { props });
    await flushPromises();
    expect(get).toHaveBeenCalledWith("/preps/g10-s1/1.2/3/warmup?section=10%2F3");
    expect(wrapper.find('[data-test="warmup-state"]').text()).toBe("اقتراح ينتظر قرارك");
    const items = wrapper.findAll('[data-test="warmup-targets"] > li');
    expect(items).toHaveLength(2);
    expect(items[0].text()).toContain("المثال 1 (ص 12) من الدرس");
    expect(items[1].text()).toContain("المثال 2 من الدرس"); // بلا صفحة معروفة لا تُخمَّن
    expect(items[0].text()).toContain("الإجابات الصحيحة 2 من 5");
    expect(items[0].text()).toContain("«عكس اتجاه أو جانب»");
    expect(items[0].text()).toContain("سؤال 1: أوجد رأس القطع");
    const options = items[0].findAll(".options li");
    expect(options.map((li) => li.find(".option-key").text())).toEqual(["أ)", "ب)", "ج)", "د)"]);
    expect(options.map((li) => li.text().slice(2))).toEqual(["(1, 2)", "(2, 1)", "(-1, 2)", "(1, -2)"]);
    expect(wrapper.find('[data-test="warmup-approve"]').text()).toBe("اعتمد الاقتراح");
    expect(wrapper.find('[data-test="warmup-reject"]').text()).toBe("ارفض الاقتراح");
    expect(wrapper.find('[data-test="warmup-approve"]').attributes("aria-describedby")).toBe("warmup-final");
    expect(wrapper.find('[data-test="warmup-reason"]').exists()).toBe(false);
  });

  it("without a suggestion shows one line with its reason and no buttons", async () => {
    vi.spyOn(api, "get").mockResolvedValue(
      state({ suggested: false, reason: "mastered", digest: "", targets: [] }) as never,
    );
    const wrapper = mount(WarmupPanel, { props });
    await flushPromises();
    expect(wrapper.find('[data-test="warmup-state"]').text()).toBe("لا اقتراح");
    expect(wrapper.find('[data-test="warmup-reason"]').text()).toBe(REASON_TEXT.mastered);
    expect(wrapper.find("button").exists()).toBe(false);
  });

  it("approving sends the whole suggestion once and shows it approved with no undo", async () => {
    vi.spyOn(api, "get").mockResolvedValue(state() as never);
    const post = vi
      .spyOn(api, "post")
      .mockResolvedValue(state({ decision: "approved", decided_at: "2026-12-05T10:00:00Z", suggested: false }) as never);
    const wrapper = mount(WarmupPanel, { props });
    await flushPromises();
    await wrapper.find('[data-test="warmup-approve"]').trigger("click");
    await flushPromises();
    expect(post).toHaveBeenCalledTimes(1);
    expect(post).toHaveBeenCalledWith("/preps/g10-s1/1.2/3/warmup", {
      section: "10/3",
      approve: true,
      digest: "ab12cd34",
    });
    expect(wrapper.find('[data-test="warmup-state"]').text()).toBe("اعتمدتَ الاقتراح");
    expect(wrapper.findAll('[data-test="warmup-targets"] > li')).toHaveLength(2);
    expect(wrapper.find("button").exists()).toBe(false); // القرار نهائي: لا زر تراجع
  });

  it("rejecting shows the default stays", async () => {
    vi.spyOn(api, "get").mockResolvedValue(state() as never);
    const post = vi
      .spyOn(api, "post")
      .mockResolvedValue(state({ decision: "rejected", suggested: false, digest: "", targets: [] }) as never);
    const wrapper = mount(WarmupPanel, { props });
    await flushPromises();
    await wrapper.find('[data-test="warmup-reject"]').trigger("click");
    await flushPromises();
    expect(post.mock.calls[0][1]).toMatchObject({ approve: false });
    expect(wrapper.find('[data-test="warmup-state"]').text()).toBe("رفضتَ الاقتراح");
    expect(wrapper.text()).toContain("يبقى سؤالا التهيئة الافتراضيان");
    expect(wrapper.find("button").exists()).toBe(false);
  });

  it("a 409 announces the server message in a live region and reloads the panel", async () => {
    const message = "تغيّر اقتراح التهيئة منذ عرضه: أعد تحميل الصفحة ثم قرّر";
    const get = vi
      .spyOn(api, "get")
      .mockResolvedValueOnce(state() as never)
      .mockResolvedValueOnce(state({ digest: "ff00ff00", targets: [target(0)] }) as never);
    vi.spyOn(api, "post").mockRejectedValue(new ApiError(409, message));
    const wrapper = mount(WarmupPanel, { props });
    await flushPromises();
    const live = wrapper.find('[aria-live="polite"]');
    expect(live.exists()).toBe(true);
    expect(live.text()).toBe("");
    await wrapper.find('[data-test="warmup-approve"]').trigger("click");
    await flushPromises();
    expect(get).toHaveBeenCalledTimes(2);
    expect(wrapper.find('[aria-live="polite"]').text()).toBe(message);
    expect(wrapper.findAll('[data-test="warmup-targets"] > li')).toHaveLength(1); // اللوحة أعيدت قراءتها
  });

  it("changing the period or section reads again, and unmounting clears the state", async () => {
    const get = vi.spyOn(api, "get").mockResolvedValue(state() as never);
    const wrapper = mount(WarmupPanel, { props });
    await flushPromises();
    await wrapper.setProps({ section: "10/1", k: 2 });
    await flushPromises();
    expect(get).toHaveBeenLastCalledWith("/preps/g10-s1/1.2/2/warmup?section=10%2F1");
    wrapper.unmount();
    const { useWarmupStore } = await import("@/stores/warmup");
    expect(useWarmupStore().data).toBeNull();
  });
});
