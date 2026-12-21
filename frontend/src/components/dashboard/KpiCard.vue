<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { money, count } from './palette'

const props = defineProps<{
  label: string; value: number | string | null; money?: boolean; suffix?: string; text?: boolean
  foot?: string | null; delta?: string | null; icon: string; color: string; to?: string
}>()
const shown = ref(0)
let raf = 0
function animate() {
  cancelAnimationFrame(raf)
  if (typeof props.value !== 'number') return
  const from = shown.value, to = props.value, t0 = performance.now()
  const step = (t: number) => {
    const p = Math.min(1, (t - t0) / 700), e = 1 - Math.pow(1 - p, 3)
    shown.value = from + (to - from) * e
    if (p < 1) raf = requestAnimationFrame(step)
  }
  raf = requestAnimationFrame(step)
}
onMounted(animate)
watch(() => props.value, animate)
const display = computed(() => {
  if (props.value == null) return '—'
  if (props.text || typeof props.value !== 'number') return String(props.value)
  const v = props.money ? money(shown.value) : count(Math.round(shown.value))
  return v + (props.suffix || '')
})
const up = computed(() => !String(props.delta || '').startsWith('-'))
</script>

<template>
  <component :is="to ? 'router-link' : 'div'" :to="to" class="kpi" :class="{ link: !!to }">
    <div class="kpi-top">
      <span class="kpi-ic" :style="{ background: color + '1f', color }"><i :class="'fa-solid fa-' + icon"></i></span>
      <span v-if="delta" class="kpi-delta" :class="up ? 'up' : 'down'">
        <i :class="'fa-solid ' + (up ? 'fa-arrow-trend-up' : 'fa-arrow-trend-down')"></i> {{ delta }}
      </span>
    </div>
    <div class="kpi-val">{{ display }}</div>
    <div class="kpi-label">{{ label }}</div>
    <div v-if="foot" class="kpi-foot">{{ foot }} <i v-if="to" class="fa-solid fa-arrow-up-right-from-square"></i></div>
  </component>
</template>

<style scoped>
.kpi { display:block; background:var(--nis-surface); border:1px solid var(--nis-line); border-radius:9px; padding:7px 9px; box-shadow:0 1px 3px rgba(18,31,92,.04);
  text-decoration:none; color:inherit; transition:transform .12s, box-shadow .12s; animation:kpi-rise .35s ease both; min-width:0; }
.kpi.link:hover { transform:translateY(-1px); box-shadow:0 4px 10px rgba(18,31,92,.07); }
@keyframes kpi-rise { from { opacity:0; transform:translateY(4px) } to { opacity:1; transform:none } }
.kpi-top { display:flex; justify-content:space-between; align-items:center; gap:4px; }
.kpi-ic { width:22px; height:22px; border-radius:6px; display:grid; place-items:center; font-size:10px; flex-shrink:0; }
.kpi-delta { font-size:8.5px; font-weight:800; padding:1px 5px; border-radius:999px; white-space:nowrap; }
.kpi-delta.up { background:#e6f4ec; color:#19633e; } .kpi-delta.down { background:#fde8e7; color:#b42318; }
.kpi-val { font-size:clamp(0.85rem, 1.3vw, 1rem); font-weight:800; color:var(--nis-navy); margin-top:3px; line-height:1.08; overflow-wrap:anywhere; font-variant-numeric:tabular-nums; }
.kpi-label { font-size:10px; font-weight:700; color:var(--nis-ink-2); margin-top:0; letter-spacing:.1px; line-height:1.15; }
.kpi-foot { font-size:9px; color:var(--nis-muted); margin-top:2px; line-height:1.2; }
.kpi-foot i { font-size:7px; color:var(--nis-green); }
</style>
