import { defineRosterFileStore, type RosterFormat } from "@/stores/rosterFile";

// نسخ الطلاب من اختبار قصير محفوظ (M7.1 ب2): نسخة لكل طالب في الشعبة باسمه ورمز ورقته بالنموذج المختار، ثم مفتاح كل
// نموذج؛ يبني الخادم الملف في العامل وتستطلعه الواجهة ثم تنزّله (`rosterFile.ts`). الطلب الورقة والشعبة والنموذج والصيغة.
export type CopiesFormat = RosterFormat;
export type CopiesForm = "A" | "B" | "alternate";

export const COPIES_FORMS: { form: CopiesForm; label: string }[] = [
  { form: "A", label: "النموذج أ للجميع" },
  { form: "B", label: "النموذج ب للجميع" },
  { form: "alternate", label: "تناوب أ وب بترتيب رقم القيد" },
];

export interface CopiesRequest {
  pk: number;
  section: string;
  form: CopiesForm;
}

export const useStudentCopiesStore = defineRosterFileStore<CopiesRequest>("studentCopies", {
  path: ({ pk }) => `/saved/${pk}/copies`,
  body: ({ section, form }) => ({ section, form }),
  queued: "في انتظار دور النسخ",
  running: "تُبنى نسخة لكل طالب في الخادم",
  failed: "تعذر بناء النسخ.",
});
