import { createPinia, setActivePinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.fn();
const post = vi.fn();
vi.mock("@/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/api/client")>();
  return {
    ...actual,
    api: {
      ...actual.api,
      get: (...a: unknown[]) => get(...a),
      post: (...a: unknown[]) => post(...a),
    },
  };
});

const { useGuardianReportStore, POLL_MS, MAX_POLLS, sundayOf, weekEnd, currentWeek, addDays } =
  await import("./guardianReport");
const { ApiError, API_BASE } = await import("@/api/client");

const WEEK = "2026-11-29"; // أحد
const out = (status: string, extra: Record<string, unknown> = {}) => ({
  status,
  detail: "",
  week_start: WEEK,
  week_end: "2026-12-03",
  consented: 3,
  reports: 2,
  ...extra,
});
const STATUS = `/guardian-reports/g10-s1?section=10%2F3&week=${WEEK}`;

async function selected(week = WEEK, section = "10/3") {
  const store = useGuardianReportStore();
  await store.select("g10-s1", section, week);
  return store;
}

describe("أسبوع التقرير", () => {
  it("أحد الأسبوع لكل أيامه، والجمعة والسبت من الأسبوع الذي انتهى", () => {
    for (const day of ["2026-11-29", "2026-12-01", "2026-12-03", "2026-12-04", "2026-12-05"])
      expect(sundayOf(day)).toBe("2026-11-29");
    expect(sundayOf("2026-12-06")).toBe("2026-12-06");
    expect(sundayOf("2027-01-02")).toBe("2026-12-27"); // عبر نهاية السنة
    expect(weekEnd("2026-11-29")).toBe("2026-12-03");
    expect(addDays("2026-02-26", 4)).toBe("2026-03-02");
  });

  it("الأسبوع الجاري بالتاريخ المحلي لا بتوقيت UTC", () => {
    // الأحد 00:30 محليًا: قد يكون السبت بتوقيت UTC، والأسبوع الجاري يبدأ اليوم نفسه
    expect(currentWeek(new Date(2026, 11, 6, 0, 30))).toBe("2026-12-06");
    expect(currentWeek(new Date(2026, 11, 5, 23, 30))).toBe("2026-11-29");
  });
});

describe("guardianReport store", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    setActivePinia(createPinia());
    get.mockReset().mockResolvedValue(out("idle"));
    post.mockReset();
  });
  afterEach(() => {
    useGuardianReportStore().reset();
    vi.useRealTimers();
  });

  it("يقرأ الأعداد ويطلب البناء بالشعبة والأسبوع ويستطلع حتى يجهز ثم يعطي رابط الأسبوع", async () => {
    const store = await selected();
    expect(get).toHaveBeenCalledWith(STATUS);
    expect(store.reports).toBe(2);
    expect(store.consented).toBe(3);
    expect(store.url).toBe("");

    post.mockResolvedValue(out("pending"));
    await store.request();
    expect(post).toHaveBeenCalledWith("/guardian-reports/g10-s1", { section: "10/3", week: WEEK });
    expect(store.busy).toBe(true);
    get.mockResolvedValue(out("ready"));
    await vi.advanceTimersByTimeAsync(POLL_MS);
    expect(store.busy).toBe(false);
    expect(store.url).toBe(`${API_BASE}/guardian-reports/g10-s1/download?section=10%2F3&week=${WEEK}`);
  });

  it("القديم لا رابط له: الخادم يقدّم ملف الأسبوع الجاهز وحده", async () => {
    get.mockResolvedValue(out("stale"));
    const store = await selected();
    expect(store.status).toBe("stale");
    expect(store.url).toBe("");
  });

  it("503 يعطّل الطلب برسالة الخادم ولا يُرسل شيئًا", async () => {
    get.mockRejectedValue(new ApiError(503, "تقارير الأسبوع غير متاحة الآن"));
    const store = await selected();
    expect(store.unavailable).toBe("تقارير الأسبوع غير متاحة الآن");
    expect(store.reports).toBeNull();
    await store.request();
    expect(post).not.toHaveBeenCalled();
  });

  it("رسالة الخادم لأسبوع مرفوض (422) تظهر كما هي", async () => {
    get.mockRejectedValue(new ApiError(422, "الأسبوع يبدأ بالأحد"));
    const store = await selected("2026-12-01");
    expect(store.error).toBe("الأسبوع يبدأ بالأحد");
  });

  it("رد متأخر لأسبوع أو شعبة سابقة يُهمل", async () => {
    let late: (value: unknown) => void = () => {};
    get.mockReturnValueOnce(new Promise((resolve) => (late = resolve)));
    const store = useGuardianReportStore();
    const first = store.select("g10-s1", "10/3", "2026-11-22");
    get.mockResolvedValueOnce(out("idle", { reports: 5 }));
    await store.select("g10-s1", "10/1", WEEK);
    late(out("ready", { reports: 9 }));
    await first;
    expect(store.reports).toBe(5);
    expect(store.status).toBe("idle");
    expect(store.url).toBe("");

    // ورد طلب البناء لشعبة سابقة لا يُطبَّق على المختارة
    let reply: (value: unknown) => void = () => {};
    post.mockReturnValueOnce(new Promise((resolve) => (reply = resolve)));
    const sent = store.request();
    get.mockResolvedValueOnce(out("idle", { reports: 1 }));
    await store.select("g10-s1", "10/3", WEEK);
    reply(out("ready", { reports: 7 }));
    await sent;
    expect(store.reports).toBe(1);
    expect(store.url).toBe("");
  });

  it("نطاق ناقص لا يُقرأ، والاستطلاع يقف عند حد مهمة العامل", async () => {
    const store = useGuardianReportStore();
    await store.select("g10-s1", "", WEEK);
    expect(get).not.toHaveBeenCalled();

    await store.select("g10-s1", "10/3", WEEK);
    get.mockResolvedValue(out("pending"));
    post.mockResolvedValue(out("pending"));
    await store.request();
    await vi.advanceTimersByTimeAsync(POLL_MS * (MAX_POLLS + 2));
    expect(store.busy).toBe(false);
    expect(store.error).toContain("أطول من المتوقع");
  });
});
