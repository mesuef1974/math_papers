import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "@/api/client";
import { useCoordinatorStore, type CoordinatorBoard } from "@/stores/coordinator";

const board = (blueprint: string, teacher: string): CoordinatorBoard => ({
  blueprint,
  title: blueprint,
  course: "g10-s1",
  school: "مدرسة أ",
  teachers: 1,
  rows: [{ teacher, section: "10/1" }],
  lesson_titles: {},
  cells: [],
});

describe("متجر لوحة المنسّق", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    vi.restoreAllMocks();
  });

  it("يقرأ الجداول ولوحة الجدول المختار من مساري المنسّق", async () => {
    const get = vi.spyOn(api, "get").mockImplementation((path: string) =>
      Promise.resolve(path === "/coordinator/readiness" ? [{ slug: "b1" }] : board("b1", "أحمد علي")),
    );
    const store = useCoordinatorStore();
    await store.loadBlueprints();
    await store.select("b1");
    expect(get.mock.calls.map(([path]) => path)).toEqual(["/coordinator/readiness", "/coordinator/readiness/b1"]);
    expect(store.blueprints).toEqual([{ slug: "b1" }]);
    expect(store.board?.rows).toEqual([{ teacher: "أحمد علي", section: "10/1" }]);
    expect(store.loading).toBe(false);
  });

  it("يُهمل رد جدول سابق يصل بعد تبديله", async () => {
    const pending: Record<string, (value: CoordinatorBoard) => void> = {};
    vi.spyOn(api, "get").mockImplementation(
      (path: string) => new Promise((resolve) => (pending[path] = resolve as (value: CoordinatorBoard) => void)),
    );
    const store = useCoordinatorStore();
    const first = store.select("old");
    const second = store.select("new");
    pending["/coordinator/readiness/new"](board("new", "سارة"));
    await second;
    pending["/coordinator/readiness/old"](board("old", "خالد"));
    await first;
    expect(store.current).toBe("new");
    expect(store.board?.blueprint).toBe("new");
    expect(store.loading).toBe(false);
  });

  it("403 يعرض رسالة الخادم كما هي في القائمة واللوحة", async () => {
    vi.spyOn(api, "get").mockRejectedValue(new ApiError(403, "لوحة المقارنة لمنسّق المادة وحده"));
    const store = useCoordinatorStore();
    await store.loadBlueprints();
    expect(store.error).toBe("لوحة المقارنة لمنسّق المادة وحده");
    expect(store.listLoaded).toBe(true);
    await store.select("b1");
    expect(store.error).toBe("لوحة المقارنة لمنسّق المادة وحده");
    expect(store.board).toBeNull();
  });
});
