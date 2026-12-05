import { createPinia, setActivePinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";

const get = vi.fn();
const post = vi.fn();
vi.mock("@/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/api/client")>();
  return { ...actual, api: { ...actual.api, get: (...a: unknown[]) => get(...a), post: (...a: unknown[]) => post(...a) } };
});

const { useExitCardsStore } = await import("@/stores/exitCards");
const { POLL_MS } = await import("@/stores/pdf");

describe("exitCards store: بطاقات الخروج بأسماء الشعبة", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    get.mockReset();
    post.mockReset();
    vi.useFakeTimers();
  });
  afterEach(() => vi.useRealTimers());

  it("يرسل الشعبة والصيغة وحدهما، ويستطلع مسارات /pdf ثم ينزّل الملف", async () => {
    post.mockResolvedValue({ id: "e1", status: "queued", error: "", filename: "x.docx" });
    get.mockResolvedValueOnce({ id: "e1", status: "done", error: "", filename: "x.docx" });
    const open = vi.fn();
    const store = useExitCardsStore();
    const run = store.download({ course: "g10-s1", lesson: "3.1", k: 2, section: "10/3" }, "docx", open);
    expect(post).toHaveBeenCalledWith("/preps/g10-s1/3.1/2/exit-cards", { section: "10/3", format: "docx" });
    expect(store.busy).toBe(true);
    await vi.advanceTimersByTimeAsync(POLL_MS);
    await run;
    expect(get).toHaveBeenLastCalledWith("/pdf/e1");
    expect(open).toHaveBeenCalledWith("/api/v1/pdf/e1/file");
    expect(store.format).toBe("docx");
    expect(store.status).toBe("done");
  });

  it("سبب تعذّر البناء من المهمة نفسها، و403 برسالة الخادم، ولا يُفتح شيء", async () => {
    post.mockResolvedValue({ id: "e2", status: "error", error: "بطاقة خروج هذه الحصة بلا بند موضوعي، فلا رمز لها", filename: "" });
    const open = vi.fn();
    const store = useExitCardsStore();
    await store.download({ course: "g10-s1", lesson: "3.1", k: 2, section: "10/3" }, "pdf", open);
    expect(store.error).toContain("بلا بند موضوعي");
    post.mockRejectedValue(new ApiError(403, "الشعبة ليست من شعبك"));
    await store.download({ course: "g10-s1", lesson: "3.1", k: 2, section: "10/9" }, "pdf", open);
    expect(store.error).toContain("ليست من شعبك");
    expect(open).not.toHaveBeenCalled();
  });

  it("مهمة طلب سابق لا تُنزَّل بعد تغيير الحصة أو الشعبة", async () => {
    post.mockResolvedValue({ id: "e3", status: "queued", error: "", filename: "x.pdf" });
    get.mockResolvedValue({ id: "e3", status: "done", error: "", filename: "x.pdf" });
    const open = vi.fn();
    const store = useExitCardsStore();
    const run = store.download({ course: "g10-s1", lesson: "3.1", k: 2, section: "10/3" }, "pdf", open);
    store.reset();
    await vi.advanceTimersByTimeAsync(POLL_MS);
    await run;
    expect(open).not.toHaveBeenCalled();
    expect(store.status).toBe("idle");
  });
});
