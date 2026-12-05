import { defineStore } from "pinia";
import { api } from "@/api/client";
import { fileUrl, failureText, type PdfJob, type PdfStatus, pollJob } from "@/stores/pdf";
import { prepPath } from "@/stores/preps";

// بطاقات الخروج بأسماء الشعبة ورموزها (M7.1): الخادم يبني الملف في العامل من قائمة الشعبة، والواجهة تستطلع المهمة
// بمسارات /pdf نفسها ثم تنزّله. لا أسماء ولا رموز في الواجهة ولا في تخزين المتصفح: الطلب الشعبة والصيغة وحدهما.
export type CardsFormat = "pdf" | "docx";

const STATUS_TEXT: Record<PdfStatus, string> = {
  idle: "",
  queued: "في انتظار دور البطاقات",
  running: "تُبنى بطاقة لكل طالب في الخادم",
  done: "جاهزة، بدأ التنزيل",
  error: "",
};

export const useExitCardsStore = defineStore("exitCards", {
  state: () => ({
    status: "idle" as PdfStatus,
    format: "pdf" as CardsFormat,
    error: "",
  }),
  getters: {
    busy: (state) => state.status === "queued" || state.status === "running",
    statusText: (state) => STATUS_TEXT[state.status],
  },
  actions: {
    reset() {
      this.$reset();
    },
    async download(
      course: string,
      lesson: string,
      k: number,
      section: string,
      format: CardsFormat,
      open: (url: string) => void = (url) => window.location.assign(url),
    ) {
      if (this.busy) return;
      this.format = format;
      this.error = "";
      this.status = "queued";
      try {
        const job = await pollJob(
          () => api.post<PdfJob>(`${prepPath(course, lesson, k)}/exit-cards`, { section, format }),
          (status) => {
            this.status = status;
          },
        );
        if (job.status === "error") {
          this.status = "error";
          this.error = job.error || "تعذر بناء البطاقات.";
          return;
        }
        this.status = "done";
        open(fileUrl(job.id));
      } catch (error) {
        this.status = "error";
        this.error = failureText(error);
      }
    },
  },
});
