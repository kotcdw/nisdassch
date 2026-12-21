<script setup lang="ts">
defineProps<{ title: string; eyebrow?: string; subtitle?: string }>()
</script>
<template>
  <header class="pg">
    <div class="pg-l">
      <span v-if="eyebrow" class="ui-eyebrow">{{ eyebrow }}</span>
      <h1 class="pg-title">{{ title }}</h1>
      <p v-if="subtitle" class="pg-sub">{{ subtitle }}</p>
    </div>
    <div class="pg-r"><slot /></div>
  </header>
</template>
<style scoped>
.pg { display:flex; justify-content:space-between; align-items:flex-end; gap:16px; margin-bottom:22px; flex-wrap:wrap; }
.pg-title { font-family:var(--nis-font-display); font-size:28px; font-weight:800; color:var(--nis-navy); letter-spacing:-.3px; line-height:1.1; }
.pg-sub { color:var(--nis-muted); font-size:14px; margin-top:4px; }
.pg-r { display:flex; gap:10px; align-items:center; flex-wrap:wrap; }
</style>
