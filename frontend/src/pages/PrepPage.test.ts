import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";
import GraphPlot from "@/components/GraphPlot.vue";
import { useCoursesStore, type Course } from "@/stores/courses";

const course = (slug: string, grade: number): Course => ({
  slug,
  title: `الصف ${grade}`,
  grade,
  track: "",
  semester: 1,
  academic_year: "2026-2027",
  edition: "",
  language: "ar",
  is_current: grade === 10,
  lesson_count: 19,
  has_generators: true,
  has_term_plan: true,
});
const useCourses = () =>
  useCoursesStore().$patch({ courses: [course("g10-s1", 10), course("g12-sci-s1", 12)], selected: "g10-s1" });
import { GENERATE_PERMISSION, useAuthStore } from "@/stores/auth";

// تحضير حصة حقيقي من الخادم (العاشر، الدرس 1.2، الحصة 1) بأهداف معلَّقة لأن نصوص الوحدة لم تُعتمد.
const sheet = {
  "course": "g10-s1",
  "lesson": "1.2",
  "lesson_title": "الدوال التربيعية بصيغة الرأس",
  "unit": 1,
  "k": 1,
  "n": 3,
  "week": 2,
  "number": 6,
  "minutes": 45,
  "year": "2026-2027",
  "semester": "الأول",
  "grade": "الصف 10",
  "unit_label": "الوحدة 1",
  "day_date": "الأسبوع 2، الحصة 1 من 3",
  "outcomes": "10.3.2، 10.3.3",
  "main_sources": "كتاب الطالب: مثال 1 (ص 12)، مثال 2 (ص 13)، مثال 3 (ص 13)",
  "support_sources": "العرض التقديمي للحصة، وورقة عمل مولَّدة من «أوراق»",
  "warmup": "توقّع قبل أن تحسب: استدعاء الدرس 1.1",
  "warmup_minutes": 5,
  "objectives": [
    {
      "example": 1,
      "text": "مثال 1 (ص 12، عمق 1، الفعل: يحسب) — نص الهدف معلَّق حتى اعتماد الوحدة",
      "pending": true,
      "teach_activity": "مثال 1 (ص 12): مثال محلول بالتفكير بصوت عالٍ",
      "teach_assessment": "«جرّب» على المثال 1: استكشاف بالأزواج",
      "teach_minutes": 8,
      "check_activity": "تدريب صفي 15، 16: ابحث عن الخطأ",
      "check_assessment": "سؤال الخروج معلَّق: لا صيغة لمهارة المثال 1 بعد",
      "check_minutes": 3
    },
    {
      "example": 2,
      "text": "مثال 2 (ص 13، عمق 1، الفعل: يحسب) — نص الهدف معلَّق حتى اعتماد الوحدة",
      "pending": true,
      "teach_activity": "مثال 2 (ص 13): مثال محلول بالتفكير بصوت عالٍ",
      "teach_assessment": "«جرّب» على المثال 2: استكشاف بالأزواج",
      "teach_minutes": 8,
      "check_activity": "تدريب صفي 22، 23: ابحث عن الخطأ",
      "check_assessment": "سؤال الخروج معلَّق: لا صيغة لمهارة المثال 2 بعد",
      "check_minutes": 3
    },
    {
      "example": 3,
      "text": "مثال 3 (ص 13، عمق 3، الفعل: يحلل) — نص الهدف معلَّق حتى اعتماد الوحدة",
      "pending": true,
      "teach_activity": "مثال 3 (ص 13): مثال محلول بالتفكير بصوت عالٍ",
      "teach_assessment": "«جرّب» على المثال 3: استكشاف بالأزواج",
      "teach_minutes": 8,
      "check_activity": "تدريب صفي 13، 27: ابحث عن الخطأ",
      "check_assessment": "بطاقة خروج من مهارة المثال 3 (عمق 1)",
      "check_minutes": 3
    }
  ],
  "closing": "بطاقة الخروج: بطاقة خروج من مهارة المثال 3",
  "closing_minutes": 5,
  "homework": "تمارين الكتاب 10، 11، 14، 20، 21، 24، 28، 29",
  "basic": "17–19",
  "advanced": "10، 11، 14",
  "quiz": "",
  "stages": [
    {
      "name": "warmup",
      "label": "التهيئة والمراجعة",
      "minutes": 5,
      "strategy": "توقّع قبل أن تحسب"
    },
    {
      "name": "objectives",
      "label": "الأهداف والمفردات",
      "minutes": 2,
      "strategy": ""
    },
    {
      "name": "direct",
      "label": "التعليم المباشر",
      "minutes": 13,
      "strategy": "مثال محلول بالتفكير بصوت عالٍ"
    },
    {
      "name": "guided",
      "label": "الممارسة الموجهة",
      "minutes": 11,
      "strategy": "استكشاف بالأزواج"
    },
    {
      "name": "independent",
      "label": "الممارسة المستقلة المتمايزة",
      "minutes": 9,
      "strategy": "ابحث عن الخطأ"
    },
    {
      "name": "closing",
      "label": "التقويم الختامي والغلق",
      "minutes": 5,
      "strategy": "بطاقة الخروج"
    }
  ],
  "checks": [
    {
      "code": "T2",
      "title": "صياغة الأهداف",
      "status": "pending",
      "kind": "blocking",
      "details": [
        "المثال 1: نص الهدف ينتظر ملف الوحدة",
        "المثال 2: نص الهدف ينتظر ملف الوحدة",
        "المثال 3: نص الهدف ينتظر ملف الوحدة"
      ]
    },
    {
      "code": "T2b",
      "title": "اكتمال سلسلة الهدف",
      "status": "fail",
      "kind": "blocking",
      "details": [
        "المثال 1: بلا صيغة لسؤال الخروج",
        "المثال 2: بلا صيغة لسؤال الخروج"
      ]
    },
    {
      "code": "T2c",
      "title": "اعتماد نصوص الوحدة",
      "status": "pending",
      "kind": "blocking",
      "details": [
        "الوحدة 1: لم يُولَّد ملفها بعد"
      ]
    },
    {
      "code": "T4",
      "title": "التدريب الصفي",
      "status": "pass",
      "kind": "blocking",
      "details": []
    },
    {
      "code": "T5",
      "title": "التدرج في العمق",
      "status": "pass",
      "kind": "blocking",
      "details": []
    },
    {
      "code": "T6",
      "title": "الزمن والمراحل",
      "status": "pass",
      "kind": "blocking",
      "details": []
    },
    {
      "code": "T7",
      "title": "التقييم البنائي",
      "status": "pass",
      "kind": "blocking",
      "details": []
    },
    {
      "code": "T8",
      "title": "التمايز",
      "status": "pass",
      "kind": "blocking",
      "details": []
    },
    {
      "code": "T9",
      "title": "الواجب",
      "status": "pass",
      "kind": "warning",
      "details": []
    },
    {
      "code": "T10",
      "title": "الربط بما قبلها",
      "status": "pass",
      "kind": "blocking",
      "details": []
    },
    {
      "code": "T12",
      "title": "الحصة الأخيرة",
      "status": "pass",
      "kind": "blocking",
      "details": []
    },
    {
      "code": "T13",
      "title": "الحقول المغلقة",
      "status": "pass",
      "kind": "blocking",
      "details": []
    },
    {
      "code": "T1",
      "title": "التغطية",
      "status": "pass",
      "kind": "blocking",
      "details": []
    },
    {
      "code": "T3",
      "title": "المعايير",
      "status": "pass",
      "kind": "blocking",
      "details": []
    },
    {
      "code": "T11",
      "title": "حمل الحصص",
      "status": "pass",
      "kind": "blocking",
      "details": []
    }
  ],
  "pending": true
};

const periods = [
  { lesson: "1.2", title: sheet.lesson_title, unit: 1, k: 1, n: 3, week: 2, status: "fail" },
  { lesson: "1.2", title: sheet.lesson_title, unit: 1, k: 2, n: 3, week: 2, status: "pending" },
];

// الوحدة معتمدة: المثال 1 بنسخة المعلم قديمة واقتراح مرفوض، والمثال 2 بالمعتمد، والحصة لم تُراجَع.
const shared1 = { behavior: "يحسب قيم الدالة", condition: "من صيغة الرأس", criterion: "بلا خطأ" };
const shared2 = { behavior: "يمثل الدالة", condition: "بيانيًا", criterion: "بثلاث نقاط" };
const approved = {
  ...sheet,
  pending: false,
  review: null as null | { reviewed_at: string; stale: boolean },
  objectives: [
    {
      ...sheet.objectives[0],
      pending: false,
      text: "يحسب قيم الدالة من جدول بدقة",
      shared: shared1,
      mine: { condition: "من جدول", criterion: "بدقة" },
      stale: true,
      editable: true,
      suggestion: {
        status: "rejected",
        condition: "من جدول",
        criterion: "بدقة",
        note: "المعيار غامض",
        created_at: "2026-11-19T08:00:00Z",
      },
    },
    {
      ...sheet.objectives[1],
      pending: false,
      text: "يمثل الدالة بيانيًا بثلاث نقاط",
      shared: shared2,
      mine: null,
      stale: false,
      editable: true,
      suggestion: null,
    },
  ],
};

const get = vi.fn();
const put = vi.fn();
const del = vi.fn();
const post = vi.fn();
const replace = vi.fn();
const push = vi.fn();
vi.mock("@/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/api/client")>();
  return {
    ...actual,
    api: {
      ...actual.api,
      get: (...a: unknown[]) => get(...a),
      put: (...a: unknown[]) => put(...a),
      del: (...a: unknown[]) => del(...a),
      post: (...a: unknown[]) => post(...a),
    },
  };
});
vi.mock("vue-router", () => ({ useRoute: () => ({ query: {} }), useRouter: () => ({ replace, push }) }));

const PrepPage = (await import("./PrepPage.vue")).default;

describe("PrepPage", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    useCourses();
    get.mockReset();
    get.mockImplementation((url: string) => Promise.resolve(url.endsWith("/1.2/1") ? sheet : periods));
    useAuthStore().user = { id: 1, username: "t", is_staff: false, admin_url: "", permissions: [GENERATE_PERMISSION] };
  });

  it("يفتح أول حصة ويعرض أهدافها معلَّقة ومعاييرها ورابط Word", async () => {
    const wrapper = mount(PrepPage);
    await flushPromises();
    expect(get).toHaveBeenCalledWith("/preps/g10-s1/1.2/1");
    expect(wrapper.findAll("select.input option")).toHaveLength(2);
    expect(wrapper.find("a.btn-primary").attributes("href")).toBe("/api/v1/preps/g10-s1/1.2/1/word");
    expect(wrapper.find(".alert-info").text()).toContain("لم تُعتمد");
    expect(wrapper.findAll(".status-pending").length).toBeGreaterThanOrEqual(sheet.objectives.length);
    expect(wrapper.text()).toContain(sheet.objectives[0].text);
    expect(wrapper.findAll(".checks > li")).toHaveLength(sheet.checks.length);
    expect(wrapper.findAll("tbody tr").length).toBe(sheet.objectives.length * 2 + sheet.stages.length);
  });

  it("يرسم GraphPlot تحت نص السؤال ذي الرسم وحده", async () => {
    const plain = mount(PrepPage);
    await flushPromises();
    expect(plain.findAllComponents(GraphPlot)).toHaveLength(0);
    const graph = { window: [-3, 3, -3, 3], label: "f", curves: [], dots: [], asymptotes: [], lines: [] };
    const drawn = {
      ...sheet,
      warmup_graphs: [graph],
      closing_graphs: [graph],
      objectives: sheet.objectives.map((o, i) => (i === 1 ? { ...o, check_assessment_graphs: [graph] } : o)),
    };
    get.mockImplementation((url: string) => Promise.resolve(url.endsWith("/1.2/1") ? drawn : periods));
    setActivePinia(createPinia());
    useCourses();
    useAuthStore().user = { id: 1, username: "t", is_staff: false, admin_url: "", permissions: [GENERATE_PERMISSION] };
    const wrapper = mount(PrepPage);
    await flushPromises();
    const plots = wrapper.findAllComponents(GraphPlot);
    expect(plots).toHaveLength(3);
    expect(plots.every((p) => p.props("compact"))).toBe(true);
    const cell = plots[1].element.closest("td");
    expect(cell?.textContent).toContain(sheet.objectives[1].check_assessment);
    // جذر GraphPlot سطري: كتلة div بعد النص هي ما يضعه تحته لا بجانب آخر سطر
    const block = plots[1].element.parentElement;
    expect(block?.tagName).toBe("DIV");
    expect(block?.classList.contains("question-graphs")).toBe(true);
    expect(cell?.lastElementChild).toBe(block);
  });

  it("الوحدة المعلَّقة بلا تعديل ولا علامة مراجعة", async () => {
    const wrapper = mount(PrepPage);
    await flushPromises();
    expect(wrapper.text()).not.toContain("تعديل");
    expect(wrapper.text()).not.toContain("راجعتُ أهداف الحصة");
  });

  describe("مراجعة المعلم لأهداف حصته", () => {
    const button = (wrapper: ReturnType<typeof mount>, label: string) =>
      wrapper.findAll("button").filter((b) => b.text() === label);

    beforeEach(() => {
      get.mockImplementation((url: string) => Promise.resolve(url.endsWith("/1.2/1") ? approved : periods));
      put.mockReset();
      del.mockReset();
      post.mockReset();
    });

    it("يعرض شارة «نسختي» وتنبيه القِدم بالنصين وحالة الاقتراح", async () => {
      const wrapper = mount(PrepPage);
      await flushPromises();
      expect(wrapper.findAll(".status-mine")).toHaveLength(1);
      const stale = wrapper.find(".stale");
      expect(stale.text()).toContain("يحسب قيم الدالة من صيغة الرأس بلا خطأ");
      expect(stale.text()).toContain(approved.objectives[0].text);
      expect(wrapper.find(".suggestion").text()).toContain("رُفض اقتراحك");
      expect(wrapper.find(".suggestion").text()).toContain("المعيار غامض");
      expect(button(wrapper, "تعديل")).toHaveLength(2);
    });

    it("التعديل يفتح المحرر، والحفظ يرسل الشرط والمعيار ويغلقه بالورقة الجديدة", async () => {
      const saved = {
        ...approved,
        objectives: [approved.objectives[0], { ...approved.objectives[1], mine: { condition: "بيانيًا", criterion: "بخمس نقاط" } }],
      };
      put.mockResolvedValue(saved);
      const wrapper = mount(PrepPage);
      await flushPromises();
      await button(wrapper, "تعديل")[1].trigger("click");
      expect(wrapper.find(".editing").exists()).toBe(true);
      expect(button(wrapper, "تعديل").every((b) => b.attributes("disabled") !== undefined)).toBe(true);
      await wrapper.findAll(".editing textarea")[1].setValue("بخمس نقاط");
      await wrapper.find(".editing form").trigger("submit");
      await flushPromises();
      expect(put).toHaveBeenCalledWith("/preps/g10-s1/1.2/1/objectives/2", {
        condition: "بيانيًا",
        criterion: "بخمس نقاط",
        suggest: false,
        note: null,
      });
      expect(wrapper.find(".editing").exists()).toBe(false);
      expect(wrapper.findAll(".status-mine")).toHaveLength(2);
    });

    it("الإلغاء يغلق المحرر بلا طلب", async () => {
      const wrapper = mount(PrepPage);
      await flushPromises();
      await button(wrapper, "تعديل")[0].trigger("click");
      await button(wrapper, "إلغاء")[0].trigger("click");
      expect(wrapper.find(".editing").exists()).toBe(false);
      expect(put).not.toHaveBeenCalled();
    });

    it("استرجاع المعتمد من تنبيه القِدم يحذف النسخة، وإبقاء نسختي يعيد حفظها بلا اقتراح", async () => {
      del.mockResolvedValue(approved);
      put.mockResolvedValue(approved);
      const wrapper = mount(PrepPage);
      await flushPromises();
      await wrapper.findAll(".stale button")[1].trigger("click");
      await flushPromises();
      expect(del).toHaveBeenCalledWith("/preps/g10-s1/1.2/1/objectives/1");
      await wrapper.findAll(".stale button")[0].trigger("click");
      await flushPromises();
      expect(put).toHaveBeenCalledWith("/preps/g10-s1/1.2/1/objectives/1", {
        condition: "من جدول",
        criterion: "بدقة",
        suggest: false,
        note: null,
      });
    });

    it("خطأ الخادم يظهر والمحرر يبقى مفتوحًا", async () => {
      const { ApiError } = await import("@/api/client");
      put.mockRejectedValue(new ApiError(422, "الشرط قصير جدًا"));
      const wrapper = mount(PrepPage);
      await flushPromises();
      await button(wrapper, "تعديل")[1].trigger("click");
      await wrapper.find(".editing form").trigger("submit");
      await flushPromises();
      expect(wrapper.find(".alert-error").text()).toContain("الشرط قصير جدًا");
      expect(wrapper.find(".editing").exists()).toBe(true);
    });

    it("علامة المراجعة: الزر ثم التاريخ، و«تحتاج مراجعة» حين تتغير النصوص", async () => {
      post.mockResolvedValue({ ...approved, review: { reviewed_at: "2026-11-19T09:00:00Z", stale: false } });
      const wrapper = mount(PrepPage);
      await flushPromises();
      expect(wrapper.text()).not.toContain("تحتاج مراجعة");
      await button(wrapper, "راجعتُ أهداف الحصة")[0].trigger("click");
      await flushPromises();
      expect(post).toHaveBeenCalledWith("/preps/g10-s1/1.2/1/review");
      expect(wrapper.find(".reviewed").text()).toContain("19 نوفمبر 2026");
      expect(button(wrapper, "راجعتُ أهداف الحصة")).toHaveLength(0);

      get.mockImplementation((url: string) =>
        Promise.resolve(url.endsWith("/1.2/1") ? { ...approved, review: { reviewed_at: "2026-11-19T09:00:00Z", stale: true } } : periods),
      );
      const again = mount(PrepPage);
      await flushPromises();
      expect(again.text()).toContain("تحتاج مراجعة");
      expect(button(again, "راجعتُ أهداف الحصة")).toHaveLength(1);
    });
  });

  it("بلا شعبة للمعلم لا يظهر اختيارها ولا لوحة التهيئة", async () => {
    const wrapper = mount(PrepPage);
    await flushPromises();
    expect(wrapper.find('select[name="section"]').exists()).toBe(false);
    expect(wrapper.find("#warmup-title").exists()).toBe(false);
  });

  it("الشعبة المختارة تدخل رابط Word والباقة وحزمة المعلم البديل وتُظهر لوحة تهيئتها فوق التحضير", async () => {
    const warmupState = {
      course: "g10-s1",
      lesson: "1.2",
      k: 1,
      section: "10/3",
      decision: null,
      decided_at: null,
      suggested: false,
      reason: "no_results",
      digest: "",
      targets: [],
    };
    get.mockImplementation((url: string) => {
      if (url === "/results/sections") return Promise.resolve(["10/1", "10/3"]);
      if (url.includes("/warmup")) return Promise.resolve(warmupState);
      if (url.includes("/package") || url.includes("/cover-pack"))
        return Promise.resolve({ status: "idle", detail: "", sheets: [], notes: [] });
      return Promise.resolve(url.endsWith("/1.2/1") ? sheet : periods);
    });
    const wrapper = mount(PrepPage);
    await flushPromises();
    const select = wrapper.find('select[name="section"]');
    expect(select.findAll("option").map((o) => o.text())).toEqual(["بلا شعبة", "10/1", "10/3"]);
    expect(wrapper.find("#warmup-title").exists()).toBe(false);
    // الزر دائمًا (قرار المالك 2026-12-13): بلا شعبة بلا لاحقتها
    expect(wrapper.find('[data-test="start-run"]').text()).toBe("ابدأ الحصة");

    await select.setValue("10/3");
    await flushPromises();
    expect(wrapper.find("a.btn-primary").attributes("href")).toBe(
      "/api/v1/preps/g10-s1/1.2/1/word?section=10%2F3",
    );
    expect(get).toHaveBeenCalledWith("/preps/g10-s1/1.2/1/warmup?section=10%2F3");
    expect(get).toHaveBeenCalledWith("/preps/g10-s1/1.2/1/package?section=10%2F3");
    expect(get).toHaveBeenCalledWith("/preps/g10-s1/1.2/1/cover-pack?section=10%2F3");
    // لوحة الحزمة مستقلة تحت لوحة الباقة
    const titles = wrapper.findAll("h3").map((h) => h.text());
    expect(titles.indexOf("حزمة المعلم البديل")).toBe(titles.indexOf("باقة الحصة") + 1);
    const panel = wrapper.find("#warmup-title");
    expect(panel.exists()).toBe(true);
    // اللوحة في لوحة الاختيار والتنزيل فوق التحضير لا داخله
    expect(panel.element.closest("article")).toBeNull();
    expect(wrapper.find('[data-test="warmup-reason"]').text()).toContain("لا نتائج للشعبة");
    // وضع الحصة للشعبة المختارة: الحصة والشعبة في الاستعلام، ولو لم يستقر طلب ملء الشاشة أبدًا
    push.mockReset();
    const fullscreen = vi.fn(() => new Promise<void>(() => undefined));
    document.documentElement.requestFullscreen = fullscreen;
    await wrapper.find('[data-test="start-run"]').trigger("click");
    await flushPromises();
    expect(fullscreen).toHaveBeenCalledOnce();
    delete (document.documentElement as Partial<HTMLElement>).requestFullscreen;
    expect(push).toHaveBeenCalledWith({
      name: "lesson-run",
      query: { course: "g10-s1", lesson: "1.2", k: "1", section: "10/3" },
    });

    await wrapper.find('select[name="section"]').setValue("");
    await flushPromises();
    expect(wrapper.find("a.btn-primary").attributes("href")).toBe("/api/v1/preps/g10-s1/1.2/1/word");
    expect(wrapper.find("#warmup-title").exists()).toBe(false);
    // وبلا شعبة يبقى الزر، والاستعلام بلا شعبة
    push.mockReset();
    await wrapper.find('[data-test="start-run"]').trigger("click");
    await flushPromises();
    expect(push).toHaveBeenCalledWith({
      name: "lesson-run",
      query: { course: "g10-s1", lesson: "1.2", k: "1" },
    });
    expect(get.mock.calls.slice(-2).map(([url]) => url)).toEqual([
      "/preps/g10-s1/1.2/1/package",
      "/preps/g10-s1/1.2/1/cover-pack",
    ]);
  });

  it("حصة غير الدرس تبدأ وضع الحصة للشعبة المختارة كحصة الدرس", async () => {
    const quiz = { lesson: "quiz-u1", title: "اختبار قصير: الوحدة 1", unit: 1, k: 1, n: 1, week: 3, status: "pass", kind: "quiz" };
    const quizSheet = { ...sheet, lesson: "quiz-u1", lesson_title: quiz.title, k: 1, n: 1, kind: "quiz", papers: [], scope: [] };
    get.mockImplementation((url: string) => {
      if (url === "/results/sections") return Promise.resolve(["10/3"]);
      if (url.includes("/package") || url.includes("/cover-pack"))
        return Promise.resolve({ status: "idle", detail: "", sheets: [], notes: [] });
      return Promise.resolve(url.endsWith("/quiz-u1/1") ? quizSheet : [quiz]);
    });
    const wrapper = mount(PrepPage);
    await flushPromises();
    expect(wrapper.find('[data-test="start-run"]').exists()).toBe(true);
    await wrapper.find('select[name="section"]').setValue("10/3");
    await flushPromises();
    // لا لوحة تهيئة متكيّفة لحصة غير الدرس، والزر يظهر
    expect(wrapper.find("#warmup-title").exists()).toBe(false);
    push.mockReset();
    await wrapper.find('[data-test="start-run"]').trigger("click");
    await flushPromises();
    expect(push).toHaveBeenCalledWith({
      name: "lesson-run",
      query: { course: "g10-s1", lesson: "quiz-u1", k: "1", section: "10/3" },
    });
  });

  it("بلا صلاحية لا يطلب شيئًا", async () => {
    useAuthStore().user = { id: 1, username: "t", is_staff: false, admin_url: "", permissions: [] };
    const wrapper = mount(PrepPage);
    await flushPromises();
    expect(get).not.toHaveBeenCalled();
    expect(wrapper.find(".alert-error").exists()).toBe(true);
  });
});
