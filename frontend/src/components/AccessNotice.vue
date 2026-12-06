<script setup lang="ts">
import { useAuthStore } from "@/stores/auth";

// سبب منع الحساب من أدوات المعلم بمصدر واحد (`auth.accessIssue`): صلاحية التوليد، أو مدرسة الحساب برسالة الخادم
// نفسها التي يرد بها 403 (M10.1 ب).
const auth = useAuthStore();
</script>

<template>
  <p v-if="auth.accessIssue" class="alert alert-error" role="alert">{{ auth.accessIssue }}</p>
</template>
