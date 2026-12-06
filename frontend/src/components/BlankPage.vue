<script setup lang="ts">
// صفحة فارغة عمدًا للطباعة على الوجهين: يضعها الخادم بعد جزء صفحاته فردية (`pdf.duplex_blanks`: تقرير طالب أو نسخته)
// فيبدأ ما بعده ورقة جديدة. جذرها `.form-block` فتبدأ صفحة جديدة بقواعد الطباعة في المكوّن الحاوي.
const BLANK = "هذه الصفحة فارغة عمدًا.";
</script>

<template>
  <div class="form-block">
    <article class="sheet blank-page">
      <p class="note">{{ BLANK }}</p>
    </article>
  </div>
</template>

<style scoped>
.note {
  margin-block-start: var(--space-3);
  font-size: var(--print-small);
}
</style>
