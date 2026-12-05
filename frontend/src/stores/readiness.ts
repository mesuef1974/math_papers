import { defineStore } from "pinia";
import { api, ApiError } from "@/api/client";
import { accessMessage, query, type Level, type Paper, type QuestionKind } from "@/stores/papers";

// صفحة الجاهزية (M4.3): خريطة خانات جدول المواصفات × شعب المعلم، وخطة مراجعة شعبة، والاختبار التجريبي للجدول.
// قراءة فقط؛ الاختبار يُجلب هنا ولا يمسّ ورقة الصفحة الرئيسية في متجر الأوراق.

export type Band = "mastered" | "developing" | "not_yet";
// نطاق النسبة المقيسة من عتبات التغذية الراجعة في الخادم (`feedback.mastery_level`)
export const BAND_NAMES: Record<Band, string> = { mastered: "متقن", developing: "نامٍ", not_yet: "لم يتقن بعد" };
export const UNMEASURED = "لم تُقَس";
// أكبر عدد لحصص المراجعة يُطلب؛ نظير MAX_REVIEW_PERIODS في apps/planning/api.py
export const MAX_REVIEW_PERIODS = 60;

export interface ReadinessBlueprint {
  slug: string;
  title: string;
  course: string;
  assessment: string;
  total_marks: number;
  is_forecast: boolean;
  ready: boolean; // يُولَّد منه الاختبار؛ غير الجاهز للقياس وحده
}

export interface Reading {
  rate: number | null; // null: لم تُقَس، لا صفر
  correct: number;
  total: number;
  band: Band | null;
}

export interface ReadinessCell {
  question: number;
  position: number;
  lesson: string;
  kind: QuestionKind;
  marks: number;
  level: Level | null; // null: الخانة بلا مستوى تُقاس بكل مستويات درسها
  sections: Record<string, Reading>;
}

export interface ReadinessMap {
  blueprint: string;
  title: string;
  course: string;
  sections: string[];
  cells: ReadinessCell[];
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
  exam_before: string | null;
  days: string[];
  requested: number;
  shortfall: number;
  reason: string | null;
  periods: { date: string; blocks: { lesson: string; minutes: number }[] }[];
  lessons: ReviewLesson[];
}

/** النسبة المقيسة نصًّا: «67% (2 من 3)»، وغير المقيسة «لم تُقَس». */
export function readingText(reading: Reading): string {
  if (reading.rate === null) return UNMEASURED;
  return `${Math.round(reading.rate * 100)}% (${reading.correct} من ${reading.total})`;
}

function message(error: unknown, fallback: string): string {
  if (error instanceof ApiError && (error.status === 404 || error.status === 422) && error.detail) return error.detail;
  return accessMessage(error) ?? fallback;
}

// رقم آخر طلب لكل قراءة: تبديل الاختيار سريعًا لا يترك ردًّا متأخرًا لاختيار سابق.
let mapTicket = 0;
let planTicket = 0;
let examTicket = 0;

export const useReadinessStore = defineStore("readiness", {
  state: () => ({
    blueprints: [] as ReadinessBlueprint[],
    blueprintsLoaded: false,
    map: null as ReadinessMap | null,
    mapLoading: false,
    error: "",
    plan: null as ReviewPlan | null,
    planLoading: false,
    planError: "",
    exam: null as Paper | null, // الاختبار التجريبي المولَّد للجدول المختار: يُنزَّل منه PDF وWord معًا
    examLoading: false,
    examError: "",
  }),
  actions: {
    async loadBlueprints() {
      this.error = "";
      try {
        this.blueprints = await api.get<ReadinessBlueprint[]>("/readiness/blueprints");
        this.blueprintsLoaded = true;
      } catch (error) {
        this.error = message(error, "تعذر تحميل جداول المواصفات. أعد تحميل الصفحة.");
      }
    },
    // اختيار جدول آخر يُسقط خريطة السابق وخطته واختباره
    async loadMap(blueprint: string) {
      const ticket = ++mapTicket;
      this.map = null;
      this.clearPlan();
      this.clearExam();
      this.error = "";
      if (!blueprint) {
        this.mapLoading = false;
        return;
      }
      this.mapLoading = true;
      try {
        const map = await api.get<ReadinessMap>(`/readiness/${encodeURIComponent(blueprint)}`);
        if (ticket === mapTicket) this.map = map;
      } catch (error) {
        if (ticket === mapTicket) this.error = message(error, "تعذر تحميل خريطة الجاهزية.");
      } finally {
        if (ticket === mapTicket) this.mapLoading = false;
      }
    },
    clearPlan() {
      planTicket += 1;
      this.plan = null;
      this.planLoading = false;
      this.planError = "";
    },
    // الفارغ: حصص مراجعة نطاق الاختبار في الخطة الفصلية
    async loadPlan(blueprint: string, section: string, periods: number | null) {
      const ticket = ++planTicket;
      this.plan = null;
      this.planError = "";
      this.planLoading = true;
      try {
        const plan = await api.get<ReviewPlan>(
          `/readiness/${encodeURIComponent(blueprint)}/review-plan?${query({ section, periods })}`,
        );
        if (ticket === planTicket) this.plan = plan;
      } catch (error) {
        if (ticket === planTicket) this.planError = message(error, "تعذر حساب خطة المراجعة.");
      } finally {
        if (ticket === planTicket) this.planLoading = false;
      }
    },
    clearExam() {
      examTicket += 1;
      this.exam = null;
      this.examLoading = false;
      this.examError = "";
    },
    /** الاختبار التجريبي للجدول (`build_exam` بأوزانه ومستوياته)، مرة واحدة حتى يُطلب نموذج آخر؛ 409 تُعرض كما هي. */
    async ensureExam(blueprint: string): Promise<Paper | null> {
      if (this.exam?.blueprint === blueprint) return this.exam;
      const ticket = ++examTicket;
      this.exam = null;
      this.examError = "";
      this.examLoading = true;
      try {
        const exam = await api.get<Paper>(`/papers/exam?${query({ blueprint })}`);
        if (ticket !== examTicket) return null;
        this.exam = exam;
        return exam;
      } catch (error) {
        if (ticket === examTicket) this.examError = message(error, "تعذر توليد الاختبار التجريبي.");
        return null;
      } finally {
        if (ticket === examTicket) this.examLoading = false;
      }
    },
  },
});
