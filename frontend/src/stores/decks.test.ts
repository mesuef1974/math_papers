import { createPinia, setActivePinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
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
import { ApiError } from "@/api/client";

const calls = { get: vi.fn(), post: vi.fn() };
vi.mock("@/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/api/client")>();
  return {
    ...actual,
    api: { get: (...a: unknown[]) => calls.get(...a), post: (...a: unknown[]) => calls.post(...a) },
  };
});

const { useDecksStore, POLL_MS, MAX_POLLS } = await import("@/stores/decks");

const out = (status: string, detail = "") => ({ status, detail, filename: "g10-s1-lesson-2.6-k1of2.pptx" });

describe("decks store", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    setActivePinia(createPinia());
    useCourses();
    Object.values(calls).forEach((fn) => fn.mockReset());
  });
  afterEach(() => vi.useRealTimers());

  it("الطلب الجاهز فورًا يعطي رابط التنزيل بالدرس ورقم الحصة", async () => {
    calls.post.mockResolvedValue(out("ready"));
    const store = useDecksStore();
    store.select("2.6", 2);
    await store.request();
    expect(calls.post).toHaveBeenCalledWith("/decks/", { course: "g10-s1", lesson: "2.6", k: 2 });
    expect(store.status).toBe("ready");
    expect(store.url).toBe("/api/v1/decks/download?course=g10-s1&lesson=2.6&k=2");
  });

  it("المعلّق يُستطلع كل بضع ثوانٍ حتى يجهز ثم يتوقف الاستطلاع", async () => {
    calls.post.mockResolvedValue(out("pending"));
    calls.get.mockResolvedValueOnce(out("pending")).mockResolvedValueOnce(out("ready"));
    const store = useDecksStore();
    store.select("2.6", 1);
    await store.request();
    expect(store.busy).toBe(true);
    await vi.advanceTimersByTimeAsync(POLL_MS);
    expect(store.status).toBe("pending");
    await vi.advanceTimersByTimeAsync(POLL_MS);
    expect(store.status).toBe("ready");
    await vi.advanceTimersByTimeAsync(POLL_MS * 3);
    expect(calls.get).toHaveBeenCalledTimes(2);
  });

  it("الفشل يحمل سبب الخادم، وتغيير الحصة يلغي الحالة والاستطلاع", async () => {
    calls.post.mockResolvedValue(out("pending"));
    calls.get.mockResolvedValue(out("failed", "مقطع تالف"));
    const store = useDecksStore();
    store.select("2.6", 1);
    await store.request();
    await vi.advanceTimersByTimeAsync(POLL_MS);
    expect(store.status).toBe("failed");
    expect(store.detail).toBe("مقطع تالف");
    store.select("2.6", 2);
    expect(store.status).toBe("idle");
    expect(store.url).toBe("");
  });

  it("الشعبة المختارة تدخل الطلب والاستطلاع والتنزيل، ولا تمسّ قِدم العرض المشترك", async () => {
    calls.post.mockResolvedValue(out("pending"));
    calls.get.mockResolvedValue(out("ready"));
    const store = useDecksStore();
    store.periods = [
      { lesson: "2.6", title: "", unit: 2, k: 2, n: 3, week: 4, status: "pass", examples: 2, clips: true, stale: true },
    ];
    store.section = "10/3";
    store.select("2.6", 2);
    await store.request();
    expect(calls.post).toHaveBeenCalledWith("/decks/", { course: "g10-s1", lesson: "2.6", k: 2, section: "10/3" });
    await vi.advanceTimersByTimeAsync(POLL_MS);
    expect(calls.get).toHaveBeenCalledWith("/decks/status?course=g10-s1&lesson=2.6&k=2&section=10%2F3");
    expect(store.url).toBe("/api/v1/decks/download?course=g10-s1&lesson=2.6&k=2&section=10%2F3");
    expect(store.periods[0].stale).toBe(true); // عرض الشعبة يُسجَّل وحده
  });

  it("بلا شعبة لا يُرسل حقلها ويزول قِدم العرض المطلوب", async () => {
    calls.post.mockResolvedValue(out("ready"));
    const store = useDecksStore();
    store.periods = [
      { lesson: "2.6", title: "", unit: 2, k: 2, n: 3, week: 4, status: "pass", examples: 2, clips: true, stale: true },
    ];
    store.select("2.6", 2);
    await store.request();
    expect(calls.post.mock.calls[0][1]).not.toHaveProperty("section");
    expect(store.url).not.toContain("section");
    expect(store.periods[0].stale).toBe(false);
  });

  it("رفض 422 يظهر رسالته العربية ولا يبقى معلقًا", async () => {
    calls.post.mockRejectedValue(new ApiError(422, "لا مقاطع منشورة للأمثلة 1، 2 من الدرس 2.6"));
    const store = useDecksStore();
    store.select("2.6", 1);
    await store.request();
    expect(store.status).toBe("idle");
    expect(store.error).toBe("لا مقاطع منشورة للأمثلة 1، 2 من الدرس 2.6");
  });

  it("الاستطلاع يتوقف بعد الحد الأقصى برسالة إعادة الطلب", async () => {
    calls.post.mockResolvedValue(out("pending"));
    calls.get.mockResolvedValue(out("pending"));
    const store = useDecksStore();
    store.select("2.6", 1);
    await store.request();
    await vi.advanceTimersByTimeAsync(POLL_MS * (MAX_POLLS + 2));
    expect(store.status).toBe("idle");
    expect(store.error).toContain("أعد الطلب");
  });
});
