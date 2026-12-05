import { computed, ref, shallowRef } from "vue";
import { api, API_BASE, ApiError } from "@/api/client";
import { accessMessage } from "@/stores/papers";

// ملف يبنيه العامل ويُنزَّل من التطبيق، المصدر الواحد لكل متاجره (الحزمة العلاجية وباقة الحصة وحزمة المعلم البديل
// وتقارير الأسبوع): تُقرأ حالة النطاق المختار، ويُطلب البناء فيُستطلع حتى الجاهز أو الفشل، و503 (لا وسيط) يعطّل الطلب
// بسبب الخادم. لكل متجر رقم طلبه ومؤقته: رد متأخر لنطاق سابق يُهمل، ولوحتا الصفحة الواحدة لا تلغي إحداهما الأخرى.
// المتجر يركّبه داخل `defineStore(id, () => ...)` ويضيف إليه اختيار نطاقه وما يخصّه من الرد.
export const POLL_MS = 2000;

export type FileStatus = "idle" | "pending" | "ready" | "stale" | "failed";

export interface FileOut {
  status: FileStatus;
  detail: string;
}

// موضع الملف: مسار حالته ولاحقة استعلامه (والتنزيل `<المسار>/download<اللاحقة>`)، وجسم طلب البناء إن كان للمسار
// جسم؛ وبلا جسم يُطلب البناء من المسار باللاحقة نفسها بجسم فارغ.
export interface FileTarget {
  path: string;
  query: string;
  body?: Record<string, string>;
}

export interface FileBuildOptions {
  requestFailed: string;
  readFailed: string;
  maxPolls: number; // حد الاستطلاع: حد مهمة العامل
  downloadable: readonly FileStatus[]; // الحالات التي يقدّم الخادم فيها الملف
  shownErrors?: readonly number[]; // رموز خطأ رسالة الخادم فيها للمعلم فتُعرض كما هي (كـ 422 للنطاق المرفوض)
}

export const TOO_LONG = "استغرق البناء أطول من المتوقع. أعد الطلب بعد قليل.";

export function useFileBuild<Out extends FileOut>(options: FileBuildOptions) {
  let ticket = 0;
  let timer: ReturnType<typeof setTimeout> | null = null;

  const target = shallowRef<FileTarget | null>(null);
  const out = shallowRef<Out | null>(null); // آخر رد كما هو: ما يخصّ كل ملف يُقرأ منه
  const status = ref<FileStatus>("idle");
  const detail = ref("");
  const error = ref("");
  const unavailable = ref(""); // سبب تعطيل الزر (503)
  const sending = ref(false);
  const polls = ref(0);

  const busy = computed(() => sending.value || status.value === "pending");
  const url = computed(() => {
    const at = target.value;
    return at && options.downloadable.includes(status.value)
      ? `${API_BASE}${at.path}/download${at.query}`
      : "";
  });

  function stop() {
    if (timer !== null) clearTimeout(timer);
    timer = null;
  }

  function reset() {
    ticket += 1;
    stop();
    target.value = null;
    out.value = null;
    status.value = "idle";
    detail.value = "";
    error.value = "";
    unavailable.value = "";
    sending.value = false;
    polls.value = 0;
  }

  function apply(reply: Out) {
    stop();
    out.value = reply;
    status.value = reply.status;
    detail.value = reply.detail;
    if (reply.status === "pending") timer = setTimeout(() => void poll(), POLL_MS);
  }

  function fail(problem: unknown, fallback: string) {
    status.value = "idle";
    detail.value = "";
    if (problem instanceof ApiError && problem.status === 503 && problem.detail)
      unavailable.value = problem.detail;
    else if (
      problem instanceof ApiError &&
      problem.detail &&
      options.shownErrors?.includes(problem.status)
    )
      error.value = problem.detail;
    else error.value = accessMessage(problem) ?? fallback;
  }

  async function poll() {
    const at = target.value;
    if (!at) return;
    const mine = ticket;
    timer = null;
    polls.value += 1;
    if (polls.value > options.maxPolls) {
      status.value = "idle";
      detail.value = "";
      error.value = TOO_LONG;
      return;
    }
    try {
      const reply = await api.get<Out>(`${at.path}${at.query}`);
      if (mine === ticket) apply(reply);
    } catch (problem) {
      if (mine === ticket) fail(problem, options.readFailed);
    }
  }

  // نطاق جديد: تُقرأ حالته فيظهر البناء الجاري أو الجاهز أو تعطّل الخدمة
  async function open(next: FileTarget) {
    reset();
    target.value = next;
    await poll();
  }

  async function request() {
    const at = target.value;
    if (!at || busy.value || unavailable.value) return;
    const mine = ++ticket;
    stop();
    sending.value = true;
    status.value = "idle";
    detail.value = "";
    error.value = "";
    polls.value = 0;
    try {
      const reply = at.body
        ? await api.post<Out>(at.path, at.body)
        : await api.post<Out>(`${at.path}${at.query}`, {});
      if (mine === ticket) apply(reply);
    } catch (problem) {
      if (mine === ticket) fail(problem, options.requestFailed);
    } finally {
      if (mine === ticket) sending.value = false;
    }
  }

  return {
    target,
    out,
    status,
    detail,
    error,
    unavailable,
    sending,
    polls,
    busy,
    url,
    reset,
    open,
    poll,
    request,
  };
}

// نصوص أزرار الملف (`FileBuildActions.vue`): البناء وإعادته والتنزيل، ورسالتا البناء الجاري والقِدم.
export interface FileActionsText {
  build: string;
  rebuild: string;
  download: string;
  busy: string;
  stale: string;
}

// ما تقرؤه أزرار الملف (`FileBuildActions.vue`) من أي متجر ركّب `useFileBuild`.
export interface FileBuildView {
  status: FileStatus;
  detail: string;
  error: string;
  unavailable: string;
  busy: boolean;
  url: string;
  request(): Promise<void>;
}
