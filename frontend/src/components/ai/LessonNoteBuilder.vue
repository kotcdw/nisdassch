<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '@/lib/api'
import { renderMarkdown } from '@/lib/markdown'
import { useToast, errMsg } from '@/lib/toast'

const toast = useToast()

interface Strand { strand: string; sub_strands: string[] }
const ref_ = ref<{ subjects: Record<string, string[]>; strands: Record<string, Strand[]>; core_competencies: string[] } | null>(null)
const plans = ref<any[]>([])
const view = ref<'form' | 'result' | 'list' | 'detail'>('form')
const detail = ref<any | null>(null)
const result = ref<any | null>(null)
const busy = ref(false)
const saved = ref(false)

const form = ref({
  level: 'primary', class_name: 'Class 4', subject: 'Mathematics', strand: '', sub_strand: '', indicator: '',
  week: '1', period: '1', duration: '60 min', date: new Date().toISOString().slice(0, 10),
  core_competencies: ['CP', 'CC'] as string[], rpk: '', tlms: '',
})

const classes: Record<string, string[]> = {
  kg: ['Creche', 'KG 1', 'KG 2'],
  primary: ['Class 1', 'Class 2', 'Class 3', 'Class 4', 'Class 5', 'Class 6'],
  jhs: ['JHS 1', 'JHS 2', 'JHS 3'],
}
const subjects = computed(() => ref_.value?.subjects[form.value.level] ?? [])
const strands = computed<Strand[]>(() => ref_.value?.strands[`${form.value.subject}|${form.value.level}`] ?? [])
const subStrands = computed(() => strands.value.find(s => s.strand === form.value.strand)?.sub_strands ?? [])
const ccOptions = computed(() => (ref_.value?.core_competencies ?? []).map(c => ({ label: c, code: c.match(/\(([A-Z]+)\)/)?.[1] || c })))

// AI v2 state
const providerReady = ref(false)
const variants = ref<any[]>([])
const activeVariant = ref(0)
const generationMode = ref<'single' | 'variants' | 'stream'>('single')
const snippets = ref<Array<{id:number,label:string,icon:string,body:string,scope:string,subject:string}>>([])
const pickedSnippets = ref<number[]>([])
const streamText = ref('')
const streaming = ref(false)
const regenBusy = ref<string>('')
const regenOpen = ref<string>('')
const regenInstruction = ref('')

onMounted(async () => {
  try {
    const [r, p, sn] = await Promise.all([
      api.get('/ai/curriculum/'),
      api.get('/ai/lesson-plans/'),
      api.get('/ai/prompt-snippets/').catch(() => ({ data: { snippets: [] } })),
    ])
    ref_.value = r.data; plans.value = p.data.results ?? p.data
    snippets.value = sn.data.snippets || []
  } catch (e) { toast.error(errMsg(e, 'Could not load curriculum data.')) }
})
function onLevel() { form.value.class_name = classes[form.value.level][0]; form.value.subject = subjects.value[0] || ''; form.value.strand = ''; form.value.sub_strand = '' }
function toggleSnippet(id: number) {
  const i = pickedSnippets.value.indexOf(id)
  if (i >= 0) pickedSnippets.value.splice(i, 1); else pickedSnippets.value.push(id)
}

async function generate(save = false) {
  busy.value = true
  try {
    const body = {
      ...form.value, save,
      snippets: pickedSnippets.value,
      variants: generationMode.value === 'variants' ? 3 : 1,
    }
    const { data } = await api.post('/ai/lesson-plan/generate/', body)
    providerReady.value = !!data.provider_ready
    variants.value = data.plans || []
    activeVariant.value = 0
    result.value = variants.value[0] || null
    saved.value = (data.saved_ids || []).length > 0
    if (saved.value) {
      // Refresh list
      const p = await api.get('/ai/lesson-plans/')
      plans.value = p.data.results ?? p.data
    }
    view.value = 'result'
  } catch (e) { toast.error(errMsg(e, 'Could not generate the lesson note.')) } finally { busy.value = false }
}

function pickVariant(i: number) {
  activeVariant.value = i
  result.value = variants.value[i]
}

async function generateStream() {
  streaming.value = true; streamText.value = ''; view.value = 'result'
  try {
    const resp = await fetch('/api/v1/ai/lesson-plan/stream/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...(api.defaults.headers.common as any) },
      body: JSON.stringify({ ...form.value, snippets: pickedSnippets.value }),
      credentials: 'include',
    })
    if (!resp.ok || !resp.body) throw new Error('Stream failed to start')
    const reader = resp.body.getReader()
    const decoder = new TextDecoder()
    let buf = ''
    while (true) {
      const { done, value } = await reader.read(); if (done) break
      buf += decoder.decode(value, { stream: true })
      const chunks = buf.split('\n\n'); buf = chunks.pop() || ''
      for (const chunk of chunks) {
        if (!chunk.startsWith('data:')) continue
        try {
          const evt = JSON.parse(chunk.slice(5).trim())
          if (evt.delta) streamText.value += evt.delta
          if (evt.error) toast.error(evt.error)
        } catch { /* keep streaming on malformed */ }
      }
    }
  } catch (e: any) {
    toast.error(e?.message || 'Stream failed')
  } finally { streaming.value = false }
}

async function regeneratePhase(phase: string) {
  if (!result.value?.id) { toast.error('Save the plan first before regenerating a phase.'); return }
  regenBusy.value = phase
  try {
    const { data } = await api.post(`/ai/lesson-plan/${result.value.id}/regenerate/`, {
      phase, instruction: regenInstruction.value || '',
    })
    result.value = { ...result.value, [phase]: data.text }
    // Also reflect into variants array
    variants.value[activeVariant.value] = result.value
    regenOpen.value = ''; regenInstruction.value = ''
    toast.success(`${phase} rewritten`)
  } catch (e) { toast.error(errMsg(e, 'Could not regenerate.')) } finally { regenBusy.value = '' }
}
function openPlan(p: any) { detail.value = p; view.value = 'detail' }
async function deletePlan(p: any) {
  if (!confirm('Delete this lesson note?')) return
  try {
    await api.delete(`/ai/lesson-plans/${p.id}/`); plans.value = plans.value.filter(x => x.id !== p.id); view.value = 'list'; toast.success('Lesson note deleted')
  } catch (e) { toast.error(errMsg(e, 'Could not delete the lesson note.')) }
}
function printPlan() { window.print() }

const planSections = (p: any) => [
  ['Relevant Previous Knowledge (RPK)', p.rpk || '—', ''],
  ['Teaching / Learning Materials (TLMs)', p.tlms || '—', ''],
  ['Phase 1 — Introduction (Starter)', p.phase1, 'phase1'],
  ['Phase 2 — Main (New Learning)', p.phase2, 'phase2'],
  ['Phase 3 — Closure (Plenary)', p.phase3, 'phase3'],
  ['Assessment', p.assessment, 'assessment'],
]
</script>

<template>
  <div class="lnb">
    <!-- Sub-nav -->
    <div class="tabs">
      <button :class="{ on: view === 'form' || view === 'result' }" @click="view = 'form'">+ New lesson note</button>
      <button :class="{ on: view === 'list' || view === 'detail' }" @click="view = 'list'">My lesson notes <span class="count">{{ plans.length }}</span></button>
    </div>

    <!-- FORM -->
    <form v-if="view === 'form'" class="form" @submit.prevent="generate(false)">
      <div class="grid3">
        <label>Level<select v-model="form.level" @change="onLevel"><option value="kg">KG</option><option value="primary">Primary</option><option value="jhs">JHS</option></select></label>
        <label>Class<select v-model="form.class_name"><option v-for="c in classes[form.level]" :key="c">{{ c }}</option></select></label>
        <label>Subject<select v-model="form.subject" @change="form.strand = ''; form.sub_strand = ''"><option v-for="s in subjects" :key="s">{{ s }}</option></select></label>
      </div>
      <div class="grid2">
        <label>Strand
          <select v-if="strands.length" v-model="form.strand" @change="form.sub_strand = ''"><option value="">Select…</option><option v-for="s in strands" :key="s.strand">{{ s.strand }}</option></select>
          <input v-else v-model="form.strand" placeholder="e.g. Number" />
        </label>
        <label>Sub-strand
          <select v-if="subStrands.length" v-model="form.sub_strand"><option value="">Select…</option><option v-for="s in subStrands" :key="s">{{ s }}</option></select>
          <input v-else v-model="form.sub_strand" placeholder="e.g. Fractions" />
        </label>
      </div>
      <label>Indicator / learning objective<input v-model="form.indicator" required placeholder="e.g. B4.1.3.1.2 Add and subtract fractions with like denominators" /></label>
      <div class="grid4">
        <label>Week<input v-model="form.week" /></label>
        <label>Period<input v-model="form.period" /></label>
        <label>Duration<input v-model="form.duration" /></label>
        <label>Date<input type="date" v-model="form.date" /></label>
      </div>
      <label>Core competencies
        <div class="cc">
          <label v-for="c in ccOptions" :key="c.code" class="cc-item"><input type="checkbox" :value="c.code" v-model="form.core_competencies" /> {{ c.label }}</label>
        </div>
      </label>
      <div class="grid2">
        <label>RPK (what learners already know)<textarea v-model="form.rpk" rows="2" placeholder="Optional — SIONAI fills a default"></textarea></label>
        <label>TLMs<textarea v-model="form.tlms" rows="2" placeholder="Optional — subject defaults used if blank"></textarea></label>
      </div>
      <!-- Prompt library -->
      <div v-if="snippets.length" class="snippets no-print">
        <div class="snippets-hd"><i class="fa-solid fa-wand-magic-sparkles"></i> Add to this lesson</div>
        <div class="snippets-chips">
          <button v-for="s in snippets" :key="s.id" type="button" class="chip"
            :class="{ on: pickedSnippets.includes(s.id) }" @click="toggleSnippet(s.id)">
            <i :class="'fa-solid ' + (s.icon || 'fa-plus')"></i> {{ s.label }}
          </button>
        </div>
      </div>

      <!-- Mode toggle -->
      <div class="mode-row no-print">
        <div class="seg">
          <button type="button" class="seg-btn" :class="{ on: generationMode === 'single' }" @click="generationMode = 'single'">
            <i class="fa-solid fa-feather"></i> Single
          </button>
          <button type="button" class="seg-btn" :class="{ on: generationMode === 'variants' }" @click="generationMode = 'variants'">
            <i class="fa-solid fa-layer-group"></i> 3 drafts
          </button>
          <button type="button" class="seg-btn" :class="{ on: generationMode === 'stream' }" @click="generationMode = 'stream'">
            <i class="fa-solid fa-wave-square"></i> Live
          </button>
        </div>
        <span class="mode-hint">
          <template v-if="generationMode === 'variants'">3 drafts generated in parallel, pick the best.</template>
          <template v-else-if="generationMode === 'stream'">Watch the plan write itself in real time.</template>
          <template v-else>One lesson note, multi-step chain with tool use.</template>
        </span>
      </div>

      <div class="actions">
        <button v-if="generationMode === 'stream'" type="button" class="btn-primary" :disabled="streaming" @click="generateStream">
          <i class="fa-solid fa-play"></i> {{ streaming ? 'Streaming…' : 'Start live generation' }}
        </button>
        <template v-else>
          <button type="submit" class="btn-primary" :disabled="busy">{{ busy ? 'Generating…' : 'Generate lesson note' }}</button>
          <button type="button" class="btn-green" :disabled="busy" @click="generate(true)">Generate &amp; save</button>
        </template>
      </div>
    </form>

    <!-- RESULT / DETAIL -->
    <div v-else-if="view === 'result' || view === 'detail'" class="plan print-area">
      <!-- Live stream view -->
      <div v-if="streaming || (generationMode === 'stream' && streamText)" class="stream-box no-print">
        <header class="stream-hd">
          <span class="dot"></span>
          <b>SIONAI is writing your lesson note…</b>
          <span class="chars">{{ streamText.length.toLocaleString() }} chars</span>
        </header>
        <pre class="stream-body">{{ streamText }}</pre>
      </div>

      <!-- Variant tabs -->
      <div v-if="variants.length > 1 && view === 'result'" class="variant-tabs no-print">
        <button v-for="(v, i) in variants" :key="i" class="vtab" :class="{ on: activeVariant === i }" @click="pickVariant(i)">
          <b>{{ v.variant_label || String.fromCharCode(65 + i) }}</b>
          <small>Draft</small>
        </button>
        <span class="vtab-hint">Click a draft letter to compare. Save the one you like.</span>
      </div>

      <div class="plan-head">
        <div>
          <div class="eyebrow">GES Lesson Note{{ saved && view === 'result' ? ' · saved' : '' }}</div>
          <h3>{{ (view === 'result' ? result : detail).subject }} — {{ (view === 'result' ? result : detail).class || (view === 'result' ? result : detail).class_name }}</h3>
        </div>
        <div class="plan-actions no-print">
          <button class="btn-ghost" @click="printPlan">Print</button>
          <button v-if="view === 'result' && !saved" class="btn-green" @click="generate(true)">Save</button>
          <button v-if="view === 'detail'" class="btn-danger" @click="deletePlan(detail)">Delete</button>
          <button class="btn-ghost" @click="view = view === 'result' ? 'form' : 'list'">Back</button>
        </div>
      </div>
      <template v-for="p in [view === 'result' ? result : detail]" :key="p.id || 'r'">
        <table class="facts">
          <tr><th>School</th><td>Naylor International S.D.A School</td><th>Date</th><td>{{ p.date || '—' }}</td></tr>
          <tr><th>Week / Period</th><td>{{ p.week }} / {{ p.period }}</td><th>Duration</th><td>{{ p.duration }}</td></tr>
          <tr><th>Strand</th><td>{{ p.strand }}</td><th>Sub-strand</th><td>{{ p.sub_strand || '—' }}</td></tr>
          <tr><th>Indicator</th><td colspan="3">{{ p.indicator }}</td></tr>
          <tr><th>Core competencies</th><td colspan="3">{{ Array.isArray(p.core_competencies) ? p.core_competencies.join(', ') : p.core_competencies }}</td></tr>
          <tr><th>Teacher</th><td colspan="3">{{ p.teacher || p.teacher_name || '' }}</td></tr>
        </table>
        <section v-for="[title, body, phase] in planSections(p)" :key="title" class="phase">
          <h4>
            {{ title }}
            <button v-if="phase && view === 'result' && p.id" type="button" class="regen-btn no-print"
              :disabled="regenBusy === phase" @click="regenOpen = regenOpen === phase ? '' : phase">
              <i class="fa-solid fa-rotate" :class="{ 'fa-spin': regenBusy === phase }"></i> Rewrite
            </button>
          </h4>
          <div v-if="regenOpen === phase" class="regen-panel no-print">
            <input v-model="regenInstruction" type="text" placeholder="How should this phase change? (optional)" />
            <button type="button" class="btn-green" :disabled="regenBusy === phase" @click="regeneratePhase(phase)">
              {{ regenBusy === phase ? 'Rewriting…' : 'Rewrite this section' }}
            </button>
            <button type="button" class="btn-ghost" @click="regenOpen = ''; regenInstruction = ''">Cancel</button>
          </div>
          <div class="md" v-html="renderMarkdown(body)"></div>
        </section>

        <!-- Visual aids pulled from Wikimedia Commons / Openverse -->
        <section v-if="Array.isArray(p.images) && p.images.length" class="phase illustrations">
          <h4>Illustrations &amp; images <small class="src-note">Free CC-licensed · from Wikimedia Commons &amp; Openverse</small></h4>
          <div class="img-grid">
            <a v-for="(img, i) in p.images" :key="i" :href="img.descriptionurl || img.full_url" target="_blank" rel="noopener" class="img-card">
              <img :src="img.thumb_url || img.full_url" :alt="img.title" loading="lazy" />
              <div class="img-meta">
                <div class="img-title">{{ img.title }}</div>
                <div class="img-license">{{ img.license }} · {{ img.source }}</div>
              </div>
            </a>
          </div>
        </section>

        <!-- Background summary from Wikipedia -->
        <section v-if="p.resources && p.resources.background" class="phase background">
          <h4>Teacher background <small class="src-note">From Wikipedia</small></h4>
          <p class="bg-summary">{{ p.resources.background.summary }}</p>
          <a :href="p.resources.background.url" target="_blank" rel="noopener" class="bg-link">
            Read the full article on Wikipedia →
          </a>
        </section>

        <!-- Official references (NaCCa curriculum + GES/WAEC/MoE) -->
        <section v-if="p.resources && (p.resources.curriculum || (p.resources.resources || []).length)" class="phase refs">
          <h4>Curriculum &amp; references <small class="src-note">GES · NaCCa · WAEC</small></h4>
          <div v-if="p.resources.curriculum" class="ref-primary">
            <div class="ref-eyebrow">OFFICIAL CURRICULUM</div>
            <a :href="p.resources.curriculum.url" target="_blank" rel="noopener" class="ref-link primary">
              NaCCa {{ p.resources.curriculum.level }} {{ p.resources.curriculum.subject }} Curriculum (PDF)
            </a>
          </div>
          <ul class="ref-list">
            <li v-for="r in (p.resources.resources || []).filter((x: any) => x.kind !== 'curriculum')" :key="r.url">
              <a :href="r.url" target="_blank" rel="noopener">{{ r.label }}</a>
            </li>
          </ul>
        </section>
      </template>
    </div>

    <!-- LIST -->
    <div v-else class="list">
      <div v-if="!plans.length" class="empty">No lesson notes yet — generate your first one.</div>
      <button v-for="p in plans" :key="p.id" class="plan-row" @click="openPlan(p)">
        <div>
          <div class="pr-title">{{ p.subject }} · {{ p.class_name }}</div>
          <div class="pr-sub">{{ p.strand }}{{ p.sub_strand ? ' › ' + p.sub_strand : '' }} · Week {{ p.week || '—' }}</div>
        </div>
        <div class="pr-date">{{ p.date || new Date(p.created_at).toLocaleDateString() }}</div>
      </button>
    </div>
  </div>
</template>

<style scoped>
.lnb { padding:18px 20px; overflow-y:auto; height:100%; font-family:var(--nis-font-body); }
.tabs { display:flex; gap:8px; margin-bottom:16px; }
.tabs button { height:36px; padding:0 14px; border-radius:9px; font:inherit; font-size:13px; font-weight:700; background:#fff; border:1.5px solid var(--nis-line); color:var(--nis-ink-2); cursor:pointer; }
.tabs button.on { background:var(--nis-brand); color:#fff; border-color:var(--nis-brand); }
.count { margin-left:6px; background:rgba(255,255,255,.2); padding:1px 7px; border-radius:999px; font-size:11px; }
.tabs button:not(.on) .count { background:var(--nis-brand-soft); color:var(--nis-brand); }

.form { display:flex; flex-direction:column; gap:14px; max-width:860px; }
.form label { display:flex; flex-direction:column; gap:5px; font-size:12.5px; font-weight:700; color:var(--nis-ink-2); }
.form input, .form select, .form textarea { font:inherit; font-size:14px; font-weight:400; color:var(--nis-ink); border:1.5px solid var(--nis-line-2); border-radius:10px; padding:9px 11px; background:#fff; }
.form input:focus, .form select:focus, .form textarea:focus { outline:none; border-color:var(--nis-royal); box-shadow:var(--nis-ring); }
.grid2 { display:grid; grid-template-columns:1fr 1fr; gap:12px; } .grid3 { display:grid; grid-template-columns:repeat(3,1fr); gap:12px; } .grid4 { display:grid; grid-template-columns:repeat(4,1fr); gap:12px; }
.cc { display:grid; grid-template-columns:repeat(2,1fr); gap:6px 14px; }
.cc-item { flex-direction:row !important; align-items:center; gap:8px !important; font-weight:500 !important; font-size:13px; }
.actions { display:flex; gap:10px; padding-top:4px; }
.btn-primary { background:var(--nis-grad-primary); box-shadow:var(--nis-shadow-primary); color:#fff; padding:10px 18px; border-radius:10px; border:0; font-weight:700; font-size:14px; cursor:pointer; } .btn-primary:disabled { opacity:.6; }
.btn-green { background:var(--nis-grad-green); color:#fff; padding:10px 18px; border-radius:10px; border:0; font-weight:700; font-size:14px; cursor:pointer; } .btn-green:disabled { opacity:.6; }
.btn-ghost { background:#fff; border:1.5px solid var(--nis-line-2); color:var(--nis-ink-2); padding:8px 14px; border-radius:10px; font-weight:700; font-size:13px; cursor:pointer; }
.btn-danger { background:var(--nis-danger-soft); border:1px solid #f5c2c0; color:var(--nis-danger); padding:8px 14px; border-radius:10px; font-weight:700; font-size:13px; cursor:pointer; }

.plan { max-width:860px; }
.plan-head { display:flex; justify-content:space-between; align-items:flex-start; gap:12px; margin-bottom:12px; }
.plan-head h3 { font-size:20px; font-weight:800; color:#121f5c; }
.eyebrow { font-size:10.5px; font-weight:800; letter-spacing:1.3px; text-transform:uppercase; color:#1f7a4d; }
.plan-actions { display:flex; gap:8px; }
.facts { width:100%; border-collapse:collapse; font-size:13px; margin-bottom:14px; }
.facts th, .facts td { border:1px solid #e3e7ee; padding:7px 10px; text-align:left; vertical-align:top; }
.facts th { background:#f7f8fb; color:#3a4459; font-weight:700; width:18%; white-space:nowrap; }
.phase { background:#fff; border:1px solid #e3e7ee; border-radius:12px; padding:14px 16px; margin-bottom:10px; }
.phase h4 { font-size:13px; font-weight:800; color:#121f5c; margin-bottom:6px; }
.md { font-size:13.5px; line-height:1.6; color:#1a2233; white-space:pre-wrap; }
.md :deep(p){ margin:0 0 4px } .md :deep(ul),.md :deep(ol){ margin:2px 0 4px 18px } .md :deep(strong){ color:#121f5c }

.list { display:flex; flex-direction:column; gap:8px; max-width:860px; }
.empty { color:#5b6478; font-size:14px; padding:24px; text-align:center; background:#fff; border:1px dashed #cfd6e1; border-radius:12px; }
.plan-row { display:flex; justify-content:space-between; align-items:center; text-align:left; background:#fff; border:1px solid #e3e7ee; border-radius:12px; padding:12px 14px; transition:box-shadow .12s, border-color .12s; }
.plan-row:hover { border-color:#cfd6e1; box-shadow:0 6px 18px rgba(18,31,92,.08); }
.pr-title { font-weight:700; color:#121f5c; font-size:14px; } .pr-sub { font-size:12.5px; color:#5b6478; margin-top:2px; } .pr-date { font-size:12px; color:#8d99bd; }

@media print {
  .no-print, .tabs { display:none !important; }
  .lnb { padding:0; overflow:visible; }
}

/* AI v2 styles */
.snippets { margin:12px 0 6px; padding:10px 12px; background:#f7f8fb; border:1px solid var(--nis-line); border-radius:10px; }
.snippets-hd { font-size:11px; font-weight:800; letter-spacing:.5px; text-transform:uppercase; color:var(--nis-muted); margin-bottom:6px; }
.snippets-chips { display:flex; flex-wrap:wrap; gap:6px; }
.chip { background:#fff; border:1px solid var(--nis-line-2); border-radius:999px; padding:4px 10px; font-size:11.5px; font-weight:700; color:var(--nis-ink-2); cursor:pointer; display:inline-flex; align-items:center; gap:6px; }
.chip i { font-size:10px; color:var(--nis-royal); }
.chip.on { background:var(--nis-royal); color:#fff; border-color:var(--nis-royal); }
.chip.on i { color:#fff; }

.mode-row { display:flex; align-items:center; gap:10px; margin:8px 0 4px; flex-wrap:wrap; }
.seg { display:inline-flex; background:#fff; border:1px solid var(--nis-line-2); border-radius:999px; padding:3px; gap:2px; }
.seg-btn { padding:5px 12px; font-size:11.5px; font-weight:700; border:0; border-radius:999px; background:transparent; color:var(--nis-ink-2); cursor:pointer; display:inline-flex; align-items:center; gap:5px; }
.seg-btn.on { background:var(--nis-royal); color:#fff; }
.seg-btn i { font-size:10px; }
.mode-hint { font-size:11.5px; color:var(--nis-muted); }

.variant-tabs { display:flex; align-items:center; gap:8px; flex-wrap:wrap; margin-bottom:10px; }
.vtab { background:#fff; border:1.5px solid var(--nis-line-2); border-radius:10px; padding:6px 14px; cursor:pointer; display:inline-flex; flex-direction:column; align-items:center; min-width:60px; }
.vtab b { font-size:14px; color:var(--nis-navy); font-weight:800; }
.vtab small { font-size:9.5px; letter-spacing:.5px; text-transform:uppercase; color:var(--nis-muted); margin-top:1px; }
.vtab.on { border-color:var(--nis-royal); background:var(--nis-brand-soft); }
.vtab.on b { color:var(--nis-royal); }
.vtab-hint { font-size:11.5px; color:var(--nis-muted); }

.stream-box { background:#0f1740; color:#e2e8f0; border-radius:12px; padding:12px 14px; margin-bottom:12px; box-shadow:0 10px 24px rgba(15,23,42,.18); }
.stream-hd { display:flex; align-items:center; gap:8px; font-size:12px; margin-bottom:8px; }
.stream-hd .dot { width:8px; height:8px; border-radius:50%; background:#10b981; animation:pulse 1.5s infinite; }
@keyframes pulse { 0%,100% { opacity:1; } 50% { opacity:.3; } }
.stream-hd b { color:#fff; }
.stream-hd .chars { margin-left:auto; color:#94a3b8; font-size:10.5px; }
.stream-body { background:rgba(0,0,0,.22); border-radius:8px; padding:10px 12px; font-family:ui-monospace,Menlo,Consolas,monospace; font-size:12px; line-height:1.5; white-space:pre-wrap; max-height:240px; overflow:auto; margin:0; color:#cbd5e1; }

.regen-btn { font-size:10.5px; font-weight:700; background:#fff; border:1px solid var(--nis-line-2); color:var(--nis-ink-2); padding:3px 8px; border-radius:7px; cursor:pointer; display:inline-flex; align-items:center; gap:5px; margin-left:8px; vertical-align:middle; }
.regen-btn:hover:not(:disabled) { border-color:var(--nis-royal); color:var(--nis-royal); }
.regen-btn i { font-size:9px; }
.regen-panel { display:flex; gap:6px; align-items:center; margin:6px 0 8px; padding:8px; background:#f8fafc; border:1px solid var(--nis-line); border-radius:8px; flex-wrap:wrap; }
.regen-panel input { flex:1; min-width:200px; height:30px; padding:0 10px; border:1px solid var(--nis-line-2); border-radius:6px; font:inherit; font-size:12.5px; }
@media print { .no-print { display:none !important; } }


/* Illustrations grid */
.illustrations h4 { display:flex; align-items:center; gap:10px; }
.src-note { font-size:10.5px; font-weight:500; color:var(--nis-ink-2); background:var(--nis-brand-soft); padding:3px 10px; border-radius:999px; }
.img-grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(180px, 1fr)); gap:14px; margin-top:8px; }
.img-card { display:block; border:1px solid var(--nis-line); border-radius:10px; overflow:hidden; text-decoration:none; color:inherit; background:#fff; transition:transform .12s, box-shadow .12s; }
.img-card:hover { transform:translateY(-2px); box-shadow:0 6px 18px rgba(0,0,0,.08); border-color:var(--nis-brand); }
.img-card img { width:100%; height:130px; object-fit:cover; display:block; background:#f1f5f9; }
.img-meta { padding:8px 10px; }
.img-title { font-size:12px; font-weight:600; color:var(--nis-ink); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.img-license { font-size:10.5px; color:var(--nis-ink-2); margin-top:3px; }

/* Teacher background panel */
.background .bg-summary { font-size:14px; line-height:1.6; color:var(--nis-ink); margin:4px 0 10px; }
.background .bg-link { color:var(--nis-brand); font-weight:600; font-size:13px; text-decoration:none; }
.background .bg-link:hover { text-decoration:underline; }

/* Curriculum references */
.refs h4 { display:flex; align-items:center; gap:10px; }
.ref-primary { background:var(--nis-brand-soft); border:1px solid var(--nis-brand); border-radius:10px; padding:12px 14px; margin:6px 0 12px; }
.ref-eyebrow { font-size:10.5px; font-weight:700; letter-spacing:1px; color:var(--nis-brand); margin-bottom:4px; }
.ref-link { color:var(--nis-brand); font-weight:600; font-size:14px; text-decoration:none; }
.ref-link:hover { text-decoration:underline; }
.ref-link.primary { font-size:15px; }
.ref-list { list-style:none; padding:0; margin:0; display:grid; grid-template-columns:repeat(auto-fill, minmax(220px, 1fr)); gap:6px; }
.ref-list li a { display:block; padding:7px 11px; background:#fff; border:1px solid var(--nis-line); border-radius:8px; color:var(--nis-ink); text-decoration:none; font-size:13px; }
.ref-list li a:hover { border-color:var(--nis-brand); color:var(--nis-brand); background:var(--nis-brand-soft); }

/* Print: illustrations stay, references become plain URLs */
@media print {
  .img-card { break-inside:avoid; border-color:#ccc !important; box-shadow:none !important; }
  .ref-list li a::after { content:" (" attr(href) ")"; font-size:10px; color:#888; }
  .background .bg-link::after { content:" (" attr(href) ")"; font-size:10px; color:#888; }
}
</style>
