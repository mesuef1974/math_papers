<script setup lang="ts">
import { isReady, NOT_READY_NOTE, useCoursesStore, type Readiness } from "@/stores/courses";

// اختيار المقرر: مصدر واحد للصفحات كلها، ولا يظهر حين لا بديل.
// `requires` شرط الجاهزية (المولّدات افتراضًا، والخطة الفصلية للنتائج وسوء الفهم): من لا يستوفيه معطّل بنصه.
// بلا `modelValue` يكتب الاختيار في متجر المقررات؛ ومعه (v-model) تملك الصفحة اختيارها وتظهر القائمة ولو لمقرر واحد.
const props = withDefaults(defineProps<{ disabled?: boolean; requires?: Readiness; modelValue?: string }>(), {
  requires: "has_generators",
  modelValue: undefined,
});
const emit = defineEmits<{ "update:modelValue": [slug: string] }>();
const courses = useCoursesStore();

function change(event: Event) {
  const slug = (event.target as HTMLSelectElement).value;
  if (props.modelValue === undefined) courses.select(slug);
  else emit("update:modelValue", slug);
}
</script>

<template>
  <label v-if="courses.courses.length > 1 || modelValue !== undefined" class="field course">
    المقرر
    <select
      class="select"
      name="course"
      :value="modelValue ?? courses.selected"
      :disabled="disabled"
      :required="modelValue !== undefined"
      @change="change"
    >
      <option v-if="modelValue !== undefined" value="" disabled>اختر المقرر</option>
      <option v-for="item in courses.courses" :key="item.slug" :value="item.slug" :disabled="!isReady(item, requires)">
        {{ item.title }}{{ isReady(item, requires) ? "" : NOT_READY_NOTE[requires] }}
      </option>
    </select>
  </label>
</template>
