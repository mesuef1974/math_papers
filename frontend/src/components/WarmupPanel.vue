<script setup lang="ts">
import { computed, onBeforeUnmount, watch } from "vue";
import GraphPlot from "@/components/GraphPlot.vue";
import OptionValue from "@/components/OptionValue.vue";
import { REASON_TEXT, useWarmupStore } from "@/stores/warmup";
import { bookRef } from "@/utils/bookRef";
import { ITEM_LETTERS } from "@/utils/options";

// لوحة تهيئة الشعبة (M5.2) فوق التحضير بجانب التنزيل: حال القرار، والاقتراح بسؤاليه وسبب كلٍّ منهما أعدادًا، وزرّا
// الاعتماد والرفض للاقتراح كله. القرار نهائي فلا زر تراجع، ورفض الخادم (409) يظهر في منطقة حية ثم تُعاد قراءة اللوحة.
const props = defineProps<{
  course: string;
  lesson: string;
  k: number;
  section: string;
}>();

const warmup = useWarmupStore();

watch(
  () => [props.course, props.lesson, props.k, props.section],
  () => void warmup.select(props.course, props.lesson, props.k, props.section),
  { immediate: true },
);
onBeforeUnmount(() => warmup.reset());

const data = computed(() => warmup.data);
const state = computed(() => {
  const value = data.value;
  if (!value) return null;
  if (value.decision === "approved")
    return { tone: "approved", label: "اعتمدتَ الاقتراح" };
  if (value.decision === "rejected")
    return { tone: "rejected", label: "رفضتَ الاقتراح" };
  return value.suggested
    ? { tone: "pending", label: "اقتراح ينتظر قرارك" }
    : { tone: "none", label: "لا اقتراح" };
});
</script>

<template>
  <section
    class="warmup"
    aria-labelledby="warmup-title"
    :aria-busy="warmup.loading || warmup.sending"
  >
    <h3 id="warmup-title">
      تهيئة الشعبة <bdi>{{ section }}</bdi>
    </h3>
    <p class="hint">
      سؤالا تهيئة هذه الحصة من أكثر أمثلة الشعبة خطأً قبلها. المعتمد يدخل عرض
      الشعبة وتحضيرها في Word وباقتها، وبلا اعتماد يبقى السؤالان الافتراضيان.
    </p>
    <p v-if="warmup.error" class="alert alert-error" role="alert">
      {{ warmup.error }}
    </p>
    <p v-else-if="!data" class="hint" role="status">تُقرأ تهيئة الشعبة…</p>
    <template v-else>
      <p v-if="state" class="state">
        <span class="badge" :class="`decision-${state.tone}`" data-test="warmup-state">{{
          state.label
        }}</span>
        <template v-if="data.decision === 'approved'">
          ما أدناه يدخل عرض الشعبة وتحضيرها في Word وباقتها.
        </template>
        <template v-else-if="data.decision === 'rejected'">
          يبقى سؤالا التهيئة الافتراضيان لهذه الحصة ولو جاءت نتائج جديدة.
        </template>
      </p>
      <p
        v-if="!data.decision && !data.suggested && data.reason"
        data-test="warmup-reason"
      >
        {{ REASON_TEXT[data.reason] }}
      </p>
      <ol v-if="data.targets.length" class="targets" data-test="warmup-targets">
        <li v-for="target in data.targets" :key="target.position" class="target">
          <h4>سؤال التهيئة {{ target.position + 1 }}</h4>
          <p class="reason">
            {{ bookRef("المثال", target.example, target.page) }} من الدرس
            <bdi dir="ltr">{{ target.lesson }}</bdi>: الإجابات الصحيحة
            {{ target.correct }} من {{ target.total }}<template
              v-if="target.misconception"
              >، والخطأ الأشيع «{{ target.misconception }}»</template
            >.
          </p>
          <p class="stem">{{ target.stem }}</p>
          <GraphPlot v-if="target.graph" :graph="target.graph" compact />
          <ol class="options">
            <li v-for="(option, i) in target.options" :key="i">
              <span class="option-key">{{ ITEM_LETTERS[i] }})</span>
              <OptionValue
                plain
                :text="option"
                :graph="target.option_graphs?.[i]"
              />
            </li>
          </ol>
        </li>
      </ol>
      <template v-if="data.suggested">
        <div class="actions">
          <button
            type="button"
            class="btn btn-primary"
            data-test="warmup-approve"
            :disabled="warmup.sending"
            aria-describedby="warmup-final"
            @click="warmup.decide(true)"
          >
            اعتمد الاقتراح
          </button>
          <button
            type="button"
            class="btn btn-secondary"
            data-test="warmup-reject"
            :disabled="warmup.sending"
            aria-describedby="warmup-final"
            @click="warmup.decide(false)"
          >
            ارفض الاقتراح
          </button>
        </div>
        <p id="warmup-final" class="hint">
          القرار للاقتراح كله، ونهائي لهذه الحصة والشعبة: لا يُعكس.
        </p>
      </template>
    </template>
    <!-- منطقة حية باقية في الصفحة: رسالة رفض الخادم (409) تُعلن ولو أُعيد رسم ما فوقها -->
    <div class="live" aria-live="polite" aria-atomic="true">
      <p v-if="warmup.notice" class="alert alert-info" data-test="warmup-notice">
        {{ warmup.notice }}
      </p>
    </div>
  </section>
</template>

<style scoped>
.warmup {
  display: grid;
  gap: var(--space-3);
  margin-block-start: var(--space-4);
  padding-block-start: var(--space-4);
  border-block-start: var(--border);
}
.warmup h3,
.warmup h4,
.warmup p {
  margin: 0;
}
.hint {
  font-size: var(--text-sm);
  color: var(--color-ink-soft);
}
.state {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}
.decision-approved {
  color: var(--color-success);
  background: var(--color-success-soft);
  border-color: transparent;
}
.decision-pending {
  color: var(--color-info);
  background: var(--color-info-soft);
  border-color: transparent;
}
.targets {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: var(--space-3);
}
.target {
  display: grid;
  gap: var(--space-2);
  padding: var(--space-3);
  border: var(--border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
}
.target h4 {
  font-size: var(--text-md);
}
.reason {
  font-size: var(--text-sm);
  color: var(--color-ink-soft);
}
.stem {
  color: var(--color-ink);
}
.options {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: var(--space-1);
}
.options li {
  display: flex;
  gap: var(--space-3);
  padding-block: var(--space-1);
  border-block-start: var(--border);
}
.option-key {
  flex: none;
  font-size: var(--text-sm);
  color: var(--color-ink-soft);
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
</style>
