<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { api } from '@/lib/api'

interface Panel {
  lessons: { total: number; last_30_days: number; last_7_days: number }
  curriculum: { unique_pairs: number; subjects: number }
  snippets: { label: string; count: number }[]
  model_mix: { source: string; n: number }[]
  avg_generation_seconds: number
  top_strands: { subject: string; strand: string; n: number }[]
}

const data = ref<Panel | null>(null)
const loading = ref(true)
const error = ref('')

async function load() {
  loading.value = true
  error.value = ''
  try {
    const { data: res } = await api.get('/ai/lesson/analytics/')
    data.value = res as Panel
  } catch (e: any) {
    error.value = e?.response?.data?.detail || e?.message || 'Could not load analytics'
  } finally {
    loading.value = false
  }
}
onMounted(load)

const snippetMax = computed(() => Math.max(1, ...(data.value?.snippets || []).map(s => s.count)))
const strandMax  = computed(() => Math.max(1, ...(data.value?.top_strands || []).map(s => s.n)))
const modelTotal = computed(() => (data.value?.model_mix || []).reduce((a, b) => a + b.n, 0) || 1)

function pct(n: number, d: number) { return Math.round((n / d) * 100) }
function label(src: string) {
  if (src === 'template') return 'Template fallback'
  if (src === 'rag_llm') return 'LLM + RAG'
  if (src === 'llm')     return 'LLM only'
  return src || 'Unknown'
}
</script>

<template>
  <div class="analytics-page">
    <header class="page-head">
      <h1>Lesson Notes · Analytics</h1>
      <button class="btn-ghost" @click="load" :disabled="loading">
        {{ loading ? 'Loading…' : 'Refresh' }}
      </button>
    </header>

    <div v-if="loading && !data" class="loading">Loading…</div>
    <div v-else-if="error" class="error">{{ error }}</div>

    <div v-else-if="data" class="grid">
      <!-- 1 — Lessons generated -->
      <section class="card stat-card">
        <div class="eyebrow">Lessons generated</div>
        <div class="big-stat">{{ data.lessons.total }}</div>
        <div class="stat-rows">
          <div><span>{{ data.lessons.last_30_days }}</span> in last 30 days</div>
          <div><span>{{ data.lessons.last_7_days }}</span> in last 7 days</div>
        </div>
      </section>

      <!-- 2 — Curriculum coverage -->
      <section class="card stat-card">
        <div class="eyebrow">Curriculum coverage</div>
        <div class="big-stat">{{ data.curriculum.unique_pairs }}</div>
        <div class="stat-rows">
          <div>unique strand × subject pairs</div>
          <div><span>{{ data.curriculum.subjects }}</span> subjects touched</div>
        </div>
      </section>

      <!-- 3 — Avg generation time -->
      <section class="card stat-card">
        <div class="eyebrow">Avg generation time</div>
        <div class="big-stat">{{ data.avg_generation_seconds }}<small>s</small></div>
        <div class="stat-rows"><div>per lesson, materials included</div></div>
      </section>

      <!-- 4 — Model mix -->
      <section class="card">
        <div class="eyebrow">Model mix</div>
        <div v-if="!data.model_mix.length" class="empty">No lessons saved yet.</div>
        <div v-else class="model-mix">
          <div v-for="m in data.model_mix" :key="m.source" class="mix-row">
            <div class="mix-label">{{ label(m.source) }}</div>
            <div class="mix-bar"><div class="mix-fill" :style="{ width: pct(m.n, modelTotal) + '%' }"></div></div>
            <div class="mix-n">{{ m.n }} · {{ pct(m.n, modelTotal) }}%</div>
          </div>
        </div>
      </section>

      <!-- 5 — Top snippets -->
      <section class="card">
        <div class="eyebrow">Top snippets used</div>
        <div v-if="!data.snippets.length" class="empty">No snippets applied yet.</div>
        <ul v-else class="bar-list">
          <li v-for="s in data.snippets" :key="s.label">
            <div class="bar-label">{{ s.label }}</div>
            <div class="bar-track"><div class="bar-fill" :style="{ width: pct(s.count, snippetMax) + '%' }"></div></div>
            <div class="bar-n">{{ s.count }}</div>
          </li>
        </ul>
      </section>

      <!-- 6 — Most-taught strands -->
      <section class="card wide">
        <div class="eyebrow">Most-taught topics</div>
        <div v-if="!data.top_strands.length" class="empty">Nothing taught yet.</div>
        <ul v-else class="bar-list">
          <li v-for="s in data.top_strands" :key="s.subject + '-' + s.strand">
            <div class="bar-label"><b>{{ s.subject }}</b> · {{ s.strand }}</div>
            <div class="bar-track"><div class="bar-fill alt" :style="{ width: pct(s.n, strandMax) + '%' }"></div></div>
            <div class="bar-n">{{ s.n }}</div>
          </li>
        </ul>
      </section>
    </div>
  </div>
</template>

<style scoped>
.analytics-page { padding: 20px 24px 40px; }
.page-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px; }
.page-head h1 { margin: 0; font-size: 22px; }
.btn-ghost { background:transparent; border:1px solid #e5e7eb; padding:6px 14px; border-radius:6px; cursor:pointer; font-size:13px; }
.btn-ghost:disabled { opacity:.5; cursor:wait; }

.loading, .error, .empty { padding:40px 0; text-align:center; color:#6b7280; }
.error { color:#b91c1c; }

.grid { display:grid; grid-template-columns: repeat(3, minmax(0,1fr)); gap:16px; }
.wide { grid-column: span 3; }

.card { background:#fff; border:1px solid #e5e7eb; border-radius:10px; padding:18px 20px; }
.eyebrow { font-size:11px; font-weight:600; text-transform:uppercase; letter-spacing:.05em; color:#6b7280; margin-bottom:10px; }

.stat-card .big-stat { font-size:48px; font-weight:700; line-height:1; color:#047857; margin-bottom:12px; }
.stat-card .big-stat small { font-size:20px; color:#6b7280; margin-left:4px; }
.stat-rows { font-size:13px; color:#374151; }
.stat-rows div { margin:3px 0; }
.stat-rows span { font-weight:600; color:#111; }

.model-mix { display:flex; flex-direction:column; gap:10px; }
.mix-row { display:grid; grid-template-columns: 120px 1fr 80px; align-items:center; gap:10px; font-size:13px; }
.mix-bar { background:#f3f4f6; border-radius:4px; height:10px; overflow:hidden; }
.mix-fill { background:#047857; height:100%; }
.mix-n { color:#6b7280; font-size:12px; text-align:right; }

.bar-list { list-style:none; padding:0; margin:0; }
.bar-list li { display:grid; grid-template-columns: 1fr 1fr 40px; align-items:center; gap:10px; padding:5px 0; font-size:13px; }
.bar-label { color:#374151; }
.bar-track { background:#f3f4f6; border-radius:4px; height:8px; overflow:hidden; }
.bar-fill { background:#0d9488; height:100%; }
.bar-fill.alt { background:#4f46e5; }
.bar-n { color:#6b7280; text-align:right; font-weight:600; }

@media (max-width: 900px) {
  .grid { grid-template-columns: 1fr; }
  .wide { grid-column: auto; }
}
</style>
