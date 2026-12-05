<script setup lang="ts">
import { watchEffect } from "vue";
import PaperHeader from "@/components/PaperHeader.vue";
import PaperSheet from "@/components/PaperSheet.vue";
import PrintFrame from "@/components/PrintFrame.vue";
import type { Paper } from "@/stores/papers";
import type { PaperHeaderData, PrintProfile } from "@/stores/print";
import type { GuardianReport, GuardianReports } from "@/types/guardianReport";

// ملف تقارير الأسبوع لأولياء الأمور (M9.2): لكل طالب صفحة تقريره (مستوى كل درس في الأسبوع والخطأ الأشيع بلا أعداد)،
// ثم ورقة تدريبه الخمسية ثم مفتاحها، وكل طالب يبدأ صفحة جديدة. اسم الطالب ورقم قيده في الترويسة وحدها.
const props = defineProps<{
  reports: GuardianReports;
  profile: PrintProfile;
  date: string;
  header: (paper: Paper) => PaperHeaderData;
}>();

const TITLE = "تقرير الأسبوع لولي الأمر";
const FILE_TITLE = "تقارير الأسبوع لأولياء الأمور";
const NO_ERROR = "—";
const NO_PAPER = "لا تدريب إضافي هذا الأسبوع.";
const BLANK = "هذه الصفحة فارغة عمدًا.";

function owner(report: GuardianReport): string {
  return `${report.student} (${report.enrollment_no})`;
}

function reportHeader(report: GuardianReport): PaperHeaderData {
  return {
    school: props.profile.school,
    teacher: props.profile.teacher_name,
    subject: props.profile.subject,
    grade: props.reports.grade || props.profile.grade,
    title: TITLE,
    minutes: null,
    date: props.date,
    section: props.reports.section,
    totalMarks: 0,
    instructions: "",
    seed: 0,
    student: owner(report),
  };
}

function paperHeader(report: GuardianReport, paper: Paper): PaperHeaderData {
  return { ...props.header(paper), section: props.reports.section, student: owner(report) };
}

// تاريخ ISO بصيغة قطر (يوم/شهر/سنة) من نصه لا من Date، فلا تزيحه منطقة زمنية؛ والمدى «إلى» لا شرطة فلا يلتبس اتجاهه
const day = (iso: string) => iso.split("-").reverse().join("/");
const week = `من ${day(props.reports.week_start)} إلى ${day(props.reports.week_end)}`;

// تذييل الملف الجاري واحد لكل صفحاته كالحزمة؛ أوراق التدريب لا تضبطه (runningFooter=false).
watchEffect(() => {
  if (typeof document === "undefined") return;
  document.documentElement.style.setProperty("--print-footer", JSON.stringify(FILE_TITLE));
});
</script>

<template>
  <PrintFrame>
    <!-- كل طالب يبدأ صفحة جديدة، والخادم يضع صفحة فارغة بعد من صفحاته فردية (blank_after) فيبدأ التالي ورقة جديدة على
         الوجهين: لا تقع صفحة طالب خلف صفحة غيره فتذهب إلى بيت آخر -->
    <section v-for="(report, index) in reports.reports" :key="`${report.enrollment_no}-${index}`" class="student-block">
      <div class="form-block report-block">
        <article class="sheet guardian-report">
          <PaperHeader :header="reportHeader(report)" />
          <p class="week">أسبوع الدراسة {{ week }}</p>
          <table class="levels">
            <thead>
              <tr>
                <th scope="col">الدرس</th>
                <th scope="col">المستوى</th>
                <th scope="col">الخطأ الأشيع</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="line in report.lessons" :key="line.code" :data-level="line.level">
                <th scope="row">{{ line.code }} {{ line.title }}</th>
                <td>{{ line.label }}</td>
                <td>{{ line.error || NO_ERROR }}</td>
              </tr>
            </tbody>
          </table>
          <p v-if="report.paper" class="note">التدريب في الصفحة التالية: خمس مسائل يحلها الطالب في البيت، ومفتاحها بعدها.</p>
          <p v-else class="note">{{ NO_PAPER }}</p>
        </article>
      </div>
      <template v-if="report.paper">
        <div class="form-block">
          <PaperSheet :paper="report.paper" :header="paperHeader(report, report.paper)" :show-key="false" :running-footer="false" />
        </div>
        <div class="form-block">
          <PaperSheet :paper="report.paper" :header="paperHeader(report, report.paper)" show-key hide-sheet :running-footer="false" />
        </div>
      </template>
      <div v-if="report.blank_after" class="form-block">
        <article class="sheet blank-page">
          <p class="note">{{ BLANK }}</p>
        </article>
      </div>
    </section>
  </PrintFrame>
</template>

<style scoped>
.week {
  margin-block: var(--space-2);
}
.levels {
  inline-size: 100%;
  border-collapse: collapse;
}
.levels th,
.levels td {
  border: 1px solid var(--color-line);
  padding: var(--space-1) var(--space-2);
  text-align: center;
  vertical-align: middle;
}
.levels thead th {
  background: var(--color-brand);
  color: var(--color-on-brand);
  border-color: var(--color-brand);
}
.levels tbody th {
  font-weight: 600;
  color: var(--color-brand-strong);
}
.note {
  margin-block-start: var(--space-3);
  font-size: var(--print-small);
}
@media print {
  .student-block {
    break-before: page;
  }
  .student-block:first-child {
    break-before: auto;
  }
  .form-block {
    break-before: page;
  }
  .form-block:first-child {
    break-before: auto;
  }
}
</style>
