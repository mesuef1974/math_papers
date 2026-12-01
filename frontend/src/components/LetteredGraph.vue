<script setup lang="ts">
import GraphPlot from "@/components/GraphPlot.vue";
import type { Graph } from "@/stores/papers";

// رسم في ورقة التحضير؛ رسم الخيار («اختر الرسم الصحيح») يسبقه حرفه.
defineProps<{ graph: Graph & { option?: string } }>();
</script>

<template>
  <span v-if="graph.option" class="option-letter">{{ graph.option }})</span>
  <GraphPlot :graph="graph" compact />
</template>
