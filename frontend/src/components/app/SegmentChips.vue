<script setup lang="ts">
defineProps<{
  modelValue: string
  options: Array<{ value: string; label: string; count?: number }>
  label?: string
}>()
defineEmits<{ (e: 'update:modelValue', v: string): void }>()
</script>

<template>
  <div class="seg-group" role="radiogroup" :aria-label="label">
    <button v-for="o in options" :key="o.value" type="button"
      class="chip" :class="{ on: modelValue === o.value }"
      @click="$emit('update:modelValue', o.value)">
      {{ o.label }}
      <small v-if="typeof o.count === 'number'">{{ o.count }}</small>
    </button>
  </div>
</template>

<style scoped>
.seg-group { display: inline-flex; background: #fff; border: 1px solid var(--nis-line-2); border-radius: 999px; padding: 3px; gap: 2px; flex-wrap: wrap; }
.chip { padding: 5px 12px; font-size: 11.5px; font-weight: 700; border: 0; border-radius: 999px; background: transparent; color: var(--nis-ink-2); cursor: pointer; font-family: inherit; display: inline-flex; align-items: center; gap: 5px; }
.chip.on { background: var(--nis-royal); color: #fff; }
.chip:hover:not(.on) { background: #eef2ff; color: var(--nis-navy); }
.chip small { font-size: 9.5px; opacity: .8; font-weight: 700; }
.chip.on small { opacity: 1; }
</style>
