<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '@/lib/api'
import { downloadFile } from '@/lib/download'
import { useToast, errMsg } from '@/lib/toast'

defineProps<{ classes: any[] }>()
const emit = defineEmits<{ (e: 'imported'): void; (e: 'open', id: number): void }>()
const toast = useToast()

const columns = ref<any[]>([]); const showCols = ref(false)
const file = ref<File | null>(null); const dragging = ref(false)
const checking = ref(false); const importing = ref(false)
const check = ref<any>(null); const result = ref<any>(null)
const show = ref<'all' | 'errors' | 'warnings' | 'ok'>('all')
const fileInput = ref<HTMLInputElement | null>(null)

onMounted(async () => {
  try { columns.value = (await api.get('/import/students/', { params: { columns: 1 } })).data.columns } catch { /* the list is help only */ }
})

async function template() {
  try { await downloadFile('/import/students/', {}, 'student-import-template') } catch (e) { toast.error(errMsg(e, 'The template could not be downloaded.')) }
}
function choose(f?: File | null) {
  if (!f) return
  if (!/\.(csv|txt|xlsx|xlsm)$/i.test(f.name)) return toast.error('Choose a CSV file (.csv) or an Excel workbook (.xlsx).')
  file.value = f; result.value = null; runCheck()
}
function onPick(e: Event) { const i = e.target as HTMLInputElement; choose(i.files?.[0]); i.value = '' }
function onDrop(e: DragEvent) { dragging.value = false; choose(e.dataTransfer?.files?.[0]) }

async function runCheck() {
  if (!file.value) return
  checking.value = true; check.value = null; show.value = 'all'
  try {
    const fd = new FormData(); fd.append('file', file.value); fd.append('dry_run', 'true')
    check.value = (await api.post('/import/students/', fd)).data
    if (check.value.invalid) show.value = 'errors'
  } catch (e) { toast.error(errMsg(e, 'That file could not be read.')); file.value = null } finally { checking.value = false }
}
async function runImport() {
  if (!file.value || !check.value?.valid || importing.value) return
  const skip = check.value.invalid ? `\n\n${check.value.invalid} row(s) with problems will be skipped. You can fix them and import them afterwards.` : ''
  if (!window.confirm(`Add ${check.value.valid} pupil(s) to the roll?${skip}`)) return
  importing.value = true
  try {
    const fd = new FormData(); fd.append('file', file.value)
    result.value = (await api.post('/import/students/', fd)).data
    toast.success(`${result.value.created} pupil(s) added.`)
    emit('imported')
  } catch (e) { toast.error(errMsg(e, 'The import failed; nothing was added.')) } finally { importing.value = false }
}
function reset() { file.value = null; check.value = null; result.value = null }

const rows = computed(() => (check.value?.preview || []).filter((r: any) =>
  show.value === 'all' ? true : show.value === 'errors' ? r.errors.length : show.value === 'warnings' ? !r.errors.length && r.warnings.length : !r.errors.length))

/** Rows that were not imported, with the reason, as a CSV the office can fix and import again. */
function errorReport() {
  const src = result.value?.errors || check.value?.errors || []
  if (!src.length) return
  const esc = (v: any) => `"${String(v ?? '').replace(/"/g, '""')}"`
  const lines = [['line', 'full_name', 'problem'].join(',')]
  for (const e of src) lines.push([e.line, esc(e.full_name), esc(e.errors.join(' '))].join(','))
  const blob = new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv' })
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'student-import-problems.csv'
  document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 2000)
}
const size = (n: number) => n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`
</script>

<template>
  <div class="imp">
    <ol class="steps">
      <li :class="{ on: !file, done: file }"><b>1</b> Get the template</li>
      <li :class="{ on: file && !result, done: result }"><b>2</b> Check your file</li>
      <li :class="{ on: result }"><b>3</b> Import</li>
    </ol>

    <!-- result -->
    <section v-if="result" class="ui-card blk">
      <div class="done">
        <i class="fa-solid fa-circle-check"></i>
        <div>
          <h3>{{ result.created }} pupil{{ result.created === 1 ? '' : 's' }} added to the roll</h3>
          <p class="sub" v-if="result.invalid">{{ result.invalid }} row{{ result.invalid === 1 ? ' was' : 's were' }} skipped. Download the problem list, fix those rows and import them again.</p>
          <div class="row">
            <button v-if="result.invalid" class="ui-btn ui-btn-ghost" @click="errorReport"><i class="fa-solid fa-file-csv"></i> Problem list</button>
            <button class="ui-btn ui-btn-primary" @click="reset"><i class="fa-solid fa-file-import"></i> Import another file</button>
          </div>
        </div>
      </div>
      <table v-if="result.students?.length" class="st mt">
        <thead><tr><th>Admission no.</th><th>Pupil</th><th>Class</th></tr></thead>
        <tbody><tr v-for="s in result.students.slice(0, 200)" :key="s.id"><td>{{ s.admission_no }}</td><td><button class="ui-btn-link" @click="emit('open', s.id)">{{ s.full_name }}</button></td><td>{{ s.class_name || '—' }}</td></tr></tbody>
      </table>
    </section>

    <template v-else>
      <section class="ui-card blk">
        <div class="two">
          <div>
            <h3 class="h">1. Start from the template</h3>
            <div class="row">
              <button class="ui-btn ui-btn-ghost" @click="template"><i class="fa-solid fa-download"></i> Download template (CSV)</button>
              <button class="ui-btn-link" @click="showCols = !showCols">{{ showCols ? 'Hide' : 'Show' }} the columns</button>
            </div>
          </div>
        </div>
        <table v-if="showCols" class="st mt">
          <thead><tr><th>Column</th><th>What goes in it</th><th>Also accepted</th></tr></thead>
          <tbody><tr v-for="c in columns" :key="c.key"><td><code>{{ c.key }}</code></td><td>{{ c.help || '—' }}</td><td class="sub">{{ c.also.join(', ') }}</td></tr></tbody>
        </table>
      </section>

      <section class="ui-card blk">
        <h3 class="h">2. Choose your file</h3>
        <label class="drop" :class="{ over: dragging }" @dragover.prevent="dragging = true" @dragleave="dragging = false" @drop.prevent="onDrop">
          <input ref="fileInput" type="file" accept=".csv,.xlsx,text/csv" hidden @change="onPick" />
          <i class="fa-solid fa-file-arrow-up"></i>
          <template v-if="file"><b>{{ file.name }}</b><small>{{ size(file.size) }} · click to choose another</small></template>
          <template v-else><b>Drop a CSV or Excel file here, or click to choose</b><small>Up to 2,000 pupils. Nothing is saved until you press Import.</small></template>
        </label>
        <div v-if="checking" class="ui-hint mt"><span class="ui-spin"></span> Checking every row…</div>
      </section>

      <section v-if="check" class="ui-card blk">
        <div class="head">
          <h3 class="h">3. Check and import</h3>
          <div class="kpis">
            <button :class="{ on: show === 'all' }" @click="show = 'all'"><b>{{ check.total }}</b>rows</button>
            <button class="ok" :class="{ on: show === 'ok' }" @click="show = 'ok'"><b>{{ check.valid }}</b>ready</button>
            <button class="warn" :class="{ on: show === 'warnings' }" @click="show = 'warnings'"><b>{{ check.with_warnings }}</b>to look at</button>
            <button class="bad" :class="{ on: show === 'errors' }" @click="show = 'errors'"><b>{{ check.invalid }}</b>with problems</button>
          </div>
        </div>
        <div v-if="check.ignored_columns?.length" class="ui-alert ui-alert-warning">Columns not used: {{ check.ignored_columns.join(', ') }}. Rename them to match the template if they hold pupil details.</div>
        <div class="tbl">
          <table class="st">
            <thead><tr><th>Line</th><th>Pupil</th><th>Sex</th><th>Class</th><th>Born</th><th>Guardian</th><th>Check</th></tr></thead>
            <tbody>
              <tr v-for="r in rows" :key="r.line" :class="{ err: r.errors.length, warn: !r.errors.length && r.warnings.length }">
                <td>{{ r.line }}</td>
                <td>{{ r.full_name || '—' }}<small>{{ r.admission_no || 'next number' }}</small></td>
                <td>{{ r.gender || '—' }}</td>
                <td>{{ r.class_name || '—' }}</td>
                <td>{{ r.date_of_birth || '—' }}</td>
                <td>{{ r.guardian || '—' }}<small>{{ r.guardian_phone }}</small></td>
                <td class="msg">
                  <span v-if="!r.errors.length && !r.warnings.length" class="ui-badge ui-badge-green">Ready</span>
                  <div v-for="(m, i) in r.errors" :key="'e' + i" class="e"><i class="fa-solid fa-circle-xmark"></i> {{ m }}</div>
                  <div v-for="(m, i) in r.warnings" :key="'w' + i" class="w"><i class="fa-solid fa-triangle-exclamation"></i> {{ m }}</div>
                </td>
              </tr>
              <tr v-if="!rows.length"><td colspan="7" class="ui-hint">Nothing in this view.</td></tr>
            </tbody>
          </table>
        </div>
        <div class="bar">
          <span class="ui-hint" v-if="check.invalid">Rows with problems are skipped. Fix them in your file and choose it again, or import the rest now.</span>
          <span class="ui-hint" v-else>Every row is ready.</span>
          <div class="row">
            <button v-if="check.invalid" class="ui-btn ui-btn-ghost" @click="errorReport"><i class="fa-solid fa-file-csv"></i> Problem list</button>
            <button class="ui-btn ui-btn-ghost" :disabled="checking" @click="runCheck"><i class="fa-solid fa-rotate"></i> Check again</button>
            <button class="ui-btn ui-btn-primary" :disabled="importing || !check.valid" @click="runImport"><span v-if="importing" class="ui-spin"></span><template v-else><i class="fa-solid fa-file-import"></i> Import {{ check.valid }} pupil{{ check.valid === 1 ? '' : 's' }}</template></button>
          </div>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.imp { max-width:1100px; }
.steps { display:flex; gap:8px; list-style:none; padding:0; margin:0 0 16px; flex-wrap:wrap; }
.steps li { display:flex; align-items:center; gap:8px; font-size:13px; color:var(--nis-muted); padding:6px 12px; border-radius:999px; background:var(--nis-surface-2, #eef2f8); }
.steps b { display:inline-grid; place-items:center; width:20px; height:20px; border-radius:50%; background:#fff; font-size:11px; }
.steps li.on { background:var(--nis-navy); color:#fff; } .steps li.on b { color:var(--nis-navy); }
.steps li.done { color:#1f7a4d; }
.blk { padding:20px 22px; margin-bottom:16px; }
.h { font-size:15px; font-weight:800; color:var(--nis-navy); margin:0 0 8px; }
.two { display:grid; grid-template-columns:1.3fr 1fr; gap:24px; }
.cls small { display:block; font-size:11px; text-transform:uppercase; letter-spacing:.6px; color:var(--nis-muted); margin-bottom:6px; }
.chip { display:inline-block; font-size:12px; padding:3px 9px; border-radius:999px; background:var(--nis-brand-soft); color:var(--nis-brand); margin:0 6px 6px 0; }
.row { display:flex; gap:10px; align-items:center; flex-wrap:wrap; margin-top:10px; }
.drop { display:flex; flex-direction:column; align-items:center; gap:4px; padding:30px; border:2px dashed var(--nis-line-2, #c9d2e3); border-radius:14px; cursor:pointer; text-align:center; color:var(--nis-ink-2); }
.drop i { font-size:26px; color:var(--nis-royal); margin-bottom:6px; }
.drop small { color:var(--nis-muted); font-size:12.5px; }
.drop.over, .drop:hover { border-color:var(--nis-royal); background:var(--nis-brand-soft); }
.head { display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; margin-bottom:10px; }
.kpis { display:flex; gap:8px; flex-wrap:wrap; }
.kpis button { border:1px solid var(--nis-line); background:#fff; border-radius:10px; padding:6px 12px; font-size:12.5px; color:var(--nis-muted); cursor:pointer; display:flex; gap:6px; align-items:baseline; }
.kpis b { font-size:16px; color:var(--nis-navy); }
.kpis .ok b { color:#1f7a4d; } .kpis .warn b { color:#b45309; } .kpis .bad b { color:var(--nis-danger); }
.kpis button.on { border-color:var(--nis-navy); box-shadow:0 0 0 1px var(--nis-navy) inset; }
.tbl { max-height:520px; overflow:auto; border:1px solid var(--nis-line); border-radius:10px; }
.st { width:100%; border-collapse:collapse; font-size:12.5px; }
.st th { position:sticky; top:0; background:var(--nis-surface-2, #f3f6fb); text-align:left; font-size:10.5px; text-transform:uppercase; letter-spacing:.5px; color:var(--nis-muted); padding:8px; border-bottom:1px solid var(--nis-line); }
.st td { padding:8px; border-bottom:1px solid var(--nis-line); vertical-align:top; }
.st td small { display:block; color:var(--nis-muted); font-size:11px; }
.st tr.err td { background:#fff6f5; } .st tr.warn td { background:#fffbeb; }
.msg { min-width:260px; } .msg .e { color:#b42318; } .msg .w { color:#92400e; } .msg div + div { margin-top:2px; }
.bar { display:flex; justify-content:space-between; align-items:center; gap:12px; margin-top:14px; flex-wrap:wrap; }
.bar .row { margin-top:0; }
.mt { margin-top:14px; }
.done { display:flex; gap:16px; } .done > i { font-size:32px; color:#1f7a4d; }
.done h3 { font-size:18px; font-weight:800; color:var(--nis-navy); margin:0 0 4px; }
.sub { color:var(--nis-muted); font-size:13px; }
code { font-size:12px; background:var(--nis-surface-2, #f3f6fb); padding:1px 6px; border-radius:5px; }
@media (max-width: 820px) { .two { grid-template-columns:1fr; } }
</style>
