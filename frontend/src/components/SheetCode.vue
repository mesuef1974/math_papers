<script setup lang="ts">
import { computed } from "vue";
import { qrPath, qrSize } from "@/utils/qrPath";

// رمز الورقة (M7.1) في بطاقة الطالب: QR من مصفوفة الخادم (segno) مسارًا واحدًا، وتحته نص الرمز نفسه لاتينيًّا معزولًا
// يُقرأ كما هو (بخط الورقة لا خط الجهاز). الوصفة بلا اسم؛ الاسم في رأس البطاقة.
const props = defineProps<{ code: string; qr: string[] }>();
const size = computed(() => qrSize(props.qr));
const path = computed(() => qrPath(props.qr));
</script>

<template>
  <figure class="sheet-code" data-test="sheet-code">
    <svg
      :viewBox="`0 0 ${size} ${size}`"
      role="img"
      aria-label="رمز الورقة"
      shape-rendering="crispEdges"
    >
      <path :d="path" />
    </svg>
    <figcaption dir="ltr">{{ code }}</figcaption>
  </figure>
</template>

<style scoped>
.sheet-code {
  margin: 0;
  inline-size: 2.8cm;
  display: grid;
  gap: var(--space-1);
  align-content: start;
}
svg {
  inline-size: 2.8cm;
  block-size: 2.8cm;
}
path {
  fill: var(--color-ink);
}
figcaption {
  font-size: 6.5pt;
  line-height: 1.3;
  text-align: center;
  unicode-bidi: isolate;
  word-break: break-all;
  color: var(--color-ink);
}
</style>
