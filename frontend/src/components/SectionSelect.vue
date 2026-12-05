<script setup lang="ts">
import { onMounted } from "vue";
import { useSectionsStore } from "@/stores/sections";

// اختيار الشعبة (M5.2): «بلا شعبة» هو ما كان قبل الشعب، ومع شعبة تدخل تهيئتها المعتمدة عرضها وتحضيرها وباقتها.
// كاختيار المقرر لا يظهر حين لا شعبة للمعلم. ومع `placeholder` الشعبة مطلوبة: الخيار الفارغ دعوة للاختيار لا «بلا شعبة».
defineProps<{ modelValue: string; disabled?: boolean; placeholder?: string }>();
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
      :required="!!placeholder"
      @change="emit('update:modelValue', ($event.target as HTMLSelectElement).value)"
    >
      <option v-if="placeholder" value="" disabled>{{ placeholder }}</option>
      <option v-else value="">بلا شعبة</option>
      <option v-for="item in sections.list" :key="item" :value="item">{{ item }}</option>
    </select>
  </label>
</template>
