<script setup lang="ts">
import { onBeforeUnmount, watch } from "vue";
import { type CardsFormat, useExitCardsStore } from "@/stores/exitCards";

// بطاقات الخروج بأسماء الشعبة (M7.1) تحت باقة الحصة: بطاقة لكل طالب من قائمة الشعبة باسمه ورمز ورقته (QR وتحته نصه)،
// تمهيدًا للتصحيح بالكاميرا. الملف PDF أو Word يبنيه الخادم ويُنزَّل من التطبيق؛ تغيّر الحصة أو الشعبة يمسح الحالة.
const props = defineProps<{ course: string; lesson: string; k: number; section: string }>();

const cards = useExitCardsStore();
const FORMATS: { format: CardsFormat; label: string }[] = [
  { format: "pdf", label: "نزّل البطاقات PDF" },
  { format: "docx", label: "نزّل البطاقات Word" },
];

watch(
  () => [props.course, props.lesson, props.k, props.section],
  () => cards.reset(),
);
onBeforeUnmount(() => cards.reset());

function download(format: CardsFormat) {
  void cards.download({ course: props.course, lesson: props.lesson, k: props.k, section: props.section }, format);
}
</script>

<template>
  <section class="exit-cards" aria-labelledby="exit-cards-title">
    <h3 id="exit-cards-title">
      بطاقات الخروج بأسماء الشعبة <bdi>{{ section }}</bdi>
    </h3>
    <p class="hint">
      بطاقة لكل طالب في الشعبة باسمه، وبجانبها رمز ورقته: يحمل الحصة والبند
      ورقمًا داخليًّا للطالب بلا اسمه، ويُقرأ لاحقًا عند تصحيح البطاقة.
    </p>
    <div class="actions">
      <button
        v-for="option in FORMATS"
        :key="option.format"
        type="button"
        class="btn btn-secondary"
        :data-test="`exit-cards-${option.format}`"
        :disabled="cards.busy"
        @click="download(option.format)"
      >
        {{ option.label }}
      </button>
    </div>
    <p v-if="cards.busy || cards.status === 'done'" class="hint" role="status">
      {{ cards.statusText }}
    </p>
    <p v-else-if="cards.error" class="alert alert-error" role="alert">
      {{ cards.error }}
    </p>
  </section>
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
