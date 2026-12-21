<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api } from '@/lib/api'
import { rows, fmtDate, relDays, today } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'
import { useToast, errMsg } from '@/lib/toast'
import PageHeader from '@/components/app/PageHeader.vue'
import Toolbar from '@/components/app/Toolbar.vue'
import DataTable from '@/components/app/DataTable.vue'
import SidePanel from '@/components/app/SidePanel.vue'

const toast = useToast(); const auth = useAuthStore()
const items = ref<any[]>([]); const quizzes = ref<any[]>([]); const classes = ref<any[]>([]); const subjects = ref<any[]>([]); const loading = ref(true); const loadError = ref('')
const q = ref(''); const status = ref(''); const tab = ref<'assignments' | 'quizzes'>('assignments')
async function load() {
  loading.value = true
  try { const [a, c, s, z] = await Promise.all([api.get('/assignments/?page_size=300'), api.get('/classes/?page_size=200'), api.get('/subjects/?page_size=200'), api.get('/quizzes/?page_size=300')]); items.value = rows(a.data); classes.value = rows(c.data); subjects.value = rows(s.data); quizzes.value = rows(z.data) }
  catch (e: any) { loadError.value = errMsg(e) } finally { loading.value = false }
}
onMounted(load)
const filteredQuizzes = computed(() => {
  const s = q.value.toLowerCase().trim()
  return quizzes.value.filter(z => !s || z.title.toLowerCase().includes(s) || z.subject_name?.toLowerCase().includes(s) || z.class_name?.toLowerCase().includes(s))
})
const qCols = [
  { key: 'title', label: 'Quiz', sortable: true }, { key: 'class_name', label: 'Class', width: '120px', sortable: true },
  { key: 'subject_name', label: 'Subject', width: '150px' }, { key: 'question_count', label: 'Questions', width: '100px', align: 'center' as const },
  { key: 'duration_minutes', label: 'Duration', width: '100px', align: 'center' as const }, { key: 'attempt_count', label: 'Attempts', width: '100px', align: 'center' as const },
  { key: 'status', label: 'Published', width: '110px' },
]

/* quiz builder */
const quizOpen = ref(false); const quizSaving = ref(false)
const quizForm = reactive({ id: 0, title: '', subject: '', school_class: '', instructions: '', duration_minutes: 20, is_published: true, questions: [] as { question: string; options: string[]; answer: number; marks: number }[] })
function addQuestion() { quizForm.questions.push({ question: '', options: ['', '', '', ''], answer: 0, marks: 1 }) }
function removeQuestion(i: number) { quizForm.questions.splice(i, 1) }
function openNewQuiz() {
  Object.assign(quizForm, { id: 0, title: '', subject: '', school_class: '', instructions: '', duration_minutes: 20, is_published: true, questions: [] })
  addQuestion(); quizOpen.value = true
}
function openQuiz(z: any) {
  Object.assign(quizForm, { id: z.id, title: z.title, subject: String(z.subject), school_class: String(z.school_class), instructions: z.instructions || '', duration_minutes: z.duration_minutes, is_published: z.is_published, questions: JSON.parse(JSON.stringify(z.questions || [])) })
  if (!quizForm.questions.length) addQuestion()
  quizOpen.value = true
}
async function saveQuiz() {
  if (!quizForm.title.trim() || !quizForm.subject || !quizForm.school_class) return toast.error('Title, subject and class are required.')
  const questions = quizForm.questions.filter(q => q.question.trim() && q.options.some(o => o.trim()))
  if (!questions.length) return toast.error('Add at least one question with options.')
  quizSaving.value = true
  try {
    const payload = { title: quizForm.title.trim(), subject: Number(quizForm.subject), school_class: Number(quizForm.school_class), instructions: quizForm.instructions, duration_minutes: Number(quizForm.duration_minutes) || 20, is_published: quizForm.is_published, questions: questions.map(q => ({ ...q, options: q.options.filter(o => o.trim()) })) }
    if (quizForm.id) await api.patch(`/quizzes/${quizForm.id}/`, payload); else await api.post('/quizzes/', payload)
    toast.success(quizForm.id ? 'Quiz updated' : 'Quiz created'); quizOpen.value = false; await load()
  } catch (e) { toast.error(errMsg(e, 'Could not save the quiz.')) } finally { quizSaving.value = false }
}
const filtered = computed(() => { const s = q.value.toLowerCase(); return items.value.filter(a => (!s || a.title.toLowerCase().includes(s) || a.subject_name?.toLowerCase().includes(s) || a.class_name?.toLowerCase().includes(s)) && (!status.value || a.status === status.value)) })
const tone: Record<string, string> = { published: 'ui-badge-green', draft: 'ui-badge-grey', closed: 'ui-badge-navy' }
const cols = [{ key: 'title', label: 'Assignment', sortable: true }, { key: 'class_name', label: 'Class', width: '110px', sortable: true }, { key: 'subject_name', label: 'Subject', width: '150px' }, { key: 'due_date', label: 'Due', width: '150px', sortable: true }, { key: 'submissions_count', label: 'Submitted', width: '110px', align: 'center' as const }, { key: 'status', label: 'Status', width: '110px' }]

/* detail */
const panel = ref(false); const cur = ref<any>(null); const subs = ref<any[]>([]); const subsLoading = ref(false)
async function open(a: any) { cur.value = a; panel.value = true; subs.value = []; subsLoading.value = true; try { subs.value = rows((await api.get('/submissions/?page_size=300')).data).filter((s: any) => s.assignment === a.id) } catch {} finally { subsLoading.value = false } }
async function setStatus(s: string) { try { await api.patch(`/assignments/${cur.value.id}/`, { status: s }); toast.success(`Assignment ${s}`); await load(); cur.value = items.value.find(i => i.id === cur.value.id) } catch (e) { toast.error(errMsg(e)) } }
async function grade(sub: any) { try { await api.patch(`/submissions/${sub.id}/`, { marks_awarded: sub.marks_awarded, teacher_feedback: sub.teacher_feedback, status: 'graded' }); toast.success(`Graded ${sub.student_name}`) } catch (e) { toast.error(errMsg(e)) } }

/* create */
const addOpen = ref(false); const saving = ref(false)
const form = reactive({ title: '', subject: '', school_class: '', instructions: '', assigned_date: today(), due_date: '', total_marks: 10, status: 'published' })
const attachment = ref<File | null>(null)
function onAttachment(e: Event) { attachment.value = (e.target as HTMLInputElement).files?.[0] || null }
async function create() {
  if (!form.title || !form.subject || !form.school_class || !form.due_date) return toast.error('Title, subject, class and due date are required.')
  saving.value = true
  try {
    if (attachment.value) {
      const fd = new FormData()
      Object.entries({ ...form, teacher: auth.user?.id || '' }).forEach(([k, v]) => fd.append(k, String(v ?? '')))
      fd.append('attachment', attachment.value)
      await api.post('/assignments/', fd)
    } else {
      await api.post('/assignments/', { ...form, teacher: auth.user?.id })
    }
    toast.success('Assignment created'); addOpen.value = false; attachment.value = null
    Object.assign(form, { title: '', instructions: '', due_date: '' }); await load()
  } catch (e) { toast.error(errMsg(e)) } finally { saving.value = false }
}
</script>

<template>
  <div>
    <PageHeader eyebrow="Academics" title="Homework & quizzes">
      <button v-if="tab === 'quizzes'" class="ui-btn ui-btn-primary" @click="openNewQuiz"><i class="fa-solid fa-plus"></i> New quiz</button>
      <button v-else class="ui-btn ui-btn-primary" data-tour="hw.new" @click="addOpen = true"><i class="fa-solid fa-plus"></i> New assignment</button>
    </PageHeader>
    <div class="mod-tabs" role="tablist">
      <button :class="{ on: tab === 'assignments' }" role="tab" :aria-selected="tab === 'assignments'" @click="tab = 'assignments'"><i class="fa-solid fa-book-open"></i> Assignments <span>{{ items.length }}</span></button>
      <button :class="{ on: tab === 'quizzes' }" role="tab" :aria-selected="tab === 'quizzes'" @click="tab = 'quizzes'"><i class="fa-solid fa-circle-question"></i> Online quizzes <span>{{ quizzes.length }}</span></button>
    </div>
    <div v-if="loadError" class="ui-alert ui-alert-danger">{{ loadError }}</div>
    <template v-else-if="tab === 'assignments'">
      <Toolbar v-model="q" placeholder="Search assignments…"><button v-for="s in ['published','draft','closed']" :key="s" class="pill" :class="{ on: status === s }" @click="status = status === s ? '' : s">{{ s }}</button></Toolbar>
      <DataTable :cols="cols" :rows="filtered" :loading="loading" clickable empty="No homework set yet." @row="open" data-tour="hw.table">
        <template #title="{ row }"><b>{{ row.title }}</b><div class="sub">by {{ row.teacher_name || '—' }} · {{ row.total_marks }} marks</div></template>
        <template #due_date="{ row }">{{ fmtDate(row.due_date) }}<div class="sub" :class="{ late: row.status === 'published' && row.due_date < today() }">{{ relDays(row.due_date) }}</div></template>
        <template #status="{ row }"><span class="ui-badge" :class="tone[row.status]">{{ row.status_display || row.status }}</span></template>
      </DataTable>
    </template>
    <template v-else>
      <Toolbar v-model="q" placeholder="Search quizzes…"><span class="spacer"></span><span class="count">{{ filteredQuizzes.length }} shown</span></Toolbar>
      <DataTable :cols="qCols" :rows="filteredQuizzes" :loading="loading" clickable empty="No online quizzes yet." @row="openQuiz">
        <template #title="{ row }"><b>{{ row.title }}</b><div class="sub">{{ row.max_score }} marks</div></template>
        <template #duration_minutes="{ value }">{{ value }} min</template>
        <template #status="{ row }"><span class="ui-badge" :class="row.is_published ? 'ui-badge-green' : 'ui-badge-grey'">{{ row.is_published ? 'Published' : 'Draft' }}</span></template>
      </DataTable>
    </template>

    <SidePanel :open="panel" :title="cur?.title || ''" :subtitle="cur ? `${cur.class_name} · ${cur.subject_name} · due ${fmtDate(cur.due_date)}` : ''" wide @close="panel = false">
      <template v-if="cur">
        <div class="row-between"><span class="ui-badge" :class="tone[cur.status]">{{ cur.status }}</span><div class="btns"><button v-if="cur.status === 'draft'" class="ui-btn ui-btn-green sm" @click="setStatus('published')">Publish</button><button v-if="cur.status === 'published'" class="ui-btn ui-btn-ghost sm" @click="setStatus('closed')">Close</button></div></div>
        <p class="instr">{{ cur.instructions || 'No instructions.' }}</p>
        <h4 class="sec">Submissions</h4>
        <p v-if="subsLoading" class="ui-hint">Loading…</p>
        <p v-else-if="!subs.length" class="ui-hint">No submissions yet.</p>
        <div v-for="s in subs" :key="s.id" class="subm">
          <div class="subm-h"><b>{{ s.student_name }}</b><span class="ui-badge" :class="s.status === 'graded' ? 'ui-badge-green' : s.status === 'late' ? 'ui-badge-amber' : 'ui-badge-grey'">{{ s.status }}</span></div>
          <p v-if="s.submission_text" class="subm-t">{{ s.submission_text }}</p>
          <p v-if="s.attachment" class="subm-t"><a :href="s.attachment" target="_blank" rel="noopener"><i class="fa-solid fa-paperclip"></i> View submitted file</a></p>
          <div class="subm-g"><input class="ui-input" type="number" v-model="s.marks_awarded" :max="cur.total_marks" min="0" placeholder="Marks" /><span>/ {{ cur.total_marks }}</span><input class="ui-input fb" v-model="s.teacher_feedback" placeholder="Feedback" /><button class="ui-btn ui-btn-primary sm" @click="grade(s)">Save</button></div>
        </div>
      </template>
    </SidePanel>

    <SidePanel :open="addOpen" title="New assignment" @close="addOpen = false">
      <div class="formgrid">
        <div class="ui-field span2"><label class="ui-label">Title <em>*</em></label><input class="ui-input" v-model="form.title" /></div>
        <div class="ui-field"><label class="ui-label">Class <em>*</em></label><div class="ui-select-wrap"><select class="ui-select" v-model="form.school_class"><option value="">Select</option><option v-for="c in classes" :key="c.id" :value="c.id">{{ c.name }}</option></select></div></div>
        <div class="ui-field"><label class="ui-label">Subject <em>*</em></label><div class="ui-select-wrap"><select class="ui-select" v-model="form.subject"><option value="">Select</option><option v-for="s in subjects" :key="s.id" :value="s.id">{{ s.name }}</option></select></div></div>
        <div class="ui-field"><label class="ui-label">Due date <em>*</em></label><input class="ui-input" type="date" v-model="form.due_date" :min="today()" /></div>
        <div class="ui-field"><label class="ui-label">Total marks</label><input class="ui-input" type="number" v-model.number="form.total_marks" /></div>
        <div class="ui-field span2"><label class="ui-label">Instructions</label><textarea class="ui-textarea" rows="4" v-model="form.instructions"></textarea></div>
        <div class="ui-field span2"><label class="ui-label">Resource attachment <span class="ui-opt">optional</span></label><input class="ui-input" type="file" @change="onAttachment" /><p v-if="attachment" class="ui-hint">{{ attachment.name }}</p></div>
        <div class="ui-field span2"><label class="ui-label">Status</label><div class="ui-select-wrap"><select class="ui-select" v-model="form.status"><option value="published">Publish now</option><option value="draft">Save as draft</option></select></div></div>
      </div>
      <template #footer><button class="ui-btn ui-btn-ghost" @click="addOpen = false">Cancel</button><button class="ui-btn ui-btn-primary" :disabled="saving" @click="create"><span v-if="saving" class="ui-spin"></span><template v-else>Create</template></button></template>
    </SidePanel>

    <SidePanel :open="quizOpen" :title="quizForm.id ? 'Edit quiz' : 'New online quiz'" subtitle="Multiple-choice quiz — students answer in the family portal" wide @close="quizOpen = false">
      <div class="formgrid">
        <div class="ui-field span2"><label class="ui-label">Quiz title <em>*</em></label><input class="ui-input" v-model="quizForm.title" placeholder="e.g. Fractions Check-in" /></div>
        <div class="ui-field"><label class="ui-label">Class <em>*</em></label><div class="ui-select-wrap"><select class="ui-select" v-model="quizForm.school_class"><option value="">Select</option><option v-for="c in classes" :key="c.id" :value="String(c.id)">{{ c.name }}</option></select></div></div>
        <div class="ui-field"><label class="ui-label">Subject <em>*</em></label><div class="ui-select-wrap"><select class="ui-select" v-model="quizForm.subject"><option value="">Select</option><option v-for="s in subjects" :key="s.id" :value="String(s.id)">{{ s.name }}</option></select></div></div>
        <div class="ui-field"><label class="ui-label">Duration (minutes)</label><input class="ui-input" type="number" min="1" v-model.number="quizForm.duration_minutes" /></div>
        <label class="ui-check"><input type="checkbox" v-model="quizForm.is_published" /><span class="box"><i class="fa-solid fa-check"></i></span><span class="txt">Published to students</span></label>
        <div class="ui-field span2"><label class="ui-label">Instructions</label><textarea class="ui-textarea" rows="2" v-model="quizForm.instructions" placeholder="Optional instructions"></textarea></div>
        <h4 class="sec span2">Questions ({{ quizForm.questions.length }})</h4>
        <div v-for="(qq, qi) in quizForm.questions" :key="qi" class="quiz-edit span2">
          <div class="q-head"><b>Question {{ qi + 1 }}</b><button type="button" class="ui-btn ui-btn-ghost xs" @click="removeQuestion(qi)"><i class="fa-solid fa-xmark"></i></button></div>
          <input class="ui-input" v-model="qq.question" placeholder="Question text" />
          <div class="opt-grid">
            <label v-for="(o, oi) in qq.options" :key="oi" class="opt"><input type="radio" :name="`ans-${qi}`" :value="oi" v-model.number="qq.answer" /> <input class="ui-input" v-model="qq.options[oi]" :placeholder="`Option ${oi + 1}`" /></label>
          </div>
          <div class="q-meta"><label>Correct answer: <b>{{ qq.options[qq.answer] || '—' }}</b></label><label>Marks <input class="ui-input marks" type="number" min="1" v-model.number="qq.marks" /></label></div>
        </div>
        <button type="button" class="ui-btn ui-btn-ghost sm span2" @click="addQuestion"><i class="fa-solid fa-plus"></i> Add question</button>
      </div>
      <template #footer>
        <button class="ui-btn ui-btn-ghost" @click="quizOpen = false">Cancel</button>
        <button class="ui-btn ui-btn-primary" :disabled="quizSaving" @click="saveQuiz"><span v-if="quizSaving" class="ui-spin"></span><template v-else>{{ quizForm.id ? 'Save quiz' : 'Create quiz' }}</template></button>
      </template>
    </SidePanel>
  </div>
</template>

<style scoped>
.sub { font-size:12.5px; color:var(--nis-muted); } .late { color:var(--nis-danger); font-weight:600; }
.row-between { display:flex; justify-content:space-between; align-items:center; } .btns { display:flex; gap:8px; } .ui-btn.sm { height:36px; padding:0 14px; font-size:13px; }
.instr { margin:14px 0; white-space:pre-wrap; color:var(--nis-ink-2); font-size:14px; line-height:1.55; }
.sec { font-size:11.5px; font-weight:800; letter-spacing:1px; text-transform:uppercase; color:var(--nis-muted); margin:18px 0 10px; }
.subm { border:1px solid var(--nis-line); border-radius:12px; padding:12px 14px; margin-bottom:10px; }
.subm-h { display:flex; justify-content:space-between; align-items:center; margin-bottom:6px; } .subm-t { font-size:13.5px; color:var(--nis-ink-2); margin-bottom:8px; white-space:pre-wrap; }
.subm-g { display:flex; gap:8px; align-items:center; } .subm-g .ui-input { width:80px; height:36px; } .subm-g .fb { flex:1; } .subm-g span { font-size:12.5px; color:var(--nis-muted); }
.formgrid { display:grid; grid-template-columns:1fr 1fr; gap:12px; } .span2 { grid-column:1/-1; }
.mod-tabs { display:flex; flex-wrap:wrap; gap:8px; margin-bottom:14px; }
.mod-tabs button { display:inline-flex; align-items:center; gap:7px; height:38px; padding:0 14px; border-radius:10px; border:1.5px solid var(--nis-line); background:#fff; color:var(--nis-ink-2); font:inherit; font-size:13px; font-weight:700; cursor:pointer; }
.mod-tabs button.on { background:var(--nis-brand); border-color:var(--nis-brand); color:#fff; }
.mod-tabs button span { display:inline-grid; place-items:center; min-width:18px; height:18px; padding:0 5px; border-radius:999px; background:var(--nis-bg); color:var(--nis-muted); font-size:10px; font-weight:800; }
.mod-tabs button.on span { background:rgba(255,255,255,.18); color:#fff; }
.quiz-edit { border:1px solid var(--nis-line); border-radius:12px; padding:12px; display:flex; flex-direction:column; gap:8px; background:var(--nis-surface-2); }
.q-head { display:flex; justify-content:space-between; align-items:center; } .q-head b { font-size:12.5px; color:var(--nis-navy); }
.ui-btn.xs { height:30px; padding:0 9px; font-size:12px; }
.opt-grid { display:grid; grid-template-columns:1fr 1fr; gap:6px; }
.opt { display:flex; align-items:center; gap:6px; } .opt .ui-input { height:34px; font-size:12.5px; }
.q-meta { display:flex; justify-content:space-between; align-items:center; font-size:12px; color:var(--nis-muted); }
.q-meta label { display:flex; align-items:center; gap:6px; } .marks { width:64px; height:32px; text-align:center; }
</style>
