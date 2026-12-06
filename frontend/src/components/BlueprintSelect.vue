<script setup lang="ts">
import { computed } from "vue";
import { blueprintGroups, type ReadinessBlueprint } from "@/stores/readiness";

// اختيار جدول مواصفات مجمّعًا بمقرره: صفحة الجاهزية ولوحة منسّق المادة من القائمة نفسها.
const props = defineProps<{ blueprints: ReadinessBlueprint[] }>();
const model = defineModel<string>({ required: true });
const groups = computed(() => blueprintGroups(props.blueprints));
</script>

<template>
  <label class="field">
    <span>جدول المواصفات</span>
    <select v-model="model" class="input" name="blueprint" required>
      <option value="" disabled>اختر الجدول</option>
      <optgroup v-for="g in groups" :key="g.title" :label="g.title">
        <option v-for="b in g.items" :key="b.slug" :value="b.slug">
          {{ b.title }} ({{ b.assessment_label }}، {{ b.total_marks }} درجة)
        </option>
      </optgroup>
    </select>
  </label>
</template>
