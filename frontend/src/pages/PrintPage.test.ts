import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";
import type { Paper } from "@/stores/papers";

const get = vi.fn();
vi.mock("@/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/api/client")>();
  return { ...actual, api: { ...actual.api, get: (...a: unknown[]) => get(...a) } };
});
vi.mock("vue-router", () => ({ useRoute: () => ({ params: { token: "tok.en" } }) }));

const PrintPage = (await import("./PrintPage.vue")).default;

const paper: Paper = {
  kind: "exam",
  form: "A",
  generator_version: "v1",
  blueprint: "bp",
  lesson_code: "",
  title: "اختبار تدريبي للطباعة",
  seed: 7,
  total_marks: 40,
  is_forecast: false,
  level_counts: {},
  level_marks: {},
  level: "",
  questions: [
    {
      number: 1,
      kind: "mcq",
      marks: 1,
      parts: [
        {
          label: "",
          lesson: "1.1",
          lesson_title: "مفهوم النهاية",
          marks: 1,
          level: "K",
          stem: "س؟",
          options: ["أ", "ب", "ج", "د"],
          answer: "أ",
          answer_index: 0,
          steps: [],
          graph: null,
          option_graphs: [],
          variant: "v",
          fingerprint: "f1",
          slot: { kind: "mcq", level: "K", needs_graph: false },
        },
      ],
    },
  ],
};

const payload = {
  papers: [paper],
  profile: {
    school: "مدرسة الطباعة",
    teacher_name: "أ. معلم",
    subject: "الرياضيات",
    grade: "الصف 12",
    exam_minutes: 150,
    exam_instructions: "أجب عن جميع الأسئلة.",
    worksheet_instructions: "",
  },
  date: "08/11/2026",
  section: "12/3",
  show_key: true,
  bubble: true,
};

describe("PrintPage: صفحة الطباعة للمتصفح الخادمي", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    get.mockReset();
    delete document.documentElement.dataset.printReady;
  });

  it("تقرأ الحمولة بالرمز وتعرض الورقة والمفتاح والتظليل ثم تعلن الجاهزية", async () => {
    get.mockResolvedValue(payload);
    const wrapper = mount(PrintPage, { global: { stubs: { MathText: true, GraphPlot: true } } });
    await flushPromises();
    expect(get).toHaveBeenCalledWith("/pdf/print/tok.en");
    const text = wrapper.text();
    for (const expected of ["مدرسة الطباعة", "اختبار تدريبي للطباعة", "الشعبة: 12/3", "08/11/2026", "مفتاح"]) {
      expect(text).toContain(expected);
    }
    expect(wrapper.findAll(".bubble").length).toBeGreaterThan(0);
    expect(document.documentElement.dataset.printReady).toBe("1");
  });

  it("حمولة الحزمة تُعرض غلافًا بفهرس ثم ورقة لكل درس", async () => {
    const sheet: Paper = { ...paper, kind: "worksheet", lesson_code: "1.1", title: "ورقة عمل: 1.1 مفهوم النهاية" };
    const plan = [
      { lesson: "1.1", title: "مفهوم النهاية", count: 1, levels: { K: 1 } },
      { lesson: "1.2", title: "حساب النهايات", count: 1, levels: { A: 1 } },
    ];
    // عنوان الحزمة يختمه الخادم على أوراق حمولتها من فصل مقرر جدولها
    const stamped = { ...sheet, bundle_title: "حزمة أوراق العمل: كل دروس الفصل الأول" };
    get.mockResolvedValue({
      ...payload,
      papers: [stamped, { ...stamped, lesson_code: "1.2", title: "ورقة عمل: 1.2 حساب النهايات" }],
      bundle: { plan, seed: 9 },
      show_key: false,
      bubble: false,
    });
    const wrapper = mount(PrintPage, { global: { stubs: { MathText: true, GraphPlot: true } } });
    await flushPromises();
    expect(wrapper.find(".bundle .cover").text()).toContain("حزمة أوراق العمل");
    expect(wrapper.findAll(".index tbody tr")).toHaveLength(2);
    expect(wrapper.text()).toContain("رقم الحزمة 9");
    expect(wrapper.findAll(".bundle-sheet")).toHaveLength(2);
    expect(document.documentElement.style.getPropertyValue("--print-footer")).toContain("حزمة أوراق العمل");
    expect(document.documentElement.dataset.printReady).toBe("1");
  });

  it("حزمة الشعبة العلاجية: اسم كل طالب في ورقته ومفتاحه بلا رقم نموذج", async () => {
    const sheet: Paper = { ...paper, kind: "worksheet", title: "ورقة علاجية: مفهوم النهاية" };
    const students = ["طالب أول (1001)", "طالب ثان (1002)", "طالب ثالث (1003)"];
    get.mockResolvedValue({ ...payload, papers: [sheet, sheet, sheet], students, bubble: false });
    const wrapper = mount(PrintPage, { global: { stubs: { MathText: true, GraphPlot: true } } });
    await flushPromises();
    const lines = wrapper.findAll(".paper-header .student").map((line) => line.text());
    expect(lines).toHaveLength(3);
    students.forEach((name, i) => expect(lines[i]).toContain(name));
    const keys = wrapper.findAll(".answer-key");
    expect(keys).toHaveLength(3);
    students.forEach((name, i) => expect(keys[i].text()).toContain(name));
    expect(wrapper.text()).not.toContain("النموذج:");
    expect(wrapper.findAll(".paper-header dt").map((dt) => dt.text())).not.toContain("النموذج");
    expect(wrapper.findAll("[data-test='sheet-code']")).toHaveLength(0); // حمولة بلا رموز كما كانت
  });

  it("رمز ورقة كل طالب من الحمولة على ورقته (M7.1 ب)", async () => {
    const sheet: Paper = { ...paper, kind: "worksheet", title: "ورقة علاجية: مفهوم النهاية" };
    const students = ["طالب أول (1001)", "طالب ثان (1002)"];
    const codes = [
      { code: "2/R/g10-s1/1.1/7/a1b2c3d4e5f6:AAAAAAAAAAAAAAAAAAAAAA", qr: ["101", "010", "101"] },
      { code: "2/R/g10-s1/1.1/8/a1b2c3d4e5f6:BBBBBBBBBBBBBBBBBBBBBB", qr: ["110", "011", "101"] },
    ];
    get.mockResolvedValue({ ...payload, papers: [sheet, sheet], students, codes, bubble: false });
    const wrapper = mount(PrintPage, { global: { stubs: { MathText: true, GraphPlot: true } } });
    await flushPromises();
    expect(wrapper.findAll("[data-test='sheet-code'] figcaption").map((c) => c.text())).toEqual(
      codes.map((c) => c.code),
    );
  });

  it("ملف تقارير الأسبوع: لكل طالب تقريره ثم ورقته ثم مفتاحها، وطالب بلا ورقة تقريره وحده", async () => {
    const sheet: Paper = { ...paper, kind: "worksheet", title: "تدريب الأسبوع" };
    const lessons = [{ code: "1.1", title: "مفهوم النهاية", level: "developing", label: "يتقدّم", error: "خطأ في الإشارة" }];
    const guardian = {
      grade: "الصف 12",
      week_start: "2026-11-29",
      week_end: "2026-12-03",
      section: "12/3",
      reports: [
        { student: "طالب أول", enrollment_no: "1001", lessons, paper: sheet },
        { student: "طالب ثان", enrollment_no: "1002", lessons, paper: null },
      ],
    };
    get.mockResolvedValue({ ...payload, papers: [], guardian, bubble: false });
    const wrapper = mount(PrintPage, { global: { stubs: { MathText: true, GraphPlot: true } } });
    await flushPromises();
    expect(wrapper.findAll(".guardian-report")).toHaveLength(2);
    expect(wrapper.findAll(".answer-key")).toHaveLength(1);
    expect(wrapper.text()).toContain("من 29/11/2026 إلى 03/12/2026");
    expect(document.documentElement.dataset.printReady).toBe("1");
  });

  it("رمز غير صالح: رسالة وإشارة خطأ حتى لا ينتظر الخادم المهلة كاملة", async () => {
    get.mockRejectedValue(new ApiError(404, "صفحة الطباعة غير متاحة"));
    const wrapper = mount(PrintPage);
    await flushPromises();
    expect(wrapper.text()).toContain("غير متاحة");
    expect(document.documentElement.dataset.printReady).toBe("error");
  });
});
