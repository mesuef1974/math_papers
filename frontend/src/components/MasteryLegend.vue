<script setup lang="ts">
import { MASTERY_NAMES, type Mastery } from "@/stores/readiness";

// دلالة ألوان فئات الإتقان، بألوان `ReadingCell` نفسها (`.m-*` في `components.css`).
const legend = Object.entries(MASTERY_NAMES) as [Mastery, string][];
</script>

<template>
  <ul class="legend" aria-label="دلالة الألوان">
    <li v-for="[key, label] in legend" :key="key" :class="`m-${key}`">{{ label }}</li>
    <li class="m-none">لم تُقَس</li>
  </ul>
</template>

<style scoped>
.legend {
  list-style: none;
  margin: 0 0 var(--space-3);
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
.legend li {
  padding-block: var(--space-1);
  padding-inline: var(--space-3);
  border-radius: var(--radius-sm);
  font-size: var(--text-sm);
}
</style>
