import { defineStore } from "pinia";
import { api } from "@/api/client";
import { fileUrl, failureText, type PdfJob, type PdfStatus, pollJob } from "@/stores/pdf";
import { prepPath } from "@/stores/preps";

// بطاقات الخروج بأسماء الشعبة ورموزها (M7.1): الخادم يبني الملف في العامل من قائمة الشعبة، والواجهة تستطلع المهمة
// بمسارات /pdf نفسها ثم تنزّله. لا أسماء ولا رموز في الواجهة ولا في تخزين المتصفح: الطلب الشعبة والصيغة وحدهما.
export type CardsFormat = "pdf" | "docx";
export const CARDS_POLL_LIMIT = 300; // ثوانٍ: مهمة العامل قد تنتظر دورها خلف باقات (`WORKER_STALE_AFTER` في pdf.py)

// رقم الطلب الحالي: مهمة طلب سابق (حصة أو شعبة غيّرها المعلم بعده) تُهمل ولا يُنزَّل ملفها.
let ticket = 0;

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
      ticket += 1;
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
      const mine = ++ticket;
      this.format = format;
      this.error = "";
      this.status = "queued";
      try {
        const job = await pollJob(
          () => api.post<PdfJob>(`${prepPath(course, lesson, k)}/exit-cards`, { section, format }),
          (status) => {
            if (mine === ticket) this.status = status;
          },
          CARDS_POLL_LIMIT,
        );
        if (mine !== ticket) return;
        if (job.status === "error") {
          this.status = "error";
          this.error = job.error || "تعذر بناء البطاقات.";
          return;
        }
        this.status = "done";
        open(fileUrl(job.id));
      } catch (error) {
        if (mine !== ticket) return;
        this.status = "error";
        this.error = failureText(error);
      }
    },
  },
});
