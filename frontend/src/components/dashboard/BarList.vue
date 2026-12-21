<script setup lang="ts">
import { computed } from 'vue'
import { colorAt, money, count, type Pt } from './palette'
const props = withDefaults(defineProps<{ items: Pt[]; money?: boolean; color?: string; cols?: number; empty?: string }>(),
  { money: false, cols: 1, empty: 'Nothing recorded yet.' })
const max = computed(() => Math.max(1, ...(props.items || []).map(i => Number(i.value) || 0)))
const fmt = (v: any) => (props.money ? money(Number(v)) : count(Number(v)))
</script>
<template>
  <p v-if="!items?.length" class="bl-empty">{{ empty }}</p>
  <ul v-else class="bl" :style="{ gridTemplateColumns: `repeat(${cols}, minmax(0,1fr))` }">
    <li v-for="(it, i) in items" :key="it.name + i">
      <div class="bl-row"><span class="bl-l">{{ it.name }}</span><b>{{ fmt(it.value) }}</b></div>
      <div class="bl-track"><div class="bl-fill" :style="{ width: (Number(it.value) / max * 100) + '%', background: color || colorAt(i, it.name) }"></div></div>
    </li>
  </ul>
</template>
<style scoped>
.bl { list-style:none; display:grid; gap:12px 24px; margin:0; padding:0; }
@media (max-width:700px){ .bl { grid-template-columns:1fr !important; } }
.bl-row { display:flex; justify-content:space-between; gap:12px; font-size:13px; margin-bottom:5px; }
.bl-l { font-weight:600; color:var(--nis-ink-2); overflow-wrap:anywhere; }
.bl-row b { flex-shrink:0; color:var(--nis-ink); font-variant-numeric:tabular-nums; }
.bl-track { height:10px; border-radius:99px; background:#eef1f6; overflow:hidden; }
.bl-fill { height:100%; border-radius:99px; transition:width .7s ease; min-width:2px; }
.bl-empty { font-size:13px; color:var(--nis-muted); padding:6px 0; }
</style>
