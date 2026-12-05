import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";

const calls = { get: vi.fn(), post: vi.fn() };
vi.mock("@/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/api/client")>();
  return {
    ...actual,
    api: { get: (...a: unknown[]) => calls.get(...a), post: (...a: unknown[]) => calls.post(...a) },
  };
});

const { useWarmupStore } = await import("@/stores/warmup");

const state = (over: Record<string, unknown> = {}) => ({
  course: "g10-s1",
  lesson: "1.2",
  k: 3,
  section: "10/3",
  decision: null,
  decided_at: null,
  suggested: true,
  reason: null,
  digest: "ab12cd34",
  targets: [],
  ...over,
});

const URL = "/preps/g10-s1/1.2/3/warmup";

describe("warmup store", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    calls.get.mockReset();
    calls.post.mockReset();
  });

  it("بلا شعبة لا يطلب شيئًا", async () => {
    const store = useWarmupStore();
    await store.select("g10-s1", "1.2", 3, "");
    expect(calls.get).not.toHaveBeenCalled();
    expect(store.data).toBeNull();
    expect(store.decision).toBeNull();
  });

  it("يقرأ حال الشعبة ويرسل القرار ببصمة ما عُرض", async () => {
    calls.get.mockResolvedValue(state());
    calls.post.mockResolvedValue(state({ decision: "approved", suggested: false }));
    const store = useWarmupStore();
    await store.select("g10-s1", "1.2", 3, "10/3");
    expect(calls.get).toHaveBeenCalledWith(`${URL}?section=10%2F3`);
    await store.decide(true);
    expect(calls.post).toHaveBeenCalledWith(URL, { section: "10/3", approve: true, digest: "ab12cd34" });
    expect(store.decision).toBe("approved");
  });

  it("409 يحفظ رسالة الخادم ويعيد القراءة دون أن يمحوها", async () => {
    calls.get.mockResolvedValueOnce(state()).mockResolvedValueOnce(state({ decision: "rejected", suggested: false }));
    calls.post.mockRejectedValue(new ApiError(409, "تغيّر اقتراح التهيئة منذ عرضه: أعد تحميل الصفحة ثم قرّر"));
    const store = useWarmupStore();
    await store.select("g10-s1", "1.2", 3, "10/3");
    await store.decide(true);
    expect(calls.get).toHaveBeenCalledTimes(2);
    expect(store.notice).toBe("تغيّر اقتراح التهيئة منذ عرضه: أعد تحميل الصفحة ثم قرّر");
    expect(store.decision).toBe("rejected");
    expect(store.error).toBe("");
  });

  it("ردّ متأخر لشعبة سابقة يُهمل", async () => {
    let late: (value: unknown) => void = () => {};
    calls.get
      .mockReturnValueOnce(new Promise((resolve) => (late = resolve)))
      .mockResolvedValueOnce(state({ section: "10/1" }));
    const store = useWarmupStore();
    const first = store.select("g10-s1", "1.2", 3, "10/3");
    await store.select("g10-s1", "1.2", 3, "10/1");
    late(state({ section: "10/3" }));
    await first;
    expect(store.data?.section).toBe("10/1");
  });

  it("الشعبة التي ليست للمعلم تظهر رسالة الخادم", async () => {
    calls.get.mockRejectedValue(new ApiError(403, "الشعبة ليست من شعبك"));
    const store = useWarmupStore();
    await store.select("g10-s1", "1.2", 3, "9/9");
    expect(store.error).toBe("الشعبة ليست من شعبك");
    expect(store.data).toBeNull();
  });
});
