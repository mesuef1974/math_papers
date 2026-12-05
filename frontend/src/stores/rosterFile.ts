import { defineStore } from "pinia";
import { api } from "@/api/client";
import { fileUrl, failureText, type PdfJob, type PdfStatus, pollJob } from "@/stores/pdf";

// ملف بأسماء شعبة المعلم يبنيه العامل (بطاقات الخروج M7.1، ونسخ الطلاب من ورقة محفوظة M7.1 ب2): الطلب ثم استطلاع
// المهمة بمسارات /pdf نفسها ثم التنزيل. لا أسماء ولا رموز في الواجهة ولا في تخزين المتصفح: الطلب الشعبة والصيغة وما
// يحدد الورقة وحدها. لكل متجر رقم طلبه في نطاقه: مهمة طلب سابق (حصة أو شعبة أو ورقة غيّرها المعلم بعده) تُهمل.
export type RosterFormat = "pdf" | "docx";
export const ROSTER_POLL_LIMIT = 300; // ثوانٍ: مهمة العامل قد تنتظر دورها خلف باقات (`WORKER_STALE_AFTER` في pdf.py)

export interface RosterFileOptions<P> {
  path: (params: P) => string;
  body: (params: P) => Record<string, unknown>; // بلا الصيغة: يضيفها المتجر
  queued: string;
  running: string;
  failed: string;
}

export function defineRosterFileStore<P>(id: string, options: RosterFileOptions<P>) {
  let ticket = 0;
  const statusText: Record<PdfStatus, string> = {
    idle: "",
    queued: options.queued,
    running: options.running,
    done: "جاهز، بدأ التنزيل",
    error: "",
  };
  return defineStore(id, {
    state: () => ({
      status: "idle" as PdfStatus,
      format: "pdf" as RosterFormat,
      error: "",
    }),
    getters: {
      busy: (state) => state.status === "queued" || state.status === "running",
      statusText: (state) => statusText[state.status],
    },
    actions: {
      reset() {
        ticket += 1;
        this.$reset();
      },
      async download(params: P, format: RosterFormat, open: (url: string) => void = (url) => window.location.assign(url)) {
        if (this.busy) return;
        const mine = ++ticket;
        this.format = format;
        this.error = "";
        this.status = "queued";
        try {
          const job = await pollJob(
            () => api.post<PdfJob>(options.path(params), { ...options.body(params), format }),
            (status) => {
              if (mine === ticket) this.status = status;
            },
            ROSTER_POLL_LIMIT,
          );
          if (mine !== ticket) return;
          if (job.status === "error") {
            this.status = "error";
            this.error = job.error || options.failed;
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
}
