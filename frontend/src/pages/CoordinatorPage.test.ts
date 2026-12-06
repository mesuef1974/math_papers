import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";

const SLUG = "g10-s1-2026-27-final";
const blueprints = [
  {
    slug: SLUG,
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
    slug: "g10-s1-2026-27-midterm",
    title: "اختبار منتصف الفصل الأول",
    course: "g10-s1",
    course_title: "العاشر، الفصل الأول",
    assessment: "midterm",
    assessment_label: "منتصف الفصل",
    total_marks: 30,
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
// معلمان بالاسم المعروض نفسه وبشعبة بالاسم نفسه، ومعلم ثالث: القراءة j للصف j لا لاسم الشعبة.
const board = (rows: { teacher: string; section: string }[]) => ({
  blueprint: SLUG,
  title: "اختبار نهاية الفصل الأول",
  course: "g10-s1",
  school: "مدرسة الوكرة",
  teachers: 2,
  rows,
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
      readings: [reading(2, 3, "developing"), reading(0, 0, null), reading(5, 5, "mastered")].slice(0, rows.length),
    },
    {
      question: 11,
      position: 2,
      lesson: "1.2",
      kind: "essay",
      kind_label: "مقالي",
      marks: 4,
      level: null,
      readings: [reading(1, 4, "not_yet"), reading(3, 3, "mastered"), reading(0, 0, null)].slice(0, rows.length),
    },
    {
      question: 11,
      position: 3,
      lesson: "1.2",
      kind: "essay",
      kind_label: "مقالي",
      marks: 4,
      level: "R",
      readings: [reading(0, 0, null), reading(0, 0, null), reading(0, 0, null)].slice(0, rows.length),
    },
  ],
});
const ROWS = [
  { teacher: "أحمد علي", section: "10/1" },
  { teacher: "أحمد علي", section: "10/1" },
  { teacher: "سارة محمد", section: "10/3" },
];

let boardOut: unknown = board(ROWS);
const get = vi.fn();
vi.mock("@/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/api/client")>();
  return { ...actual, api: { ...actual.api, get: (...a: unknown[]) => get(...a) } };
});

const CoordinatorPage = (await import("./CoordinatorPage.vue")).default;

async function open(slug = SLUG) {
  const wrapper = mount(CoordinatorPage, { global: { stubs: { EmptyState: false } } });
  await flushPromises();
  await wrapper.find('select[name="blueprint"]').setValue(slug);
  await flushPromises();
  return wrapper;
}

describe("CoordinatorPage", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    boardOut = board(ROWS);
    get.mockReset().mockImplementation((path: string) =>
      Promise.resolve(path === "/coordinator/readiness" ? blueprints : boardOut),
    );
  });

  it("صفوف «المعلم — الشعبة» وخانات الجدول أعمدةً بالنسبة والأعداد، و«لم تُقَس» لا صفرًا", async () => {
    const wrapper = await open();
    expect(get).toHaveBeenCalledWith(`/coordinator/readiness/${SLUG}`);
    const table = wrapper.find('[data-test="board"]');
    const heads = table.findAll("thead th");
    expect(heads.slice(0, 2).map((th) => th.text())).toEqual(["المعلم", "الشعبة"]);
    expect(heads[2].text()).toContain("س 1");
    expect(heads[2].find(".badge-k").text()).toBe("سهل");
    expect(heads[3].text()).toContain("س 11، فرع 2");
    expect(heads[3].text()).toContain("كل المستويات");
    expect(heads[3].attributes("title")).toBe("صيغة الرأس");
    const rows = table.findAll("tbody tr");
    expect(rows.map((r) => [r.find("th").text(), r.find("td").text()])).toEqual([
      ["أحمد علي", "10/1"],
      ["أحمد علي", "10/1"],
      ["سارة محمد", "10/3"],
    ]);
    const cellsOf = (i: number) => rows[i].findAll("td.reading");
    expect(cellsOf(0).map((c) => c.text())).toEqual(["67%2 من 3", "25%1 من 4", "لم تُقَس"]);
    expect(cellsOf(1).map((c) => c.text())).toEqual(["لم تُقَس", "100%3 من 3", "لم تُقَس"]);
    expect(cellsOf(2).map((c) => c.attributes("data-mastery"))).toEqual(["mastered", "none", "none"]);
    expect(cellsOf(0)[1].classes()).toContain("m-not_yet");
    expect(cellsOf(1)[0].classes()).toContain("m-none");
    expect(wrapper.find('[data-test="summary"]').text()).toContain("مدرسة الوكرة: 2 من المعلمين و3 من الشعب");
  });

  it("بلا شعب لها نتائج في مقرر الجدول: حالة فارغة لا جدول", async () => {
    boardOut = board([]);
    const wrapper = await open();
    expect(wrapper.find('[data-test="no-rows"]').exists()).toBe(true);
    expect(wrapper.find('[data-test="board"]').exists()).toBe(false);
  });

  it("403 من الخادم (صلاحية سُحبت): رسالته كما هي بلا حالة «لا جداول»", async () => {
    get.mockReset().mockRejectedValue(new ApiError(403, "لوحة المقارنة لمنسّق المادة وحده"));
    const wrapper = mount(CoordinatorPage, { global: { stubs: { EmptyState: false } } });
    await flushPromises();
    expect(wrapper.find('[data-test="error"]').text()).toBe("لوحة المقارنة لمنسّق المادة وحده");
    expect(wrapper.text()).not.toContain("لا جداول مواصفات");
    expect(wrapper.find('select[name="blueprint"]').exists()).toBe(false);
  });
});
