import { defineStore } from "pinia";
import { computed } from "vue";
import {
  useFileBuild,
  type FileActionsText,
  type FileOut,
  type FileStatus,
} from "@/stores/fileBuild";
import { prepPath } from "@/stores/preps";
import { sectionQuery } from "@/stores/sections";

export { POLL_MS } from "@/stores/fileBuild";

// ملف حصة المعلم المضغوط (باقة الحصة وحزمة المعلم البديل): فهرسه قبل التنزيل، وبناء ملفه مهمة خلفية تُستطلع حالتها ثم
// يُنزَّل من التطبيق (`useFileBuild`). ومع شعبة للمعلم `?section=` في الحالة والطلب والتنزيل: ملفها بتهيئتها المعتمدة،
// وبلا شعبة كما كان. والملف القديم يُنزَّل كالجاهز حتى يُعاد بناؤه.
export const MAX_POLLS = 300; // عشر دقائق: ملف لكل ورقة

export type PackageStatus = FileStatus;

export interface PackageOut extends FileOut {
  sheets: string[];
  notes: string[];
}

// نصوص لوحة الملف (`PeriodFilePanel.vue`): العنوان وسطره ثم نصوص الأزرار.
export interface PeriodFileText extends FileActionsText {
  title: string;
  hint: string;
}

export interface PeriodFileOptions {
  route: string; // آخر المسار بعد الحصة: `package` أو `cover-pack`
  requestFailed: string;
  readFailed: string;
}

export function definePeriodFileStore(id: string, options: PeriodFileOptions) {
  return defineStore(id, () => {
    const file = useFileBuild<PackageOut>({
      requestFailed: options.requestFailed,
      readFailed: options.readFailed,
      maxPolls: MAX_POLLS,
      downloadable: ["ready", "stale"],
    });
    const sheets = computed(() => file.out.value?.sheets ?? []);
    const notes = computed(() => file.out.value?.notes ?? []);

    function select(course: string, lesson: string, k: number, section = "") {
      return file.open({
        path: `${prepPath(course, lesson, k)}/${options.route}`,
        query: sectionQuery(section),
      });
    }

    return { ...file, sheets, notes, select };
  });
}

export type PeriodFileStore = ReturnType<ReturnType<typeof definePeriodFileStore>>;
