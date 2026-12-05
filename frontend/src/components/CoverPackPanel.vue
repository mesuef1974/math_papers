<script setup lang="ts">
import PeriodFilePanel from "@/components/PeriodFilePanel.vue";
import { useCoverPackStore } from "@/stores/coverPack";
import type { PeriodFileText } from "@/stores/periodFile";

// حزمة المعلم البديل (M6.2، قرار المالك 2026-12-05): لوحة مستقلة تحت باقة الحصة بفهرسها وسطور «ليس في الحزمة» قبل
// التنزيل، وتتبع الشعبة المختارة فعرضها وسير حصتها بتهيئتها المعتمدة.
defineProps<{
  course: string;
  lesson: string;
  k: number;
  version?: unknown;
  section?: string;
  decision?: string | null;
}>();

const cover = useCoverPackStore();
const TEXT: PeriodFileText = {
  title: "حزمة المعلم البديل",
  hint:
    "لمن يغطّي الحصة: ملف مضغوط واحد فيه صفحة سير الحصة والورقة الصفية وبطاقة الخروج ومفتاحهما، " +
    "ومعها العرض في حصص الدروس، وللشعبة المختارة بتهيئتها المعتمدة.",
  build: "جهّز الحزمة",
  rebuild: "أعد بناء الحزمة",
  download: "نزّل الحزمة",
  busy: "تُبنى الحزمة، وقد يستغرق ذلك دقائق…",
  stale: "الحزمة المبنية قديمة: تغيّر التحضير بعدها.",
};
</script>

<template>
  <PeriodFilePanel :store="cover" name="cover" :text="TEXT" v-bind="$props" />
</template>
