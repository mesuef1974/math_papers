<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import BlueprintSelect from "@/components/BlueprintSelect.vue";
import EmptyState from "@/components/EmptyState.vue";
import MasteryLegend from "@/components/MasteryLegend.vue";
import ReadingCell from "@/components/ReadingCell.vue";
import { useCoordinatorStore } from "@/stores/coordinator";
import { levelName, questionLabeler } from "@/stores/readiness";

// لوحة منسّق المادة (M10.2 ب): يختار جدول مواصفات فيرى شعب معلمي مدرسته (ومنها شعبه) صفوفًا «المعلم — الشعبة»
// وخانات الجدول أعمدةً، وكل خانة بنسبتها وفئة إتقانها أو «لم تُقَس». الصفحة لمن `/me` يقول إنه منسّق (حارس الموجّه)،
// والخادم يقرأ العلم في كل طلب: من سُحبت صلاحيته يرى رسالة الخادم كما هي.
const store = useCoordinatorStore();
const blueprint = ref("");

onMounted(async () => {
  await store.loadBlueprints();
  if (store.blueprints.length === 1) blueprint.value = store.blueprints[0].slug;
});
watch(blueprint, (slug) => store.select(slug));

const board = computed(() => store.board);
const questionLabel = computed(() => questionLabeler(board.value?.cells ?? []));
const titleOf = (lesson: string) => board.value?.lesson_titles[lesson] ?? "";
</script>

<template>
  <header class="page-head">
    <span class="eyebrow">منسّق المادة</span>
    <h1>مقارنة شعب المدرسة</h1>
    <p class="lead">
      اختر جدول مواصفات الاختبار، فترى لكل شعبة من شعب معلمي مدرستك في مقرره
      نسبة الإجابات الصحيحة في كل خانة من خاناته، من نتائج بطاقات الخروج بدرس
      الخانة ومستواها. أعداد بلا أسماء طلاب.
    </p>
  </header>

  <div class="panel" :aria-busy="store.loading">
    <p v-if="store.error" class="alert alert-error" role="alert" data-test="error">{{ store.error }}</p>
    <EmptyState v-if="store.listLoaded && !store.blueprints.length && !store.error">
      لا جداول مواصفات محمَّلة بعد.
    </EmptyState>
    <form v-else-if="store.listLoaded && store.blueprints.length" class="form" @submit.prevent>
      <BlueprintSelect v-model="blueprint" :blueprints="store.blueprints" />
    </form>

    <p v-if="store.loading" class="hint" role="status">تُحمَّل اللوحة…</p>
    <section v-else-if="board" class="block" aria-labelledby="board-title">
      <h2 id="board-title">{{ board.title }}</h2>
      <p class="hint" data-test="summary">
        {{ board.school }}: {{ board.teachers }} من المعلمين و{{ board.rows.length }} من الشعب لها نتائج في مقرر هذا
        الجدول.
      </p>
      <EmptyState v-if="!board.rows.length" class="empty" data-test="no-rows">
        لا نتائج لشعب معلمي مدرستك في مقرر هذا الجدول بعد: تظهر الشعبة هنا بعد
        إدخال معلمها نتائج طلابها في بنود درس من دروسه.
      </EmptyState>
      <template v-else>
        <MasteryLegend />
        <div class="table-scroll">
          <table class="grid" data-test="board">
            <thead>
              <tr>
                <th scope="col">المعلم</th>
                <th scope="col">الشعبة</th>
                <th
                  v-for="cell in board.cells"
                  :key="`${cell.question}-${cell.position}`"
                  scope="col"
                  class="cell-head"
                  :title="titleOf(cell.lesson)"
                >
                  <span class="question">س {{ questionLabel(cell) }}</span>
                  <span class="lesson">{{ cell.lesson }}</span>
                  <span v-if="cell.level" :class="`badge badge-${cell.level.toLowerCase()}`">{{
                    levelName(cell.level)
                  }}</span>
                  <span v-else class="badge">{{ levelName(null) }}</span>
                  <span class="marks">{{ cell.marks }} درجة</span>
                </th>
              </tr>
            </thead>
            <tbody>
              <!-- الصف بموضعه: معلمان قد يتطابق اسماهما المعروضان واسما شعبتيهما، والقراءة j للصف j -->
              <tr v-for="(row, j) in board.rows" :key="j">
                <th scope="row">{{ row.teacher }}</th>
                <td>{{ row.section }}</td>
                <ReadingCell
                  v-for="cell in board.cells"
                  :key="`${cell.question}-${cell.position}`"
                  :reading="cell.readings[j]"
                />
              </tr>
            </tbody>
          </table>
        </div>
      </template>
    </section>
  </div>
</template>

<style scoped>
.form {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-3);
  align-items: end;
}
.form .field {
  flex: 1 1 220px;
}
.hint {
  margin-block: var(--space-3) 0;
  color: var(--color-ink-soft);
}
.empty {
  margin-block-start: var(--space-3);
}
.block {
  margin-block-start: var(--space-6);
}
.block h2 {
  margin: 0 0 var(--space-2);
  font-size: var(--text-lg);
  font-weight: var(--weight-heading);
}
.block .hint {
  margin-block: 0 var(--space-3);
}
.grid {
  inline-size: 100%;
  border-collapse: collapse;
  font-size: var(--text-sm);
}
.grid th,
.grid td {
  padding: var(--space-2) var(--space-3);
  border: var(--border);
  text-align: center;
  vertical-align: middle;
}
.grid thead th {
  background: var(--color-surface-sunken);
  color: var(--color-ink);
  font-weight: var(--weight-bold);
  white-space: nowrap;
}
/* الخانات كثيرة: الجدول يُمرَّر داخل إطاره ولا تنكسر «لم تُقَس» في عمود ضيق دون جاره */
.grid tbody th,
.grid tbody td {
  white-space: nowrap;
}
.cell-head span {
  display: block;
}
.cell-head .badge {
  display: inline-flex;
  margin-block: var(--space-1);
}
.cell-head .lesson,
.cell-head .marks {
  font-size: var(--text-xs);
  font-weight: var(--weight-medium);
}
</style>
