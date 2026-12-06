<script setup lang="ts">
import { percent, type Reading } from "@/stores/readiness";

// خانة قراءة واحدة (نسبة الصحيح وأعدادها بفئة إتقانها من الخادم، أو «لم تُقَس» لا صفرًا) في خريطة الجاهزية ولوحة المنسّق.
// اللون مع النص دائمًا، فلا يحمل اللون المعنى وحده؛ ألوان الفئات `.m-*` في `components.css`.
defineProps<{ reading: Reading }>();
</script>

<template>
  <td class="reading" :class="`m-${reading.mastery ?? 'none'}`" :data-mastery="reading.mastery ?? 'none'">
    <template v-if="reading.rate !== null">
      <strong>{{ percent(reading.rate) }}</strong>
      <span class="count">{{ reading.correct }} من {{ reading.total }}</span>
    </template>
    <span v-else>لم تُقَس</span>
  </td>
</template>

<style scoped>
.reading strong {
  display: block;
}
.reading .count {
  font-size: var(--text-xs);
}
</style>
