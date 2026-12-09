<script setup lang="ts">
import { COPYRIGHT_NAME } from "@/utils/brand";
</script>

<template>
  <!-- تذييل الورق: خط علوي، والشعار المقفل يمينًا، وسطران: عنوان الورقة الجاري (--print-footer) ثم سطر الحقوق. -->
  <div class="print-foot-inner">
    <!-- الشعار خلفية لا svg مضمَّنًا: Chromium لا يعيد رسم svg مضمَّن في tfoot المكرَّر بعد الصفحة الأولى -->
    <span class="pf-logo" role="img" aria-label="أوراق"></span>
    <div class="pf-text">
      <p class="pf-title"></p>
      <p class="pf-copy">©&nbsp;{{ COPYRIGHT_NAME }}</p>
    </div>
  </div>
</template>
