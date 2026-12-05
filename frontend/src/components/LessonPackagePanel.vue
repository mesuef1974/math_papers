<script setup lang="ts">
import PeriodFilePanel from "@/components/PeriodFilePanel.vue";
import { useLessonPackageStore } from "@/stores/lessonPackage";
import type { PeriodFileText } from "@/stores/periodFile";

// باقة الحصة: لوحة ملف الحصة بمتجر الباقة. `section` شعبة المعلم (M5.2) و`decision` قراره في تهيئتها.
defineProps<{
  course: string;
  lesson: string;
  k: number;
  version?: unknown;
  section?: string;
  decision?: string | null;
}>();

const pack = useLessonPackageStore();
const TEXT: PeriodFileText = {
  title: "باقة الحصة",
  hint: "ملف مضغوط واحد: التحضير وأوراق الحصة ومفاتيحها، ومعها العرض في حصص الدروس.",
  build: "جهّز الباقة",
  rebuild: "أعد بناء الباقة",
  download: "نزّل الباقة",
  busy: "تُبنى الباقة، وقد يستغرق ذلك دقائق…",
  stale: "الباقة المبنية قديمة: تغيّر التحضير بعدها.",
};
</script>

<template>
  <PeriodFilePanel :store="pack" name="package" :text="TEXT" v-bind="$props" />
</template>
