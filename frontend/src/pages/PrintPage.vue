<script setup lang="ts">
import { nextTick, onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import { api } from "@/api/client";
import GuardianReportSet from "@/components/GuardianReportSet.vue";
import LessonPackageSheets from "@/components/LessonPackageSheets.vue";
import PaperBundle from "@/components/PaperBundle.vue";
import PaperSet from "@/components/PaperSet.vue";
import PrintFrame from "@/components/PrintFrame.vue";
import type { BundleEntry, Paper } from "@/stores/papers";
import type { PdfRequest } from "@/stores/pdf";
import { usePrintStore } from "@/stores/print";
import type { GuardianReports } from "@/types/guardianReport";
import type { LessonPackage, SheetCodeData } from "@/types/lessonPackage";
import { ensurePrintFonts } from "@/utils/printFonts";

// صفحة الطباعة للمتصفح الخادمي: تقرأ الحمولة برمز موقّع قصير العمر (بلا جلسة) وتعرض الأوراق بالمكونات
// نفسها، ثم تعلن جاهزيتها في data-print-ready بعد تحميل الخطوط حتى يطبع Chromium ما اكتمل لا ما بدأ.
const route = useRoute();
const print = usePrintStore();
const papers = ref<Paper[]>([]);
const bundle = ref<{ plan: BundleEntry[]; seed: number } | null>(null);
const students = ref<string[]>([]);
const codes = ref<SheetCodeData[]>([]);
const keys = ref<Paper[]>([]);
const copies = ref(false);
const blankAfter = ref<boolean[]>([]);
const error = ref("");
const pack = ref<LessonPackage | null>(null);
const guardian = ref<GuardianReports | null>(null);

function signal(state: "1" | "error") {
  document.documentElement.dataset.printReady = state;
}

onMounted(async () => {
  try {
    const token = String(route.params.token ?? "");
    const payload = await api.get<
      PdfRequest & {
        students?: string[];
        codes?: SheetCodeData[];
        keys?: Paper[];
        copies?: boolean;
        blank_after?: boolean[];
        package?: LessonPackage | null;
        guardian?: GuardianReports | null;
      }
    >(`/pdf/print/${encodeURIComponent(token)}`);
    print.profile = payload.profile;
    print.date = payload.date;
    print.section = payload.section;
    print.showKey = payload.show_key;
    print.bubble = payload.bubble;
    bundle.value = payload.bundle ?? null;
    students.value = payload.students ?? [];
    codes.value = payload.codes ?? [];
    keys.value = payload.keys ?? [];
    copies.value = payload.copies ?? false;
    blankAfter.value = payload.blank_after ?? [];
    pack.value = payload.package ?? null;
    guardian.value = payload.guardian ?? null;
    papers.value = payload.papers;
    await nextTick();
    await ensurePrintFonts();
    await (document.fonts?.ready ?? Promise.resolve());
    signal("1");
  } catch {
    error.value = "صفحة الطباعة غير متاحة أو انتهت مهلتها.";
    signal("error");
  }
});
const hasMcq = () => papers.value.some((paper) => paper.questions.some((q) => q.kind === "mcq"));
</script>

<template>
  <p v-if="error" class="alert alert-error" role="alert">{{ error }}</p>
  <GuardianReportSet v-else-if="guardian" :reports="guardian" :profile="print.profile" :date="print.date" :header="print.header" />
  <PrintFrame v-else-if="pack">
    <LessonPackageSheets :pack="pack" :profile="print.profile" :date="print.date" :section="print.section" />
  </PrintFrame>
  <PaperBundle
    v-else-if="papers.length && bundle"
    :papers="papers"
    :plan="bundle.plan"
    :seed="bundle.seed"
    :header="print.header"
    :show-key="print.showKey"
  />
  <PaperSet
    v-else-if="papers.length"
    :papers="papers"
    :header="print.header"
    :show-key="print.showKey"
    :bubble="print.bubble && hasMcq()"
    :students="students"
    :codes="codes"
    :keys="keys"
    :copies="copies"
    :blank-after="blankAfter"
  />
</template>
