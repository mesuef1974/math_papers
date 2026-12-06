import { computed } from "vue";
import { defineStore } from "pinia";
import { API_BASE } from "@/api/client";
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

  // رابط تنزيل الحزمة Word بالأوراق والأسماء والرموز نفسها (M7.1 ب): رابط PDF نفسه بصيغة docx، ولا رابط إلا للجاهز
  const wordUrl = computed(() => {
    const at = file.target.value;
    if (!at || !file.url.value) return "";
    const params = new URLSearchParams(at.query);
    params.set("format", "docx");
    return `${API_BASE}${at.path}/download?${params}`;
  });

  function select(course: string, lesson: string, section: string) {
    return file.open({
      path: `/remedial-packs/${encodeURIComponent(course)}/${encodeURIComponent(lesson)}`,
      query: `?${new URLSearchParams({ section })}`,
      body: { section },
    });
  }

  return { ...file, wordUrl, select };
});
