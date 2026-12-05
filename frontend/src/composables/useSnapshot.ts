import { computed, onBeforeUnmount, onMounted, ref, type Ref } from "vue";
import { api, ApiError } from "@/api/client";

// المشغّل يرسل كل 5 دقائق على الأقل؛ ما تجاوز هذا يعني أن الجهاز مطفأ أو الإرسال متعطل.
export const STALE_MS = 12 * 60_000;

/** لقطة يرسلها جهاز المالك (البث الحي، الخطة): قراءة دورية تتوقف والتبويب مخفي، وتحذير حين ينقطع الإرسال. */
export function useSnapshot<T extends { received_at: string | null }>(path: string, refreshMs: number) {
  const data = ref(null) as Ref<T | null>;
  const error = ref("");
  const now = ref(Date.now());
  let timer: number | undefined;

  async function load() {
    if (document.hidden) return;
    try {
      data.value = await api.get<T>(path);
      error.value = "";
    } catch (failure) {
      const forbidden = failure instanceof ApiError && failure.status === 403;
      if (forbidden) data.value = null;
      error.value = forbidden ? "هذه الصفحة للمشرف العام فقط." : "تعذّر التحديث؛ تُعاد المحاولة تلقائيًا.";
    }
    now.value = Date.now();
  }

  onMounted(() => {
    void load();
    timer = window.setInterval(load, refreshMs);
    document.addEventListener("visibilitychange", load);
  });
  onBeforeUnmount(() => {
    window.clearInterval(timer);
    document.removeEventListener("visibilitychange", load);
  });

  const received = computed(() => (data.value?.received_at ? new Date(data.value.received_at) : null));
  const stale = computed(() => !!received.value && now.value - received.value.getTime() > STALE_MS);
  return { data, error, received, stale };
}
