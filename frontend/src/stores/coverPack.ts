import { definePeriodFileStore } from "@/stores/periodFile";

// حزمة المعلم البديل (M6.2، قرار المالك 2026-12-05): صفحة سير الحصة والعرض والورقة الصفية وبطاقة الخروج ومفتاحهما في
// ملف مضغوط واحد لمن يغطّي الحصة، ومع شعبة للمعلم بعرضها وسير حصتها بتهيئتها المعتمدة كالباقة.
export const useCoverPackStore = definePeriodFileStore("coverPack", {
  route: "cover-pack",
  requestFailed: "تعذر طلب حزمة المعلم البديل.",
  readFailed: "تعذر قراءة حالة حزمة المعلم البديل.",
});
