<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import CourseSelect from "@/components/CourseSelect.vue";
import EmptyState from "@/components/EmptyState.vue";
import GuardianReportPanel from "@/components/GuardianReportPanel.vue";
import SectionSelect from "@/components/SectionSelect.vue";
import { useAuthStore } from "@/stores/auth";
import {
  localToday,
  useConsentsStore,
  type ConsentStudent,
} from "@/stores/consents";
import { pickReady, useCoursesStore } from "@/stores/courses";
import { useSectionsStore } from "@/stores/sections";

// طلاب الشعبة وموافقة أولياء أمورهم (M9.1، قرار المالك 2026-12-05): المعلم يختار المقرر (يحدد العام الدراسي) وشعبة من
// شعبه، فيرى طلابها وحالة الموافقة، ويسجّل وصول النموذج الموقّع لمختارين أو يسحب موافقة طالب. الطالب يظهر بعد أول
// إدخال لنتائجه، ولا إضافة طلاب ولا حقول لولي الأمر من هنا. وتحت الجدول لوحة تقرير الأسبوع لأولياء الأمور (M9.2 ب).
const auth = useAuthStore();
const courses = useCoursesStore();
const sections = useSectionsStore();
const store = useConsentsStore();
const course = ref("");
const section = ref("");
const picked = ref<string[]>([]);
const today = ref(localToday());
const receivedOn = ref(today.value);
const sectionsTried = ref(false);

onMounted(async () => {
  if (!auth.canGenerate) return;
  store.clear();
  await Promise.all([
    courses.courses.length ? Promise.resolve() : courses.load(),
    sections.ensure(true), // الشعبة التي أُدخلت نتائجها للتو تظهر
  ]);
  sectionsTried.value = true;
  course.value = pickReady(courses.courses, "any", courses.selected);
});
onBeforeUnmount(() => store.clear()); // لا تبقى الأسماء في الذاكرة بعد الصفحة

watch(
  () => sections.list,
  (list) => {
    if (!section.value && list.length === 1) section.value = list[0];
  },
  { immediate: true },
);

watch([course, section], ([c, s]) => {
  picked.value = []; // اختيار شعبة سابقة لا يُرسل إلى غيرها
  void store.select(c, s);
});

const data = computed(() => store.data);
const students = computed(() => data.value?.students ?? []);
// السارية لا يغيّرها التسجيل، فلا تُختار
const pickable = computed(() =>
  students.value.filter((s) => s.status !== "active").map((s) => s.enrollment_no),
);
const allPicked = computed(
  () =>
    pickable.value.length > 0 &&
    pickable.value.every((no) => picked.value.includes(no)),
);
const dateValid = computed(
  () => !!receivedOn.value && receivedOn.value <= today.value,
);
const canRecord = computed(
  () => picked.value.length > 0 && dateValid.value && !store.saving,
);

function toggleAll(event: Event) {
  picked.value = (event.target as HTMLInputElement).checked
    ? [...pickable.value]
    : [];
}

async function record() {
  if (!canRecord.value) return;
  if (await store.record([...picked.value], receivedOn.value)) picked.value = [];
}

function withdraw(student: ConsentStudent) {
  const name = `${student.first_name} ${student.last_name}`;
  if (
    window.confirm(
      `تُسحب موافقة ولي أمر الطالب ${name}، فلا يُبنى له تقرير بعدها. هل تتابع؟`,
    )
  )
    void store.withdraw(student.enrollment_no);
}

const STATUS_LABEL = {
  active: "سارية",
  withdrawn: "مسحوبة",
  none: "لا موافقة",
} as const;
</script>

<template>
  <header class="page-head">
    <span class="eyebrow">الطلاب</span>
    <h1>طلاب الشعبة</h1>
    <p class="lead">
      اختر المقرر والشعبة، فترى طلابها وحالة موافقة أولياء أمورهم في العام
      الدراسي. حدّد من وصل نموذجه الموقّع وسجّل تاريخ وصوله، أو اسحب موافقة
      طالب حين يطلب ولي أمره ذلك.
    </p>
    <RouterLink
      v-if="auth.canGenerate"
      class="btn btn-secondary btn-small"
      to="/results/entry"
      >أدخل نتائج الطلاب</RouterLink
    >
  </header>

  <p v-if="!auth.canGenerate" class="alert alert-error" role="alert">
    حسابك لا يملك صلاحية توليد الأوراق.
  </p>
  <div v-else class="panel" :aria-busy="store.loading || store.saving">
    <p v-if="courses.error" class="alert alert-error" role="alert">
      {{ courses.error }}
    </p>
    <p
      v-if="sectionsTried && !sections.loaded && !sections.loading"
      class="alert alert-error"
      role="alert"
    >
      تعذر تحميل شعبك. أعد تحميل الصفحة.
    </p>
    <EmptyState v-else-if="sections.loaded && !sections.list.length">
      لا شعب لك بعد: تظهر الشعبة وطلابها هنا بعد أول إدخال لنتائجهم في بنود
      درس.
    </EmptyState>
    <template v-else-if="sections.loaded">
      <form class="form" @submit.prevent>
        <CourseSelect v-model="course" requires="any" />
        <SectionSelect v-model="section" placeholder="اختر الشعبة" />
      </form>

      <p v-if="store.error" class="alert alert-error" role="alert">
        {{ store.error }}
      </p>
      <p v-if="store.loading && !data" class="hint" role="status">
        يُحمَّل طلاب الشعبة…
      </p>
      <template v-else-if="data">
        <EmptyState v-if="!students.length" class="empty">
          لا طلاب في هذه الشعبة بعد: يظهر الطالب هنا بعد أول إدخال لنتائجه.
        </EmptyState>
        <template v-else>
          <p class="summary" data-test="summary">
            الموافقات السارية في العام
            <bdi dir="ltr">{{ data.academic_year }}</bdi>:
            {{ data.consented }} من {{ students.length }}
          </p>

          <div class="record">
            <label class="field">
              <span>تاريخ وصول النموذج</span>
              <input
                v-model="receivedOn"
                class="input"
                type="date"
                name="received_on"
                :max="today"
                required
              />
            </label>
            <button
              type="button"
              class="btn"
              data-test="record"
              :disabled="!canRecord"
              @click="record"
            >
              تسجيل الموافقة
            </button>
            <span class="hint" role="status">
              المختارون: {{ picked.length }}
            </span>
          </div>

          <p v-if="store.actionError" class="alert alert-error" role="alert">
            {{ store.actionError }}
          </p>
          <p v-else-if="store.notice" class="alert alert-info" role="status">
            {{ store.notice }}
          </p>

          <div class="table-scroll">
            <table class="grid">
              <caption class="visually-hidden">
                طلاب الشعبة {{ data.section }} وموافقة أولياء أمورهم
              </caption>
              <thead>
                <tr>
                  <th scope="col">
                    <input
                      type="checkbox"
                      aria-label="اختيار كل من لا موافقة سارية له"
                      :checked="allPicked"
                      :disabled="!pickable.length"
                      @change="toggleAll"
                    />
                  </th>
                  <th scope="col">رقم القيد</th>
                  <th scope="col">الاسم</th>
                  <th scope="col">موافقة ولي الأمر</th>
                  <th scope="col">سحب</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="s in students"
                  :key="s.enrollment_no"
                  :data-enrollment="s.enrollment_no"
                >
                  <td>
                    <input
                      v-model="picked"
                      type="checkbox"
                      name="pick"
                      :value="s.enrollment_no"
                      :disabled="s.status === 'active'"
                      :aria-label="`اختيار ${s.first_name} ${s.last_name}`"
                    />
                  </td>
                  <td><bdi dir="ltr">{{ s.enrollment_no }}</bdi></td>
                  <td>{{ s.first_name }} {{ s.last_name }}</td>
                  <td>
                    <span
                      class="status"
                      :class="`status-${s.status}`"
                      :data-status="s.status"
                    >
                      {{ STATUS_LABEL[s.status] }}
                      <template v-if="s.status === 'active' && s.received_on">
                        منذ <bdi dir="ltr">{{ s.received_on }}</bdi>
                      </template>
                      <template
                        v-else-if="s.status === 'withdrawn' && s.withdrawn_on"
                      >
                        في <bdi dir="ltr">{{ s.withdrawn_on }}</bdi>
                      </template>
                    </span>
                  </td>
                  <td>
                    <button
                      v-if="s.status === 'active'"
                      type="button"
                      class="btn btn-secondary btn-small"
                      data-test="withdraw"
                      :disabled="store.saving"
                      @click="withdraw(s)"
                    >
                      سحب
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <GuardianReportPanel
            :course="data.course"
            :section="data.section"
            :students="students.length"
            :consented="data.consented"
            :version="store.reads"
          />
        </template>
      </template>
    </template>
  </div>
</template>

<style scoped>
.form,
.record {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-3);
  align-items: end;
}
.form .field {
  flex: 1 1 200px;
}
.record {
  margin-block-end: var(--space-4);
}
.record .field {
  flex: 0 1 220px;
}
.hint {
  margin-block: var(--space-4) 0;
  color: var(--color-ink-soft);
}
.record .hint {
  margin: 0;
}
.empty {
  margin-block-start: var(--space-4);
}
.summary {
  margin-block: var(--space-5) var(--space-4);
  font-weight: var(--weight-bold);
  color: var(--color-ink);
}
.alert {
  margin-block-end: var(--space-4);
}
.grid {
  inline-size: 100%;
  border-collapse: collapse;
}
.grid th,
.grid td {
  padding: var(--space-2);
  border: var(--border);
  text-align: center;
  vertical-align: middle;
}
.grid th {
  font-size: var(--text-sm);
  font-weight: var(--weight-bold);
  color: var(--color-ink);
  background: var(--color-surface-sunken);
  white-space: nowrap;
}
.status {
  display: inline-flex;
  gap: var(--space-1);
  align-items: center;
  padding-inline: var(--space-2);
  border-radius: var(--radius-pill);
  font-size: var(--text-sm);
  white-space: nowrap;
}
.status-active {
  color: var(--color-success);
  background: var(--color-success-soft);
}
.status-withdrawn {
  color: var(--color-danger);
  background: var(--color-danger-soft);
}
.status-none {
  color: var(--color-ink-soft);
}
</style>
