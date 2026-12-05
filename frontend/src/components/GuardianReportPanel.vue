<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import FileBuildActions from "@/components/FileBuildActions.vue";
import { localToday } from "@/stores/consents";
import type { FileActionsText } from "@/stores/fileBuild";
import {
  currentWeek,
  sundayOf,
  useGuardianReportStore,
  weekEnd,
} from "@/stores/guardianReport";

// تقرير الأسبوع لأولياء الأمور (M9.2 ب، قرار المالك 2026-12-05): تحت جدول طلاب الشعبة، يختار المعلم الأسبوع (أحده،
// افتراضه الأسبوع الجاري بالتاريخ المحلي) فيرى من يُبنى لهم تقرير ومن لا تقرير لهم لغياب الموافقة، ويبني ملف الشعبة
// ثم ينزّله. `version` عدّاد قراءات الشعبة: كل إعادة قراءة (بعد تسجيل موافقة أو سحبها) تعيد قراءة حالة الملف، فالسحب
// يحذفه على الخادم ولا يبقى رابطه. `students` و`consented` من قراءة الشعبة: يُعرضان ولو تعطّل العامل (503).
const props = defineProps<{
  course: string;
  section: string;
  students: number;
  consented: number;
  version?: unknown;
}>();

const report = useGuardianReportStore();
const today = localToday();
const week = ref(currentWeek());

// أي يوم يختاره المعلم يصير أحد أسبوعه، ولا يتجاوز الأسبوع الجاري: فلا يُطلب أسبوع لم يبدأ.
function pick(event: Event) {
  const input = event.target as HTMLInputElement;
  if (input.value) {
    const sunday = sundayOf(input.value);
    const latest = currentWeek();
    week.value = sunday > latest ? latest : sunday;
  }
  input.value = week.value;
}

watch(
  [() => props.course, () => props.section, week, () => props.version],
  ([course, section, sunday]) => void report.select(course, section, sunday),
  { immediate: true },
);
onBeforeUnmount(() => report.reset());

const consented = computed(() => report.consented ?? props.consented);
const without = computed(() => Math.max(props.students - consented.value, 0));
// لا شيء يُبنى: البناء يفشل على الخادم بلا تقرير، فالزر معطّل بسببه
const blocked = computed(() => {
  if (consented.value === 0)
    return "لا موافقة سارية في الشعبة: سجّل موافقات أولياء الأمور أولًا.";
  if (report.reports === 0)
    return "لا نتائج في هذا الأسبوع لمن لهم موافقة سارية: اختر أسبوعًا آخر.";
  return "";
});

const TEXT: FileActionsText = {
  build: "بناء التقارير",
  rebuild: "إعادة بناء التقارير",
  download: "تنزيل التقارير",
  busy: "تُبنى التقارير، وقد يستغرق ذلك دقائق…",
  stale:
    "التقارير المبنية قديمة: تغيّرت النتائج أو الموافقات بعد بنائها، فأعد بناءها لتنزيلها.",
};
</script>

<template>
  <section class="guardian" aria-labelledby="guardian-title">
    <h2 id="guardian-title">تقرير الأسبوع لأولياء الأمور</h2>
    <p class="hint" data-test="guardian-note">
      يُطبع الملف ويحمل كل طالب تقريره ورقًا، ولا يُرسل من المنصة. كل طالب يبدأ
      ورقة جديدة، فالملف آمن للطباعة على الوجهين. لا تقرير لطالب بلا موافقة
      ولي أمر سارية.
    </p>
    <div class="week">
      <label class="field">
        <span>الأسبوع</span>
        <input
          class="input"
          type="date"
          name="week"
          data-test="guardian-week"
          :value="week"
          :max="today"
          required
          @change="pick"
        />
      </label>
      <p class="range" data-test="guardian-range">
        من الأحد <bdi dir="ltr">{{ week }}</bdi> إلى الخميس
        <bdi dir="ltr">{{ weekEnd(week) }}</bdi>
      </p>
    </div>
    <ul class="counts" data-test="guardian-counts">
      <li v-if="report.reports !== null" data-test="guardian-reports">
        يُبنى تقرير لـ {{ report.reports }} من {{ consented }} لهم موافقة
        سارية: من له نتائج في الأسبوع.
      </li>
      <li v-else data-test="guardian-consented">
        لهم موافقة سارية: {{ consented }}.
      </li>
      <li data-test="guardian-without">
        لا تقرير لـ {{ without }} لغياب الموافقة.
      </li>
    </ul>
    <FileBuildActions
      :file="report"
      name="guardian"
      :text="TEXT"
      :blocked="blocked"
    />
  </section>
</template>

<style scoped>
.guardian {
  display: grid;
  gap: var(--space-3);
  margin-block-start: var(--space-5);
  padding-block-start: var(--space-4);
  border-block-start: var(--border);
}
.guardian h2 {
  margin: 0;
}
.hint {
  margin: 0;
  color: var(--color-ink-soft);
}
.week {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-3);
  align-items: end;
}
.week .field {
  flex: 0 1 220px;
}
.range {
  margin: 0;
  color: var(--color-ink);
}
.counts {
  margin: 0;
  padding-inline-start: var(--space-4);
  color: var(--color-ink);
}
</style>
