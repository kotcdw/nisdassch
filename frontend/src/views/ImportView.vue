<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '@/lib/api'
import { useToast, errMsg } from '@/lib/toast'
import PageHeader from '@/components/app/PageHeader.vue'

const toast = useToast()
type Step = 'choose' | 'check' | 'done'
const step = ref<Step>('choose')

const readers = ref<any>(null)
const fields = ref<{ key: string; label: string }[]>([])
const reading = ref(false); const saving = ref(false); const dragging = ref(false)

const preview = ref<any>(null)
const rows = ref<any[]>([])
const mapping = ref<string[]>([])
const result = ref<any>(null)
const onlyProblems = ref(false)

onMounted(async () => {
  try {
    const { data } = await api.get('/import/capabilities/')
    readers.value = data.readers; fields.value = data.fields
  } catch (e) { /* the page still works; the panel just stays quiet */ }
})

const READER_LABELS: Record<string, string> = {
  csv: 'CSV & text', xlsx: 'Excel (.xlsx)', docx: 'Word (.docx)',
  pdf_text: 'PDF with text', ocr: 'Scans & photographs',
}
const readerList = computed(() => Object.entries(readers.value || {})
  .map(([key, v]: any) => ({ key, label: READER_LABELS[key] || key, ...v })))

/* ── Step 1: read the file ──────────────────────────────────── */
async function handleFile(file: File | undefined) {
  if (!file || reading.value) return
  reading.value = true; result.value = null
  try {
    const fd = new FormData(); fd.append('file', file)
    const { data } = await api.post('/import/preview/', fd)
    preview.value = data
    mapping.value = [...data.mapping]
    rows.value = data.rows.map((r: any) => ({ ...r, drop: false, values: { ...r.values } }))
    step.value = 'check'
    if (data.ocr) toast.success('Read by OCR — check the names before saving.')
  } catch (e) { toast.error(errMsg(e, 'That file could not be read.')) } finally { reading.value = false }
}
function onDrop(e: DragEvent) { dragging.value = false; handleFile(e.dataTransfer?.files?.[0]) }
function onPick(e: Event) { handleFile((e.target as HTMLInputElement).files?.[0] || undefined) }

/* ── Step 2: check and correct ──────────────────────────────── */
// Changing a column's meaning re-reads that column out of the raw cells.
function remap(col: number, key: string) {
  const previous = mapping.value[col]
  mapping.value[col] = key
  for (const r of rows.value) {
    if (previous) delete r.values[previous]
    if (key) r.values[key] = (r.raw?.[previous] ?? r.raw?.[key] ?? '') || ''
  }
}
const usedFields = computed(() => {
  const seen = new Set<string>()
  for (const m of mapping.value) if (m) seen.add(m)
  return [...seen]
})
const columns = computed(() => fields.value.filter(f => usedFields.value.includes(f.key)))
const keeping = computed(() => rows.value.filter(r => !r.drop))
const problemCount = computed(() => keeping.value.filter(r => Object.keys(r.issues || {}).length).length)
const readyCount = computed(() => keeping.value.filter(r => (r.values.full_name || '').trim()).length)
const shown = computed(() => onlyProblems.value
  ? rows.value.filter(r => Object.keys(r.issues || {}).length) : rows.value)

// Editing a cell clears the complaint about it — the person has looked.
function edit(row: any, key: string, value: string) {
  row.values[key] = value
  if (row.issues?.[key]) delete row.issues[key]
  if (key === 'full_name' && !value.trim()) row.issues.full_name = 'A name is required.'
  row.low_confidence = (row.low_confidence || []).filter((k: string) => k !== key)
}
const isLow = (row: any, key: string) => (row.low_confidence || []).includes(key)

async function save() {
  const payload = keeping.value
    .filter(r => (r.values.full_name || '').trim())
    .map(r => r.values)
  if (!payload.length) { toast.error('There is nothing to save.'); return }
  saving.value = true
  try {
    const { data } = await api.post('/import/commit/', { rows: payload })
    result.value = data; step.value = 'done'
  } catch (e) { toast.error(errMsg(e, 'Those rows could not be saved.')) } finally { saving.value = false }
}
function startOver() {
  step.value = 'choose'; preview.value = null; rows.value = []; result.value = null; onlyProblems.value = false
}
</script>

<template>
  <div>
    <PageHeader eyebrow="Administration" title="Bulk import"
      subtitle="Bring pupils in from a spreadsheet, a Word document, a PDF or a photograph of a class list." />

    <!-- what this server can read -->
    <section v-if="readerList.length" class="ui-card readers">
      <h3>What can be read</h3>
      <ul>
        <li v-for="r in readerList" :key="r.key" :class="{ off: !r.ok }">
          <i class="fa-solid" :class="r.ok ? 'fa-circle-check' : 'fa-circle-exclamation'"></i>
          <b>{{ r.label }}</b><span>{{ r.note }}</span>
        </li>
      </ul>
    </section>

    <!-- ───────── 1. choose ───────── -->
    <template v-if="step === 'choose'">
      <label class="drop" :class="{ on: dragging, busy: reading }"
        @dragover.prevent="dragging = true" @dragleave="dragging = false" @drop.prevent="onDrop">
        <input type="file" hidden accept=".csv,.tsv,.txt,.xlsx,.xlsm,.docx,.pdf,.png,.jpg,.jpeg,.webp,.bmp,.tif,.tiff" @change="onPick" />
        <template v-if="reading"><span class="ui-spin big"></span><b>Reading the file…</b><p>Scans take a few seconds longer.</p></template>
        <template v-else>
          <i class="fa-solid fa-file-arrow-up"></i>
          <b>Drop a file here, or click to choose one</b>
          <p>CSV, Excel, Word, PDF, or a photograph of a printed list. Nothing is saved until you have checked it.</p>
        </template>
      </label>
      <div class="tips">
        <div><b>A header row helps</b><span>Name the columns and they are matched for you — “Name of pupil”, “DOB”, “Parent phone” all work.</span></div>
        <div><b>No header is fine too</b><span>Columns are worked out from what is in them: dates, phone numbers, M/F.</span></div>
        <div><b>Photographs</b><span>Shoot the page straight on in good light. Every name is yours to check before it saves.</span></div>
      </div>
    </template>

    <!-- ───────── 2. check and correct ───────── -->
    <template v-else-if="step === 'check'">
      <div class="summary ui-card">
        <div class="s-main">
          <b>{{ preview.filename }}</b>
          <span class="ui-badge">{{ preview.kind.toUpperCase() }}</span>
          <span v-if="preview.ocr" class="ui-badge ui-badge-amber">Read by OCR</span>
        </div>
        <p>
          {{ readyCount }} pupil{{ readyCount === 1 ? '' : 's' }} ready to save<template v-if="problemCount">,
          <b class="warn">{{ problemCount }} needing a look</b></template>.
          <template v-if="preview.ocr"> Anything the reader was unsure of is underlined.</template>
        </p>
        <div class="s-actions">
          <label class="chk"><input type="checkbox" v-model="onlyProblems" /> Show only rows with a problem</label>
          <button class="ui-btn ui-btn-ghost" @click="startOver"><i class="fa-solid fa-rotate-left"></i> Different file</button>
          <button class="ui-btn ui-btn-primary" :disabled="saving || !readyCount" @click="save">
            <span v-if="saving" class="ui-spin"></span>
            <template v-else><i class="fa-solid fa-check"></i> Save {{ readyCount }} pupil{{ readyCount === 1 ? '' : 's' }}</template>
          </button>
        </div>
      </div>

      <div class="ui-card tbl">
        <table>
          <thead>
            <tr>
              <th class="c keep">Keep</th>
              <th class="c num">#</th>
              <th v-for="f in columns" :key="f.key">{{ f.label }}</th>
            </tr>
            <tr class="remap">
              <th colspan="2" class="c"><small>Column is</small></th>
              <th v-for="(f, i) in columns" :key="f.key">
                <div class="ui-select-wrap tight">
                  <select class="ui-select" :value="f.key" @change="remap(mapping.indexOf(f.key), ($event.target as HTMLSelectElement).value)">
                    <option value="">— ignore —</option>
                    <option v-for="opt in fields" :key="opt.key" :value="opt.key">{{ opt.label }}</option>
                  </select>
                </div>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="!shown.length"><td :colspan="2 + columns.length" class="ui-hint pad">Nothing to show.</td></tr>
            <tr v-for="r in shown" :key="r.index" :class="{ dropped: r.drop, bad: Object.keys(r.issues || {}).length }">
              <td class="c keep"><input type="checkbox" :checked="!r.drop" @change="r.drop = !r.drop" :title="r.drop ? 'Skip this row' : 'Save this row'" /></td>
              <td class="c num">{{ r.index + 1 }}</td>
              <td v-for="f in columns" :key="f.key" class="cell">
                <input class="ce" :class="{ err: r.issues?.[f.key], low: isLow(r, f.key) }"
                  :value="r.values[f.key] || ''" :disabled="r.drop"
                  :placeholder="r.raw?.[f.key] ? `was “${r.raw[f.key]}”` : ''"
                  @input="edit(r, f.key, ($event.target as HTMLInputElement).value)" />
                <small v-if="r.issues?.[f.key]" class="msg">{{ r.issues[f.key] }}</small>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="foot ui-hint">
        Edit any cell to correct it — the warning clears once you have.
        Untick <b>Keep</b> to leave a row out. Pupils already on roll are skipped automatically.
      </p>
    </template>

    <!-- ───────── 3. done ───────── -->
    <template v-else>
      <section class="ui-card done">
        <i class="fa-solid fa-circle-check"></i>
        <h3>{{ result.created_count }} pupil{{ result.created_count === 1 ? '' : 's' }} added</h3>
        <p v-if="result.skipped?.length">{{ result.skipped.length }} row{{ result.skipped.length === 1 ? ' was' : 's were' }} skipped as already on roll.</p>
        <ul v-if="result.created?.length" class="made">
          <li v-for="c in result.created" :key="c.id"><b>{{ c.admission_no }}</b> {{ c.name }}</li>
        </ul>
        <ul v-if="result.skipped?.length" class="skips">
          <li v-for="(s, i) in result.skipped" :key="i"><b>{{ s.name }}</b> — {{ s.detail }}</li>
        </ul>
        <div class="d-actions">
          <RouterLink to="/students" class="ui-btn ui-btn-primary">Open Students</RouterLink>
          <button class="ui-btn ui-btn-ghost" @click="startOver">Import another file</button>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.readers { padding:16px 20px; margin-bottom:18px; }
.readers h3 { font-size:10.5px; text-transform:uppercase; letter-spacing:.8px; color:var(--nis-muted); font-weight:800; margin-bottom:10px; }
.readers ul { display:grid; grid-template-columns:repeat(auto-fit,minmax(240px,1fr)); gap:8px 20px; }
.readers li { display:flex; align-items:baseline; gap:8px; font-size:12.5px; }
.readers li i { color:var(--nis-green); font-size:12px; } .readers li.off i { color:var(--nis-amber,#b4690e); }
.readers li b { color:var(--nis-navy); white-space:nowrap; } .readers li span { color:var(--nis-muted); }
.drop { display:grid; place-items:center; gap:8px; padding:56px 24px; border:2px dashed var(--nis-line-2); border-radius:16px; background:#fff; cursor:pointer; text-align:center; transition:border-color .15s, background .15s; }
.drop:hover, .drop.on { border-color:var(--nis-royal); background:var(--nis-brand-soft); }
.drop.busy { cursor:progress; } .drop i { font-size:30px; color:var(--nis-royal); }
.drop b { font-family:var(--nis-font-display); font-size:17px; color:var(--nis-navy); }
.drop p { font-size:13px; color:var(--nis-muted); max-width:460px; }
.ui-spin.big { width:26px; height:26px; }
.tips { display:grid; grid-template-columns:repeat(auto-fit,minmax(240px,1fr)); gap:16px; margin-top:18px; }
.tips div { padding:14px 16px; border-radius:12px; background:var(--nis-surface-2); }
.tips b { display:block; font-size:13px; color:var(--nis-navy); margin-bottom:4px; }
.tips span { font-size:12.5px; color:var(--nis-muted); line-height:1.5; }
.summary { padding:16px 20px; margin-bottom:14px; }
.s-main { display:flex; align-items:center; gap:10px; margin-bottom:6px; }
.s-main b { font-family:var(--nis-font-display); font-size:16px; color:var(--nis-navy); }
.summary p { font-size:13px; color:var(--nis-muted); } .summary .warn { color:var(--nis-danger); }
.s-actions { display:flex; align-items:center; gap:12px; margin-top:12px; flex-wrap:wrap; }
.s-actions .ui-btn-primary { margin-left:auto; }
.chk { font-size:12.5px; color:var(--nis-muted); display:inline-flex; align-items:center; gap:7px; cursor:pointer; }
.tbl { overflow:auto; } table { width:100%; border-collapse:collapse; font-size:13px; }
th { text-align:left; font-size:11px; text-transform:uppercase; letter-spacing:.6px; color:var(--nis-muted); padding:9px 8px; border-bottom:1px solid var(--nis-line); background:var(--nis-surface-2); white-space:nowrap; }
tr.remap th { padding:6px 8px; border-bottom:1.5px solid var(--nis-line-2); }
tr.remap small { font-size:10px; font-weight:700; }
.ui-select-wrap.tight .ui-select { height:30px; font-size:12px; padding:0 26px 0 8px; min-width:150px; }
td { padding:5px 8px; border-bottom:1px solid var(--nis-line); vertical-align:top; }
.c { text-align:center; } .num { color:var(--nis-muted); font-size:12px; padding-top:11px; } .keep { width:52px; }
tr.dropped { opacity:.4; } tr.bad td { background:#fff9f6; }
.cell { min-width:150px; }
.ce { width:100%; height:32px; padding:0 8px; font:inherit; font-size:12.5px; border:1.5px solid transparent; border-radius:8px; background:transparent; color:var(--nis-navy); }
.ce:hover:not(:disabled) { border-color:var(--nis-line-2); background:#fff; }
.ce:focus { outline:0; border-color:var(--nis-royal); background:#fff; }
.ce.err { border-color:var(--nis-danger); background:#fff5f3; }
.ce.low { border-bottom:2px solid var(--nis-amber,#d08700); border-radius:8px 8px 0 0; }
.msg { display:block; font-size:11px; color:var(--nis-danger); padding:2px 8px 4px; line-height:1.35; max-width:230px; }
.foot { margin-top:12px; font-size:12.5px; }
.done { padding:40px; text-align:center; }
.done i { font-size:34px; color:var(--nis-green); } .done h3 { font-family:var(--nis-font-display); font-size:22px; color:var(--nis-navy); margin:10px 0 4px; }
.done p { font-size:13px; color:var(--nis-muted); }
.made, .skips { text-align:left; max-width:520px; margin:16px auto 0; font-size:13px; }
.made li, .skips li { padding:5px 0; border-bottom:1px solid var(--nis-line); color:var(--nis-muted); }
.made b { color:var(--nis-navy); font-family:var(--nis-font-mono,monospace); margin-right:8px; }
.skips b { color:var(--nis-navy); }
.d-actions { display:flex; gap:10px; justify-content:center; margin-top:22px; }
</style>
