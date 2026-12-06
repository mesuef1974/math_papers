<script setup lang="ts">
import { computed } from "vue";
import AnswerSheet from "@/components/AnswerSheet.vue";
import BlankPage from "@/components/BlankPage.vue";
import PaperSheet from "@/components/PaperSheet.vue";
import PrintFrame from "@/components/PrintFrame.vue";
import type { Paper } from "@/stores/papers";
import type { PaperHeaderData } from "@/stores/print";
import type { SheetCodeData } from "@/types/lessonPackage";

// مجموعة نماذج الورقة (أ، وب إن طُلب): الأوراق أولًا بورقة تظليلها، ثم المفاتيح كلها في الآخر.
// الاستبدال على النموذج أ فقط؛ النموذج ب يُعاد حتميًا من رقم النموذج.
const props = withDefaults(
  defineProps<{
    papers: Paper[];
    header: (paper: Paper) => PaperHeaderData;
    showKey: boolean;
    bubble?: boolean;
    replaceable?: boolean;
    replacing?: string;
    modified?: boolean;
    students?: string[]; // حزمة الشعبة: صاحب كل ورقة بترتيبها، فلا تُعدّ الأوراق نماذج
    codes?: SheetCodeData[]; // رمز ورقة كل طالب بترتيبها (M7.1 ب)، على ورقته وورقة تظليله لا مفتاحها
    keys?: Paper[]; // نسخ الطلاب من ورقة محفوظة (M7.1 ب2): مفتاح كل نموذج مرة بدل مفتاح كل نسخة
    copies?: boolean; // نسخ الطلاب من ورقة محفوظة: نموذج كل نسخة في ترويستها مع الاسم (`copies` في الحمولة)
    blankAfter?: boolean[]; // صفحة فارغة عمدًا بعد النسخة بترتيبها فتبدأ التالية ورقة جديدة على الوجهين (يحسبها الخادم)
  }>(),
  {
    bubble: false,
    replaceable: false,
    replacing: "",
    modified: false,
    students: () => [],
    codes: () => [],
    keys: () => [],
    copies: false,
    blankAfter: () => [],
  },
);
const emit = defineEmits<{ replace: [question: number, label: string] }>();

const FORM_LABELS: Record<string, string> = { A: "أ", B: "ب" };
const multi = computed(() => props.papers.length > 1);
// نموذج الورقة في ترويستها: نماذج ورقة واحدة بلا أسماء، أو نسخ الطلاب مع الاسم (`header_of` في Word بالقاعدة نفسها)؛
// صريحًا لا من المفاتيح، فنسخة الطالب تُطبع منفردة بترويستها نفسها لعدّ صفحاتها
const formLabelled = (student: string) => (multi.value && !student) || props.copies;
function headerOf(paper: Paper, index: number): PaperHeaderData {
  const student = props.students[index] ?? "";
  return { ...props.header(paper), student, form: formLabelled(student) ? FORM_LABELS[paper.form] : "" };
}
const keyHeader = (paper: Paper): PaperHeaderData => ({ ...props.header(paper), student: "", form: FORM_LABELS[paper.form] });
const hasMcq = (paper: Paper) => paper.questions.some((q) => q.kind === "mcq");
</script>

<template>
  <div class="paper-set">
    <PrintFrame>
      <template v-for="(paper, index) in papers" :key="`sheet-${index}`">
        <div class="form-block">
          <PaperSheet
            :paper="paper"
            :header="headerOf(paper, index)"
            :show-key="false"
            :replaceable="replaceable && index === 0"
            :replacing="replacing"
            :modified="modified && index === 0"
            :code="codes[index]"
            @replace="(q, l) => emit('replace', q, l)"
          />
          <AnswerSheet
            v-if="bubble && hasMcq(paper)"
            :paper="paper"
            :header="headerOf(paper, index)"
            :code="codes[index]"
          />
        </div>
        <BlankPage v-if="blankAfter[index]" />
      </template>
      <template v-if="keys.length">
        <div v-for="(paper, index) in keys" :key="`form-key-${index}`" class="form-block">
          <PaperSheet :paper="paper" :header="keyHeader(paper)" show-key hide-sheet />
          <AnswerSheet v-if="bubble && hasMcq(paper)" :paper="paper" :header="keyHeader(paper)" answers />
        </div>
      </template>
      <template v-else-if="showKey">
        <div v-for="(paper, index) in papers" :key="`key-${index}`" class="form-block">
          <PaperSheet :paper="paper" :header="headerOf(paper, index)" show-key hide-sheet :modified="modified && index === 0" />
          <AnswerSheet v-if="bubble && hasMcq(paper)" :paper="paper" :header="headerOf(paper, index)" answers />
        </div>
      </template>
    </PrintFrame>
  </div>
</template>

<style scoped>
@media print {
  .form-block {
    break-before: page;
  }
  .form-block:first-child {
    break-before: auto;
  }
}
</style>
