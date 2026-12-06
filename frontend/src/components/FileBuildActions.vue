<script setup lang="ts">
import { computed } from "vue";
import type { FileActionsText, FileBuildView } from "@/stores/fileBuild";

// أزرار ملف يبنيه العامل وحالته، لكل لوحة ملف (باقة الحصة وحزمة المعلم البديل وتقارير الأسبوع): زر البناء (وإعادته
// للقديم)، ورابط التنزيل حين يقدّمه الخادم، ثم سطر واحد: سبب تعطيل الزر، أو البناء الجاري، أو القِدم، أو الخطأ.
// سبب التعطيل 503 من الخادم، أو `blocked` من اللوحة (لا شيء يُبنى). `name` بادئة المعرّفات وعلامات الاختبار.
const props = defineProps<{
  file: FileBuildView;
  name: string;
  text: FileActionsText;
  blocked?: string;
}>();

const reason = computed(() => props.file.unavailable || props.blocked || "");
</script>

<template>
  <div class="actions">
    <button
      type="button"
      class="btn btn-secondary"
      :data-test="`${name}-build`"
      :disabled="file.busy || !!reason"
      :aria-describedby="reason ? `${name}-reason` : undefined"
      @click="file.request()"
    >
      {{ file.status === "stale" ? text.rebuild : text.build }}
    </button>
    <a v-if="file.url" class="btn btn-primary" :href="file.url" download>{{
      text.download
    }}</a>
  </div>
  <p v-if="reason" :id="`${name}-reason`" class="hint">
    {{ reason }}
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
