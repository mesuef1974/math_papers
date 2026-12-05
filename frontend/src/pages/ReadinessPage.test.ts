import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";
import { GENERATE_PERMISSION, useAuthStore } from "@/stores/auth";
import { usePapersStore } from "@/stores/papers";

const courses = [
  {
    slug: "g10-s1",
    title: "العاشر، الفصل الأول",
    grade: 10,
    track: "",
    semester: 1,
    academic_year: "2026-2027",
    edition: "",
    language: "ar",
    is_current: true,
    lesson_count: 2,
    has_generators: true,
    has_term_plan: true,
  },
];
const FINAL = "g10-s1-final";
const blueprints = [
  { slug: FINAL, title: "النهائي", course: "g10-s1", assessment: "final", total_marks: 100, is_forecast: true, ready: true },
  { slug: "g10-s1-mid", title: "منتصف الفصل", course: "g10-s1", assessment: "midterm", total_marks: 50, is_forecast: true, ready: false },
];
const unmeasured = { rate: null, correct: 0, total: 0, band: null };
// خريطة كما يرسلها الخادم: خانة مقيسة بصفر في شعبة وغير مقيسة في الأخرى، وخانة بلا قياس
const map = {
  blueprint: FINAL,
  title: "النهائي",
  course: "g10-s1",
  sections: ["10/1", "10/2"],
  cells: [
    {
      question: 1,
      position: 1,
      lesson: "1.1",
      kind: "mcq",
      marks: 2,
      level: "K",
      sections: { "10/1": { rate: 0, correct: 0, total: 3, band: "not_yet" }, "10/2": unmeasured },
    },
    {
      question: 2,
      position: 1,
      lesson: "1.2",
      kind: "essay",
      marks: 6,
      level: null,
      sections: { "10/1": { rate: 2 / 3, correct: 2, total: 3, band: "developing" }, "10/2": unmeasured },
    },
  ],
};
const plan = {
  blueprint: FINAL,
  title: "النهائي",
  course: "g10-s1",
  assessment: "final",
  section: "10/1",
  exam_before: "2026-12-20",
  days: ["2026-12-16", "2026-12-17"],
  requested: 3,
  shortfall: 1,
  reason: null,
  periods: [
    { date: "2026-12-16", blocks: [{ lesson: "1.1", minutes: 30 }, { lesson: "1.2", minutes: 15 }] },
    { date: "2026-12-17", blocks: [{ lesson: "1.2", minutes: 45 }] },
  ],
  lessons: [
    { lesson: "1.2", minutes: 60, weight: 4, measured: true, cells: [] },
    { lesson: "1.1", minutes: 30, weight: 2, measured: false, cells: [] },
  ],
};
const exam = { kind: "exam", form: "A", blueprint: FINAL, title: "النهائي", seed: 4242, total_marks: 100, questions: [] };
const profile = {
  school: "مدرسة",
  teacher_name: "",
  subject: "الرياضيات",
  grade: "",
  exam_minutes: 150,
  exam_instructions: "",
  worksheet_instructions: "",
};

let mapOut: unknown = map;
let examOut: () => Promise<unknown> = () => Promise.resolve(exam);
const get = vi.fn();
const post = vi.fn();
vi.mock("@/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/api/client")>();
  return {
    ...actual,
    api: { ...actual.api, get: (...a: unknown[]) => get(...a), post: (...a: unknown[]) => post(...a) },
  };
});

const ReadinessPage = (await import("./ReadinessPage.vue")).default;

async function open() {
  const wrapper = mount(ReadinessPage);
  await flushPromises();
  return wrapper;
}

describe("ReadinessPage", () => {
  const assign = vi.fn();
  const realLocation = window.location;

  beforeEach(() => {
    setActivePinia(createPinia());
    mapOut = map;
    examOut = () => Promise.resolve(exam);
    post.mockReset().mockResolvedValue({ id: "job1", status: "done", error: "", filename: "x.pdf" });
    get.mockReset().mockImplementation((path: string) => {
      if (path === "/courses") return Promise.resolve(courses);
      if (path === "/print-profile") return Promise.resolve(profile);
      if (path === "/readiness/blueprints") return Promise.resolve(blueprints);
      if (path.includes("/review-plan")) return Promise.resolve(plan);
      if (path.startsWith("/readiness/")) return Promise.resolve(mapOut);
      if (path.startsWith("/papers/exam")) return examOut();
      return Promise.reject(new Error(path));
    });
    assign.mockReset();
    Object.defineProperty(window, "location", { configurable: true, value: { ...realLocation, assign } });
    useAuthStore().user = { id: 1, username: "t", is_staff: false, admin_url: "", permissions: [GENERATE_PERMISSION] };
  });
  afterEach(() => {
    Object.defineProperty(window, "location", { configurable: true, value: realLocation });
  });

  it("يعرض الخريطة نصًّا: النسبة وعددها ونطاقها، و«لم تُقَس» لا صفر", async () => {
    const wrapper = await open();
    expect(get).toHaveBeenCalledWith(`/readiness/${FINAL}`);
    const rows = wrapper.findAll('[data-test="map"] tbody tr');
    expect(rows).toHaveLength(2);
    const zero = rows[0].find('[data-section="10/1"]');
    expect(zero.text()).toBe("0% (0 من 3)لم يتقن بعد");
    expect(zero.classes()).toContain("band-not-yet");
    const none = rows[0].find('[data-section="10/2"]');
    expect(none.text()).toBe("لم تُقَس");
    expect(none.classes()).toContain("unmeasured");
    expect(rows[1].find('[data-section="10/1"]').text()).toBe("67% (2 من 3)نامٍ");
    expect(rows[1].text()).toContain("كل المستويات");
    expect(rows[1].text()).toContain("مقالي");
  });

  it("بلا شعب لها نتائج في المقرر: حالة فارغة برابط إدخال النتائج، والتنزيل باقٍ", async () => {
    mapOut = { ...map, sections: [], cells: map.cells.map((cell) => ({ ...cell, sections: {} })) };
    const wrapper = await open();
    expect(wrapper.find('[data-test="no-sections"]').text()).toContain("إدخال نتائج الطلاب");
    expect(wrapper.find('[data-test="map"]').exists()).toBe(false);
    expect(wrapper.find('[data-test="download-pdf"]').attributes("disabled")).toBeUndefined();
  });

  it("يطلب خطة مراجعة الشعبة بعدد الحصص ويعرض أيامها ودقائق دروسها وعجز التقويم", async () => {
    const wrapper = await open();
    await wrapper.find('select[name="section"]').setValue("10/1");
    await wrapper.find('input[name="periods"]').setValue("3");
    const form = wrapper.findAll("form").at(-1)!;
    await form.trigger("submit");
    await flushPromises();
    expect(get).toHaveBeenCalledWith(`/readiness/${FINAL}/review-plan?section=10%2F1&periods=3`);
    expect(wrapper.find('[data-test="requested"]').text()).toBe("3");
    expect(wrapper.find('[data-test="available"]').text()).toBe("2");
    expect(wrapper.find('[data-test="shortfall"]').text()).toContain("2 من 3");
    const days = wrapper.findAll('[data-test="periods"] tbody tr');
    expect(days.map((row) => row.find("th").text())).toEqual(["16/12/2026", "17/12/2026"]);
    expect(days[0].text()).toContain("30 دقيقة");
    const lessons = wrapper.findAll('[data-test="lessons"] tbody tr');
    expect(lessons.map((row) => row.find("th").text())).toEqual(["1.2", "1.1"]);
    expect(lessons[1].text()).toContain("لم تُقَس");
  });

  it("بلا عدد حصص يُطلب عدد الخطة الفصلية، والعدد السالب لا يُرسل", async () => {
    const wrapper = await open();
    await wrapper.find('select[name="section"]').setValue("10/2");
    await wrapper.findAll("form").at(-1)!.trigger("submit");
    await flushPromises();
    expect(get).toHaveBeenCalledWith(`/readiness/${FINAL}/review-plan?section=10%2F2`);
    get.mockClear();
    await wrapper.find('input[name="periods"]').setValue("-1");
    await wrapper.findAll("form").at(-1)!.trigger("submit");
    await flushPromises();
    expect(get).not.toHaveBeenCalledWith(expect.stringContaining("review-plan"));
  });

  it("ينزّل اختبار الجدول PDF ثم Word من النموذج نفسه دون المسّ بورقة الصفحة الرئيسية", async () => {
    const papers = usePapersStore();
    const home = { kind: "worksheet", title: "ورقة الصفحة الرئيسية" } as never;
    papers.paper = home;
    const wrapper = await open();
    await wrapper.find('[data-test="download-pdf"]').trigger("click");
    await flushPromises();
    expect(get).toHaveBeenCalledWith(`/papers/exam?blueprint=${FINAL}`);
    expect(post).toHaveBeenCalledWith("/pdf", expect.objectContaining({ papers: [exam], profile, bundle: null }));
    expect(assign).toHaveBeenCalledWith(expect.stringContaining("/pdf/job1/file"));
    expect(wrapper.find('[data-test="exam"]').text()).toContain("4242");
    await wrapper.find('[data-test="download-docx"]').trigger("click");
    await flushPromises();
    expect(post).toHaveBeenLastCalledWith("/docx", expect.objectContaining({ papers: [exam] }));
    expect(get.mock.calls.filter(([path]) => String(path).startsWith("/papers/exam"))).toHaveLength(1);
    expect(papers.paper).toStrictEqual(home);
    expect(papers.recipe).toBeNull();
  });

  it("الجدول غير الجاهز يُعرض للقياس وزر التنزيل معطّل", async () => {
    const wrapper = await open();
    await wrapper.find('select[name="blueprint"]').setValue("g10-s1-mid");
    await flushPromises();
    expect(get).toHaveBeenCalledWith("/readiness/g10-s1-mid");
    expect(wrapper.find('[data-test="not-ready"]').exists()).toBe(true);
    expect(wrapper.find('[data-test="download-pdf"]').attributes("disabled")).toBeDefined();
    expect(wrapper.find('[data-test="download-docx"]').attributes("disabled")).toBeDefined();
  });

  it("رفض توليد الاختبار (409) يُعرض برسالة الخادم ولا يُطلب ملف", async () => {
    examOut = () => Promise.reject(new ApiError(409, "جدول المواصفات فيه خانات أكثر من صيغ درسها"));
    const wrapper = await open();
    await wrapper.find('[data-test="download-pdf"]').trigger("click");
    await flushPromises();
    expect(wrapper.find('[data-test="exam-error"]').text()).toBe("جدول المواصفات فيه خانات أكثر من صيغ درسها");
    expect(post).not.toHaveBeenCalled();
  });

  it("بلا صلاحية التوليد: تنبيه ولا طلب", async () => {
    useAuthStore().user = { id: 1, username: "t", is_staff: false, admin_url: "", permissions: [] };
    const wrapper = await open();
    expect(wrapper.find('[role="alert"]').text()).toContain("لا يملك صلاحية");
    expect(get).not.toHaveBeenCalled();
  });
});
