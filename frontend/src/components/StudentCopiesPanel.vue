<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from "vue";
import SectionSelect from "@/components/SectionSelect.vue";
import { useSectionsStore } from "@/stores/sections";
import { COPIES_FORMS, type CopiesForm, type CopiesFormat, useStudentCopiesStore } from "@/stores/studentCopies";

// نسخ الطلاب من اختبار قصير أو تجريبي محفوظ (M7.1 ب2 وب3) في «أوراقي»: نسخة لكل طالب في الشعبة باسمه ورمز ورقته (QR
// وتحته نصه) بالنموذج المختار، ومع التجريبي ورقة تظليل باسمه ورمزه، ثم مفتاح كل نموذج مرة. الملف PDF أو Word يبنيه
// الخادم ويُنزَّل من التطبيق؛ تغيّر الورقة أو الشعبة أو النموذج يمسح الحالة.
const props = withDefaults(defineProps<{ pk: number; exam?: boolean }>(), { exam: false });

const copies = useStudentCopiesStore();
const sections = useSectionsStore();
const section = ref("");
const form = ref<CopiesForm>("A");
const FORMATS: { format: CopiesFormat; label: string }[] = [
  { format: "pdf", label: "نزّل النسخ PDF" },
  { format: "docx", label: "نزّل النسخ Word" },
];

watch(
  () => [props.pk, section.value, form.value],
  () => copies.reset(),
);
onBeforeUnmount(() => copies.reset());

function download(format: CopiesFormat) {
  if (!section.value) return;
  void copies.download({ pk: props.pk, section: section.value, form: form.value }, format);
}
</script>

<template>
  <section class="student-copies" aria-labelledby="student-copies-title">
    <h3 id="student-copies-title">نسخ الطلاب بأسمائهم ورموزهم</h3>
    <p class="hint">
      نسخة من الاختبار لكل طالب في الشعبة باسمه، وبعد ختامها رمز ورقته: يحمل رقم الورقة ونموذجها ورقمًا داخليًّا للطالب
      بلا اسمه، ويُقرأ لاحقًا عند التصحيح. وبعد النسخ مفتاح كل نموذج مرة واحدة.
    </p>
    <p v-if="exam" class="hint" data-test="copies-bubble">
      ومع كل نسخة من الاختبار التجريبي ورقة تظليل لأسئلة الاختيار من متعدد باسم الطالب ورمز ورقته نفسه، ومع كل مفتاح
      مفتاح ورقة الإجابة.
    </p>
    <p v-if="sections.loaded && !sections.list.length" class="hint" role="status">
      لا شعب لك بعد: تظهر الشعبة بعد أول إدخال لنتائج طلابها.
    </p>
    <template v-else>
      <SectionSelect v-model="section" placeholder="اختر الشعبة" :disabled="copies.busy" />
      <fieldset class="forms" :disabled="copies.busy">
        <legend>النموذج</legend>
        <label v-for="option in COPIES_FORMS" :key="option.form" class="choice">
          <input v-model="form" type="radio" name="copies-form" :value="option.form" />
          {{ option.label }}
        </label>
      </fieldset>
      <div class="actions">
        <button
          v-for="option in FORMATS"
          :key="option.format"
          type="button"
          class="btn btn-secondary"
          :data-test="`copies-${option.format}`"
          :disabled="copies.busy || !section"
          @click="download(option.format)"
        >
          {{ option.label }}
        </button>
      </div>
    </template>
    <p v-if="copies.busy || copies.status === 'done'" class="hint" role="status">
      {{ copies.statusText }}
    </p>
    <p v-else-if="copies.error" class="alert alert-error" role="alert">
      {{ copies.error }}
    </p>
  </section>
</template>

<style scoped>
.student-copies {
  display: grid;
  gap: var(--space-3);
}
.forms {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2) var(--space-4);
  border: 0;
  padding: 0;
  margin: 0;
}
.forms legend {
  padding: 0;
  margin-block-end: var(--space-1);
  color: var(--color-ink-soft);
}
.choice {
  display: inline-flex;
  gap: var(--space-1);
  align-items: center;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
.hint {
  font-size: var(--text-sm);
  color: var(--color-ink-soft);
}
</style>
