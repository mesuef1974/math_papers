import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.fn();
const post = vi.fn();
vi.mock("@/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/api/client")>();
  return {
    ...actual,
    api: { ...actual.api, get: (...a: unknown[]) => get(...a), post: (...a: unknown[]) => post(...a) },
  };
});
vi.mock("vue-router", () => ({
  useRoute: () => ({ query: { course: "g10-s1", lesson: "1.2", k: "1", section: "10/3" } }),
}));

const LessonRunPage = (await import("./LessonRunPage.vue")).default;
// حمولة حقيقية من `GET .../run` (العاشر 1.1 الحصة 2 من test_lesson_mode_api): تهيئة برسم، وغلق بأسئلة مقالية.
const real = (await import("./fixtures/lessonRunPlan.json")).default;

const plan = {
  course: "g10-s1",
  lesson: "1.2",
  title: "الدوال التربيعية بصيغة الرأس",
  kind: "lesson",
  k: 1,
  section: "10/3",
  period_minutes: 45,
  notes: [],
  stages: [
    {
      name: "warmup",
      label: "التهيئة",
      minutes: 5,
      bounds: [3, 8],
      tasks: ["اعرض سؤالي التهيئة"],
      hand_outs: [],
      graphs: [],
      questions: [
        {
          kind: "recall",
          example: 1,
          stem: "أوجد رأس القطع",
          options: ["(1, 2)", "(2, 1)", "(-1, 2)", "(1, -2)"],
          answer: "(2, 1)",
          answer_index: 1,
        },
      ],
    },
    {
      name: "closing",
      label: "الغلق",
      minutes: 40,
      bounds: [30, 42],
      tasks: [],
      hand_outs: ["بطاقة الخروج"],
      graphs: [],
      questions: [],
    },
  ],
};

const T0 = Date.UTC(2026, 11, 13, 6, 0, 0);
const mountPage = () =>
  mount(LessonRunPage, { global: { stubs: { RouterLink: { template: "<a><slot /></a>" } } } });

beforeEach(() => {
  setActivePinia(createPinia());
  sessionStorage.clear();
  get.mockReset().mockResolvedValue(plan);
  post.mockReset();
  vi.useFakeTimers({ toFake: ["Date", "setInterval", "clearInterval"] });
  vi.setSystemTime(T0);
});
afterEach(() => vi.useRealTimers());

describe("LessonRunPage", () => {
  it("الإجابة لا تدخل الصفحة قبل كشفها", async () => {
    const wrapper = mountPage();
    await flushPromises();
    expect(get).toHaveBeenCalledWith("/preps/g10-s1/1.2/1/run?section=10%2F3");
    // فراغ بين رمز الدرس و«الحصة» (ضاع مرة بين قالبين)
    expect(wrapper.find("h1").text()).toContain("1.2\u2069 الحصة 1 للشعبة");
    await wrapper.find('[data-test="run-start"]').trigger("click");
    expect(wrapper.find('[data-test="run-questions"]').text()).toContain("أوجد رأس القطع");
    expect(wrapper.find('[data-test="answer"]').exists()).toBe(false);
    await wrapper.find('[data-test="reveal"]').trigger("click");
    expect(wrapper.find('[data-test="answer"]').text()).toContain("ب) (2, 1)");
  });

  it("إلغاء الحصة لا يترك أثرًا: البدء من جديد بلا إجابة مكشوفة، والأحمر يطلب الاقتراح ثانية", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    post.mockResolvedValue({ stage: "warmup", overrun: true, minutes: null, left: 39, shortfall: 2, surplus: 0 });
    const wrapper = mountPage();
    await flushPromises();
    await wrapper.find('[data-test="run-start"]').trigger("click");
    await wrapper.find('[data-test="reveal"]').trigger("click");
    vi.advanceTimersByTime(6 * 60_000);
    await flushPromises();
    expect(post).toHaveBeenCalledTimes(1);
    expect(wrapper.find('[data-test="answer"]').exists()).toBe(true);

    await wrapper.find('[data-test="run-abandon"]').trigger("click");
    await wrapper.find('[data-test="run-start"]').trigger("click");
    expect(wrapper.find('[data-test="run-questions"]').text()).toContain("أوجد رأس القطع");
    expect(wrapper.find('[data-test="answer"]').exists()).toBe(false);
    vi.advanceTimersByTime(6 * 60_000);
    await flushPromises();
    expect(post).toHaveBeenCalledTimes(2);
  });

  it("حصة غير الدرس: عنوانها بدل مفتاح بندها، والنشاط بمهامه وأوراقه بلا أسئلة كشف", async () => {
    const stage = (name: string, label: string, minutes: number, tasks: string[], hand_outs: string[] = []) => ({
      name,
      label,
      minutes,
      bounds: [1, 45],
      tasks,
      hand_outs,
      graphs: [],
      questions: [],
    });
    get.mockResolvedValue({
      ...plan,
      lesson: "quiz-u1",
      title: "اختبار قصير: الوحدة 1",
      kind: "quiz",
      stages: [
        stage("warmup", "التهيئة", 5, ["مراجعة سريعة لأفكار دروس الوحدة 1"]),
        stage(
          "activity",
          "النشاط",
          30,
          ["تعليمات الاختبار وتوزيع الأوراق", "الاختبار القصير من الدرسين 1.2 و1.3"],
          ["اختبار قصير: 1.2 و1.3"],
        ),
        stage("closing", "الغلق", 10, ["مناقشة الحل وتحديد الأخطاء الشائعة"]),
      ],
    });
    const wrapper = mountPage();
    await flushPromises();
    const title = wrapper.find("h1").text();
    expect(title).toContain("اختبار قصير: الوحدة 1، الحصة 1 للشعبة");
    expect(title).not.toContain("quiz-u1");
    await wrapper.find('[data-test="run-start"]').trigger("click");
    await wrapper.find('[data-test="run-skip"]').trigger("click");
    expect(wrapper.find("h2").text()).toBe("النشاط");
    expect(wrapper.text()).toContain("الاختبار القصير من الدرسين 1.2 و1.3");
    expect(wrapper.text()).toContain("اختبار قصير: 1.2 و1.3");
    expect(wrapper.find('[data-test="run-questions"]').exists()).toBe(false);
    expect(wrapper.find('[data-test="reveal"]').exists()).toBe(false);
  });

  it("حمولة الخادم الحقيقية: المعادلات مرسومة لا نصًّا خطيًّا، وحرف الخيار قبل نص إجابته، والمقالي بلا خيارات ولا حرف", async () => {
    get.mockResolvedValue(real);
    const wrapper = mountPage();
    await flushPromises();
    await wrapper.find('[data-test="run-start"]').trigger("click");
    const first = real.stages[0].questions[0];
    expect(wrapper.findAll('[data-test="run-questions"] > li')).toHaveLength(real.stages[0].questions.length);
    expect(wrapper.findAll(".question svg").length).toBeGreaterThan(0); // رسم السؤال
    await wrapper.find('[data-test="reveal"]').trigger("click");
    const shown = wrapper.find('[data-test="answer"]').text();
    expect(shown).toContain(`${"أبجد"[first.answer_index as number]})`);
    expect(first.stem).toContain("$"); // الخادم يرسل الصيغة بـ $...$ لا نصها الخطي
    expect(wrapper.find(".stem .katex").exists()).toBe(true);
    expect(wrapper.find(".stem").text()).not.toContain("$");
    expect(wrapper.find('[data-test="answer"] .katex').exists()).toBe(true);
    expect(shown).not.toContain("$");
    // مرحلة الأهداف تعرض نص الهدفين ليقرأهما المعلم على الطلاب
    const goals = real.stages.findIndex((s) => s.name === "objectives");
    for (let i = 0; i < goals; i++) await wrapper.find('[data-test="run-skip"]').trigger("click");
    const objectives = real.stages[goals].objectives as string[];
    expect(objectives.length).toBeGreaterThan(0);
    const listed = wrapper.findAll('[data-test="run-objectives"] li').map((li) => li.text());
    expect(listed).toEqual(objectives);
    for (let i = goals; i < real.stages.length - 1; i++)
      await wrapper.find('[data-test="run-skip"]').trigger("click");
    expect(wrapper.find('[data-test="run-objectives"]').exists()).toBe(false);
    const closing = real.stages[real.stages.length - 1];
    expect(wrapper.find("h2").text()).toBe(closing.label);
    expect(wrapper.find(".options").exists()).toBe(false);
    await wrapper.find('[data-test="reveal"]').trigger("click");
    const answer = wrapper.find('[data-test="answer"]');
    expect(answer.text()).toMatch(/^الإجابة:/);
    expect(answer.text()).not.toMatch(/^الإجابة:\s*[أبجد]\)/);
    expect(answer.find(".katex").exists()).toBe(true);
  });

  it("خيارات الرسوم: الإجابة حرفها من الخادم بلا حرف مكرر", async () => {
    const graph = real.stages[0].questions[0].graph; // رسم مستوى حقيقي من الخادم
    const withGraphs = structuredClone(plan);
    withGraphs.stages[0].questions = [
      {
        kind: "recall",
        example: 2,
        stem: "اختر التمثيل الصحيح",
        options: [],
        answer: "الخيار (ب)",
        answer_index: 1,
        option_graphs: [graph, graph, graph, graph],
      } as never,
    ];
    get.mockResolvedValue(withGraphs);
    const wrapper = mountPage();
    await flushPromises();
    await wrapper.find('[data-test="run-start"]').trigger("click");
    expect(wrapper.findAll(".options > li")).toHaveLength(4);
    await wrapper.find('[data-test="reveal"]').trigger("click");
    expect(wrapper.find('[data-test="answer"]').text()).toBe("الإجابة: الخيار (ب)");
  });

  it("المؤقت أحمر بعد دقائق المرحلة فيُطلب الاقتراح مرة، والاعتماد يعيد المؤقت", async () => {
    post.mockResolvedValue({
      stage: "warmup",
      overrun: true,
      minutes: { warmup: 1, closing: 38 },
      left: 39,
      shortfall: 0,
      surplus: 0,
    });
    const wrapper = mountPage();
    await flushPromises();
    await wrapper.find('[data-test="run-start"]').trigger("click");
    expect(wrapper.find('[data-test="overrun"]').exists()).toBe(false);
    vi.advanceTimersByTime(6 * 60_000);
    await flushPromises();
    expect(wrapper.find('[data-test="overrun"]').exists()).toBe(true);
    expect(wrapper.find('[data-test="stage-clock"]').classes()).toContain("over");
    expect(post).toHaveBeenCalledTimes(1);
    expect(post.mock.calls[0][0]).toBe("/preps/g10-s1/1.2/1/run/replan");
    vi.advanceTimersByTime(5_000);
    await flushPromises();
    expect(post).toHaveBeenCalledTimes(1); // لا استطلاع
    expect(wrapper.find('[data-test="suggestion"]').text()).toContain("التهيئة: 1 د");
    await wrapper.find('[data-test="adopt"]').trigger("click");
    expect(wrapper.find('[data-test="overrun"]').exists()).toBe(false);
  });

  it("إغلاق آخر مرحلة يحفظ التقرير ويعرض ملخصه", async () => {
    post.mockResolvedValue({
      saved: true,
      created: true,
      finished: true,
      planned_minutes: 45,
      actual_minutes: 44,
      phases: [
        { phase: "warmup", label: "التهيئة", planned: 5, actual: 4, skipped: false },
        { phase: "closing", label: "الغلق", planned: 40, actual: 40, skipped: false },
      ],
    });
    const wrapper = mountPage();
    await flushPromises();
    await wrapper.find('[data-test="run-start"]').trigger("click");
    vi.advanceTimersByTime(4 * 60_000);
    await wrapper.find('[data-test="run-advance"]').trigger("click");
    expect(wrapper.find('[data-test="run-advance"]').text()).toBe("أنهِ الحصة");
    vi.advanceTimersByTime(40 * 60_000);
    await wrapper.find('[data-test="run-advance"]').trigger("click");
    await flushPromises();
    expect(post).toHaveBeenLastCalledWith("/preps/g10-s1/1.2/1/run/report", {
      section: "10/3",
      started_at: new Date(T0).toISOString(),
      closed: [
        { phase: "warmup", seconds: 240, skipped: false },
        { phase: "closing", seconds: 2400, skipped: false },
      ],
    });
    // الأزمنة دقائق وثوانٍ لا كسورًا عشرية (ملاحظة تجربة 2026-12-12)
    expect(wrapper.find('[data-test="report-summary"]').text()).toContain("44:00 من 45 دقيقة");
    expect(wrapper.find('[data-test="report-summary"]').text()).toContain("وحُفظ تقريرها للشعبة");
    expect(wrapper.find(".stages li.done").text()).toContain("4:00 من 5 د");
    expect(wrapper.findAll(".report-table tbody tr")).toHaveLength(2);
  });

  it("المرحلة المغلقة والتقرير بالدقائق والثواني، والكسر يُقرَّب إلى الثانية، وغير المحفوظ يُقال", async () => {
    post.mockResolvedValue({
      saved: false,
      created: true,
      finished: true,
      planned_minutes: 45,
      actual_minutes: 2.3 + 40.0166666,
      phases: [
        { phase: "warmup", label: "التهيئة", planned: 5, actual: 2.3, skipped: true },
        { phase: "closing", label: "الغلق", planned: 40, actual: 40.0166666, skipped: false },
      ],
    });
    const wrapper = mountPage();
    await flushPromises();
    await wrapper.find('[data-test="run-start"]').trigger("click");
    vi.advanceTimersByTime(138_000);
    await wrapper.find('[data-test="run-skip"]').trigger("click");
    expect(wrapper.find(".stages li.done").text()).toContain("2:18 من 5 د، متخطّاة");
    vi.advanceTimersByTime(2401_000);
    await wrapper.find('[data-test="run-advance"]').trigger("click");
    await flushPromises();
    const cells = wrapper.findAll(".report-table tbody td").map((td) => td.text());
    expect(cells).toEqual(["5", "2:18", "متخطّاة", "40", "40:01", "أُنجزت"]);
    expect(wrapper.find('[data-test="report-summary"]').text()).toContain("42:19 من 45 دقيقة");
    expect(wrapper.find('[data-test="report-summary"]').text()).toContain("لا يُحفظ تقرير لحصة بلا شعبة");
    expect(wrapper.find(".report").text()).not.toMatch(/\d\.\d/);
  });

  it("ملء الشاشة المرفوض أو غير المتاح يُقال للمعلم بدل زر لا يفعل شيئًا", async () => {
    const wrapper = mountPage();
    await flushPromises();
    const button = wrapper.findAll(".run-tools button")[0];
    Object.defineProperty(document, "fullscreenEnabled", { value: false, configurable: true });
    await button.trigger("click");
    await flushPromises();
    expect(wrapper.find('[data-test="fullscreen-refused"]').text()).toContain("F11");
    Object.defineProperty(document, "fullscreenEnabled", { value: true, configurable: true });
    const request = vi.fn((): Promise<void> => Promise.reject(new Error("denied")));
    document.documentElement.requestFullscreen = request;
    await button.trigger("click");
    await flushPromises();
    expect(request).toHaveBeenCalledOnce();
    expect(wrapper.find('[data-test="fullscreen-refused"]').exists()).toBe(true);
    request.mockImplementation(() => Promise.resolve());
    await button.trigger("click");
    await flushPromises();
    expect(wrapper.find('[data-test="fullscreen-refused"]').exists()).toBe(false);
    delete (document.documentElement as Partial<HTMLElement>).requestFullscreen;
    delete (document as Partial<Document> & { fullscreenEnabled?: boolean }).fullscreenEnabled;
  });
});
