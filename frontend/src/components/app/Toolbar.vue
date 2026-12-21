<script setup lang="ts">
defineProps<{ modelValue?: string; placeholder?: string }>()
defineEmits<{ (e: 'update:modelValue', v: string): void }>()
</script>
<template>
  <div class="tb">
    <label v-if="modelValue !== undefined" class="tb-search">
      <i class="fa-solid fa-magnifying-glass"></i>
      <input :value="modelValue" @input="$emit('update:modelValue', ($event.target as HTMLInputElement).value)" :placeholder="placeholder || 'Search…'" />
    </label>
    <slot />
  </div>
</template>
<style scoped>
.tb { display:flex; gap:10px; align-items:center; flex-wrap:wrap; margin-bottom:14px; }
.tb-search { display:flex; align-items:center; gap:10px; height:40px; padding:0 14px; background:#fff; border:1.5px solid var(--nis-line-2); border-radius:12px; min-width:260px; flex:1; max-width:380px; color:var(--nis-muted); }
.tb-search:focus-within { border-color:var(--nis-royal); box-shadow:var(--nis-ring); }
.tb-search input { border:0; outline:0; background:transparent; font:inherit; font-size:14px; color:var(--nis-ink); width:100%; }
:deep(.pill) { height:40px; padding:0 14px; border-radius:12px; border:1.5px solid var(--nis-line-2); background:#fff; font:inherit; font-size:13.5px; font-weight:600; color:var(--nis-ink-2); cursor:pointer; }
:deep(.pill.on) { background:var(--nis-brand-soft); border-color:var(--nis-brand); color:var(--nis-brand); }
:deep(select.pill) { padding-right:30px; appearance:auto; }
:deep(.spacer) { flex:1; }
</style>
