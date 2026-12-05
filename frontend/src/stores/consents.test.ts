import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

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

const { useConsentsStore, localToday } = await import("./consents");
const { ApiError } = await import("@/api/client");

function roster(section: string, status: "active" | "withdrawn" | "none" = "none") {
  return {
    course: "g10-s1",
    academic_year: "2026-2027",
    section,
    consented: status === "active" ? 1 : 0,
    students: [
      {
        enrollment_no: "1001",
        first_name: "سالم",
        last_name: "المري",
        status,
        received_on: status === "none" ? null : "2026-12-01",
        withdrawn_on: status === "withdrawn" ? "2026-12-03" : null,
      },
    ],
  };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((r) => (resolve = r));
  return { promise, resolve };
}

describe("consents store", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    get.mockReset().mockImplementation((path: string) =>
      Promise.resolve(roster(new URLSearchParams(path.split("?")[1]).get("section") ?? "")),
    );
    post.mockReset();
  });

  it("يحمّل طلاب الشعبة من مسار المقرر بالشعبة", async () => {
    const store = useConsentsStore();
    await store.select("g10-s1", "10/3");
    expect(get).toHaveBeenCalledWith("/consents/g10-s1?section=10%2F3");
    expect(store.data?.students[0].first_name).toBe("سالم");
    expect(store.loading).toBe(false);
  });

  it("بلا مقرر أو شعبة لا يقرأ شيئًا", async () => {
    const store = useConsentsStore();
    await store.select("g10-s1", "");
    expect(get).not.toHaveBeenCalled();
    expect(store.data).toBeNull();
  });

  it("يسجّل الموافقة للمختارين بتاريخ الوصول ثم يعيد القراءة", async () => {
    const store = useConsentsStore();
    await store.select("g10-s1", "10/3");
    get.mockResolvedValueOnce(roster("10/3", "active"));
    post.mockResolvedValue({ students: 1 });
    expect(await store.record(["1001"], "2026-12-04")).toBe(true);
    expect(post).toHaveBeenCalledWith("/consents/g10-s1", {
      section: "10/3",
      received_on: "2026-12-04",
      enrollment_nos: ["1001"],
    });
    expect(get).toHaveBeenCalledTimes(2);
    expect(store.data?.students[0].status).toBe("active");
    expect(store.notice).toContain("1");
  });

  it("يسحب موافقة طالب ثم يعيد القراءة", async () => {
    const store = useConsentsStore();
    get.mockResolvedValueOnce(roster("10/3", "active"));
    await store.select("g10-s1", "10/3");
    get.mockResolvedValueOnce(roster("10/3", "withdrawn"));
    post.mockResolvedValue({ students: 1 });
    expect(await store.withdraw("1001")).toBe(true);
    expect(post).toHaveBeenCalledWith("/consents/g10-s1/withdraw", {
      section: "10/3",
      enrollment_no: "1001",
    });
    expect(store.data?.students[0].status).toBe("withdrawn");
  });

  it.each([
    [404, "رقم القيد 9999 ليس في الشعبة 10/3"],
    [422, "تاريخ وصول الموافقة لا يكون بعد اليوم"],
    [403, "الشعبة ليست من شعبك"],
  ])("رسالة الخادم %i تبقى كما هي بعد إعادة القراءة", async (status, detail) => {
    const store = useConsentsStore();
    await store.select("g10-s1", "10/3");
    post.mockRejectedValue(new ApiError(status, detail));
    expect(await store.record(["9999"], "2026-12-04")).toBe(false);
    expect(store.actionError).toBe(detail);
    expect(get).toHaveBeenCalledTimes(2); // أعيدت القراءة ولم تمسح الرسالة
    expect(store.data).not.toBeNull();
  });

  it("رد متأخر لشعبة سابقة لا يحل محل الشعبة الحالية", async () => {
    const store = useConsentsStore();
    const late = deferred<unknown>();
    get.mockImplementationOnce(() => late.promise);
    const first = store.select("g10-s1", "10/1");
    await store.select("g10-s1", "10/3");
    late.resolve(roster("10/1"));
    await first;
    expect(store.data?.section).toBe("10/3");
    expect(store.target).toEqual({ course: "g10-s1", section: "10/3" });
  });

  it("تسجيل لشعبة سابقة انتهى بعد تبديلها لا يمسّ الشعبة الحالية", async () => {
    const store = useConsentsStore();
    await store.select("g10-s1", "10/1");
    const slow = deferred<{ students: number }>();
    post.mockImplementationOnce(() => slow.promise);
    const pending = store.record(["1001"], "2026-12-04");
    await store.select("g10-s1", "10/3");
    const reads = get.mock.calls.length;
    slow.resolve({ students: 1 });
    await pending;
    expect(get.mock.calls.length).toBe(reads); // لا إعادة قراءة لشعبة لم تعد مختارة
    expect(store.data?.section).toBe("10/3");
    expect(store.notice).toBe("");
  });

  it("clear يفرغ الأسماء من الذاكرة", async () => {
    const store = useConsentsStore();
    await store.select("g10-s1", "10/3");
    store.clear();
    expect(store.data).toBeNull();
    expect(store.target).toBeNull();
  });

  it("اليوم بالتاريخ المحلي لا بتوقيت UTC", () => {
    expect(localToday(new Date(2026, 11, 5, 1, 30))).toBe("2026-12-05");
    expect(localToday(new Date(2026, 0, 9))).toBe("2026-01-09");
  });
});
