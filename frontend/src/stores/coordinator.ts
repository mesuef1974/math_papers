import { defineStore } from "pinia";
import { api } from "@/api/client";
import { failure, type BlueprintCell, type ReadinessBlueprint, type Reading } from "@/stores/readiness";

// لوحة منسّق المادة (M10.2، قرار المالك 2026-12-06): شعب معلمي مدرسته صفوفًا (المعلم باسمه، الشعبة) على خانات جدول
// مواصفات، وكل قراءة من خريطة جاهزية معلمها نفسها في الخادم. أعداد بلا أسماء طلاب. غير المنسّق 403 برسالة الخادم كما هي.

export interface BoardRow {
  teacher: string; // اسم المعلم المعروض: الاسم الأول والأخير، وإلا اسم الدخول
  section: string;
}

export interface BoardCell extends BlueprintCell {
  readings: Reading[]; // بترتيب `rows`: القراءة j للصف j، فالصفان بالاسمين نفسيهما لا يختلطان
}

export interface CoordinatorBoard {
  blueprint: string;
  title: string;
  course: string;
  school: string;
  teachers: number;
  rows: BoardRow[];
  lesson_titles: Record<string, string>;
  cells: BoardCell[];
}

export const useCoordinatorStore = defineStore("coordinator", {
  state: () => ({
    blueprints: [] as ReadinessBlueprint[],
    listLoaded: false,
    current: "", // الجدول المعروض: ما يصل لغيره بعد تبديله يُهمَل
    board: null as CoordinatorBoard | null,
    loading: false,
    error: "",
  }),
  actions: {
    async loadBlueprints() {
      this.error = "";
      try {
        this.blueprints = await api.get<ReadinessBlueprint[]>("/coordinator/readiness");
      } catch (error) {
        this.error = failure(error, "تعذر تحميل جداول المواصفات.");
      } finally {
        this.listLoaded = true;
      }
    },
    async select(slug: string) {
      this.current = slug;
      this.board = null;
      this.error = "";
      if (!slug) return;
      this.loading = true;
      try {
        const board = await api.get<CoordinatorBoard>(`/coordinator/readiness/${encodeURIComponent(slug)}`);
        if (this.current === slug) this.board = board;
      } catch (error) {
        if (this.current === slug) this.error = failure(error, "تعذر تحميل لوحة المقارنة.");
      } finally {
        if (this.current === slug) this.loading = false;
      }
    },
  },
});
