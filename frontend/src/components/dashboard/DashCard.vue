<script setup lang="ts">
defineProps<{ title?: string; sub?: string; span?: number }>()
</script>
<template>
  <section class="dcard" :style="span ? { gridColumn: `span ${span}` } : undefined">
    <div v-if="title || $slots.action" class="dcard-h">
      <div><h3>{{ title }}</h3><p v-if="sub">{{ sub }}</p></div>
      <slot name="action" />
    </div>
    <slot />
  </section>
</template>
<style scoped>
.dcard { background:var(--nis-surface); border:1px solid var(--nis-line); border-radius:16px; padding:18px 20px; box-shadow:0 2px 14px rgba(18,31,92,.05); min-width:0; }
@media (max-width:1000px){ .dcard { grid-column:auto !important; } }
.dcard-h { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:flex-start; gap:10px; margin-bottom:14px; }
.dcard-h h3 { font-size:15px; font-weight:800; color:var(--nis-navy); margin:0; }
.dcard-h p { font-size:12px; color:var(--nis-muted); margin:2px 0 0; }
</style>
