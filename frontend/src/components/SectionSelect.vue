<script setup lang="ts">
import { onMounted } from "vue";
import { useSectionsStore } from "@/stores/sections";

// اختيار الشعبة (M5.2): «بلا شعبة» هو ما كان قبل الشعب، ومع شعبة تدخل تهيئتها المعتمدة عرضها وتحضيرها وباقتها.
// كاختيار المقرر لا يظهر حين لا شعبة للمعلم.
defineProps<{ modelValue: string; disabled?: boolean }>();
const emit = defineEmits<{ "update:modelValue": [section: string] }>();
const sections = useSectionsStore();

onMounted(() => void sections.ensure());
</script>

<template>
  <label v-if="sections.list.length" class="field section">
    الشعبة
    <select
      class="select"
      name="section"
      :value="modelValue"
      :disabled="disabled"
      @change="emit('update:modelValue', ($event.target as HTMLSelectElement).value)"
    >
      <option value="">بلا شعبة</option>
      <option v-for="item in sections.list" :key="item" :value="item">{{ item }}</option>
    </select>
  </label>
</template>
