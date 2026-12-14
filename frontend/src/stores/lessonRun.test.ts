import { createPinia, setActivePinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";

const calls = { get: vi.fn(), post: vi.fn() };
vi.mock("@/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/api/client")>();
  return {
    ...actual,
    api: { get: (...a: unknown[]) => calls.get(...a), post: (...a: unknown[]) => calls.post(...a) },
  };
});

const { TOO_LONG, useLessonRunStore } = await import("@/stores/lessonRun");

const stage = (name: string, minutes: number) => ({
  name,
  label: `مرحلة ${name}`,
  minutes,
  bounds: [1, 45] as [number, number],
  tasks: [],
  hand_outs: [],
  graphs: [],
  questions: [],
});
const plan = () => ({
  course: "g10-s1",
  lesson: "1.2",
  k: 1,
  section: "10/3",
  period_minutes: 45,
  stages: [stage("warmup", 5), stage("teach", 20), stage("closing", 20)],
  notes: [],
});

const BASE = "/preps/g10-s1/1.2/1/run";
const T0 = Date.UTC(2026, 11, 13, 6, 0, 0);
const min = (m: number) => T0 + m * 60_000;

async function opened() {
  calls.get.mockResolvedValue(plan());
  const store = useLessonRunStore();
  await store.open("g10-s1", "1.2", 1, "10/3");
  return store;
}

describe("lessonRun store", () => {
  // ساعة الاختبار مثبّتة عند يوم T0: الاستئناف يقيس عمر السجل بـ Date.now()، فبالساعة الحقيقية يسقط الاختبار بعد يومه.
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(min(60));
    setActivePinia(createPinia());
    calls.get.mockReset();
    calls.post.mockReset();
    sessionStorage.clear();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("يقرأ خطة الحصة للشعبة، وبلا شعبة بلا لاحقتها، وبلا حصة لا يطلب شيئًا", async () => {
    const none = useLessonRunStore();
    await none.open("g10-s1", "1.2", 0, "10/3");
    expect(calls.get).not.toHaveBeenCalled();
    expect(none.error).not.toBe("");
    calls.get.mockResolvedValueOnce({ ...plan(), section: "" });
    const bare = useLessonRunStore();
    await bare.open("g10-s1", "1.2", 1, "");
    expect(calls.get).toHaveBeenCalledWith(BASE);
    expect(bare.error).toBe("");
    const store = await opened();
    expect(calls.get).toHaveBeenCalledWith(`${BASE}?section=10%2F3`);
    expect(store.current?.name).toBe("warmup");
    expect(store.started).toBe(false);
  });

  it("رسالة الخادم كما هي، والرد بلا نص له رسالة عامة", async () => {
    calls.get.mockRejectedValueOnce(new ApiError(422, "وضع الحصة لحصص الدروس وحدها"));
    const store = useLessonRunStore();
    await store.open("g10-s1", "1.2", 1, "10/3");
    expect(store.error).toBe("وضع الحصة لحصص الدروس وحدها");
    calls.get.mockRejectedValueOnce(new ApiError(422, ""));
    await store.open("g10-s1", "1.2", 1, "10/3");
    expect(store.error).toBe("تعذّرت قراءة خطة الحصة.");
  });

  it("المؤقت من فروق الطوابع: الأحمر بعد دقائق المرحلة، والانتقال يسجّل ثوانيها", async () => {
    const store = await opened();
    store.start(T0);
    expect(store.overrun(min(5))).toBe(false);
    expect(store.overrun(min(5.1))).toBe(true);
    store.advance(min(6));
    expect(store.closed).toEqual([{ phase: "warmup", seconds: 360, skipped: false }]);
    expect(store.current?.name).toBe("teach");
    expect(store.phaseSeconds(min(7))).toBe(60);
    expect(store.periodSeconds(min(7))).toBe(420);
  });

  it("الاعتماد يجعل الجارية ما مضى منها عند الطلب مع ما بقي مقرَّبًا إلى الأعلى، والباقيات كما اقتُرحت", async () => {
    const store = await opened();
    store.start(T0);
    store.advance(min(8)); // التهيئة 8 بدل 5
    calls.post.mockResolvedValueOnce({
      stage: "teach",
      overrun: false,
      minutes: { teach: 16, closing: 18 },
      left: 34,
      shortfall: 0,
      surplus: 0,
    });
    await store.suggest(min(11)); // 3 دقائق في التدريس
    expect(calls.post).toHaveBeenCalledWith(`${BASE}/replan`, {
      section: "10/3",
      closed: [{ phase: "warmup", seconds: 480, skipped: false }],
      elapsed: 180,
      targets: {},
    });
    store.adopt();
    expect(store.targets).toEqual({ teach: 19, closing: 18 });
    expect(store.overrun(min(11))).toBe(false);
    // المرحلة المغلقة تخرج من المعتمد: الخادم يرفضه لها
    store.advance(min(30));
    expect(store.targets).toEqual({ closing: 18 });
  });

  it("العجز يُعرض بقدره ولا اعتماد له، وفشل الاقتراح ملاحظة لا توقف الحصة", async () => {
    const store = await opened();
    store.start(T0);
    calls.post.mockResolvedValueOnce({
      stage: "warmup",
      overrun: true,
      minutes: null,
      left: 2,
      shortfall: 3,
      surplus: 0,
    });
    await store.suggest(min(43));
    expect(store.suggestion?.shortfall).toBe(3);
    store.adopt();
    expect(store.targets).toEqual({});
    calls.post.mockRejectedValueOnce(new ApiError(500, ""));
    await store.suggest(min(43.5));
    expect(store.suggestError).toBe("تعذّر اقتراح دقائق الباقي.");
    store.skip(min(44));
    expect(store.current?.name).toBe("teach");
  });

  it("إغلاق آخر مرحلة يرسل التقرير ببداية الحصة، وفشله يُعاد بالسجل نفسه", async () => {
    const store = await opened();
    store.start(T0);
    store.advance(min(5));
    store.skip(min(5));
    calls.post.mockRejectedValueOnce(new ApiError(503, ""));
    store.advance(min(44));
    await vi.waitFor(() => expect(store.reportError).not.toBe(""));
    const body = {
      section: "10/3",
      started_at: new Date(T0).toISOString(),
      closed: [
        { phase: "warmup", seconds: 300, skipped: false },
        { phase: "teach", seconds: 0, skipped: true },
        { phase: "closing", seconds: 2340, skipped: false },
      ],
    };
    expect(calls.post).toHaveBeenLastCalledWith(`${BASE}/report`, body);
    const report = { saved: true, created: true, finished: true, planned_minutes: 45, actual_minutes: 44, phases: [] };
    calls.post.mockResolvedValueOnce(report);
    await store.sendReport();
    expect(calls.post).toHaveBeenLastCalledWith(`${BASE}/report`, body);
    expect(store.report).toEqual(report);
    expect(sessionStorage.length).toBe(0);
  });

  it("إعادة التحميل تستأنف سجل الحصة بلا الخطة، والسجل الذي لا يطابق الخطة يُهمل", async () => {
    // الساعة بعد البداية بدقائق: بلا تثبيتها يصير السجل بعد MAX_RUN_MS من T0 حصة منتهية لا تُستأنف فيفشل الاختبار بمرور الوقت
    const now = vi.spyOn(Date, "now").mockReturnValue(min(6));
    const first = await opened();
    first.start(T0);
    first.advance(min(5));
    expect(sessionStorage.length).toBe(1);
    const saved = sessionStorage.getItem(sessionStorage.key(0) ?? "") ?? "";
    expect(saved).toContain("warmup");
    expect(saved).not.toContain("مرحلة"); // لا نص من الخطة في المتصفح

    setActivePinia(createPinia());
    const again = await opened();
    expect(again.startedAt).toBe(T0);
    expect(again.closed).toHaveLength(1);
    expect(again.current?.name).toBe("teach");

    setActivePinia(createPinia());
    calls.get.mockResolvedValue({ ...plan(), stages: [stage("other", 45)] });
    const changed = useLessonRunStore();
    await changed.open("g10-s1", "1.2", 1, "10/3");
    expect(changed.started).toBe(false);
    expect(sessionStorage.length).toBe(0);
    now.mockRestore();
  });

  it("حصة محفوظة بدأت قبل أربع ساعات لا تُستأنف: الخادم يرفض تقريرها", async () => {
    const first = await opened();
    first.start(Date.now() - 4 * 3600 * 1000 - 1000);
    setActivePinia(createPinia());
    const again = await opened();
    expect(again.started).toBe(false);
    expect(sessionStorage.length).toBe(0);
  });

  it("بداية الحصة في التقرير بزمن الخادم: جهاز ساعته متقدمة ثلاث ساعات، والفرق ثابت بعد إعادة التحميل", async () => {
    const AHEAD = 3 * 3600 * 1000;
    const now = vi.spyOn(Date, "now").mockReturnValue(T0 + AHEAD);
    calls.get.mockResolvedValue({ ...plan(), server_time: new Date(T0).toISOString() });
    const first = useLessonRunStore();
    await first.open("g10-s1", "1.2", 1, "10/3");
    first.start(T0 + AHEAD);
    first.advance(T0 + AHEAD + 5 * 60_000);

    // إعادة التحميل بعد ثوانٍ وساعة الخادم في ردها تختلف بزمن الطلب: الفرق المحفوظ عند البداية هو المعتمد
    setActivePinia(createPinia());
    now.mockReturnValue(T0 + AHEAD + 6 * 60_000);
    calls.get.mockResolvedValue({ ...plan(), server_time: new Date(T0 + 6 * 60_000 + 700).toISOString() });
    const again = useLessonRunStore();
    await again.open("g10-s1", "1.2", 1, "10/3");
    expect(again.closed).toHaveLength(1);
    calls.post.mockResolvedValue({ saved: true, created: true, finished: true, planned_minutes: 45, actual_minutes: 44, phases: [] });
    again.advance(T0 + AHEAD + 25 * 60_000);
    again.advance(T0 + AHEAD + 44 * 60_000);
    await vi.waitFor(() => expect(again.report).not.toBeNull());
    expect(calls.post.mock.calls[0][1].started_at).toBe(new Date(T0).toISOString());
    now.mockRestore();
  });

  it("ردّ اقتراح أُرسل قبل الإلغاء لا يظهر في الحصة التالية، وزر الاقتراح لا يبقى معطّلًا", async () => {
    let answer: (value: unknown) => void = () => {};
    calls.post.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    const store = await opened();
    store.start(T0);
    const pending = store.suggest(min(6));
    expect(store.suggesting).toBe(true);
    store.abandon();
    expect(store.suggesting).toBe(false);
    store.start(min(7));
    answer({ stage: "warmup", overrun: true, minutes: { warmup: 9, teach: 18, closing: 18 }, left: 45, shortfall: 0, surplus: 0 });
    await pending;
    expect(store.suggestion).toBeNull();
    expect(store.suggesting).toBe(false);
  });

  it("مرحلة تُركت أكثر من أربع ساعات: لا اقتراح ولا تقرير يُرسل، ورسالة بسببها", async () => {
    const store = await opened();
    store.start(T0);
    const late = T0 + 4 * 3600 * 1000 + 1000;
    await store.suggest(late);
    expect(store.suggestError).toBe(TOO_LONG);
    store.advance(late);
    store.advance(late);
    store.advance(late);
    await store.sendReport();
    expect(store.reportError).toBe(TOO_LONG);
    expect(calls.post).not.toHaveBeenCalled();
  });

  it("الإلغاء يمحو الحصة بلا تقرير، وبعد تقرير مرفوض يعيد الشعبة إلى البداية", async () => {
    const failed = await opened();
    failed.start(T0);
    calls.post.mockRejectedValueOnce(new ApiError(422, "زمن مرحلة غير صالح"));
    failed.advance(min(5));
    failed.advance(min(25));
    failed.advance(min(45));
    await vi.waitFor(() => expect(failed.reportError).toBe("زمن مرحلة غير صالح"));
    failed.abandon();
    expect(failed.reportError).toBe("");
    expect(failed.started).toBe(false);
    expect(failed.current?.name).toBe("warmup");
    calls.post.mockReset();

    const store = await opened();
    store.start(T0);
    store.advance(min(5));
    store.abandon();
    expect(store.started).toBe(false);
    expect(store.closed).toEqual([]);
    expect(calls.post).not.toHaveBeenCalled();
    expect(sessionStorage.length).toBe(0);
  });
});
