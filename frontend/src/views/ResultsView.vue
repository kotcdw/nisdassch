<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '@/lib/api'
import { rows, initials, termLabel } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'
import PageHeader from '@/components/app/PageHeader.vue'
import Toolbar from '@/components/app/Toolbar.vue'

const toast = useToast(); const route = useRoute()
const terms = ref<any[]>([]); const classes = ref<any[]>([])
const termId = ref(''); const classId = ref('')
const q = ref(''); const loading = ref(false); const loadError = ref('')
const data = ref<any>(null); const selectedId = ref<number | null>(null)
const fmt = ref<'pdf' | 'docx'>('pdf')
const busy = ref(''); const savingRemark = ref(false)

/* The card is printed either way; the picker only decides the file. */
const FORMATS = [
  { v: 'pdf', label: 'PDF', icon: 'fa-file-pdf' },
  { v: 'docx', label: 'Word', icon: 'fa-file-word' },
] as const

const bank = ref<Record<string, string[]>>({})
async function loadBank() {
  try {
    const out: Record<string, string[]> = {}
    for (const c of rows((await api.get('/comment-bank/', { params: { active: 'true' } })).data)) (out[c.category] ||= []).push(c.text)
    bank.value = out
  } catch { /* the remark boxes still take free text */ }
}
function pick(field: string, text: string) { if (text) remark.value[field] = text }
onMounted(async () => {
  loadBank()
  try {
    const [t, c] = await Promise.all([api.get('/terms/'), api.get('/classes/?page_size=200')])
    terms.value = rows(t.data); classes.value = rows(c.data)
    termId.value = String(terms.value.find((x: any) => x.is_current)?.id || terms.value[0]?.id || '')
    classId.value = String(classes.value[0]?.id || '')
    await load()
  } catch (e: any) {
    loadError.value = e?.response?.status === 403
      ? 'Results are only available to staff who have been granted the Results module.'
      : errMsg(e)
  }
})

async function load() {
  if (!termId.value || !classId.value) return
  loading.value = true; selectedId.value = null
  try {
    const { data: d } = await api.get('/results/terminal/', { params: { term: termId.value, school_class: classId.value } })
    data.value = d
    const pre = typeof route.query.student === 'string' ? route.query.student : ''
    if (pre && d.students?.some((s: any) => String(s.student_id) === pre)) selectedId.value = Number(pre)
  } catch (e) { data.value = null; toast.error(errMsg(e)) } finally { loading.value = false }
}
watch([termId, classId], load)

const config = computed(() => data.value?.config || { method: 'ca_exam', ca_weight: 30, exam_weight: 70 })
const caExam = computed(() => config.value.method === 'ca_exam')
const subjects = computed<{ id: number; name: string }[]>(() => data.value?.subjects || [])
const list = computed(() => {
  const all = data.value?.students || []
  const needle = q.value.trim().toLowerCase()
  if (!needle) return all
  return all.filter((s: any) => s.name.toLowerCase().includes(needle) || (s.admission_no || '').toLowerCase().includes(needle))
})
const pupil = computed(() => (data.value?.students || []).find((s: any) => s.student_id === selectedId.value) || null)
const classAvg = computed(() => {
  const d = (data.value?.students || []).filter((s: any) => s.average != null)
  return d.length ? Math.round(d.reduce((a: number, s: any) => a + s.average, 0) / d.length * 10) / 10 : null
})
const className = computed(() => data.value?.class_name || classes.value.find((c: any) => String(c.id) === classId.value)?.name || '')
const subjectOf = (s: any, name: string) => (s.subjects || []).find((x: any) => x.subject === name) || null

/* Remarks are edited on the card and saved per pupil per term. */
const remark = ref<any>({ conduct: '', interest: '', attitude: '', class_teacher_remark: '', head_teacher_remark: '', promotion: '', next_term_begins: '' })
watch(pupil, (p) => {
  const stored = (p && data.value?.remarks?.[p.student_id]) || {}
  remark.value = {
    conduct: stored.conduct || '', interest: stored.interest || '', attitude: stored.attitude || '',
    class_teacher_remark: stored.class_teacher_remark || '', head_teacher_remark: stored.head_teacher_remark || '',
    promotion: stored.promotion || '', next_term_begins: stored.next_term_begins || '',
  }
})
async function saveRemark() {
  if (!pupil.value || savingRemark.value) return
  savingRemark.value = true
  try {
    await api.post('/results/terminal/remark/', { student: pupil.value.student_id, term: termId.value, ...remark.value })
    if (data.value) { data.value.remarks = data.value.remarks || {}; data.value.remarks[pupil.value.student_id] = { ...remark.value } }
    toast.success('Remarks saved')
  } catch (e) { toast.error(errMsg(e)) } finally { savingRemark.value = false }
}

function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a'); a.href = url; a.download = filename
  document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url)
}
function filenameFrom(res: any, fallback: string) {
  const m = String(res.headers?.['content-disposition'] || '').match(/filename="?([^";]+)"?/)
  return m ? m[1] : fallback
}
/* fmt, not format: DRF reserves ?format= for its own content negotiation. */
async function download(scope: 'one' | 'class') {
  if (busy.value) return
  const params: any = { term: termId.value, fmt: fmt.value }
  if (scope === 'one') { if (!pupil.value) return; params.student = pupil.value.student_id } else params.school_class = classId.value
  busy.value = scope
  try {
    const res = await api.get('/results/terminal/report-cards/', { params, responseType: 'blob' })
    saveBlob(res.data, filenameFrom(res, `report-card.${fmt.value}`))
  } catch (e: any) {
    let msg = ''
    try { msg = JSON.parse(await (e?.response?.data as Blob)?.text?.() || '{}')?.detail || '' } catch { /* not JSON */ }
    toast.error(msg || errMsg(e, 'Could not build the report card.'))
  } finally { busy.value = '' }
}
async function emailParents() {
  const examId = data.value?.exams?.[data.value.exams.length - 1]?.id
  if (!examId || busy.value) return
  busy.value = 'email'
  try {
    const { data: r } = await api.post(`/exams/${examId}/report-cards/email/`)
    toast.success(`Report cards queued for ${r.queued} email(s)${r.skipped_no_email ? ` · ${r.skipped_no_email} skipped (no email on file)` : ''}.`)
  } catch (e) { toast.error(errMsg(e, 'Could not queue the emails.')) } finally { busy.value = '' }
}
function print() { window.print() }
</script>

<template>
  <div>
    <PageHeader eyebrow="Assessment" title="Results &amp; report cards">
      <div class="ui-select-wrap pick"><select class="ui-select" v-model="termId"><option v-for="t in terms" :key="t.id" :value="String(t.id)">{{ termLabel(t.name) }}{{ t.is_current ? ' (current)' : '' }}</option></select><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><path d="m6 9 6 6 6-6"/></svg></div>
      <div class="ui-select-wrap pick" data-tour="results.pick"><select class="ui-select" v-model="classId"><option v-for="c in classes" :key="c.id" :value="String(c.id)">{{ c.name }}</option></select><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><path d="m6 9 6 6 6-6"/></svg></div>
    </PageHeader>

    <div v-if="loadError" class="ui-alert ui-alert-danger">{{ loadError }}</div>
    <template v-else>
      <div class="bar" data-tour="results.report">
        <span class="lbl">Print as</span>
        <div class="seg">
          <button v-for="f in FORMATS" :key="f.v" :class="{ on: fmt === f.v }" @click="fmt = f.v as any"><i class="fa-solid" :class="f.icon"></i>{{ f.label }}</button>
        </div>
        <button class="ui-btn ui-btn-primary" :disabled="!!busy || !data?.students?.length" @click="download('class')">
          <span v-if="busy === 'class'" class="ui-spin"></span>
          <template v-else><i class="fa-solid fa-layer-group"></i> Whole class</template>
        </button>
        <button class="ui-btn ui-btn-ghost" :disabled="!!busy || !pupil" @click="download('one')">
          <span v-if="busy === 'one'" class="ui-spin"></span>
          <template v-else><i class="fa-solid fa-download"></i> This card</template>
        </button>
        <button class="ui-btn ui-btn-ghost" :disabled="!!busy || !data?.exams?.length" @click="emailParents">
          <span v-if="busy === 'email'" class="ui-spin"></span>
          <template v-else><i class="fa-solid fa-envelope"></i> Email parents</template>
        </button>
        <span class="method">{{ caExam ? `Class score ${config.ca_weight}% + exam ${config.exam_weight}%` : 'Weighted exam types' }}</span>
      </div>

      <div v-if="loading" class="ui-card empty"><span class="ui-spin"></span><p>Working out positions and averages…</p></div>
      <div v-else-if="!data || !data.students?.length" class="ui-card empty">
        <i class="fa-regular fa-folder-open"></i>
        <p>No marked exams for this class in {{ data?.term?.name || 'the selected term' }}. Enter scores in <RouterLink to="/exams">Exams</RouterLink> first.</p>
      </div>

      <div v-else class="split" :class="{ has: pupil }">
        <section>
          <Toolbar v-model="q" placeholder="Find a pupil…" />
          <div class="ui-card tbl" data-tour="results.table">
            <table>
              <thead><tr><th class="c">Pos</th><th>Pupil</th><th v-for="s in subjects" :key="s.id" class="c subj" :title="s.name">{{ s.name.slice(0, 4) }}</th><th class="c">Total</th><th class="c">Avg</th><th class="c">Grade</th></tr></thead>
              <tbody>
                <tr v-if="!list.length"><td :colspan="5 + subjects.length" class="ui-hint pad">No pupil matches that search.</td></tr>
                <tr v-for="r in list" :key="r.student_id" :class="{ on: selectedId === r.student_id }" @click="selectedId = r.student_id">
                  <td class="c pos">{{ r.position_label || '—' }}</td>
                  <td><div class="who"><span class="av" :class="r.gender === 'F' ? 'f' : 'm'">{{ initials(r.name) }}</span><div><b>{{ r.name }}</b><small>{{ r.admission_no }}</small></div></div></td>
                  <td v-for="s in subjects" :key="s.id" class="c">{{ subjectOf(r, s.name)?.total ?? '—' }}</td>
                  <td class="c">{{ r.total ?? '—' }}</td>
                  <td class="c avg">{{ r.average ?? '—' }}</td>
                  <td class="c"><span v-if="r.grade" class="ui-badge ui-badge-green">{{ r.grade }}</span><span v-else>—</span></td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <aside v-if="pupil" class="report ui-card">
          <header class="rp-head">
            <img src="/img/app-logo.png" alt="" />
            <div><b>Naylor International S.D.A School</b><small>Terminal report · {{ data.term?.name }} · {{ data.term?.year }}</small></div>
            <button class="ui-btn ui-btn-ghost sm no-print" @click="print"><i class="fa-solid fa-print"></i> Print</button>
          </header>

          <div class="rp-id">
            <span class="av lg" :class="pupil.gender === 'F' ? 'f' : 'm'">{{ initials(pupil.name) }}</span>
            <div><h3>{{ pupil.name }}</h3><p>{{ pupil.admission_no }} · {{ className }}</p></div>
            <div class="rp-pos"><b>{{ pupil.position_label || '—' }}</b><small>of {{ data.class_size }}</small></div>
          </div>
          <div class="rp-meta">
            <span><i>Attendance</i>{{ pupil.attendance_present ?? '—' }} of {{ pupil.attendance_total ?? '—' }}</span>
            <span><i>Subjects</i>{{ pupil.subjects_taken ?? (pupil.subjects || []).length }}</span>
            <span><i>Aggregate</i>{{ pupil.total ?? '—' }}</span>
          </div>

          <table class="rp-t">
            <thead>
              <tr>
                <th>Subject</th>
                <template v-if="caExam"><th class="c">Class<br />{{ config.ca_weight }}%</th><th class="c">Exam<br />{{ config.exam_weight }}%</th></template>
                <th class="c">Total</th><th class="c">Grade</th><th class="c">Pos.</th><th>Remark</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="s in pupil.subjects" :key="s.subject">
                <td>{{ s.subject }}</td>
                <template v-if="caExam"><td class="c">{{ s.class_score ?? '—' }}</td><td class="c">{{ s.exam_score ?? '—' }}</td></template>
                <td class="c"><b>{{ s.total ?? '—' }}</b></td>
                <td class="c">{{ s.grade || '—' }}</td>
                <td class="c">{{ s.position_label || '—' }}</td>
                <td class="rem">{{ s.remark || '' }}</td>
              </tr>
            </tbody>
            <tfoot>
              <tr>
                <td>Total / Average</td>
                <template v-if="caExam"><td></td><td></td></template>
                <td class="c"><b>{{ pupil.total ?? '—' }} / {{ pupil.average ?? '—' }}</b></td>
                <td class="c"><b>{{ pupil.grade || '' }}</b></td>
                <td class="c"><b>{{ pupil.position_label || '' }}</b></td>
                <td class="rem">{{ pupil.overall_remark || '' }}</td>
              </tr>
            </tfoot>
          </table>

          <div class="rp-aff">
            <label><span>Conduct</span><input class="ui-input" v-model="remark.conduct" list="cb-conduct" placeholder="e.g. Respectful and well behaved" /></label>
            <label><span>Interest</span><input class="ui-input" v-model="remark.interest" list="cb-interest" placeholder="e.g. Reading" /></label>
            <label><span>Attitude</span><input class="ui-input" v-model="remark.attitude" list="cb-attitude" placeholder="e.g. Hardworking" /></label>
          </div>
          <label class="rp-rem"><span>Class teacher's remark <select v-if="bank.class_teacher?.length" class="cb-pick" @change="pick('class_teacher_remark', ($event.target as HTMLSelectElement).value); ($event.target as HTMLSelectElement).value = ''"><option value="">Pick from comment bank…</option><option v-for="t in bank.class_teacher" :key="t" :value="t">{{ t }}</option></select></span><textarea class="ui-input" rows="2" v-model="remark.class_teacher_remark"></textarea></label>
          <label class="rp-rem"><span>Head teacher's remark <select v-if="bank.head_teacher?.length" class="cb-pick" @change="pick('head_teacher_remark', ($event.target as HTMLSelectElement).value); ($event.target as HTMLSelectElement).value = ''"><option value="">Pick from comment bank…</option><option v-for="t in bank.head_teacher" :key="t" :value="t">{{ t }}</option></select></span><textarea class="ui-input" rows="2" v-model="remark.head_teacher_remark"></textarea></label>
          <datalist v-for="c in ['conduct', 'interest', 'attitude']" :id="`cb-${c}`" :key="c"><option v-for="t in bank[c] || []" :key="t" :value="t" /></datalist>
          <div class="rp-aff">
            <label><span>Promotion</span><input class="ui-input" v-model="remark.promotion" placeholder="e.g. Promoted to JHS 2" /></label>
            <label><span>Next term begins</span><input class="ui-input" type="date" v-model="remark.next_term_begins" /></label>
          </div>
          <div class="rp-save no-print">
            <button class="ui-btn ui-btn-primary" :disabled="savingRemark" @click="saveRemark"><span v-if="savingRemark" class="ui-spin"></span><template v-else>Save remarks</template></button>
            <span class="ui-hint">Saved remarks appear on the printed card.</span>
          </div>

          <div class="rp-foot"><div><span>Class teacher</span><i></i></div><div><span>Head teacher</span><i></i></div></div>
        </aside>
      </div>
    </template>
  </div>
</template>

<style scoped>
.pick { width:220px; } .pick .ui-select { height:40px; font-weight:600; }
.bar { display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:14px; }
.bar .lbl { font-size:11px; text-transform:uppercase; letter-spacing:.6px; color:var(--nis-muted); font-weight:700; }
.seg { display:inline-flex; border:1.5px solid var(--nis-line-2); border-radius:10px; overflow:hidden; background:#fff; }
.seg button { height:38px; padding:0 14px; font-size:13px; font-weight:600; color:var(--nis-muted); background:transparent; border:0; cursor:pointer; display:inline-flex; align-items:center; gap:7px; }
.seg button + button { border-left:1.5px solid var(--nis-line-2); }
.seg button.on { background:var(--nis-brand-soft); color:var(--nis-brand); }
.bar .method { margin-left:auto; font-size:12.5px; color:var(--nis-muted); }
.empty { padding:40px; text-align:center; color:var(--nis-muted); } .empty i { font-size:28px; display:block; margin-bottom:10px; color:#c3cad8; } .empty a { color:var(--nis-brand); font-weight:700; } .empty p { margin-top:10px; }
.split { display:grid; grid-template-columns:1fr; gap:18px; align-items:start; } .split.has { grid-template-columns:minmax(0,1fr) 460px; }
@media (max-width:1280px){ .split.has { grid-template-columns:1fr; } }
.tbl { overflow:auto; } table { width:100%; border-collapse:collapse; font-size:13.5px; }
th { text-align:left; font-size:11px; text-transform:uppercase; letter-spacing:.6px; color:var(--nis-muted); padding:10px; border-bottom:1px solid var(--nis-line); background:var(--nis-surface-2); white-space:nowrap; }
td { padding:8px 10px; border-bottom:1px solid var(--nis-line); } tbody tr { cursor:pointer; } tbody tr:hover td, tr.on td { background:#f6f8fd; }
.c { text-align:center; } .pos { font-weight:800; color:var(--nis-navy); } .avg { font-weight:800; } .fail { color:var(--nis-danger); } .pad { padding:20px; }
.who { display:flex; align-items:center; gap:10px; } .who b { display:block; } .who small { color:var(--nis-muted); font-size:12px; }
.av { width:32px; height:32px; border-radius:50%; display:grid; place-items:center; font-size:11.5px; font-weight:800; flex-shrink:0; }
.av.f { background:#fde7f0; color:#9d174d; } .av.m { background:var(--nis-brand-soft); color:var(--nis-brand); } .av.lg { width:52px; height:52px; font-size:16px; }
.report { padding:22px 24px; position:sticky; top:0; }
.rp-head { display:flex; align-items:center; gap:12px; padding-bottom:14px; border-bottom:2px solid var(--nis-navy); margin-bottom:14px; }
.rp-head img { width:40px; height:40px; border-radius:50%; } .rp-head b { font-family:var(--nis-font-display); color:var(--nis-navy); display:block; } .rp-head small { color:var(--nis-muted); font-size:12px; } .rp-head .sm { margin-left:auto; height:34px; padding:0 12px; font-size:12.5px; }
.rp-id { display:flex; align-items:center; gap:12px; margin-bottom:10px; } .rp-id h3 { font-family:var(--nis-font-display); font-size:18px; color:var(--nis-navy); } .rp-id p { font-size:12.5px; color:var(--nis-muted); }
.rp-pos { margin-left:auto; text-align:center; background:var(--nis-brand-soft); border-radius:12px; padding:6px 14px; } .rp-pos b { display:block; font-size:18px; color:var(--nis-brand); } .rp-pos small { font-size:11px; color:var(--nis-muted); }
.rp-meta { display:flex; gap:18px; padding:8px 0 14px; border-bottom:1px solid var(--nis-line); margin-bottom:12px; }
.rp-meta span { font-size:13px; color:var(--nis-navy); font-weight:600; } .rp-meta i { display:block; font-style:normal; font-size:10.5px; text-transform:uppercase; letter-spacing:.6px; color:var(--nis-muted); font-weight:700; }
.rp-t { font-size:12.5px; } .rp-t th { background:transparent; line-height:1.25; } .rp-t .rem { font-size:11.5px; color:var(--nis-muted); }
.rp-t tfoot td { border-top:2px solid var(--nis-line-2); border-bottom:0; font-weight:700; background:var(--nis-surface-2); }
.rp-aff { display:grid; grid-template-columns:repeat(3,1fr); gap:10px; margin-top:16px; }
.rp-aff label, .rp-rem { display:block; } .rp-rem { margin-top:10px; }
.rp-aff span, .rp-rem span { display:block; font-size:10.5px; text-transform:uppercase; letter-spacing:.6px; color:var(--nis-muted); font-weight:700; margin-bottom:4px; }
.rp-aff .ui-input, .rp-rem .ui-input { font-size:13px; }
.rp-save { display:flex; align-items:center; gap:12px; margin-top:14px; }
.rp-foot { display:flex; gap:24px; margin-top:24px; } .rp-foot div { flex:1; } .rp-foot span { font-size:11px; text-transform:uppercase; letter-spacing:.6px; color:var(--nis-muted); } .rp-foot i { display:block; border-bottom:1px solid var(--nis-ink-2); height:28px; }
@media print { .no-print, .bar, section, :deep(aside.sb), :deep(header) { display:none !important; } .report { position:static; border:0; box-shadow:none; } }
.cb-pick { margin-left:8px; font:inherit; font-size:11.5px; height:24px; border:1px solid var(--nis-line-2); border-radius:6px; background:#fff; color:var(--nis-ink-2); max-width:220px; }
</style>
