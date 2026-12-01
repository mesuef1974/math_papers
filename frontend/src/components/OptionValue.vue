<script setup lang="ts">
import GraphPlot from "@/components/GraphPlot.vue";
import MathText from "@/components/MathText.vue";
import type { Graph } from "@/stores/papers";

// قيمة خيار: رسمه إن كان «اختر الرسم الصحيح»، وإلا نصه. مصدر واحد للورقة وباقة الحصة وإدخال النتائج.
// plain: النص وصل جاهزًا للقراءة من الخادم (إدخال النتائج) فلا يُمرَّر على KaTeX.
defineProps<{ text: string; graph?: Graph; plain?: boolean }>();
</script>

<template>
  <GraphPlot v-if="graph" :graph="graph" compact />
  <span v-else-if="plain">{{ text }}</span>
  <MathText v-else :text="text" />
</template>
