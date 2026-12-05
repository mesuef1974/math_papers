<script setup lang="ts">
import { onBeforeUnmount, watch } from "vue";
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
    <div class="actions">
      <button
        type="button"
        class="btn btn-secondary"
        :data-test="`${name}-build`"
        :disabled="file.busy || !!file.unavailable"
        :aria-describedby="file.unavailable ? `${name}-reason` : undefined"
        @click="file.request()"
      >
        {{ file.status === "stale" ? text.rebuild : text.build }}
      </button>
      <a v-if="file.url" class="btn btn-primary" :href="file.url" download>{{
        text.download
      }}</a>
    </div>
    <p v-if="file.unavailable" :id="`${name}-reason`" class="hint">
      {{ file.unavailable }}
    </p>
    <p v-else-if="file.busy" class="hint" role="status">{{ text.busy }}</p>
    <p v-else-if="file.status === 'stale'" class="hint" role="status">
      {{ text.stale }}
    </p>
    <p
      v-else-if="file.error || file.status === 'failed'"
      class="alert alert-error"
      role="alert"
    >
      {{ file.error || file.detail }}
    </p>
  </section>
</template>

<style scoped>
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
.hint {
  font-size: var(--print-small);
  color: var(--color-ink-soft);
}
</style>
