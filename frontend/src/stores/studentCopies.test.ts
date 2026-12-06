import { createPinia, setActivePinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";

const get = vi.fn();
const post = vi.fn();
vi.mock("@/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/api/client")>();
  return { ...actual, api: { ...actual.api, get: (...a: unknown[]) => get(...a), post: (...a: unknown[]) => post(...a) } };
});

const { useStudentCopiesStore } = await import("@/stores/studentCopies");
const { useExitCardsStore } = await import("@/stores/exitCards");
const { POLL_MS } = await import("@/stores/pdf");

describe("studentCopies store: نسخ الطلاب من اختبار قصير محفوظ (M7.1 ب2)", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    get.mockReset();
    post.mockReset();
    vi.useFakeTimers();
  });
  afterEach(() => vi.useRealTimers());

  it("يرسل الشعبة والنموذج والصيغة وحدها إلى مسار الورقة، ويستطلع ثم ينزّل", async () => {
    post.mockResolvedValue({ id: "c1", status: "queued", error: "", filename: "x.pdf" });
    get.mockResolvedValueOnce({ id: "c1", status: "done", error: "", filename: "x.pdf" });
    const open = vi.fn();
    const store = useStudentCopiesStore();
    const run = store.download({ pk: 17, section: "12/2", form: "alternate" }, "pdf", open);
    expect(post).toHaveBeenCalledWith("/saved/17/copies", { section: "12/2", form: "alternate", format: "pdf" });
    expect(store.statusText).toBe("في انتظار دور النسخ");
    await vi.advanceTimersByTimeAsync(POLL_MS);
    await run;
    expect(open).toHaveBeenCalledWith("/api/v1/pdf/c1/file");
    expect(store.status).toBe("done");
  });

  it("سبب تعذّر النموذج ب من المهمة، و404 برسالة الخادم، ولا يُفتح شيء", async () => {
    post.mockResolvedValue({ id: "c2", status: "error", error: "تعذّر بناء النموذج ب من هذه الورقة المحفوظة", filename: "" });
    const open = vi.fn();
    const store = useStudentCopiesStore();
    await store.download({ pk: 17, section: "12/2", form: "B" }, "docx", open);
    expect(store.error).toContain("النموذج ب");
    post.mockRejectedValue(new ApiError(404, "الورقة المحفوظة غير موجودة"));
    await store.download({ pk: 99, section: "12/2", form: "A" }, "docx", open);
    expect(store.error).toContain("غير موجودة");
    expect(open).not.toHaveBeenCalled();
  });

  it("المتجران من مصدر واحد بحالة مستقلة: إعادة أحدهما لا تُهمل طلب الآخر", async () => {
    post.mockImplementation((path: string) =>
      Promise.resolve({ id: path.includes("copies") ? "c3" : "e3", status: "queued", error: "", filename: "x.pdf" }),
    );
    get.mockImplementation((path: string) => Promise.resolve({ id: path.slice(5), status: "done", error: "", filename: "x.pdf" }));
    const open = vi.fn();
    const copies = useStudentCopiesStore();
    const cards = useExitCardsStore();
    const run = copies.download({ pk: 17, section: "12/2", form: "A" }, "pdf", open);
    cards.reset();
    await vi.advanceTimersByTimeAsync(POLL_MS);
    await run;
    expect(open).toHaveBeenCalledWith("/api/v1/pdf/c3/file");
    expect(cards.status).toBe("idle");
  });
});
