import { shallowMount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { describe, expect, it, vi } from "vitest";
import { usePapersStore, type Blueprint } from "@/stores/papers";

vi.mock("vue-router", () => ({
  useRoute: () => ({ meta: {}, query: {} }),
  useRouter: () => ({ replace: vi.fn() }),
}));
vi.mock("@/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/api/client")>();
  return { ...actual, api: { ...actual.api, get: vi.fn().mockResolvedValue([]) } };
});

const HomePage = (await import("./HomePage.vue")).default;

function blueprint(total_marks: number): Blueprint {
  return { slug: `b-${total_marks}`, title: "", total_marks, is_forecast: true, course: "c" };
}

function page(blueprints: Blueprint[], forecastPaper = false) {
  setActivePinia(createPinia());
  const store = usePapersStore();
  store.blueprints = blueprints;
  if (forecastPaper) store.paper = { is_forecast: true, level_marks: {}, questions: [] } as unknown as typeof store.paper;
  return shallowMount(HomePage);
}

describe("رأس صفحة التوليد", () => {
  it("درجة الاختبار الكامل من جداول المقرر المختار لا رقمًا ثابتًا", () => {
    expect(page([blueprint(60)]).find(".lead").text()).toMatch(/^ولّد اختبارًا تدريبيًا من 60، أو اختبارًا قصيرًا من 10/);
    expect(page([blueprint(50), blueprint(50)]).find(".lead").text()).toContain("تدريبيًا من 50، أو");
    expect(page([blueprint(60), blueprint(40)]).find(".lead").text()).toContain("تدريبيًا من 40 أو 60، أو");
  });

  it("المقرر بلا جدول جاهز لا يَعِد باختبار كامل", () => {
    const lead = page([]).find(".lead").text();
    expect(lead).toMatch(/^ولّد اختبارًا قصيرًا من 10/);
    expect(lead).not.toContain("تدريبيًا");
  });

  it("تنبيه الجدول «مرجح» لا «متوقع» (قرار المالك 2026-11-30)", () => {
    const notice = page([blueprint(60)], true).find(".notice").text();
    expect(notice).toContain("جدول مواصفات مرجح غير رسمي");
    expect(notice).not.toContain("متوقع");
  });
});
