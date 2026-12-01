<script setup lang="ts">
import { computed } from "vue";
import katex from "katex";
import "katex/dist/katex.min.css";
import { hasArabic } from "@/utils/bidi";
import { splitMath } from "@/utils/mathText";

const props = defineProps<{ text: string }>();

// صيغة غير صالحة تُعرض كنص بلون الخطر؛ لون الخطر من متغيرات الهوية (ومنها print.css على الورق)، لا أحمر KaTeX الافتراضي.
const segments = computed(() =>
  splitMath(props.text).map((segment) =>
    segment.math
      ? {
          ...segment,
          // السطري بحجم كامل (كسور ونهايات كما في الكتب)؛ المعروض كامل أصلًا، فلا نكرر.
          value: katex.renderToString(segment.display ? segment.value : `\\displaystyle ${segment.value}`, {
            throwOnError: false,
            displayMode: segment.display,
            errorColor: "var(--color-danger)",
          }),
        }
      : segment,
  ),
);

// الجملة التي فيها كلام عربي خارج المعادلات عربية الاتجاه من محتواها لا من حاويها: بدائل الاختيار تُصفّ A ثم B
// من اليسار (حاوٍ LTR)، ولو ورثت الجملة اتجاهه لانقلب «للدالة $g$» ووقع الرمز في غير آخر الجملة.
// الرياضي الخالص بلا اتجاه خاص: يبقى على اتجاه حاويه.
const dir = computed(() =>
  segments.value.some((segment) => !segment.math && hasArabic(segment.value)) ? "rtl" : undefined,
);
</script>

<template>
  <span class="math-text" :dir="dir">
    <template v-for="(segment, index) in segments" :key="index">
      <bdi v-if="segment.math" class="math" :class="{ display: segment.display }" dir="ltr" v-html="segment.value" />
      <template v-else>{{ segment.value }}</template>
    </template>
  </span>
</template>

<style scoped>
.math {
  unicode-bidi: isolate;
}
/* المعادلة السطرية قطعة واحدة: KaTeX يسمح بالكسر بعد «=» و«+»، فكانت تنقسم بين سطرين في نص السؤال الطويل.
   الصندوق السطري ينزل كله إلى السطر التالي، وعرضه لا يتجاوز عرض السطر، فالأعرض من السطر وحدها تنكسر داخله
   ولا تخرج عن الهامش (ولهذا لا white-space: nowrap). */
.math:not(.display) {
  display: inline-block;
}
.math.display {
  display: block;
  text-align: center;
  margin-block: var(--space-2);
}
</style>
