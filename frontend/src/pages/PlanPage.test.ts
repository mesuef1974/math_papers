import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "@/api/client";
import PlanPage, { type Plan } from "./PlanPage.vue";

const milestone = (id: string, status: string, extra = {}) => ({
  id,
  title: `معلَم ${id}`,
  done_when: `شرط ${id}`,
  status,
  late: false,
  probes_ok: status === "done" ? 1 : 0,
  probes_total: 1,
  cards: [],
  ...extra,
});

const plan: Plan = {
  title: "خطة مبادرات المنصة",
  date: "2026-12-05",
  summary: {
    milestones_done: 1,
    milestones_total: 3,
    late: [],
    kpis_met: 0,
    kpis_unmeasured: 1,
    kpis_total: 1,
    open_decisions: 1,
  },
  principles: ["مبدأ أول"],
  waves: [{ id: "W1", title: "حلقة التشخيص", due: "2026-12-24", initiatives: ["M0", "M7"], done: 1, total: 3 }],
  next: ["M7.1"],
  initiatives: [
    {
      id: "M0",
      title: "القياس",
      wave: "W1",
      goal: "مؤشرات من الإنتاج",
      status: "active",
      ready: true,
      waiting_on: [],
      milestones: [
        milestone("M0.1", "done"),
        milestone("M0.2", "active", { cards: [{ id: "20261204-abc123", state: "pr_opened" }] }),
      ],
      kpis: [],
      decisions: [{ text: "قرار محسوم", status: "decided" }],
      risks: [],
    },
    {
      id: "M7",
      title: "تصحيح بالكاميرا",
      wave: "W1",
      goal: "قراءة الإجابات",
      status: "todo",
      ready: true,
      waiting_on: [],
      milestones: [milestone("M7.1", "todo")],
      kpis: [{ key: "accuracy", title: "دقة القراءة", unit: "%", baseline: null, target: 99, value: null, met: null }],
      decisions: [{ text: "تجربة على الاختيار من متعدد أولًا", status: "open" }],
      risks: ["خطر"],
    },
  ],
} as Plan;

afterEach(() => vi.restoreAllMocks());

async function open(payload: unknown) {
  vi.spyOn(api, "get").mockResolvedValue(payload);
  const wrapper = mount(PlanPage);
  await flushPromises();
  return wrapper;
}

describe("صفحة الخطة", () => {
  it("تعرض الخلاصة والموجة والقرار المنتظر والمعلَم التالي", async () => {
    const wrapper = await open({ received_at: new Date().toISOString(), plan });
    const stats = wrapper.find('[aria-label="الخلاصة"]').text();
    expect(stats).toContain("1 من 3");
    expect(stats).toContain("33%");
    expect(wrapper.find("#decisions").text()).toContain("تجربة على الاختيار من متعدد أولًا");
    expect(wrapper.find("#decisions").text()).not.toContain("قرار محسوم");
    expect(wrapper.text()).toContain("يحين بعد 19 يومًا");
    expect(wrapper.find('[aria-labelledby="next-title"]').text()).toContain("معلَم M7.1");
    expect(wrapper.text()).toContain("طلبها مفتوح");
    expect(wrapper.text()).not.toContain("انقطع الإرسال");
    wrapper.unmount();
  });

  it("تصفّي المبادرات بحالتها وبالبحث", async () => {
    const wrapper = await open({ received_at: new Date().toISOString(), plan });
    const ids = () => wrapper.findAll("[data-initiative]").map((d) => d.attributes("data-initiative"));
    expect(ids()).toEqual(["M0", "M7"]);
    await wrapper.find('input[type="radio"][value="todo"]').setValue();
    expect(ids()).toEqual(["M7"]);
    await wrapper.find('input[type="radio"][value="all"]').setValue();
    await wrapper.find('input[type="search"]').setValue("M0.2");
    expect(ids()).toEqual(["M0"]);
    await wrapper.find('input[type="search"]').setValue("لا يطابق شيئًا");
    expect(wrapper.text()).toContain("لا مبادرة تطابق التصفية.");
    wrapper.unmount();
  });

  it("تنبّه حين ينقطع الإرسال", async () => {
    const old = new Date(Date.now() - 60 * 60_000).toISOString();
    const wrapper = await open({ received_at: old, plan });
    expect(wrapper.text()).toContain("انقطع الإرسال");
    wrapper.unmount();
  });

  it("تقول إن الخطة لم تصل بعد", async () => {
    const wrapper = await open({ received_at: null, plan: null });
    expect(wrapper.text()).toContain("لم تصل حالة الخطة من الجهاز بعد.");
    wrapper.unmount();
  });

  it("للمشرف العام فقط", async () => {
    vi.spyOn(api, "get").mockRejectedValue(new ApiError(403, "للمشرف العام فقط"));
    const wrapper = mount(PlanPage);
    await flushPromises();
    expect(wrapper.text()).toContain("هذه الصفحة للمشرف العام فقط.");
    wrapper.unmount();
  });
});
