import { defineStore } from "pinia";
import { api, ApiError } from "@/api/client";
import { accessMessage } from "@/stores/papers";

// موافقة ولي الأمر لطلاب شعبة المعلم (M9.1، قرار المالك 2026-12-05): قراءة وتسجيل وسحب عبر `/consents/<مقرر>`.
// الموافقة للعام الدراسي، والمقرر يحدد عامه. الأسماء في ذاكرة الصفحة وحدها: لا localStorage ولا sessionStorage،
// و`clear()` عند مغادرة الصفحة. لا بيان لولي الأمر: النموذج الورقي عند المدرسة.
export type ConsentStatus = "active" | "withdrawn" | "none";

export interface ConsentStudent {
  enrollment_no: string;
  first_name: string;
  last_name: string;
  status: ConsentStatus;
  received_on: string | null;
  withdrawn_on: string | null;
}

export interface SectionConsents {
  course: string;
  academic_year: string;
  section: string;
  consented: number;
  students: ConsentStudent[];
}

interface Target {
  course: string;
  section: string;
}

// رسالة الخادم كما هي لـ 403 (شعبة ليست للمعلم) و404 (رقم قيد ليس فيها) و422 (تاريخ بعد اليوم).
function message(error: unknown, fallback: string): string {
  if (
    error instanceof ApiError &&
    (error.status === 404 || error.status === 422) &&
    error.detail
  )
    return error.detail;
  return accessMessage(error) ?? fallback;
}

// اليوم بالتاريخ المحلي YYYY-MM-DD: `toISOString` بتوقيت UTC فيعطي أمس قبل الثالثة فجرًا في قطر.
export function localToday(now: Date = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

const path = (course: string) => `/consents/${encodeURIComponent(course)}`;
const same = (a: Target | null, b: Target) =>
  !!a && a.course === b.course && a.section === b.section;

// رقم آخر قراءة: تبديل الشعبة سريعًا لا يترك ردًّا متأخرًا لشعبة سابقة.
let ticket = 0;

export const useConsentsStore = defineStore("consents", {
  state: () => ({
    target: null as Target | null,
    data: null as SectionConsents | null,
    // يزيد مع كل قراءة ناجحة: ما يتبع الشعبة (لوحة تقرير الأسبوع) يعيد قراءته بعد كل تسجيل أو سحب
    reads: 0,
    loading: false,
    saving: false,
    // خطأ القراءة وحده؛ خطأ التسجيل أو السحب في `actionError` فيبقى ظاهرًا بعد إعادة القراءة التي تليه.
    error: "",
    actionError: "",
    notice: "",
  }),
  actions: {
    clear() {
      ticket += 1;
      this.target = null;
      this.data = null;
      this.loading = false;
      this.error = "";
      this.actionError = "";
      this.notice = "";
    },
    async select(course: string, section: string) {
      this.clear();
      if (!course || !section) return;
      this.target = { course, section };
      await this.load();
    },
    async load() {
      const target = this.target;
      if (!target) return;
      const mine = ++ticket;
      this.error = "";
      this.loading = true;
      try {
        const data = await api.get<SectionConsents>(
          `${path(target.course)}?${new URLSearchParams({ section: target.section })}`,
        );
        if (mine === ticket) {
          this.data = data;
          this.reads += 1;
        }
      } catch (error) {
        if (mine === ticket) {
          this.data = null;
          this.error = message(error, "تعذر تحميل طلاب الشعبة.");
        }
      } finally {
        if (mine === ticket) this.loading = false;
      }
    },
    // يعيد true حين قبل الخادم الطلب. بعد النجاح والخطأ معًا تُعاد القراءة إن بقيت الشعبة نفسها مختارة.
    async write(
      target: Target,
      send: () => Promise<{ students: number }>,
      done: (changed: number) => string,
      fallback: string,
    ): Promise<boolean> {
      this.saving = true;
      this.actionError = "";
      this.notice = "";
      let ok = false;
      try {
        const { students } = await send();
        if (same(this.target, target)) this.notice = done(students);
        ok = true;
      } catch (error) {
        if (same(this.target, target))
          this.actionError = message(error, fallback);
      } finally {
        this.saving = false;
      }
      if (same(this.target, target)) await this.load();
      return ok;
    },
    async record(enrollmentNos: string[], receivedOn: string): Promise<boolean> {
      const target = this.target;
      if (!target || !enrollmentNos.length) return false;
      return this.write(
        target,
        () =>
          api.post<{ students: number }>(path(target.course), {
            section: target.section,
            received_on: receivedOn,
            enrollment_nos: enrollmentNos,
          }),
        (n) =>
          n ? `سُجِّلت موافقة ${n} من الطلاب.` : "موافقات المختارين مسجَّلة من قبل.",
        "تعذر تسجيل الموافقة.",
      );
    },
    async withdraw(enrollmentNo: string): Promise<boolean> {
      const target = this.target;
      if (!target) return false;
      return this.write(
        target,
        () =>
          api.post<{ students: number }>(`${path(target.course)}/withdraw`, {
            section: target.section,
            enrollment_no: enrollmentNo,
          }),
        (n) => (n ? "سُحبت الموافقة." : "الموافقة مسحوبة من قبل."),
        "تعذر سحب الموافقة.",
      );
    },
  },
});
