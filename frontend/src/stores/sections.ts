import { defineStore } from "pinia";
import { api } from "@/api/client";

// شعب المعلم (ما أدخل فيه طلابًا، `GET /results/sections`) لاختيار الشعبة في صفحتي التحضير والعروض (M5.2): تُقرأ مرة.
// القراءة الفاشلة لا تحجب الصفحة: لا يظهر الاختيار فيبقى كل شيء «بلا شعبة» كما كان.
export const useSectionsStore = defineStore("sections", {
  state: () => ({
    list: [] as string[],
    loaded: false,
    loading: false,
  }),
  actions: {
    // `force` يعيد القراءة: صفحة طلاب الشعبة تريد الشعبة التي أُدخلت نتائجها للتو.
    async ensure(force = false) {
      if ((this.loaded && !force) || this.loading) return;
      this.loading = true;
      try {
        const list = await api.get<unknown>("/results/sections");
        this.list = Array.isArray(list)
          ? list.filter((s): s is string => typeof s === "string" && s !== "")
          : [];
        this.loaded = true;
      } catch {
        this.list = [];
      } finally {
        this.loading = false;
      }
    },
  },
});

// لاحقة الشعبة في رابط: فارغة بلا شعبة فيبقى الرابط كما كان قبلها حرفًا حرفًا.
export function sectionQuery(section: string): string {
  return section ? `?${new URLSearchParams({ section })}` : "";
}
