import { defineStore } from "pinia";
import { api } from "@/api/client";
import { accessMessage, LEVEL_NAMES, query, type Level, type Paper } from "@/stores/papers";

// صفحة الجاهزية (M4.3): جداول المواصفات، وخريطة الجاهزية لشعب المعلم، وخطة مراجعة شعبة، واختبار تجريبي مطابق للجدول.
// كلها أعداد بلا أسماء طلاب؛ فئة الإتقان من الخادم (`feedback.mastery_level`) فلا تُعاد عتباتها هنا.
// الأنواع والعرض المشترك هنا مصدر واحد لصفحة الجاهزية ولوحة منسّق المادة (M10.2).

export type Mastery = "mastered" | "developing" | "not_yet";

export interface ReadinessBlueprint {
  slug: string;
  title: string;
  course: string;
  course_title: string;
  assessment: string;
  assessment_label: string;
  total_marks: number;
  is_forecast: boolean;
  ready: boolean; // يُعرض للتوليد؛ غير الجاهز خريطته للقياس وحدها
}

export interface Reading {
  rate: number | null; // null: «لم تُقَس»، لا صفر
  correct: number;
  total: number;
  mastery: Mastery | null;
}

// خانة جدول المواصفات كما تصل في الخريطة واللوحة معًا؛ قراءاتها تختلف بين الاثنين.
export interface BlueprintCell {
  question: number;
  position: number;
  lesson: string;
  kind: string;
  kind_label: string;
  marks: number;
  level: string | null;
}

export interface ReadinessCell extends BlueprintCell {
  sections: Record<string, Reading>;
}

export interface ReadinessMap {
  blueprint: string;
  title: string;
  course: string;
  sections: string[];
  lesson_titles: Record<string, string>;
  cells: ReadinessCell[];
}

export interface ReviewPeriod {
  date: string;
  blocks: { lesson: string; minutes: number }[];
}

export interface ReviewLesson {
  lesson: string;
  minutes: number;
  weight: number;
  measured: boolean;
}

export interface ReviewPlan {
  blueprint: string;
  section: string;
  assessment: string;
  exam_before: string | null;
  days: string[];
  requested: number;
  shortfall: number;
  reason: string | null;
  periods: ReviewPeriod[];
  lessons: ReviewLesson[];
}

export const MASTERY_NAMES: Record<Mastery, string> = {
  mastered: "متقنة",
  developing: "نامية",
  not_yet: "تحتاج إعادة",
};

// الجداول مجمّعة بمقررها لقائمة الاختيار، بترتيب وصولها من الخادم.
export function blueprintGroups(blueprints: ReadinessBlueprint[]): { title: string; items: ReadinessBlueprint[] }[] {
  const byCourse = new Map<string, { title: string; items: ReadinessBlueprint[] }>();
  for (const b of blueprints) {
    const group = byCourse.get(b.course) ?? { title: b.course_title, items: [] };
    group.items.push(b);
    byCourse.set(b.course, group);
  }
  return [...byCourse.values()];
}

// السؤال ذو الفروع يُعرض كل فرع برقمه: «11، فرع 2»، والسؤال بلا فروع برقمه وحده.
export function questionLabeler(cells: BlueprintCell[]): (cell: BlueprintCell) => string {
  const counts = new Map<number, number>();
  for (const c of cells) counts.set(c.question, (counts.get(c.question) ?? 0) + 1);
  return (cell) => ((counts.get(cell.question) ?? 0) > 1 ? `${cell.question}، فرع ${cell.position}` : `${cell.question}`);
}

export const levelName = (level: string | null) => (level ? LEVEL_NAMES[level as Level] ?? level : "كل المستويات");
export const percent = (rate: number) => `${Math.round(rate * 100)}%`;

export const failure = (error: unknown, fallback: string) => accessMessage(error) ?? fallback;

export const useReadinessStore = defineStore("readiness", {
  state: () => ({
    blueprints: [] as ReadinessBlueprint[],
    listLoaded: false,
    current: "", // الجدول المعروض: ما يصل لغيره بعد تبديله يُهمَل
    map: null as ReadinessMap | null,
    loading: false,
    error: "",
    plan: null as ReviewPlan | null,
    planLoading: false,
    planError: "",
    exam: null as Paper | null, // آخر اختبار تجريبي للجدول المعروض: PDF وWord منه نفسه
    examLoading: false,
    examError: "",
  }),
  actions: {
    async loadBlueprints() {
      this.error = "";
      try {
        this.blueprints = await api.get<ReadinessBlueprint[]>("/readiness");
      } catch (error) {
        this.error = failure(error, "تعذر تحميل جداول المواصفات.");
      } finally {
        this.listLoaded = true;
      }
    },
    async select(slug: string) {
      this.current = slug;
      this.map = null;
      this.plan = null;
      this.exam = null;
      this.error = this.planError = this.examError = "";
      if (!slug) return;
      this.loading = true;
      try {
        const map = await api.get<ReadinessMap>(`/readiness/${encodeURIComponent(slug)}`);
        if (this.current === slug) this.map = map;
      } catch (error) {
        if (this.current === slug) this.error = failure(error, "تعذر تحميل خريطة الجاهزية.");
      } finally {
        if (this.current === slug) this.loading = false;
      }
    },
    async loadPlan(section: string, periods: number | null) {
      const slug = this.current;
      this.plan = null;
      this.planError = "";
      if (!slug || !section) return;
      this.planLoading = true;
      try {
        const path = `/readiness/${encodeURIComponent(slug)}/review?${query({ section, periods })}`;
        const plan = await api.get<ReviewPlan>(path);
        if (this.current === slug && plan.section === section) this.plan = plan;
      } catch (error) {
        if (this.current === slug) this.planError = failure(error, "تعذر حساب خطة المراجعة.");
      } finally {
        if (this.current === slug) this.planLoading = false;
      }
    },
    // اختبار بأوزان الجدول ومستوياته من مولّد الاختبار نفسه في صفحة التوليد؛ `fresh` نموذج آخر ببذرة جديدة.
    async mockExam(fresh = false): Promise<Paper | null> {
      const slug = this.current;
      if (!slug) return null;
      if (this.exam && !fresh) return this.exam;
      this.examLoading = true;
      this.examError = "";
      try {
        const paper = await api.get<Paper>(`/papers/exam?${query({ blueprint: slug })}`);
        if (this.current !== slug) return null;
        this.exam = paper;
        return paper;
      } catch (error) {
        if (this.current === slug) this.examError = failure(error, "تعذر توليد الاختبار التجريبي.");
        return null;
      } finally {
        if (this.current === slug) this.examLoading = false;
      }
    },
  },
});
