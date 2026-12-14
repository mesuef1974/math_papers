import type { Paper } from "@/stores/papers";

// حمولة ملف تقارير الأسبوع كما يبنيها `apps/planning/weekly_report.payload` (M9.2).
// unmeasured: أقل من ثلاث إجابات في الدرس، فلا حكم بمستوى (قرار المالك 2026-12-13) والعبارة من الخادم بعددها
export type MasteryLevel = "mastered" | "developing" | "not_yet" | "unmeasured";

export interface GuardianLesson {
  code: string;
  title: string;
  level: MasteryLevel;
  label: string; // عبارة المستوى من الخادم
  error: string; // عبارة الخطأ الأشيع، فارغة بلا خطأ
}

export interface GuardianReport {
  student: string;
  enrollment_no: string;
  lessons: GuardianLesson[];
  paper: Paper | null; // ورقة التدريب الخمسية، أو لا ورقة إن لم تصلح مسألة
  blank_after?: boolean; // صفحة فارغة عمدًا بعده فيبدأ التالي ورقة جديدة على الوجهين
}

export interface GuardianReports {
  grade: string;
  week_start: string; // ISO، الأحد
  week_end: string; // ISO، الخميس
  section: string;
  reports: GuardianReport[];
}
