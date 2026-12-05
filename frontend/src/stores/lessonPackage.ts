import { definePeriodFileStore } from "@/stores/periodFile";

export { MAX_POLLS, POLL_MS, type PackageOut, type PackageStatus } from "@/stores/periodFile";

// باقة الحصة: التحضير وأوراق الحصة ومفاتيحها والعرض في ملف مضغوط واحد، ومع شعبة للمعلم (M5.2) بتهيئتها المعتمدة.
export const useLessonPackageStore = definePeriodFileStore("lessonPackage", {
  route: "package",
  requestFailed: "تعذر طلب باقة الحصة.",
  readFailed: "تعذر قراءة حالة باقة الحصة.",
});
