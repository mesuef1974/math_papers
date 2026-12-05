import { defineStore } from "pinia";
import { computed } from "vue";
import { localToday } from "@/stores/consents";
import { useFileBuild, type FileOut } from "@/stores/fileBuild";

export { POLL_MS } from "@/stores/fileBuild";

// تقرير الطالب الأسبوعي لأولياء الأمور (M9.2، قرار المالك 2026-12-05): ملف PDF واحد لشعبة المعلم في مقرر وأسبوع،
// يُبنى مهمة خلفية من `/guardian-reports/<مقرر>` ويُنزَّل من التطبيق (`useFileBuild`)، ويطبعه المعلم فيحمله الطالب.
// الخادم يقدّم ملف الأسبوع الجاهز وحده: القديم (تغيّرت النتائج أو الموافقات بعد بنائه) يُعاد بناؤه ولا يُنزَّل.
// الأعداد وحدها في الرد: لا أسماء.
export const MAX_POLLS = 150; // خمس دقائق: حد مهمة العامل

export interface GuardianReportOut extends FileOut {
  week_start: string;
  week_end: string;
  consented: number; // طلاب الشعبة ذوو الموافقة السارية في العام
  reports: number; // من له منهم نتائج في الأسبوع: من يُبنى له تقرير
}

// الأسبوع أحده (YYYY-MM-DD) بالتاريخ المحلي: الحساب على `Date` محلي و`localToday` لا `toISOString` بتوقيت UTC.
function parse(day: string): Date {
  const [year, month, date] = day.split("-").map(Number);
  return new Date(year, month - 1, date);
}

export function addDays(day: string, days: number): string {
  const at = parse(day);
  at.setDate(at.getDate() + days);
  return localToday(at);
}

// أحد الأسبوع الذي فيه اليوم: الجمعة والسبت من الأسبوع الذي انتهى قبلهما.
export const sundayOf = (day: string) => addDays(day, -parse(day).getDay());
export const weekEnd = (sunday: string) => addDays(sunday, 4); // الخميس
export const currentWeek = (now: Date = new Date()) => sundayOf(localToday(now));

export const useGuardianReportStore = defineStore("guardianReport", () => {
  const file = useFileBuild<GuardianReportOut>({
    requestFailed: "تعذر طلب تقارير الأسبوع.",
    readFailed: "تعذر قراءة حالة تقارير الأسبوع.",
    maxPolls: MAX_POLLS,
    downloadable: ["ready"],
    shownErrors: [404, 422], // مقرر مجهول، وأسبوع ليس أحدًا أو لم يبدأ
  });
  const consented = computed(() => file.out.value?.consented ?? null);
  const reports = computed(() => file.out.value?.reports ?? null);

  // نطاق التقارير: المقرر والشعبة وأحد الأسبوع؛ ناقصه لا يُقرأ.
  async function select(course: string, section: string, week: string) {
    if (!course || !section || !week) {
      file.reset();
      return;
    }
    await file.open({
      path: `/guardian-reports/${encodeURIComponent(course)}`,
      query: `?${new URLSearchParams({ section, week })}`,
      body: { section, week },
    });
  }

  return { ...file, consented, reports, select };
});
