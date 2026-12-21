<script setup lang="ts">
defineProps<{ options: { value: string; label: string }[]; modelValue: string; label?: string }>()
defineEmits<{ (e: 'update:modelValue', v: string): void }>()
</script>
<template>
  <div class="pt" role="radiogroup" :aria-label="label">
    <button v-for="o in options" :key="o.value" type="button" role="radio" :aria-checked="modelValue === o.value"
      :class="{ on: modelValue === o.value }" @click="$emit('update:modelValue', o.value)">{{ o.label }}</button>
  </div>
</template>
<style scoped>
.pt { display:flex; flex-wrap:wrap; gap:4px; background:#eef1f6; border-radius:999px; padding:4px; }
.pt button { border:0; background:transparent; font:inherit; font-size:12px; font-weight:800; color:var(--nis-ink-2); padding:6px 12px; border-radius:999px; cursor:pointer; }
.pt button.on { background:var(--nis-navy); color:#fff; box-shadow:0 2px 6px rgba(18,31,92,.25); }
.pt button:not(.on):hover { color:var(--nis-ink); }
</style>
