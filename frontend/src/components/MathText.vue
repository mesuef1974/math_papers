<script setup lang="ts">
import { computed } from "vue";
import katex from "katex";
import "katex/dist/katex.min.css";
import { hasArabic } from "@/utils/bidi";
import { attachPunctuation, splitMath } from "@/utils/mathText";

const props = defineProps<{ text: string }>();

// صيغة غير صالحة تُعرض كنص بلون الخطر؛ لون الخطر من متغيرات الهوية (ومنها print.css على الورق)، لا أحمر KaTeX الافتراضي.
const units = computed(() =>
  attachPunctuation(splitMath(props.text)).map((segment) =>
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
  units.value.some((unit) => !unit.math && hasArabic(unit.value)) ? "rtl" : undefined,
);
</script>

<template>
  <span class="math-text" :dir="dir">
    <template v-for="(unit, index) in units" :key="index">
      <bdi v-if="unit.math && unit.display" class="math display" dir="ltr" v-html="unit.value" />
      <span v-else-if="unit.math" class="math-unit"
        >{{ unit.lead }}<bdi class="math" dir="ltr" v-html="unit.value" />{{ unit.tail }}</span
      >
      <template v-else>{{ unit.value }}</template>
    </template>
  </span>
</template>

<style scoped>
.math {
  unicode-bidi: isolate;
}
/* المعادلة السطرية وما يلاصقها (علامة الترقيم والقوس) وحدة واحدة: KaTeX يسمح بالكسر بعد «=» و«+» فكانت المعادلة
   تنقسم بين سطرين في نص السؤال الطويل، وبين الصندوق والحرف الملاصق له فرصة كسر فكانت «.» تنزل وحدها.
   الصندوق السطري ينزل كله إلى السطر التالي، وعرضه لا يتجاوز عرض السطر، فالأعرض من السطر وحدها تنكسر داخله ولا
   تخرج عن الهامش. nowrap على الوحدة يلصق العلامة بالمعادلة، وnormal على المعادلة يُبقي لها كسرها الداخلي. */
.math-unit {
  display: inline-block;
  white-space: nowrap;
}
.math-unit > .math {
  white-space: normal;
}
.math.display {
  display: block;
  text-align: center;
  margin-block: var(--space-2);
}
</style>
