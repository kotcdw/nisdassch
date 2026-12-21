<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api } from '@/lib/api'
import { rows, fmtDate, today, termLabel } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/components/app/PageHeader.vue'
import Toolbar from '@/components/app/Toolbar.vue'
import DataTable from '@/components/app/DataTable.vue'
import SidePanel from '@/components/app/SidePanel.vue'

const toast = useToast(); const auth = useAuthStore()
const isAdmin = computed(() => ['superadmin', 'head', 'admin'].includes(String(auth.user?.role || '')) || !!auth.user?.is_super_admin)
const exams = ref<any[]>([]); const types = ref<any[]>([]); const classes = ref<any[]>([]); const subjects = ref<any[]>([]); const terms = ref<any[]>([])
const loading = ref(true); const loadError = ref(''); const q = ref(''); const status = ref('')
async function load() {
  loading.value = true
  try {
    const [e, t, c, s, tm] = await Promise.all([api.get('/exams/?page_size=300'), api.get('/exam-types/'), api.get('/classes/?page_size=200'), api.get('/subjects/?page_size=200'), api.get('/terms/')])
    exams.value = rows(e.data); types.value = rows(t.data); classes.value = rows(c.data); subjects.value = rows(s.data); terms.value = rows(tm.data)
  } catch (e: any) { loadError.value = e?.response?.status === 403 ? 'Exams are only available to staff accounts.' : errMsg(e) } finally { loading.value = false }
}
onMounted(load)
const filtered = computed(() => { const s = q.value.toLowerCase(); return exams.value.filter(e => (!s || e.name.toLowerCase().includes(s) || e.class_name?.toLowerCase().includes(s)) && (!status.value || e.status === status.value)) })
const tone: Record<string, string> = { planned: 'ui-badge-grey', in_progress: 'ui-badge-navy', marking: 'ui-badge-amber', published: 'ui-badge-green', archived: 'ui-badge-grey' }
const cols = [{ key: 'name', label: 'Exam', sortable: true }, { key: 'class_name', label: 'Class', width: '120px', sortable: true }, { key: 'exam_type_name', label: 'Type', width: '140px' }, { key: 'start_date', label: 'Dates', width: '200px', sortable: true }, { key: 'papers', label: 'Papers', width: '90px', align: 'center' as const }, { key: 'status', label: 'Status', width: '120px' }]

/* exam detail + score entry */
const panel = ref(false); const exam = ref<any>(null); const paper = ref<any>(null); const grid = ref<any>(null); const saving = ref(false)
function open(e: any) { exam.value = e; paper.value = null; grid.value = null; panel.value = true }
async function openPaper(p: any) { paper.value = p; grid.value = null; try { const { data } = await api.get(`/exam-papers/${p.id}/scores/`); grid.value = data } catch (e) { toast.error(errMsg(e)) } }
const entered = computed(() => grid.value?.rows.filter((r: any) => r.raw_score !== null && r.raw_score !== '' || r.absent).length || 0)
async function saveScores() {
  saving.value = true
  try {
    const { data } = await api.post(`/exam-papers/${paper.value.id}/scores/`, { scores: grid.value.rows.map((r: any) => ({ student: r.student, raw_score: r.absent ? null : r.raw_score, absent: r.absent })) })
    if (data.errors?.length) toast.error(`${data.saved} saved · ${data.errors.length} invalid (check scores above ${grid.value.total_marks})`); else toast.success(`${data.saved} scores saved`)
    await load(); const fresh = exams.value.find(e => e.id === exam.value.id); if (fresh) exam.value = fresh
  } catch (e) { toast.error(errMsg(e)) } finally { saving.value = false }
}
async function setStatus(s: string) { try { await api.patch(`/exams/${exam.value.id}/`, { status: s }); toast.success(`Exam marked ${s.replace('_', ' ')}`); await load(); exam.value = exams.value.find(e => e.id === exam.value.id) } catch (e) { toast.error(errMsg(e)) } }
const APPROVAL: Record<string, [string, string]> = { not_submitted: ['Not submitted', 'ui-badge-grey'], submitted: ['Awaiting approval', 'ui-badge-amber'], returned: ['Sent back', 'ui-badge-red'], approved: ['Approved', 'ui-badge-green'] }
const approvalNote = ref(''); const approvalBusy = ref(false)
async function approval(action: 'submit' | 'approve' | 'return') {
  if (action === 'return' && !approvalNote.value.trim()) return toast.error('Write what needs fixing so the teacher knows.')
  if (action === 'approve' && !window.confirm('Approve these results and publish them to parents and students?')) return
  approvalBusy.value = true
  try {
    const { data } = await api.post(`/exams/${exam.value.id}/approval/`, { action, note: approvalNote.value })
    exam.value = data; approvalNote.value = ''
    toast.success(action === 'submit' ? 'Sent to the head for approval' : action === 'approve' ? 'Results approved and published' : 'Results sent back to the teacher')
    await load()
  } catch (e) { toast.error(errMsg(e)) } finally { approvalBusy.value = false }
}
const pct = (r: any) => grid.value?.total_marks && r.raw_score !== null && r.raw_score !== '' && !r.absent ? Math.round(Number(r.raw_score) * 100 / grid.value.total_marks) : null

/* create exam */
const addOpen = ref(false); const addSaving = ref(false)
const form = reactive({ name: '', exam_type: '', term: '', school_class: '', start_date: today(), end_date: today(), papers: [] as { subject: string; total_marks: number; pass_mark: number }[] })
function addPaper() { form.papers.push({ subject: '', total_marks: 100, pass_mark: 50 }) }
async function createExam() {
  if (!form.name || !form.exam_type || !form.term || !form.school_class) return toast.error('Fill in name, type, term and class.')
  addSaving.value = true
  try {
    const { data } = await api.post('/exams/', { name: form.name, exam_type: form.exam_type, term: form.term, school_class: form.school_class, start_date: form.start_date, end_date: form.end_date, status: 'planned' })
    for (const p of form.papers.filter(p => p.subject)) await api.post('/exam-papers/', { exam: data.id, subject: p.subject, total_marks: p.total_marks, pass_mark: p.pass_mark })
    toast.success('Exam created'); addOpen.value = false; form.papers = []; form.name = ''; await load()
  } catch (e) { toast.error(errMsg(e)) } finally { addSaving.value = false }
}
</script>

<template>
  <div>
    <PageHeader eyebrow="Assessment" title="Exams">
      <button class="ui-btn ui-btn-primary" data-tour="exams.new" @click="addOpen = true; if (!form.term) form.term = String(terms.find(t => t.is_current)?.id || '')"><i class="fa-solid fa-plus"></i> New exam</button>
    </PageHeader>
    <div v-if="loadError" class="ui-alert ui-alert-danger">{{ loadError }}</div>
    <template v-else>
      <Toolbar v-model="q" placeholder="Search exams or classes…">
        <button v-for="s in ['planned','in_progress','marking','published']" :key="s" class="pill" :class="{ on: status === s }" @click="status = status === s ? '' : s">{{ s.replace('_',' ') }}</button>
      </Toolbar>
      <DataTable :cols="cols" :rows="filtered" :loading="loading" clickable empty="No exams yet — create the first one." @row="open" data-tour="exams.table">
        <template #name="{ row }"><b>{{ row.name }}</b><div class="sub">{{ termLabel(row.term_name) }}</div></template>
        <template #start_date="{ row }">{{ fmtDate(row.start_date) }} – {{ fmtDate(row.end_date) }}</template>
        <template #papers="{ row }">{{ row.papers?.length ?? row.paper_count ?? 0 }}</template>
        <template #status="{ row }"><span class="ui-badge" :class="tone[row.status]">{{ row.status_display || row.status }}</span><div v-if="row.approval_state === 'submitted' || row.approval_state === 'returned'" class="sub">{{ APPROVAL[row.approval_state][0] }}</div></template>
      </DataTable>
    </template>

    <SidePanel :open="panel" :title="exam?.name || ''" :subtitle="exam ? `${exam.class_name} · ${exam.exam_type_name} · ${termLabel(exam.term_name)}` : ''" wide @close="panel = false">
      <template v-if="exam && !paper">
        <div class="row-between"><span class="ui-badge" :class="tone[exam.status]">{{ exam.status_display || exam.status }}</span>
          <div class="btns">
            <button v-if="exam.status === 'planned'" class="ui-btn ui-btn-ghost sm" @click="setStatus('in_progress')">Start</button>
            <button v-if="exam.status !== 'published' && exam.approval_state !== 'submitted'" class="ui-btn ui-btn-primary sm" :disabled="approvalBusy" @click="approval('submit')"><i class="fa-solid fa-paper-plane"></i> Submit for approval</button>
          </div></div>
        <div class="appr" :class="exam.approval_state">
          <div><span class="ui-badge" :class="APPROVAL[exam.approval_state || 'not_submitted'][1]">{{ APPROVAL[exam.approval_state || 'not_submitted'][0] }}</span>
            <small v-if="exam.submitted_by_name && exam.approval_state === 'submitted'"> by {{ exam.submitted_by_name }}</small>
            <small v-if="exam.approved_by_name && exam.approval_state === 'approved'"> by {{ exam.approved_by_name }}, {{ fmtDate(exam.approved_at) }}</small></div>
          <p v-if="exam.approval_note" class="note"><i class="fa-regular fa-comment"></i> {{ exam.approval_note }}</p>
          <template v-if="isAdmin && exam.status !== 'published'">
            <p class="ui-hint">Check the marks in each paper below (or in Results), then approve to publish them to families, or send them back with a note.</p>
            <input class="ui-input" v-model="approvalNote" placeholder="Note for the teacher (needed to send back)" />
            <div class="btns">
              <button class="ui-btn ui-btn-ghost sm" :disabled="approvalBusy" @click="approval('return')"><i class="fa-solid fa-rotate-left"></i> Send back</button>
              <button class="ui-btn ui-btn-green sm" :disabled="approvalBusy" @click="approval('approve')"><i class="fa-solid fa-check"></i> Approve & publish</button>
            </div>
          </template>
          <template v-else-if="isAdmin && exam.status === 'published'">
            <input class="ui-input" v-model="approvalNote" placeholder="Reason to withdraw and send back" />
            <div class="btns"><button class="ui-btn ui-btn-ghost sm" :disabled="approvalBusy" @click="approval('return')"><i class="fa-solid fa-rotate-left"></i> Withdraw & send back</button></div>
          </template>
        </div>
        <h4 class="sec">Papers · click to enter scores</h4>
        <p v-if="!exam.papers?.length" class="ui-hint">No papers added yet.</p>
        <ul class="papers">
          <li v-for="p in exam.papers" :key="p.id" @click="openPaper(p)">
            <div><b>{{ p.subject_name }}</b><small>{{ p.total_marks }} marks · pass {{ p.pass_mark }}{{ p.scheduled_date ? ' · ' + fmtDate(p.scheduled_date) : '' }}</small></div>
            <div class="pr"><span class="ui-badge" :class="p.scores_entered ? 'ui-badge-green' : 'ui-badge-grey'">{{ p.scores_entered || 0 }} entered</span><span v-if="p.average != null" class="avg">avg {{ Math.round(p.average) }}%</span><i class="fa-solid fa-chevron-right"></i></div>
          </li>
        </ul>
      </template>
      <template v-else-if="paper">
        <button class="back" @click="paper = null; grid = null"><i class="fa-solid fa-arrow-left"></i> All papers</button>
        <div class="row-between mb"><div><h3 class="ui-h2">{{ grid?.subject || paper.subject_name }}</h3><p class="ui-hint">Out of {{ grid?.total_marks }} · pass mark {{ grid?.pass_mark }} · {{ entered }}/{{ grid?.rows?.length ?? 0 }} entered</p></div></div>
        <p v-if="!grid" class="ui-hint">Loading…</p>
        <table v-else class="grid">
          <thead><tr><th>Student</th><th class="c">Score</th><th class="c">%</th><th class="c">Absent</th></tr></thead>
          <tbody><tr v-for="(r, i) in grid.rows" :key="r.student" :class="{ fail: pct(r) !== null && pct(r)! < (grid.pass_mark * 100 / grid.total_marks) }">
            <td><b>{{ r.full_name }}</b><small>{{ r.admission_no }}</small></td>
            <td class="c"><input class="score" v-model="r.raw_score" :disabled="r.absent" inputmode="decimal" :max="grid.total_marks" min="0" type="number" :tabindex="i + 1" /></td>
            <td class="c pct">{{ r.absent ? 'ABS' : (pct(r) ?? '—') }}</td>
            <td class="c"><input type="checkbox" v-model="r.absent" @change="r.absent && (r.raw_score = null)" /></td>
          </tr></tbody>
        </table>
      </template>
      <template #footer>
        <button class="ui-btn ui-btn-ghost" @click="panel = false">Close</button>
        <button v-if="paper && grid" class="ui-btn ui-btn-primary" :disabled="saving" @click="saveScores"><span v-if="saving" class="ui-spin"></span><template v-else><i class="fa-solid fa-floppy-disk"></i> Save scores</template></button>
      </template>
    </SidePanel>

    <SidePanel :open="addOpen" title="New exam" subtitle="Add the papers now or later" @close="addOpen = false">
      <div class="formgrid">
        <div class="ui-field span2"><label class="ui-label">Exam name <em>*</em></label><input class="ui-input" v-model="form.name" placeholder="e.g. End of Term 1 Examination" /></div>
        <div class="ui-field"><label class="ui-label">Type <em>*</em></label><div class="ui-select-wrap"><select class="ui-select" v-model="form.exam_type"><option value="">Select</option><option v-for="t in types" :key="t.id" :value="t.id">{{ t.name }}</option></select></div></div>
        <div class="ui-field"><label class="ui-label">Class <em>*</em></label><div class="ui-select-wrap"><select class="ui-select" v-model="form.school_class"><option value="">Select</option><option v-for="c in classes" :key="c.id" :value="c.id">{{ c.name }}</option></select></div></div>
        <div class="ui-field span2"><label class="ui-label">Term <em>*</em></label><div class="ui-select-wrap"><select class="ui-select" v-model="form.term"><option value="">Select</option><option v-for="t in terms" :key="t.id" :value="String(t.id)">{{ t.name_display || t.name }} · {{ t.academic_year_name || t.year || '' }}</option></select></div></div>
        <div class="ui-field"><label class="ui-label">Starts</label><input class="ui-input" type="date" v-model="form.start_date" /></div>
        <div class="ui-field"><label class="ui-label">Ends</label><input class="ui-input" type="date" v-model="form.end_date" /></div>
        <h4 class="sec span2">Papers</h4>
        <div v-for="(p, i) in form.papers" :key="i" class="paper-row span2">
          <div class="ui-select-wrap"><select class="ui-select" v-model="p.subject"><option value="">Subject</option><option v-for="s in subjects" :key="s.id" :value="s.id">{{ s.name }}</option></select></div>
          <input class="ui-input" type="number" v-model.number="p.total_marks" title="Total marks" /><input class="ui-input" type="number" v-model.number="p.pass_mark" title="Pass mark" />
          <button class="x" @click="form.papers.splice(i, 1)"><i class="fa-solid fa-xmark"></i></button>
        </div>
        <button class="ui-btn ui-btn-ghost sm span2" @click="addPaper"><i class="fa-solid fa-plus"></i> Add paper</button>
      </div>
      <template #footer>
        <button class="ui-btn ui-btn-ghost" @click="addOpen = false">Cancel</button>
        <button class="ui-btn ui-btn-primary" :disabled="addSaving" @click="createExam"><span v-if="addSaving" class="ui-spin"></span><template v-else>Create exam</template></button>
      </template>
    </SidePanel>
  </div>
</template>

<style scoped>
.sub { font-size:12.5px; color:var(--nis-muted); }
.row-between { display:flex; justify-content:space-between; align-items:center; gap:10px; } .mb { margin-bottom:12px; } .btns { display:flex; gap:8px; }
.ui-btn.sm { height:36px; padding:0 14px; font-size:13px; }
.sec { font-size:11.5px; font-weight:800; letter-spacing:1px; text-transform:uppercase; color:var(--nis-muted); margin:18px 0 10px; }
.papers { list-style:none; display:flex; flex-direction:column; gap:8px; }
.papers li { display:flex; justify-content:space-between; align-items:center; padding:12px 14px; border:1px solid var(--nis-line); border-radius:12px; cursor:pointer; }
.papers li:hover { border-color:var(--nis-royal); background:#f8f9fe; } .papers b { display:block; font-size:14.5px; } .papers small { font-size:12.5px; color:var(--nis-muted); }
.pr { display:flex; align-items:center; gap:10px; color:var(--nis-muted); } .avg { font-size:12.5px; font-weight:700; color:var(--nis-ink-2); }
.back { background:none; border:0; color:var(--nis-brand); font-weight:700; font-size:13.5px; cursor:pointer; margin-bottom:10px; padding:0; }
.grid { width:100%; border-collapse:collapse; font-size:14px; } .grid th { text-align:left; font-size:11.5px; text-transform:uppercase; letter-spacing:.6px; color:var(--nis-muted); padding:8px 6px; border-bottom:1px solid var(--nis-line); }
.grid td { padding:6px; border-bottom:1px solid var(--nis-line); } .grid .c { text-align:center; } .grid b { display:block; } .grid small { color:var(--nis-muted); font-size:12px; }
.grid tr.fail td { background:#fff7f7; } .pct { font-weight:700; font-variant-numeric:tabular-nums; }
.score { width:80px; height:38px; text-align:center; border:1.5px solid var(--nis-line-2); border-radius:10px; font:inherit; font-size:15px; font-weight:700; }
.score:focus { outline:0; border-color:var(--nis-royal); box-shadow:var(--nis-ring); } .score:disabled { background:var(--nis-bg); }
.formgrid { display:grid; grid-template-columns:1fr 1fr; gap:12px; } .span2 { grid-column:1/-1; }
.paper-row { display:grid; grid-template-columns:1fr 90px 90px 36px; gap:8px; align-items:center; }
.x { height:36px; border:1px solid var(--nis-line-2); border-radius:8px; background:#fff; color:var(--nis-muted); cursor:pointer; }
.appr { border:1px solid var(--nis-line); border-radius:12px; padding:12px; margin:12px 0; display:flex; flex-direction:column; gap:8px; background:var(--nis-surface-2); }
.appr.submitted { border-color:#f3c98b; background:#fffaf2; } .appr.returned { border-color:#f2b8b0; background:#fff6f4; } .appr.approved { border-color:#b5e0c6; background:#f5fbf7; }
.appr small { color:var(--nis-muted); font-size:12px; } .appr .note { font-size:13px; color:var(--nis-ink-2); } .appr .ui-input { height:36px; } .appr .btns { display:flex; gap:8px; justify-content:flex-end; }
</style>
