import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { GENERATE_PERMISSION, useAuthStore } from "@/stores/auth";
import { usePdfStore } from "@/stores/pdf";

const READY = "g10-s1-2026-27-final";
const NOT_READY = "g12-s2-2026-27-final";
const blueprints = [
  {
    slug: READY,
    title: "اختبار نهاية الفصل الأول",
    course: "g10-s1",
    course_title: "العاشر، الفصل الأول",
    assessment: "final",
    assessment_label: "نهاية الفصل",
    total_marks: 40,
    is_forecast: true,
    ready: true,
  },
  {
    slug: NOT_READY,
    title: "اختبار نهاية الفصل الثاني",
    course: "g12-s2",
    course_title: "الثاني عشر، الفصل الثاني",
    assessment: "final",
    assessment_label: "نهاية الفصل",
    total_marks: 40,
    is_forecast: true,
    ready: false,
  },
];
const reading = (correct: number, total: number, mastery: string | null) => ({
  rate: total ? correct / total : null,
  correct,
  total,
  mastery,
});
const map = (sections: string[]) => ({
  blueprint: READY,
  title: "اختبار نهاية الفصل الأول",
  course: "g10-s1",
  sections,
  lesson_titles: { "1.1": "الدوال الرئيسة", "1.2": "صيغة الرأس" },
  cells: [
    {
      question: 1,
      position: 1,
      lesson: "1.1",
      kind: "mcq",
      kind_label: "موضوعي",
      marks: 2,
      level: "K",
      sections: Object.fromEntries(sections.map((s, i) => [s, i ? reading(0, 0, null) : reading(2, 3, "developing")])),
    },
    {
      question: 2,
      position: 1,
      lesson: "1.2",
      kind: "essay",
      kind_label: "مقالي",
      marks: 4,
      level: "A",
      sections: Object.fromEntries(sections.map((s) => [s, reading(5, 5, "mastered")])),
    },
  ],
});
const plan = {
  blueprint: READY,
  section: "10/1",
  assessment: "final",
  exam_before: "2026-12-20",
  days: ["2026-12-14", "2026-12-15"],
  requested: 3,
  shortfall: 1,
  reason: null,
  periods: [
    { date: "2026-12-14", blocks: [{ lesson: "1.1", minutes: 45 }] },
    { date: "2026-12-15", blocks: [{ lesson: "1.1", minutes: 20 }, { lesson: "1.2", minutes: 25 }] },
  ],
  lessons: [
    { lesson: "1.1", minutes: 65, weight: 0.67, measured: true },
    { lesson: "1.2", minutes: 25, weight: 0, measured: true },
  ],
};
const paper = { kind: "exam", seed: 4242, questions: [{ number: 1, kind: "mcq", marks: 2, parts: [] }] };

let mapOut: unknown = map(["10/1", "10/2"]);
const get = vi.fn();
vi.mock("@/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/api/client")>();
  return { ...actual, api: { ...actual.api, get: (...a: unknown[]) => get(...a) } };
});

const ReadinessPage = (await import("./ReadinessPage.vue")).default;

async function open(slug = READY) {
  const wrapper = mount(ReadinessPage, { global: { stubs: { RouterLink: true, EmptyState: false } } });
  await flushPromises();
  await wrapper.find('select[name="blueprint"]').setValue(slug);
  await flushPromises();
  return wrapper;
}

describe("ReadinessPage", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    mapOut = map(["10/1", "10/2"]);
    get.mockReset().mockImplementation((path: string) => {
      if (path === "/readiness") return Promise.resolve(blueprints);
      if (path === "/print-profile") return Promise.resolve({ school: "مدرسة", teacher_name: "", subject: "" });
      if (path.startsWith("/papers/exam")) return Promise.resolve(paper);
      if (path.includes("/review?")) return Promise.resolve(plan);
      return Promise.resolve(mapOut);
    });
    useAuthStore().user = {
      id: 1,
      username: "t",
      is_staff: false,
      admin_url: "",
      permissions: [GENERATE_PERMISSION],
    };
  });

  it("يعرض الخريطة خانة × شعبة بالنسبة والأعداد نصًا، و«لم تُقَس» لا صفرًا", async () => {
    const wrapper = await open();
    expect(get).toHaveBeenCalledWith(`/readiness/${READY}`);
    const options = wrapper.findAll('select[name="blueprint"] optgroup');
    expect(options.map((g) => g.attributes("label"))).toEqual(["العاشر، الفصل الأول", "الثاني عشر، الفصل الثاني"]);
    const table = wrapper.find('[data-test="map"]');
    expect(table.findAll("thead th").map((th) => th.text()).slice(-2)).toEqual(["الشعبة 10/1", "الشعبة 10/2"]);
    const [first, second] = table.findAll("tbody tr");
    const readings = first.findAll("td.reading");
    expect(readings[0].text()).toBe("67%2 من 3");
    expect(readings[0].attributes("data-mastery")).toBe("developing");
    expect(readings[0].classes()).toContain("m-developing");
    expect(readings[1].text()).toBe("لم تُقَس");
    expect(readings[1].classes()).toContain("m-none");
    expect(first.text()).toContain("الدوال الرئيسة");
    expect(first.text()).toContain("موضوعي");
    expect(second.find("td.reading").attributes("data-mastery")).toBe("mastered");
    expect(second.find("td.reading").text()).toBe("100%5 من 5");
  });

  it("بلا شعب للمعلم في مقرر الجدول: حالة فارغة لا جدول", async () => {
    mapOut = map([]);
    const wrapper = await open();
    expect(wrapper.find('[data-test="no-sections"]').exists()).toBe(true);
    expect(wrapper.find('[data-test="map"]').exists()).toBe(false);
    expect(wrapper.find('select[name="section"]').exists()).toBe(false);
  });

  it("الجدول غير الجاهز للتوليد: التنزيل معطّل بسببه ولا يُطلب اختبار", async () => {
    const wrapper = await open(NOT_READY);
    const pdfButton = wrapper.find('[data-test="exam-pdf"]');
    expect(pdfButton.attributes("disabled")).toBeDefined();
    expect(pdfButton.attributes("aria-describedby")).toBe("exam-reason");
    expect(wrapper.find('[data-test="exam-docx"]').attributes("disabled")).toBeDefined();
    expect(wrapper.find("#exam-reason").text()).toContain("لم تكتمل مولّدات دروسه");
    expect(get.mock.calls.some(([path]) => String(path).startsWith("/papers/exam"))).toBe(false);
  });

  it("ينزّل PDF وWord من الاختبار التجريبي نفسه، و«نموذج آخر» يولّد غيره", async () => {
    const wrapper = await open();
    const pdf = usePdfStore();
    const download = vi.spyOn(pdf, "download").mockResolvedValue(undefined);
    await wrapper.find('[data-test="exam-pdf"]').trigger("click");
    await flushPromises();
    await wrapper.find('[data-test="exam-docx"]').trigger("click");
    await flushPromises();
    const examCalls = get.mock.calls.filter(([path]) => String(path).startsWith("/papers/exam"));
    expect(examCalls).toEqual([[`/papers/exam?blueprint=${READY}`]]);
    expect(download).toHaveBeenCalledTimes(2);
    expect(download.mock.calls[0][0].papers).toEqual([paper]);
    expect(download.mock.calls[0][2]).toBe("pdf");
    expect(download.mock.calls[1][0].papers).toEqual([paper]);
    expect(download.mock.calls[1][2]).toBe("docx");
    expect(wrapper.find('[data-test="exam-seed"]').text()).toContain("4242");
    await wrapper.find('[data-test="exam-fresh"]').trigger("click");
    await flushPromises();
    expect(get.mock.calls.filter(([path]) => String(path).startsWith("/papers/exam"))).toHaveLength(2);
  });

  it("حالة تنزيل سابق من صفحة أخرى لا تظهر هنا قبل أن يطلب المعلم ملفًا", async () => {
    const pdf = usePdfStore();
    pdf.status = "done";
    pdf.error = "خطأ ملف سابق";
    const wrapper = await open();
    expect(wrapper.find('[data-test="exam-status"]').exists()).toBe(false);
    expect(wrapper.find('[data-test="exam-error"]').exists()).toBe(false);
    pdf.error = "";
    vi.spyOn(pdf, "download").mockResolvedValue(undefined);
    await wrapper.find('[data-test="exam-pdf"]').trigger("click");
    await flushPromises();
    expect(wrapper.find('[data-test="exam-status"]').text()).toContain("جاهز");
    await wrapper.find('select[name="blueprint"]').setValue(NOT_READY);
    await flushPromises();
    expect(wrapper.find('[data-test="exam-status"]').exists()).toBe(false);
  });

  it("خطة مراجعة الشعبة: أيامها ودقائق كل درس، والنقص عن المطلوب", async () => {
    const wrapper = await open();
    await wrapper.find('select[name="section"]').setValue("10/1");
    await flushPromises();
    expect(get).toHaveBeenCalledWith(`/readiness/${READY}/review?section=10%2F1`);
    const periods = wrapper.find('[data-test="plan-periods"]').findAll(":scope > li");
    expect(periods).toHaveLength(2);
    expect(periods[1].text()).toContain("1.2 صيغة الرأس: 25 دقيقة");
    expect(wrapper.find('[data-test="plan-shortfall"]').text()).toContain("عدد الحصص المطلوبة 3");
    const rows = wrapper.find('[data-test="plan-lessons"]').findAll("tbody tr");
    expect(rows.map((r) => r.findAll("td")[1].text())).toEqual(["65", "25"]);
    await wrapper.find('input[name="periods"]').setValue("4");
    await flushPromises();
    expect(get).toHaveBeenCalledWith(`/readiness/${READY}/review?section=10%2F1&periods=4`);
  });
});
