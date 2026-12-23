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

const activeTab = ref<'plan' | 'slides' | 'worksheet' | 'homework' | 'rubric' | 'materials' | 'vocab' | 'script'>('plan')
const editing = ref<string>('')         // which tab is in edit mode (or '')
const savingEdit = ref(false)
const dlOpen = ref(false)

// Simple click-outside directive for the dropdown menu
const vClickOutside = {
  mounted(el: HTMLElement, binding: any) {
    (el as any).__ccHandler__ = (e: Event) => {
      if (!el.contains(e.target as Node)) binding.value()
    }
    document.addEventListener('mousedown', (el as any).__ccHandler__)
  },
  unmounted(el: any) {
    document.removeEventListener('mousedown', (el as any).__ccHandler__)
  },
}
const editSnapshot = ref<Record<string, any>>({})  // for Cancel

function startEdit(p: any) {
  editing.value = activeTab.value
  // deep clone the editable JSON so Cancel can revert
  const slot: Record<string, any> = {}
  const keys = ['phase1', 'phase2', 'phase3', 'assessment', 'remarks',
                'slides', 'worksheet', 'homework', 'rubric',
                'materials_list', 'local_vocab', 'teacher_script']
  for (const k of keys) slot[k] = JSON.parse(JSON.stringify(p[k] ?? (Array.isArray(p[k]) ? [] : (typeof p[k] === 'object' ? {} : ''))))
  editSnapshot.value = slot
}

function cancelEdit(p: any) {
  // revert to snapshot
  for (const k of Object.keys(editSnapshot.value)) p[k] = editSnapshot.value[k]
  editing.value = ''
}

async function saveEdit(p: any) {
  if (!p?.id) { editing.value = ''; return }
  savingEdit.value = true
  try {
    // map UI tab → payload fields to send
    const payload: Record<string, any> = {}
    if (activeTab.value === 'plan') {
      for (const k of ['phase1','phase2','phase3','assessment','remarks']) payload[k] = p[k]
    } else if (activeTab.value === 'slides') {
      payload.slides = p.slides || []
    } else if (activeTab.value === 'worksheet') {
      payload.worksheet = p.worksheet || {}
    } else if (activeTab.value === 'homework') {
      payload.homework = p.homework || {}
    } else if (activeTab.value === 'rubric') {
      payload.rubric = p.rubric || []
    } else if (activeTab.value === 'materials') {
      payload.materials_list = p.materials_list || []
    } else if (activeTab.value === 'vocab') {
      payload.local_vocab = p.local_vocab || []
    } else if (activeTab.value === 'script') {
      payload.teacher_script = p.teacher_script || {}
    }
    const { data } = await api.patch(`/ai/lesson-plan/${p.id}/materials/`, payload)
    p.edit_count = data.edit_count
    p.last_edited_at = data.last_edited_at
    editing.value = ''
  } catch (e: any) {
    alert('Save failed: ' + (e?.response?.data?.detail || e?.message || 'unknown'))
  } finally {
    savingEdit.value = false
  }
}

// ─── Downloads ───
function downloadLesson(p: any, fmt: 'docx' | 'pdf') {
  if (!p?.id) { alert('Save the lesson first, then download.'); return }
  // Use the token from the auth store so backend sees the user
  const url = `/api/v1/ai/lesson-plan/${p.id}/export/${fmt}/`
  // Use api.get with blob to attach auth headers; then trigger download
  api.get(url.replace('/api/v1', ''), { responseType: 'blob' }).then(r => {
    const blob = new Blob([r.data], { type: fmt === 'pdf' ? 'application/pdf' : 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' })
    const link = document.createElement('a')
    link.href = URL.createObjectURL(blob)
    const cd = r.headers['content-disposition'] || ''
    const match = cd.match(/filename="?([^";]+)"?/i)
    link.download = match ? match[1] : `lesson-note.${fmt}`
    document.body.appendChild(link); link.click(); link.remove()
    setTimeout(() => URL.revokeObjectURL(link.href), 1000)
  }).catch(e => {
    alert('Download failed: ' + (e?.response?.data?.detail || e?.message || 'unknown'))
  })
}

// ─── Slide/question/row helpers for inline editing ───
function addSlide(p: any)      { (p.slides ||= []).push({ title: 'New slide', bullets: [''], notes: '' }) }
function removeSlide(p: any, i: number) { p.slides.splice(i, 1) }
function addBullet(s: any)     { (s.bullets ||= []).push('') }
function removeBullet(s: any, i: number) { s.bullets.splice(i, 1) }

function addWsQ(p: any)        { p.worksheet ||= { questions: [] }; (p.worksheet.questions ||= []).push({ q: '', marks: 1, answer: '' }) }
function removeWsQ(p: any, i: number) { p.worksheet.questions.splice(i, 1) }
function addHwQ(p: any)        { p.homework  ||= { questions: [] }; (p.homework.questions  ||= []).push({ q: '', answer: '' }) }
function removeHwQ(p: any, i: number) { p.homework.questions.splice(i, 1) }

function addRubricRow(p: any)  { (p.rubric ||= []).push({ level: 'New level', score_range: '', descriptor: '' }) }
function removeRubricRow(p: any, i: number) { p.rubric.splice(i, 1) }

function addMaterial(p: any)   { (p.materials_list ||= []).push({ item: '', purpose: '', sourcing_hint: '' }) }
function removeMaterial(p: any, i: number) { p.materials_list.splice(i, 1) }

function addVocab(p: any)      { (p.local_vocab ||= []).push({ term: '', twi: '', ewe: '', ga: '' }) }
function removeVocab(p: any, i: number) { p.local_vocab.splice(i, 1) }

function addScriptLine(p: any, phase: string) {
  p.teacher_script ||= { intro: [], main: [], closure: [] }
  p.teacher_script[phase] ||= []
  p.teacher_script[phase].push('')
}
function removeScriptLine(p: any, phase: string, i: number) {
  p.teacher_script[phase].splice(i, 1)
}

const TABS = [
  { k: 'plan',      label: 'Plan' },
  { k: 'slides',    label: 'Slides' },
  { k: 'worksheet', label: 'Worksheet' },
  { k: 'homework',  label: 'Homework' },
  { k: 'rubric',    label: 'Rubric' },
  { k: 'materials', label: 'Materials' },
  { k: 'vocab',     label: 'Local vocab' },
  { k: 'script',    label: 'Script' },
] as const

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
          <div v-if="(view === 'result' ? result : detail).edit_count" class="edited-chip">
            <i class="fa-solid fa-pen"></i> Edited {{ (view === 'result' ? result : detail).edit_count }}× · {{ new Date((view === 'result' ? result : detail).last_edited_at).toLocaleString() }}
          </div>
        </div>
        <div class="plan-actions no-print">
          <div class="dl-wrap" v-click-outside="() => dlOpen = false">
            <button class="btn-ghost" @click="dlOpen = !dlOpen" title="Download or print">
              <i class="fa-solid fa-download"></i> Download
              <i class="fa-solid fa-caret-down" style="margin-left:4px"></i>
            </button>
            <div v-if="dlOpen" class="dl-menu">
              <button type="button" class="dl-item" @click="dlOpen = false; printPlan()">
                <i class="fa-solid fa-print"></i> Print
              </button>
              <button type="button" class="dl-item"
                      :disabled="!(view === 'result' ? result : detail).id"
                      @click="dlOpen = false; downloadLesson(view === 'result' ? result : detail, 'docx')">
                <i class="fa-solid fa-file-word"></i> Download as Word
              </button>
              <button type="button" class="dl-item"
                      :disabled="!(view === 'result' ? result : detail).id"
                      @click="dlOpen = false; downloadLesson(view === 'result' ? result : detail, 'pdf')">
                <i class="fa-solid fa-file-pdf"></i> Download as PDF
              </button>
            </div>
          </div>
          <button v-if="(view === 'result' ? result : detail).id && !editing"
                  class="btn-ghost edit-btn" @click="startEdit(view === 'result' ? result : detail)" title="Edit this tab">
            <i class="fa-solid fa-pen-to-square"></i> Edit
          </button>
          <button v-if="editing" class="btn-green" :disabled="savingEdit"
                  @click="saveEdit(view === 'result' ? result : detail)">
            {{ savingEdit ? 'Saving…' : 'Save edit' }}
          </button>
          <button v-if="editing" class="btn-ghost" @click="cancelEdit(view === 'result' ? result : detail)">Cancel</button>
          <button v-if="view === 'result' && !saved && !editing" class="btn-green" @click="generate(true)">Save</button>
          <button v-if="view === 'detail' && !editing" class="btn-danger" @click="deletePlan(detail)">Delete</button>
          <button v-if="!editing" class="btn-ghost" @click="view = view === 'result' ? 'form' : 'list'">Back</button>
        </div>
      </div>
      <!-- Tab bar — choose which artefact to view/print -->
      <nav class="artefact-tabs no-print">
        <button v-for="t in TABS" :key="t.k" type="button"
          class="art-tab" :class="{ on: activeTab === t.k }"
          @click="activeTab = t.k as typeof activeTab">{{ t.label }}</button>
      </nav>
      <template v-for="p in [view === 'result' ? result : detail]" :key="p.id || 'r'">
        <table v-show="activeTab === 'plan'" class="facts">
          <tr><th>School</th><td>Naylor International S.D.A School</td><th>Date</th><td>{{ p.date || '—' }}</td></tr>
          <tr><th>Week / Period</th><td>{{ p.week }} / {{ p.period }}</td><th>Duration</th><td>{{ p.duration }}</td></tr>
          <tr><th>Strand</th><td>{{ p.strand }}</td><th>Sub-strand</th><td>{{ p.sub_strand || '—' }}</td></tr>
          <tr><th>Indicator</th><td colspan="3">{{ p.indicator }}</td></tr>
          <tr><th>Core competencies</th><td colspan="3">{{ Array.isArray(p.core_competencies) ? p.core_competencies.join(', ') : p.core_competencies }}</td></tr>
          <tr><th>Teacher</th><td colspan="3">{{ p.teacher || p.teacher_name || '' }}</td></tr>
        </table>
        <section v-show="activeTab === 'plan'" v-for="[title, body, phase] in planSections(p)" :key="title" class="phase">
          <h4>
            {{ title }}
            <button v-if="phase && view === 'result' && p.id && editing !== 'plan'" type="button" class="regen-btn no-print"
              :disabled="regenBusy === phase" @click="regenOpen = regenOpen === phase ? '' : phase">
              <i class="fa-solid fa-rotate" :class="{ 'fa-spin': regenBusy === phase }"></i> Rewrite
            </button>
          </h4>
          <div v-if="regenOpen === phase && editing !== 'plan'" class="regen-panel no-print">
            <input v-model="regenInstruction" type="text" placeholder="How should this phase change? (optional)" />
            <button type="button" class="btn-green" :disabled="regenBusy === phase" @click="regeneratePhase(phase)">
              {{ regenBusy === phase ? 'Rewriting…' : 'Rewrite this section' }}
            </button>
            <button type="button" class="btn-ghost" @click="regenOpen = ''; regenInstruction = ''">Cancel</button>
          </div>
          <div v-if="editing !== 'plan'" class="md" v-html="renderMarkdown(body)"></div>
          <textarea v-else-if="phase" class="fld plan-edit" rows="5" v-model="p[phase]"></textarea>
        </section>

        <!-- Visual aids pulled from Wikimedia Commons / Openverse -->
        <section v-show="activeTab === 'plan'" v-if="Array.isArray(p.images) && p.images.length" class="phase illustrations">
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
        <section v-show="activeTab === 'plan'" v-if="p.resources && p.resources.background" class="phase background">
          <h4>Teacher background <small class="src-note">From Wikipedia</small></h4>
          <p class="bg-summary">{{ p.resources.background.summary }}</p>
          <a :href="p.resources.background.url" target="_blank" rel="noopener" class="bg-link">
            Read the full article on Wikipedia →
          </a>
        </section>

        <!-- Official references (NaCCa curriculum + GES/WAEC/MoE) -->
        <section v-show="activeTab === 'plan'" v-if="p.resources && (p.resources.curriculum || (p.resources.resources || []).length)" class="phase refs">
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

        <!-- ─── Slides tab ─── -->
        <section v-show="activeTab === 'slides'" class="art-panel slides-panel">
          <!-- VIEW -->
          <template v-if="editing !== 'slides'">
            <div v-if="!(p.slides && p.slides.length)" class="art-empty">No slides generated yet.</div>
            <article v-for="(s, i) in (p.slides || [])" :key="i" class="slide-card">
              <div class="slide-no">{{ i + 1 }}</div>
              <h4>{{ s.title }}</h4>
              <ul><li v-for="(b, j) in (s.bullets || [])" :key="j">{{ b }}</li></ul>
              <p v-if="s.notes" class="slide-notes"><b>Teacher notes:</b> {{ s.notes }}</p>
            </article>
          </template>
          <!-- EDIT -->
          <template v-else>
            <article v-for="(s, i) in (p.slides || [])" :key="i" class="slide-card edit-card">
              <div class="slide-no">{{ i + 1 }}</div>
              <button class="row-del" @click="removeSlide(p, i)" title="Delete slide"><i class="fa-solid fa-trash"></i></button>
              <label class="fld-lbl">Title</label>
              <input class="fld" v-model="s.title" />
              <label class="fld-lbl">Bullets</label>
              <div v-for="(b, j) in (s.bullets || [])" :key="j" class="bul-row">
                <input class="fld" v-model="s.bullets[j]" />
                <button class="row-del-sm" @click="removeBullet(s, j)">×</button>
              </div>
              <button class="add-row" @click="addBullet(s)"><i class="fa-solid fa-plus"></i> Add bullet</button>
              <label class="fld-lbl">Teacher notes</label>
              <textarea class="fld" rows="2" v-model="s.notes"></textarea>
            </article>
            <button class="add-row big" @click="addSlide(p)"><i class="fa-solid fa-plus"></i> Add slide</button>
          </template>
        </section>

        <!-- ─── Worksheet tab ─── -->
        <section v-show="activeTab === 'worksheet'" class="art-panel sheet-panel">
          <template v-if="editing !== 'worksheet'">
            <div v-if="!(p.worksheet && (p.worksheet.questions || []).length)" class="art-empty">No worksheet generated yet.</div>
            <template v-else>
              <h4>{{ p.worksheet.title || 'Practice worksheet' }}</h4>
              <p v-if="p.worksheet.instructions" class="sheet-instr">{{ p.worksheet.instructions }}</p>
              <ol class="sheet-qs">
                <li v-for="(q, i) in p.worksheet.questions" :key="i">
                  <div class="q-text">{{ q.q }} <span v-if="q.marks" class="q-marks">[{{ q.marks }}]</span></div>
                  <div v-if="q.answer" class="q-answer"><b>Answer:</b> {{ q.answer }}</div>
                </li>
              </ol>
              <p v-if="p.worksheet.total_marks" class="sheet-total"><b>Total marks:</b> {{ p.worksheet.total_marks }}</p>
            </template>
          </template>
          <template v-else>
            <label class="fld-lbl">Title</label>
            <input class="fld" v-model="(p.worksheet ||= {}).title" />
            <label class="fld-lbl">Instructions</label>
            <textarea class="fld" rows="2" v-model="p.worksheet.instructions"></textarea>
            <label class="fld-lbl">Questions</label>
            <div v-for="(q, i) in (p.worksheet.questions || [])" :key="i" class="q-edit">
              <div class="q-head">
                <span class="q-num">{{ i + 1 }}.</span>
                <input class="fld marks" type="number" v-model.number="q.marks" placeholder="marks" />
                <button class="row-del-sm" @click="removeWsQ(p, i)">×</button>
              </div>
              <textarea class="fld" rows="2" v-model="q.q" placeholder="Question"></textarea>
              <input class="fld" v-model="q.answer" placeholder="Answer" />
            </div>
            <button class="add-row" @click="addWsQ(p)"><i class="fa-solid fa-plus"></i> Add question</button>
            <label class="fld-lbl">Total marks</label>
            <input class="fld marks" type="number" v-model.number="p.worksheet.total_marks" />
          </template>
        </section>

        <!-- ─── Homework tab ─── -->
        <section v-show="activeTab === 'homework'" class="art-panel sheet-panel">
          <template v-if="editing !== 'homework'">
            <div v-if="!(p.homework && (p.homework.questions || []).length)" class="art-empty">No homework generated yet.</div>
            <template v-else>
              <h4>{{ p.homework.title || 'Homework' }}</h4>
              <p v-if="p.homework.instructions" class="sheet-instr">{{ p.homework.instructions }}</p>
              <p v-if="p.homework.due_in_days" class="sheet-due">Due in {{ p.homework.due_in_days }} day(s).</p>
              <ol class="sheet-qs">
                <li v-for="(q, i) in p.homework.questions" :key="i">
                  <div class="q-text">{{ q.q }}</div>
                  <div v-if="q.answer" class="q-answer"><b>Answer:</b> {{ q.answer }}</div>
                </li>
              </ol>
            </template>
          </template>
          <template v-else>
            <label class="fld-lbl">Title</label>
            <input class="fld" v-model="(p.homework ||= {}).title" />
            <label class="fld-lbl">Instructions</label>
            <textarea class="fld" rows="2" v-model="p.homework.instructions"></textarea>
            <label class="fld-lbl">Due in (days)</label>
            <input class="fld marks" type="number" v-model.number="p.homework.due_in_days" />
            <label class="fld-lbl">Questions</label>
            <div v-for="(q, i) in (p.homework.questions || [])" :key="i" class="q-edit">
              <div class="q-head">
                <span class="q-num">{{ i + 1 }}.</span>
                <button class="row-del-sm" @click="removeHwQ(p, i)">×</button>
              </div>
              <textarea class="fld" rows="2" v-model="q.q" placeholder="Question"></textarea>
              <input class="fld" v-model="q.answer" placeholder="Answer" />
            </div>
            <button class="add-row" @click="addHwQ(p)"><i class="fa-solid fa-plus"></i> Add question</button>
          </template>
        </section>

        <!-- ─── Rubric tab ─── -->
        <section v-show="activeTab === 'rubric'" class="art-panel rubric-panel">
          <template v-if="editing !== 'rubric'">
            <div v-if="!(p.rubric && p.rubric.length)" class="art-empty">No rubric generated yet.</div>
            <table v-else class="rubric-table">
              <thead><tr><th>Level</th><th>Score</th><th>Descriptor</th></tr></thead>
              <tbody>
                <tr v-for="(r, i) in p.rubric" :key="i" :class="'lvl-' + i">
                  <td><b>{{ r.level }}</b></td>
                  <td>{{ r.score_range }}</td>
                  <td>{{ r.descriptor }}</td>
                </tr>
              </tbody>
            </table>
          </template>
          <template v-else>
            <table class="rubric-table edit-table">
              <thead><tr><th>Level</th><th>Score</th><th>Descriptor</th><th></th></tr></thead>
              <tbody>
                <tr v-for="(r, i) in (p.rubric || [])" :key="i">
                  <td><input class="fld sm" v-model="r.level" /></td>
                  <td><input class="fld sm" v-model="r.score_range" /></td>
                  <td><textarea class="fld" rows="2" v-model="r.descriptor"></textarea></td>
                  <td><button class="row-del-sm" @click="removeRubricRow(p, i)">×</button></td>
                </tr>
              </tbody>
            </table>
            <button class="add-row" @click="addRubricRow(p)"><i class="fa-solid fa-plus"></i> Add row</button>
          </template>
        </section>

        <!-- ─── Materials tab ─── -->
        <section v-show="activeTab === 'materials'" class="art-panel mat-panel">
          <template v-if="editing !== 'materials'">
            <div v-if="!(p.materials_list && p.materials_list.length)" class="art-empty">No materials list generated yet.</div>
            <ul v-else class="mat-list">
              <li v-for="(m, i) in p.materials_list" :key="i" class="mat-item">
                <div class="mat-head"><b>{{ m.item }}</b> <span class="mat-purpose">{{ m.purpose }}</span></div>
                <div v-if="m.sourcing_hint" class="mat-hint">{{ m.sourcing_hint }}</div>
              </li>
            </ul>
          </template>
          <template v-else>
            <div v-for="(m, i) in (p.materials_list || [])" :key="i" class="mat-item edit-row">
              <button class="row-del-sm" @click="removeMaterial(p, i)">×</button>
              <label class="fld-lbl">Item</label>
              <input class="fld" v-model="m.item" />
              <label class="fld-lbl">Purpose</label>
              <input class="fld" v-model="m.purpose" />
              <label class="fld-lbl">Sourcing hint</label>
              <input class="fld" v-model="m.sourcing_hint" />
            </div>
            <button class="add-row" @click="addMaterial(p)"><i class="fa-solid fa-plus"></i> Add material</button>
          </template>
        </section>

        <!-- ─── Local vocab tab ─── -->
        <section v-show="activeTab === 'vocab'" class="art-panel vocab-panel">
          <template v-if="editing !== 'vocab'">
            <div v-if="!(p.local_vocab && p.local_vocab.length)" class="art-empty">No vocabulary generated yet.</div>
            <table v-else class="vocab-table">
              <thead><tr><th>English</th><th>Twi</th><th>Ewe</th><th>Ga</th></tr></thead>
              <tbody>
                <tr v-for="(v, i) in p.local_vocab" :key="i">
                  <td><b>{{ v.term }}</b></td><td>{{ v.twi }}</td><td>{{ v.ewe }}</td><td>{{ v.ga }}</td>
                </tr>
              </tbody>
            </table>
          </template>
          <template v-else>
            <table class="vocab-table edit-table">
              <thead><tr><th>English</th><th>Twi</th><th>Ewe</th><th>Ga</th><th></th></tr></thead>
              <tbody>
                <tr v-for="(v, i) in (p.local_vocab || [])" :key="i">
                  <td><input class="fld sm" v-model="v.term" /></td>
                  <td><input class="fld sm" v-model="v.twi" /></td>
                  <td><input class="fld sm" v-model="v.ewe" /></td>
                  <td><input class="fld sm" v-model="v.ga" /></td>
                  <td><button class="row-del-sm" @click="removeVocab(p, i)">×</button></td>
                </tr>
              </tbody>
            </table>
            <button class="add-row" @click="addVocab(p)"><i class="fa-solid fa-plus"></i> Add term</button>
          </template>
        </section>

        <!-- ─── Teacher script tab ─── -->
        <section v-show="activeTab === 'script'" class="art-panel script-panel">
          <template v-if="editing !== 'script'">
            <div v-if="!p.teacher_script || !Object.keys(p.teacher_script).length" class="art-empty">No script generated yet.</div>
            <template v-else>
              <div v-for="phaseKey in ['intro', 'main', 'closure']" :key="phaseKey" class="script-phase">
                <h5>{{ phaseKey === 'intro' ? 'Introduction' : phaseKey === 'main' ? 'Main' : 'Closure' }}</h5>
                <ul>
                  <li v-for="(line, i) in (p.teacher_script[phaseKey] || [])" :key="i">{{ line }}</li>
                </ul>
              </div>
            </template>
          </template>
          <template v-else>
            <div v-for="phaseKey in ['intro', 'main', 'closure']" :key="phaseKey" class="script-phase edit-script">
              <h5>{{ phaseKey === 'intro' ? 'Introduction' : phaseKey === 'main' ? 'Main' : 'Closure' }}</h5>
              <div v-for="(line, i) in ((p.teacher_script ||= {})[phaseKey] || [])" :key="i" class="bul-row">
                <input class="fld" v-model="p.teacher_script[phaseKey][i]" />
                <button class="row-del-sm" @click="removeScriptLine(p, phaseKey, i)">×</button>
              </div>
              <button class="add-row" @click="addScriptLine(p, phaseKey)"><i class="fa-solid fa-plus"></i> Add line</button>
            </div>
          </template>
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

/* ─── Artefact tabs ─── */
.artefact-tabs { display:flex; flex-wrap:wrap; gap:4px; margin:12px 0; border-bottom:1px solid var(--border, #e5e7eb); padding:0 4px; }
.art-tab { background:transparent; border:none; padding:8px 14px; font-weight:500; color:var(--muted, #6b7280); cursor:pointer; border-bottom:2px solid transparent; font-size:14px; }
.art-tab:hover { color:var(--fg, #111); }
.art-tab.on { color:var(--accent, #047857); border-bottom-color:var(--accent, #047857); }

/* Panels */
.art-panel { padding:16px 4px; }
.art-empty { color:var(--muted, #9ca3af); font-style:italic; padding:40px 0; text-align:center; }

/* Slides */
.slide-card { border:1px solid var(--border, #e5e7eb); border-radius:8px; padding:16px 20px; margin-bottom:12px; position:relative; background:var(--card, #fff); }
.slide-card .slide-no { position:absolute; top:12px; right:14px; background:var(--accent, #047857); color:#fff; font-size:11px; font-weight:600; padding:2px 8px; border-radius:999px; }
.slide-card h4 { margin:0 0 10px; padding-right:40px; font-size:16px; }
.slide-card ul { margin:0; padding-left:20px; }
.slide-card li { margin:4px 0; }
.slide-notes { margin-top:10px; padding-top:10px; border-top:1px dashed var(--border, #e5e7eb); font-size:13px; color:var(--muted, #6b7280); }

/* Worksheet / Homework */
.sheet-panel h4 { margin:0 0 6px; }
.sheet-instr { color:var(--muted, #6b7280); margin:0 0 14px; }
.sheet-due { color:#b45309; font-size:13px; margin:4px 0 14px; }
.sheet-qs { padding-left:24px; }
.sheet-qs li { margin:10px 0; }
.q-marks { color:var(--muted, #9ca3af); font-size:12px; margin-left:4px; }
.q-answer { font-size:13px; color:var(--muted, #6b7280); margin-top:4px; padding-left:8px; border-left:2px solid var(--accent, #047857); }
.sheet-total { margin-top:14px; font-size:14px; }

/* Rubric */
.rubric-table { width:100%; border-collapse:collapse; margin-top:4px; }
.rubric-table th, .rubric-table td { padding:10px 12px; border-bottom:1px solid var(--border, #e5e7eb); text-align:left; font-size:14px; vertical-align:top; }
.rubric-table th { background:var(--muted-bg, #f9fafb); font-weight:600; }
.rubric-table .lvl-0 { background:rgba(4, 120, 87, 0.05); }

/* Materials */
.mat-list { list-style:none; padding:0; margin:0; }
.mat-item { padding:10px 12px; border:1px solid var(--border, #e5e7eb); border-radius:6px; margin-bottom:8px; }
.mat-head { font-size:14px; }
.mat-purpose { color:var(--muted, #6b7280); font-weight:400; margin-left:6px; }
.mat-hint { font-size:12px; color:var(--muted, #9ca3af); margin-top:4px; font-style:italic; }

/* Vocab */
.vocab-table { width:100%; border-collapse:collapse; }
.vocab-table th, .vocab-table td { padding:8px 10px; border-bottom:1px solid var(--border, #e5e7eb); text-align:left; font-size:13px; }
.vocab-table th { background:var(--muted-bg, #f9fafb); font-weight:600; font-size:12px; text-transform:uppercase; }

/* Script */
.script-phase { margin-bottom:16px; }
.script-phase h5 { margin:0 0 6px; color:var(--accent, #047857); font-size:14px; text-transform:uppercase; letter-spacing:0.05em; }
.script-phase ul { padding-left:20px; margin:0; }
.script-phase li { margin:6px 0; font-style:italic; }

@media print {
  .artefact-tabs { display:none; }
  .art-panel { break-inside:avoid; }
}


/* ─── In-app editing ─── */
.plan-actions .dl-btn { gap:4px; }

.dl-wrap { position:relative; display:inline-block; }
.dl-menu {
  position:absolute; top:calc(100% + 4px); right:0; z-index:100;
  background:#fff; border:1px solid #e5e7eb; border-radius:8px;
  box-shadow:0 10px 24px rgba(0,0,0,.12);
  min-width:210px; padding:4px; display:flex; flex-direction:column;
}
.dl-item {
  background:transparent; border:none; text-align:left;
  padding:9px 14px; border-radius:6px; cursor:pointer;
  font-size:13px; color:#111827; display:flex; align-items:center; gap:10px;
}
.dl-item i { color:#047857; width:16px; }
.dl-item:hover:not(:disabled) { background:#f3f4f6; }
.dl-item:disabled { color:#9ca3af; cursor:not-allowed; }
.dl-item:disabled i { color:#9ca3af; }
.plan-actions .edit-btn { border-color: var(--accent, #047857); color: var(--accent, #047857); }
.edited-chip { display:inline-block; margin-top:6px; font-size:11px; color:#6b7280; background:#f3f4f6; padding:2px 8px; border-radius:999px; }

.fld-lbl { display:block; font-size:11px; font-weight:600; text-transform:uppercase; letter-spacing:.05em; color:#6b7280; margin:10px 0 4px; }
.fld { width:100%; padding:7px 10px; border:1px solid #e5e7eb; border-radius:6px; font-size:14px; font-family:inherit; box-sizing:border-box; }
.fld:focus { outline:none; border-color:#047857; box-shadow:0 0 0 2px rgba(4,120,87,.15); }
.fld.sm { padding:5px 8px; font-size:13px; }
.fld.marks { width:80px; display:inline-block; }
textarea.fld { resize:vertical; min-height:60px; }
textarea.plan-edit { font-family:inherit; font-size:14px; min-height:120px; }

.bul-row { display:flex; gap:6px; margin-bottom:5px; align-items:center; }
.bul-row .fld { flex:1; }

.row-del { position:absolute; top:12px; right:50px; background:transparent; border:none; color:#dc2626; cursor:pointer; padding:4px 8px; }
.row-del-sm { background:transparent; border:none; color:#dc2626; cursor:pointer; font-size:18px; line-height:1; padding:0 6px; }
.row-del-sm:hover { color:#991b1b; }

.add-row { background:transparent; border:1px dashed #d1d5db; color:#6b7280; padding:7px 14px; border-radius:6px; margin-top:8px; cursor:pointer; font-size:13px; }
.add-row:hover { border-color:#047857; color:#047857; }
.add-row.big { display:block; width:100%; margin-top:16px; padding:12px; }

.slide-card.edit-card { background:#fafafa; }

.q-edit { padding:10px 12px; background:#f9fafb; border-radius:6px; margin-bottom:10px; }
.q-head { display:flex; align-items:center; gap:8px; margin-bottom:6px; }
.q-num { font-weight:600; color:#6b7280; }

.edit-table td { padding:4px 6px !important; }
.edit-table .fld { margin:0; }

.mat-item.edit-row { position:relative; padding:12px 14px; background:#f9fafb; }
.mat-item.edit-row .row-del-sm { position:absolute; top:8px; right:8px; }

.edit-script { padding:10px 14px; background:#f9fafb; border-radius:6px; margin-bottom:12px; }

@media print {
  .plan-edit, .fld, .add-row, .row-del-sm, .row-del, .edit-card .row-del { display:none !important; }
}
</style>
