import { defineStore } from "pinia";
import { useFileBuild, type FileOut } from "@/stores/fileBuild";

export { POLL_MS } from "@/stores/fileBuild";

// الحزمة العلاجية لشعبة في درس: البناء مهمة خلفية، والواجهة تطلبه وتستطلع حالته ثم تعرض رابط التنزيل من التطبيق
// (`useFileBuild`). لا أسماء ولا ملف في تخزين المتصفح.
export const MAX_POLLS = 150; // خمس دقائق: حد مهمة العامل

export const useRemedialStore = defineStore("remedial", () => {
  const file = useFileBuild<FileOut>({
    requestFailed: "تعذر طلب الأوراق العلاجية.",
    readFailed: "تعذر قراءة حالة الأوراق العلاجية.",
    maxPolls: MAX_POLLS,
    downloadable: ["ready"],
  });

  function select(course: string, lesson: string, section: string) {
    return file.open({
      path: `/remedial-packs/${encodeURIComponent(course)}/${encodeURIComponent(lesson)}`,
      query: `?${new URLSearchParams({ section })}`,
      body: { section },
    });
  }

  return { ...file, select };
});
