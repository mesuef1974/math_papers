import { defineStore } from "pinia";
import { api, ApiError } from "@/api/client";
import { accessMessage, type Graph } from "@/stores/papers";
import { prepPath } from "@/stores/preps";
import { sectionQuery } from "@/stores/sections";

// تهيئة الشعبة المتكيّفة (M5.2): قرار المعلم في اقتراح سؤالي تهيئة الحصة لشعبته، أو الاقتراح الحالي بأعداد سببه.
// القرار كله بضغطة ونهائي (لا تراجع)؛ والاعتماد يرسل بصمة ما عُرض (`digest`) فيرفضه الخادم 409 إن تغيّر الاقتراح بعد
// عرضه، وكذلك القرار المسبوق بغيره: تظهر رسالته ويُعاد تحميل اللوحة. أعداد بلا أسماء طلاب.
export type WarmupDecision = "approved" | "rejected";
export type WarmupReason = "no_results" | "mastered" | "no_item" | "covered";

export interface WarmupTarget {
  position: number; // موضع السؤال في التهيئة: 0 الأول، 1 الثاني
  lesson: string;
  example: number;
  page?: number | null; // صفحة المثال المطبوعة
  kind: string | null;
  misconception: string | null; // نوع الخطأ الأشيع بالعربية
  correct: number;
  total: number;
  stem: string;
  options: string[];
  graph?: Graph | null;
  option_graphs?: Graph[];
}

export interface WarmupOut {
  course: string;
  lesson: string;
  k: number;
  section: string;
  decision: WarmupDecision | null;
  decided_at: string | null;
  suggested: boolean;
  reason: WarmupReason | null;
  digest: string;
  targets: WarmupTarget[];
}

export const REASON_TEXT: Record<WarmupReason, string> = {
  no_results:
    "لا اقتراح: لا نتائج للشعبة في أمثلة الدرس قبل هذه الحصة بعد، فيبقى سؤالا التهيئة الافتراضيان.",
  mastered: "لا اقتراح: بلغت الشعبة عتبة الإتقان في كل مثال قيس قبل هذه الحصة، فيبقى سؤالا التهيئة الافتراضيان.",
  no_item:
    "لا اقتراح: لا بند لم يره طلاب الشعبة يصلح للشريحة من أمثلتها الضعيفة، فيبقى سؤالا التهيئة الافتراضيان.",
  covered: "لا اقتراح: سؤالا التهيئة الافتراضيان يسألان عن أضعف أمثلة الشعبة نفسها، فلا تغيير.",
};

// رقم آخر اختيار: ردّ متأخر لحصة أو شعبة سابقة يُهمل.
let ticket = 0;

export const useWarmupStore = defineStore("warmup", {
  state: () => ({
    path: "",
    section: "",
    data: null as WarmupOut | null,
    loading: false,
    sending: false,
    error: "",
    notice: "", // رسالة الخادم حين يرفض القرار (409)؛ تبقى بعد إعادة التحميل
  }),
  getters: {
    decision: (state) => state.data?.decision ?? null,
  },
  actions: {
    reset() {
      ticket += 1;
      this.$reset();
    },
    // بلا شعبة لا لوحة ولا طلب: كل شيء كما كان.
    async select(course: string, lesson: string, k: number, section: string) {
      this.reset();
      this.section = section;
      if (!section) return;
      this.path = `${prepPath(course, lesson, k)}/warmup`;
      await this.load();
    },
    async load() {
      if (!this.path) return;
      const mine = ticket;
      this.loading = true;
      this.error = "";
      try {
        const out = await api.get<WarmupOut>(`${this.path}${sectionQuery(this.section)}`);
        if (mine === ticket) this.data = out;
      } catch (error) {
        if (mine !== ticket) return;
        this.data = null;
        this.error =
          error instanceof ApiError && error.status === 404 && error.detail
            ? error.detail
            : (accessMessage(error) ?? "تعذر قراءة تهيئة الشعبة.");
      } finally {
        if (mine === ticket) this.loading = false;
      }
    },
    // الاقتراح كله اعتمادًا أو رفضًا بضغطة؛ 409 يعرض سبب الخادم ويعيد تحميل اللوحة على حالها الجديدة.
    async decide(approve: boolean) {
      if (!this.data || this.sending) return;
      const mine = ticket;
      this.sending = true;
      this.error = "";
      this.notice = "";
      try {
        const out = await api.post<WarmupOut>(this.path, {
          section: this.section,
          approve,
          digest: this.data.digest,
        });
        if (mine === ticket) this.data = out;
      } catch (error) {
        if (mine !== ticket) return;
        if (error instanceof ApiError && error.status === 409) {
          this.notice = error.detail || "تغيّرت حال تهيئة الشعبة: أعد النظر فيها.";
          await this.load();
        } else this.error = accessMessage(error) ?? "تعذر حفظ قرارك في التهيئة.";
      } finally {
        if (mine === ticket) this.sending = false;
      }
    },
  },
});
