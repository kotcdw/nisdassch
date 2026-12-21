<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  Chart, BarController, BarElement, LineController, LineElement, PointElement, DoughnutController, ArcElement,
  CategoryScale, LinearScale, Tooltip, Legend, Filler,
} from 'chart.js'
import { SERIES, colorAt, money, moneyShort, count } from './palette'

Chart.register(BarController, BarElement, LineController, LineElement, PointElement, DoughnutController, ArcElement,
  CategoryScale, LinearScale, Tooltip, Legend, Filler)

interface DS { label: string; data: (number | null)[]; color?: string }
const props = withDefaults(defineProps<{
  type: 'bar' | 'line' | 'area' | 'doughnut'
  labels: string[]
  datasets: DS[]
  money?: boolean
  height?: number
  /** colour each bar by its category (one series only) */
  perBar?: boolean
  horizontal?: boolean
  center?: string
  centerSub?: string
  ariaLabel?: string
}>(), { money: false, height: 240, perBar: false, horizontal: false })

const canvas = ref<HTMLCanvasElement | null>(null)
let chart: Chart | null = null
const fmt = (v: number) => (props.money ? money(v) : count(v))

function config(): any {
  const ink2 = '#3a4459', muted = '#5b6478', grid = '#eef1f6'
  if (props.type === 'doughnut') {
    const ds = props.datasets[0]
    return {
      type: 'doughnut',
      data: { labels: props.labels, datasets: [{ data: ds?.data || [], backgroundColor: props.labels.map((l, i) => colorAt(i, l)),
        borderColor: '#fff', borderWidth: 2, hoverOffset: 6 }] },
      options: { responsive: true, maintainAspectRatio: false, cutout: '64%', animation: { duration: 600 },
        plugins: {
          legend: { position: 'bottom', labels: { usePointStyle: true, pointStyle: 'circle', boxWidth: 8, color: ink2, font: { size: 12 } } },
          tooltip: { callbacks: { label: (c: any) => {
            const tot = (c.dataset.data as number[]).reduce((a, b) => a + Number(b || 0), 0)
            return ` ${c.label}: ${fmt(c.parsed)} (${tot ? Math.round(c.parsed * 100 / tot) : 0}%)` } } },
        } },
    }
  }
  const isLine = props.type === 'line' || props.type === 'area'
  const datasets = props.datasets.map((d, i) => {
    const c = d.color || SERIES[i % SERIES.length]
    if (isLine) return { label: d.label, data: d.data, borderColor: c, backgroundColor: props.type === 'area' ? c + '2e' : c,
      fill: props.type === 'area', tension: .3, cubicInterpolationMode: 'monotone', borderWidth: 2, pointRadius: 4, pointHoverRadius: 6, pointBackgroundColor: '#fff', pointBorderWidth: 2 }
    return { label: d.label, data: d.data,
      backgroundColor: props.perBar && props.datasets.length === 1 ? props.labels.map((l, j) => colorAt(j, l)) : c,
      borderRadius: 4, borderSkipped: 'start', maxBarThickness: 38, categoryPercentage: .72, barPercentage: .9 }
  })
  const valueAxis = { beginAtZero: true, grid: { color: grid }, border: { display: false },
    ticks: { color: muted, font: { size: 11 }, precision: 0, callback: (v: any) => (props.money ? moneyShort(Number(v)) : count(Number(v))) } }
  const catAxis = { grid: { display: false }, border: { color: '#dfe4ec' }, ticks: { color: muted, font: { size: 11 }, autoSkip: true, maxRotation: 0 } }
  return {
    type: isLine ? 'line' : 'bar',
    data: { labels: props.labels, datasets },
    options: {
      responsive: true, maintainAspectRatio: false, animation: { duration: 600 },
      indexAxis: props.horizontal ? 'y' : 'x',
      interaction: { mode: 'index', intersect: false },
      scales: props.horizontal ? { x: valueAxis, y: catAxis } : { x: catAxis, y: valueAxis },
      plugins: {
        legend: { display: props.datasets.length > 1, position: 'bottom', labels: { usePointStyle: true, boxWidth: 8, color: ink2, font: { size: 12 } } },
        tooltip: { backgroundColor: '#121f5c', padding: 10, cornerRadius: 10,
          callbacks: { label: (c: any) => ` ${c.dataset.label}: ${c.raw == null ? '—' : fmt(Number(c.raw))}` } },
      },
    },
  }
}
function draw() {
  if (!canvas.value) return
  chart?.destroy()
  chart = new Chart(canvas.value, config())
}
onMounted(draw)
watch(() => [props.labels, props.datasets, props.type, props.money], draw, { deep: true })
onBeforeUnmount(() => chart?.destroy())
</script>

<template>
  <div class="dc" :style="{ height: height + 'px' }">
    <canvas ref="canvas" role="img" :aria-label="ariaLabel || 'Chart'"></canvas>
    <div v-if="type === 'doughnut' && center" class="dc-center">
      <b>{{ center }}</b><span v-if="centerSub">{{ centerSub }}</span>
    </div>
  </div>
</template>

<style scoped>
.dc { position:relative; width:100%; }
.dc-center { position:absolute; left:0; right:0; top:0; bottom:34px; display:flex; flex-direction:column; align-items:center; justify-content:center; pointer-events:none; text-align:center; }
.dc-center b { font-size:19px; font-weight:800; color:var(--nis-navy); line-height:1.1; }
.dc-center span { font-size:11px; font-weight:700; color:var(--nis-muted); }
</style>
