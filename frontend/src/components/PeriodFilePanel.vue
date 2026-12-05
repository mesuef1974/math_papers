<script setup lang="ts">
import { onBeforeUnmount, watch } from "vue";
import FileBuildActions from "@/components/FileBuildActions.vue";
import type { PeriodFileStore, PeriodFileText } from "@/stores/periodFile";

// لوحة ملف حصة المعلم (باقة الحصة وحزمة المعلم البديل): الفهرس وملاحظاته قبل التنزيل، ثم طلب البناء والتنزيل.
// `version` يتغير مع تعديل التحضير، و`section` شعبة المعلم و`decision` قراره في تهيئتها: كلها تغيّر الملف فتُقرأ حالته
// من جديد. `name` بادئة المعرّفات وعلامات الاختبار، فلكل لوحة في الصفحة معرّفاتها.
const props = defineProps<{
  store: PeriodFileStore;
  name: string;
  text: PeriodFileText;
  course: string;
  lesson: string;
  k: number;
  version?: unknown;
  section?: string;
  decision?: string | null;
}>();

const file = props.store;

watch(
  () => [props.course, props.lesson, props.k, props.version, props.section, props.decision],
  () => void file.select(props.course, props.lesson, props.k, props.section ?? ""),
  { immediate: true },
);
onBeforeUnmount(() => file.reset());
</script>

<template>
  <section class="period-file" :aria-labelledby="`${name}-title`">
    <h3 :id="`${name}-title`">{{ text.title }}</h3>
    <p class="hint">{{ text.hint }}</p>
    <ul v-if="file.sheets.length" :data-test="`${name}-sheets`">
      <li v-for="title in file.sheets" :key="title">{{ title }}</li>
    </ul>
    <ul v-if="file.notes.length" class="hint" :data-test="`${name}-notes`">
      <li v-for="note in file.notes" :key="note">{{ note }}</li>
    </ul>
    <FileBuildActions :file="file" :name="name" :text="text" />
  </section>
</template>

<style scoped>
.hint {
  font-size: var(--print-small);
  color: var(--color-ink-soft);
}
</style>
