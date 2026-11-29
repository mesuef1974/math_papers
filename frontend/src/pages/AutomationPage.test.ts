import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "@/api/client";
import AutomationPage from "./AutomationPage.vue";

const board = {
  received_at: new Date().toISOString(),
  board: {
    stages: ["في الطابور", "البرمجة", "الدمج والنشر"],
    cards: [{ id: "20261126-abc123", title: "بطاقة تعمل", group: "running", at_stage: 1, age: "2 د", url: "", note: "" }],
    pulse: { text: "آخر نبض", warn: false },
  },
};

afterEach(() => vi.restoreAllMocks());

describe("صفحة البث الحي", () => {
  it("تعرض البطاقة في مرحلتها بلا تحذير انقطاع", async () => {
    vi.spyOn(api, "get").mockResolvedValue(board);
    const wrapper = mount(AutomationPage);
    await flushPromises();
    const station = wrapper.find('[data-station="build"]');
    expect(station.classes()).toContain("run");
    expect(station.text()).toContain("بطاقة تعمل");
    expect(wrapper.text()).not.toContain("انقطع البث");
    wrapper.unmount();
  });

  it("تحرّك البطاقة حين تنتقل محطتها فقط", async () => {
    vi.useFakeTimers();
    const moved = { ...board, board: { ...board.board, cards: [{ ...board.board.cards[0], at_stage: 2 }] } };
    const get = vi.spyOn(api, "get").mockResolvedValue(board);
    const wrapper = mount(AutomationPage);
    await vi.advanceTimersByTimeAsync(0);
    expect(wrapper.find("[data-token]").exists()).toBe(false);
    get.mockResolvedValue(moved);
    await vi.advanceTimersByTimeAsync(10_000);
    expect(wrapper.find("[data-token]").attributes("data-token")).toBe("20261126-abc123");
    await vi.advanceTimersByTimeAsync(10_000);
    expect(wrapper.find("[data-token]").exists()).toBe(false);
    wrapper.unmount();
    vi.useRealTimers();
  });

  const stages = ["في الطابور", "البرمجة", "الفحص المحلي", "المراجعة المستقلة", "اعتمادك", "الدمج والنشر"];
  const card = (id: string, group: string, at_stage: number, note = "") => ({
    ...board.board.cards[0], id, group, at_stage, note, title: `عنوان ${id}`,
  });
  const full = {
    ...board,
    board: {
      ...board.board,
      stages,
      cards: [
        card("run001", "running", 1),
        card("stk002", "stuck", 2),
        card("que003", "queued", 0),
        card("new004", "backlog", 1),
        ...[1, 2, 3, 4, 5, 6, 7].map((n) => card(`done0${n}`, "done", 5, "منشورة")),
      ],
    },
  };

  async function open(payload: unknown) {
    vi.spyOn(api, "get").mockResolvedValue(payload);
    const wrapper = mount(AutomationPage);
    await flushPromises();
    return wrapper;
  }

  it("ترسم المراحل الست بأعدادها وبطاقاتها وأحدث خمس مدموجة", async () => {
    const wrapper = await open(full);
    const columns = wrapper.findAll(".stages > li");
    expect(columns.map((c) => c.find(".stage-name").text())).toEqual(
      ["1", "1", "1", "0", "0", "7"].map((total, i) => `${stages[i]} ${total}`),
    );
    expect(columns[1].classes()).toContain("busy");
    expect(columns[1].text()).toContain("عنوان run001");
    expect(columns[2].find(".chip").classes()).toContain("stuck");
    expect(columns[5].findAll(".chip")).toHaveLength(5);
    expect(columns[5].text()).toContain("عنوان done05");
    expect(columns[5].text()).not.toContain("عنوان done06");
    expect(wrapper.find(".stages").text()).not.toContain("عنوان new004");
    wrapper.unmount();
  });

  it("تضع لكل بطاقة شريط مراحلها من at_stage", async () => {
    const wrapper = await open(full);
    const steps = wrapper.findAll(".group.stuck .steps li");
    expect(steps.map((s) => s.text())).toEqual(stages);
    expect(steps.map((s) => s.classes().join())).toEqual(["past", "past", "now", "", "", ""]);
    expect(wrapper.find(".group.backlog .steps").exists()).toBe(false);
    wrapper.unmount();
  });

  it("تطوي المنتهية وغير المجهَّزة وتُظهر الأقسام الفارغة بالترتيب", async () => {
    const wrapper = await open(full);
    const groups = wrapper.findAll(".group");
    expect(groups.map((g) => g.classes()[2])).toEqual(["running", "approval", "queued", "stuck", "done", "backlog"]);
    expect(groups.map((g) => g.element.tagName)).toEqual(
      ["SECTION", "SECTION", "SECTION", "SECTION", "DETAILS", "DETAILS"],
    );
    expect(groups[4].attributes("open")).toBeUndefined();
    expect(groups[1].text()).toContain("لا شيء");
    wrapper.unmount();
  });

  it("تنبّه حين يقدم عمر اللقطة", async () => {
    vi.spyOn(api, "get").mockResolvedValue({ ...board, received_at: "2020-01-01T00:00:00Z" });
    const wrapper = mount(AutomationPage);
    await flushPromises();
    expect(wrapper.text()).toContain("انقطع البث");
    wrapper.unmount();
  });

  it("ترفض غير المشرف العام", async () => {
    vi.spyOn(api, "get").mockRejectedValue(new ApiError(403, ""));
    const wrapper = mount(AutomationPage);
    await flushPromises();
    expect(wrapper.text()).toContain("للمشرف العام فقط");
    wrapper.unmount();
  });
});
