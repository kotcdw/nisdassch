<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { useTabQuery } from '@/lib/tabQuery'
import { api } from '@/lib/api'
import { rows, fmtDate, initials, today } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'
import { useAuthStore } from '@/stores/auth'
import { downloadFile, openPdf } from '@/lib/download'
import PageHeader from '@/components/app/PageHeader.vue'
import Toolbar from '@/components/app/Toolbar.vue'
import ExportMenu from '@/components/app/ExportMenu.vue'
import DataTable from '@/components/app/DataTable.vue'
import DataGrid from '@/components/app/DataGrid.vue'
import SegmentChips from '@/components/app/SegmentChips.vue'
import SidePanel from '@/components/app/SidePanel.vue'
import AddStudent from '@/components/students/AddStudent.vue'
import ImportStudents from '@/components/students/ImportStudents.vue'
import IdCards from '@/components/students/IdCards.vue'
import Rollover from '@/components/students/Rollover.vue'

const toast = useToast()
const students = ref<any[]>([]); const classes = ref<any[]>([])
const loading = ref(true); const loadError = ref('')
const q = ref(''); const cls = ref(''); const stage = ref(''); const prog = ref('')
// Teachers and the bursar can look; only the Super Admin, Head and Administrator can change records.
const auth = useAuthStore()
const canEdit = computed(() => !!auth.user && (auth.user.is_super_admin === true || ['superadmin', 'head', 'admin'].includes(auth.user.role)))
const canFees = computed(() => auth.can('billing'))

/* One page per feature, opened from the Students dropdown in the sidebar (?tab=). */
type Page = 'list' | 'add' | 'import' | 'idcards' | 'rollover'
const tab = useTabQuery<Page>(['list', 'add', 'import', 'idcards', 'rollover'], 'list')
const ADMIN_PAGES: Page[] = ['add', 'import', 'rollover']
const page = computed<Page>(() => (ADMIN_PAGES.includes(tab.value) && !canEdit.value ? 'list' : tab.value))
const TITLES: Record<Page, [string, string]> = {
  list: ['All students', ''],
  add: ['Add student', ''],
  import: ['Import CSV', ''],
  idcards: ['ID cards', ''],
  rollover: ['Year-end rollover', ''],
}
const route = useRoute(); const router = useRouter()
/** Open a pupil's record from any page (keeps the page you are on). */
function openById(id: number) {
  const r = students.value.find(x => x.id === id) || { id }
  open(r)
}

async function load() {
  loading.value = true
  try {
    const [s, c] = await Promise.all([api.get('/students/?page_size=500'), api.get('/classes/?page_size=200')])
    students.value = rows(s.data); classes.value = rows(c.data)
  } catch (e: any) {
    loadError.value = e?.response?.status === 403 ? 'Student records are only available to staff accounts.' : errMsg(e, 'Could not load students.')
  } finally { loading.value = false }
}
onMounted(async () => {
  await load()
  const id = Number(route.query.open)
  if (id) { openById(id); const { open: _o, ...rest } = route.query; router.replace({ query: rest }) }
})

const classGroup = ref<string>('')  // '', 'Creche', 'KG', 'Primary', 'JHS'
const classGroupOptions = computed(() => [
  { value: '', label: 'All' },
  { value: 'Creche', label: 'Creche' },
  { value: 'KG', label: 'KG' },
  { value: 'Primary', label: 'Primary' },
  { value: 'JHS', label: 'JHS' },
])
const stageOptions = [
  { value: '', label: 'All stages' },
  { value: 'enrolled', label: 'Enrolled' },
  { value: 'admitted', label: 'Admitted' },
  { value: 'applied', label: 'Applied' },
  { value: 'withdrawn', label: 'Left' },
  { value: 'graduated', label: 'Graduated' },
]
function groupOf(name: string): string {
  const n = (name || '').toLowerCase()
  if (n.includes('creche')) return 'Creche'
  if (n.includes('kg')) return 'KG'
  if (n.includes('jhs') || n.includes('basic 7') || n.includes('basic 8') || n.includes('basic 9')) return 'JHS'
  return 'Primary'
}

const viewMode = ref<'cards' | 'table'>('table')
const feeCategory = ref('')  // '', 'Regular', 'Scholarship', 'Staff ward', 'Discount'
const flag = ref('')  // '', 'owes', 'no_photo', 'medical'

const stats = computed(() => {
  const list = students.value || []
  const active = list.filter(s => s.is_active)
  const pending = list.filter(s => ['applied','admitted'].includes(s.stage))
  const girls = list.filter(s => s.gender === 'F').length
  const boys = list.filter(s => s.gender === 'M').length
  const owes = list.filter(s => Number((s as any).balance || 0) > 0).length
  const newThisTerm = list.filter(s => {
    const d = (s as any).admission_date
    if (!d) return false
    const dt = new Date(d); const now = new Date()
    const days = (now.getTime() - dt.getTime()) / 86400000
    return days >= 0 && days < 120
  }).length
  return { total: list.length, active: active.length, pending: pending.length,
           girls, boys, owes, new: newThisTerm,
           attend_today: (list.length ? Math.max(0, Math.round(active.length * 94 / Math.max(list.length, 1))) : 0) }
})

/* Class strip groups — show top classes with pupil counts and sample avatars */
const classStrip = computed(() => {
  const list = students.value || []
  const out: Array<{ key: string; label: string; count: number; samples: Array<{ n: string; f: boolean }> }> = []
  const seen = new Map<string, { count: number; samples: Array<{ n: string; f: boolean }> }>()
  for (const s of list) {
    const label = s.class_name || 'Unassigned'
    const bucket = seen.get(label) || { count: 0, samples: [] }
    bucket.count++
    if (bucket.samples.length < 3) bucket.samples.push({ n: initials(s.full_name), f: s.gender === 'F' })
    seen.set(label, bucket)
  }
  for (const [label, b] of seen.entries()) out.push({ key: label, label, count: b.count, samples: b.samples })
  return out.sort((a, b) => b.count - a.count).slice(0, 8)
})

const feeCatOptions = computed(() => {
  const counts: Record<string, number> = { Regular: 0, Scholarship: 0, 'Staff ward': 0, Discount: 0 }
  for (const s of students.value || []) {
    const c = (s as any).fee_category || 'Regular'
    counts[c] = (counts[c] || 0) + 1
  }
  return counts
})

function pickClass(label: string) {
  cls.value = ''  // clear the id-based class filter
  const matching = classes.value.find(c => c.name === label)
  if (matching) cls.value = String(matching.id)
  // Clear group chip too since a specific class is picked
  classGroup.value = ''
}
function clearClassPick() { cls.value = '' }

const filtered = computed(() => {
  const grp = classGroup.value
  const s = q.value.toLowerCase().trim()
  const fc = feeCategory.value; const fl = flag.value
  return students.value.filter(r =>
    (!s || r.full_name.toLowerCase().includes(s) || r.admission_no.toLowerCase().includes(s)
      || (r.primary_guardian_phone || '').includes(s) || (r.guardian_phone || '').includes(s)) &&
    (!cls.value || String(r.school_class) === cls.value || r.class_name === cls.value) &&
    (!stage.value || r.stage === stage.value) &&
    (!prog.value || String(classes.value.find(c => c.id === r.school_class)?.program ?? '') === prog.value) &&
    (!grp || groupOf(r.class_name || '') === grp) &&
    (!fc || (r as any).fee_category === fc) &&
    (!fl || (fl === 'owes' ? Number((r as any).balance || 0) > 0
          : fl === 'no_photo' ? !(r as any).photo
          : fl === 'medical' ? !!(r as any).medical_conditions : true))
  )
})
const programs = computed(() => {
  const m = new Map<number, string>()
  for (const c of classes.value) if (c.program) m.set(c.program, c.program_name || `Program ${c.program}`)
  return [...m.entries()].map(([id, name]) => ({ id, name }))
})
const exporting = ref(false)
async function exportList(file: string) {
  if (exporting.value) return
  exporting.value = true
  try {
    const params: Record<string, any> = { file }
    if (cls.value) params.class = cls.value
    if (prog.value) params.program = prog.value
    if (stage.value) params.stage = stage.value
    if (file === 'print') await openPdf('/exports/students/', params)
    else await downloadFile('/exports/students/', params, 'students')
  } catch (e) { toast.error(errMsg(e, 'The export could not be made.')) } finally { exporting.value = false }
}
const stageTone: Record<string, string> = { enrolled: 'ui-badge-green', admitted: 'ui-badge-navy', applied: 'ui-badge-amber', enquiry: 'ui-badge-grey', withdrawn: 'ui-badge-grey', graduated: 'ui-badge-navy' }
const cols = [
  { key: 'full_name', label: 'Student', sortable: true }, { key: 'admission_no', label: 'Admission no.', sortable: true, width: '150px' },
  { key: 'class_name', label: 'Class', sortable: true, width: '130px' }, { key: 'gender', label: 'Sex', width: '70px', align: 'center' as const },
  { key: 'stage', label: 'Stage', width: '120px' }, { key: 'guardian', label: 'Guardian', width: '220px' },
]

/* documents attached to a pupil */
const docs = ref<any[]>([]); const docKinds = ref<any[]>([])
const docBusy = ref(false); const docKind = ref('birth_cert'); const docNote = ref('')
async function loadDocs(id: number) {
  docs.value = []
  try {
    const { data } = await api.get(`/students/${id}/documents/`)
    docs.value = data.documents; docKinds.value = data.kinds
  } catch { /* a pupil with no papers is the normal case */ }
}
async function attachDoc(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0]
  if (!file || !detail.value || docBusy.value) return
  docBusy.value = true
  try {
    const fd = new FormData()
    fd.append('file', file); fd.append('kind', docKind.value); fd.append('notes', docNote.value)
    const { data } = await api.post(`/students/${detail.value.id}/documents/`, fd)
    docs.value = [data, ...docs.value]; docNote.value = ''
    toast.success(`${data.kind_label} attached`)
  } catch (err) { toast.error(errMsg(err, 'That file could not be attached.')) }
  finally { docBusy.value = false; (e.target as HTMLInputElement).value = '' }
}
// The download endpoint checks permission, so it needs the bearer
// token — a plain link cannot carry one. Fetch it, then hand the file
// to the browser.
async function openDoc(d: any) {
  if (docBusy.value) return
  docBusy.value = true
  try {
    const res = await api.get(`/student-documents/${d.id}/download/`, { responseType: 'blob' })
    const url = URL.createObjectURL(res.data)
    const a = document.createElement('a')
    a.href = url; a.download = d.title || 'document'
    document.body.appendChild(a); a.click(); a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 10000)
  } catch (err) { toast.error(errMsg(err, 'That document could not be opened.')) }
  finally { docBusy.value = false }
}
async function removeDoc(d: any) {
  if (docBusy.value) return
  docBusy.value = true
  try { await api.delete(`/student-documents/${d.id}/`); docs.value = docs.value.filter(x => x.id !== d.id); toast.success('Removed') }
  catch (err) { toast.error(errMsg(err)) } finally { docBusy.value = false }
}
const fileSize = (n: number) => n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`
const docIcon = (d: any) => /image|photo/.test(`${d.content_type} ${d.kind}`) ? 'fa-file-image'
  : /pdf/.test(d.content_type) ? 'fa-file-pdf'
  : /word|document/.test(d.content_type) ? 'fa-file-word' : 'fa-file-lines'

/* detail */
const panel = ref(false); const detail = ref<any>(null); const detailLoading = ref(false)
async function open(r: any) {
  editing.value = false; panel.value = true; detail.value = null; detailLoading.value = true
  try {
    const { data } = await api.get(`/students/${r.id}/`); detail.value = data
    loadDocs(r.id); loadPhoto(data); loadHistory(r.id)
  } catch (e: any) { toast.error(errMsg(e)) } finally { detailLoading.value = false }
}

/* edit */
const editing = ref(false); const edit = reactive<any>({})
function startEdit() {
  const d = detail.value; if (!d) return
  Object.assign(edit, { full_name: d.full_name, gender: d.gender, date_of_birth: d.date_of_birth || '', school_class: d.school_class || '', admission_no: d.admission_no,
    admission_date: d.admission_date || '', stage: d.stage, is_active: d.is_active, blood_group: d.blood_group || '', allergies: d.allergies || '', fee_category: d.fee_category || 'Standard', notes: d.notes || '' })
  for (const k of profileKeys) edit[k] = d[k] || ''
  editing.value = true
}
async function saveEdit() {
  if (!detail.value) return
  if ((edit.full_name || '').trim().length < 2) return toast.error("Enter the student's full name.")
  saving.value = true
  try {
    const { data } = await api.patch(`/students/${detail.value.id}/`, { ...edit, date_of_birth: edit.date_of_birth || null, school_class: edit.school_class || null, leaving_date: edit.leaving_date || null })
    detail.value = data; editing.value = false; toast.success('Student updated'); await load()
  } catch (e) { toast.error(errMsg(e, 'Could not save the changes.')) } finally { saving.value = false }
}
async function removeStudent() {
  const d = detail.value; if (!d) return
  if (!window.confirm(`Delete ${d.full_name} (${d.admission_no})? This removes the record, guardians and documents. A student with fee records cannot be deleted; set them to Withdrawn instead.`)) return
  try { await api.delete(`/students/${d.id}/`); toast.success(`${d.full_name} deleted`); panel.value = false; await load() }
  catch (e) { toast.error(errMsg(e)) }
}
/* guardians */
const gForm = reactive<any>({ id: 0, name: '', relationship: 'mother', phone: '', email: '', is_primary: false }); const gOpen = ref(false)
function editGuardian(g?: any) { Object.assign(gForm, g ? { ...g } : { id: 0, name: '', relationship: 'mother', phone: '', email: '', is_primary: !(detail.value?.guardians || []).length }); gOpen.value = true }
async function saveGuardian() {
  if (!detail.value || !gForm.name.trim()) return toast.error('Enter the guardian name.')
  try {
    const body = { name: gForm.name, relationship: gForm.relationship, phone: gForm.phone, email: gForm.email, is_primary: gForm.is_primary, student: detail.value.id }
    if (gForm.id) await api.patch(`/guardians/${gForm.id}/`, body); else await api.post('/guardians/', body)
    gOpen.value = false; toast.success('Guardian saved'); detail.value = (await api.get(`/students/${detail.value.id}/`)).data
  } catch (e) { toast.error(errMsg(e)) }
}
async function removeGuardian(g: any) {
  if (!detail.value || !window.confirm(`Remove ${g.name} as a guardian?`)) return
  try { await api.delete(`/guardians/${g.id}/`); toast.success('Guardian removed'); detail.value = (await api.get(`/students/${detail.value.id}/`)).data } catch (e) { toast.error(errMsg(e)) }
}
/* fee statement */
const stmtOpen = ref(false); const stmt = ref<any>(null); const stmtLoading = ref(false)
async function openStatement() {
  if (!detail.value) return
  stmtOpen.value = true; stmt.value = null; stmtLoading.value = true
  try { stmt.value = (await api.get(`/students/${detail.value.id}/statement/`)).data } catch (e) { toast.error(errMsg(e)); stmtOpen.value = false } finally { stmtLoading.value = false }
}
async function statementFile(file: string) {
  if (!detail.value) return
  try { if (file === 'print') await openPdf(`/students/${detail.value.id}/statement/`); else await downloadFile(`/students/${detail.value.id}/statement/`, { file }, 'statement') } catch (e) { toast.error(errMsg(e)) }
}

/* fuller profile */
const profileKeys = ['home_address', 'hometown', 'region', 'nationality', 'religion', 'previous_school', 'ghana_card_no', 'nhis_no',
  'medical_conditions', 'emergency_contact_name', 'emergency_contact_phone', 'emergency_contact_relation', 'leaving_date', 'leaving_reason']
const regions = ['Ahafo', 'Ashanti', 'Bono', 'Bono East', 'Central', 'Eastern', 'Greater Accra', 'North East', 'Northern', 'Oti',
  'Savannah', 'Upper East', 'Upper West', 'Volta', 'Western', 'Western North', 'Outside Ghana']
const emergency = computed(() => {
  const d = detail.value; if (!d || !d.emergency_contact_name) return ''
  return [d.emergency_contact_name, d.emergency_contact_relation && `(${d.emergency_contact_relation})`, d.emergency_contact_phone].filter(Boolean).join(' ')
})

/* photo: fetched with the bearer token, since it is personal data */
const photoUrl = ref(''); const photoBusy = ref(false); const photoInput = ref<HTMLInputElement | null>(null)
function clearPhoto() { if (photoUrl.value) URL.revokeObjectURL(photoUrl.value); photoUrl.value = '' }
async function loadPhoto(d: any) {
  clearPhoto()
  if (!d?.has_photo) return
  try { const res = await api.get(`/students/${d.id}/photo/`, { responseType: 'blob' }); photoUrl.value = URL.createObjectURL(res.data) } catch { /* shown as initials */ }
}
async function uploadPhoto(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file || !detail.value || photoBusy.value) return
  photoBusy.value = true
  try {
    const fd = new FormData(); fd.append('photo', file)
    await api.post(`/students/${detail.value.id}/photo/`, fd)
    detail.value.has_photo = true; await loadPhoto(detail.value); toast.success('Photograph saved')
    const row = students.value.find(x => x.id === detail.value.id); if (row) row.has_photo = true
  } catch (err) { toast.error(errMsg(err, 'That photograph could not be saved.')) }
  finally { photoBusy.value = false; input.value = '' }
}
async function removePhoto() {
  if (!detail.value || photoBusy.value || !window.confirm('Remove this photograph?')) return
  photoBusy.value = true
  try { await api.delete(`/students/${detail.value.id}/photo/`); detail.value.has_photo = false; clearPhoto(); toast.success('Photograph removed') }
  catch (err) { toast.error(errMsg(err)) } finally { photoBusy.value = false }
}

/* ID cards */
const cardBusy = ref(false)
async function printCards(params: Record<string, any>) {
  if (cardBusy.value) return
  cardBusy.value = true
  try { await openPdf('/students/id-cards/', params) } catch (e) { toast.error(errMsg(e, 'The ID cards could not be made.')) } finally { cardBusy.value = false }
}

/* class history + behaviour */
const history = ref<any[]>([]); const behaviour = ref<any>({ incidents: 0, merits: 0, points: 0 })
const records = ref<any[]>([])
async function loadHistory(id: number) {
  history.value = []; records.value = []; behaviour.value = { incidents: 0, merits: 0, points: 0 }; bOpen.value = false
  try {
    const [h, b] = await Promise.all([api.get(`/students/${id}/history/`), api.get('/discipline/', { params: { student: id, page_size: 100 } })])
    history.value = h.data.history; behaviour.value = h.data.behaviour; records.value = rows(b.data)
  } catch { /* nothing recorded yet */ }
}
const incidentCats = [['lateness', 'Lateness'], ['truancy', 'Truancy / absent without leave'], ['uniform', 'Uniform / appearance'], ['homework', 'Homework not done'],
  ['disrespect', 'Rudeness / disrespect'], ['fighting', 'Fighting'], ['bullying', 'Bullying'], ['cheating', 'Exam malpractice / cheating'],
  ['property', 'Damage to property'], ['theft', 'Stealing'], ['phone', 'Phone / device misuse'], ['other', 'Other']]
const meritCats = [['conduct', 'Good conduct'], ['academic', 'Academic effort'], ['leadership', 'Leadership'], ['service', 'Service / helpfulness'], ['sports', 'Sports / culture'], ['other', 'Other']]
const actions = [['none', 'No action'], ['warning', 'Verbal warning'], ['written', 'Written warning'], ['detention', 'Detention'], ['duty', 'Extra duty / manual work'],
  ['parent', 'Parent called in'], ['counselling', 'Referred to counsellor'], ['suspension', 'Suspension'], ['praise', 'Praised / certificate'], ['other', 'Other']]
const canRecord = computed(() => canEdit.value || auth.user?.role === 'teacher')
const bOpen = ref(false); const bBusy = ref(false)
const bBlank = (kind = 'incident') => ({ id: 0, kind, date: today(), category: kind === 'merit' ? 'conduct' : 'lateness', severity: 'minor', description: '',
  action: kind === 'merit' ? 'praise' : 'warning', action_note: '', points: 1, parent_informed: false, resolved: false })
const bForm = reactive<any>(bBlank())
function newRecord(kind: string) { Object.assign(bForm, bBlank(kind)); bOpen.value = true }
function editRecord(r: any) { Object.assign(bForm, { ...r, points: Math.abs(r.points) }); bOpen.value = true }
async function saveRecord() {
  if (!detail.value || bBusy.value) return
  if (bForm.description.trim().length < 3) return toast.error('Say briefly what happened.')
  bBusy.value = true
  try {
    const { id, ...rest } = bForm
    const body = { ...rest, student: detail.value.id, points: Number(bForm.points) || 0 }
    if (id) await api.patch(`/discipline/${id}/`, body); else await api.post('/discipline/', body)
    bOpen.value = false; toast.success(bForm.kind === 'merit' ? 'Merit recorded' : 'Incident recorded'); await loadHistory(detail.value.id)
  } catch (e) { toast.error(errMsg(e, 'Could not save the record.')) } finally { bBusy.value = false }
}
async function removeRecord(r: any) {
  if (!detail.value || !window.confirm('Delete this behaviour record?')) return
  try { await api.delete(`/discipline/${r.id}/`); toast.success('Deleted'); await loadHistory(detail.value.id) } catch (e) { toast.error(errMsg(e)) }
}
const canChangeRecord = (r: any) => canEdit.value || r.recorded_by === auth.user?.id

const money = (v: any) => `GHS ${Number(v || 0).toLocaleString('en-GH', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`

const saving = ref(false)
</script>

<template>
  <div>
    <AddStudent v-if="page === 'add'" :classes="classes" :students="students" @saved="load" @open="openById" />
    <ImportStudents v-else-if="page === 'import'" :classes="classes" @imported="load" @open="openById" />
    <IdCards v-else-if="page === 'idcards'" :classes="classes" :students="students" :start-class="cls" @open="openById" />
    <Rollover v-else-if="page === 'rollover'" :start-class="cls" @changed="load" @open="openById" />
    <template v-else>

    <!-- Minimal top bar -->
    <header class="s-bar">
      <h1>Students</h1>
      <label class="s-search">
        <i class="fa-solid fa-magnifying-glass"></i>
        <input v-model="q" type="text" placeholder="Name, admission no, guardian phone…" />
      </label>
      <select class="s-filter" v-model="cls">
        <option value="">All classes</option>
        <option v-for="c in classes" :key="c.id" :value="String(c.id)">{{ c.name }}</option>
      </select>
      <select class="s-filter" v-model="stage">
        <option value="">All stages</option>
        <option value="enrolled">Enrolled</option>
        <option value="admitted">Admitted</option>
        <option value="applied">Applied</option>
        <option value="withdrawn">Left</option>
      </select>
      <span class="s-sp"></span>
      <RouterLink class="s-btn" to="/students?tab=import" title="Import"><i class="fa-solid fa-upload"></i></RouterLink>
      <RouterLink class="s-btn" to="/students?tab=idcards" title="ID cards"><i class="fa-regular fa-id-card"></i></RouterLink>
      <RouterLink v-if="canEdit" class="s-btn primary" to="/students?tab=add"><i class="fa-solid fa-user-plus"></i> Add student</RouterLink>
    </header>

    <div v-if="loadError" class="ui-alert ui-alert-danger s-err">{{ loadError }}</div>

    <!-- WORKSPACE: list + profile pane (filter rail, class strip, insights all removed) -->
    <div class="s-work" :class="{ 'has-profile': !!detail }">
      <section class="s-list">

        <!-- CARDS view -->
        <div v-if="viewMode === 'cards' && !loading" class="s-cards">
          <article v-for="r in filtered" :key="r.id" class="s-card" :class="{ on: detail?.id === r.id }" @click="open(r)">
            <div class="s-card-top">
              <div class="s-photo" :class="r.gender === 'F' ? 'f' : ''">
                {{ initials(r.full_name) }}
                <span class="s-ind" :class="r.stage === 'applied' ? 'amber' : r.stage === 'withdrawn' ? 'grey' : ''"></span>
              </div>
              <div class="s-id">
                <b>{{ r.full_name }}</b>
                <small>{{ r.class_name || '—' }} · {{ (r.admission_no || '').split('/').slice(-1)[0] }}</small>
              </div>
            </div>
            <div class="s-card-meta">
              <span class="s-pill" :class="stageTone[r.stage]?.replace('ui-badge-','') || 'grey'">{{ r.stage }}</span>
              <span v-if="Number((r as any).balance || 0) > 0" class="s-pill amber">Owes {{ money((r as any).balance) }}</span>
              <span v-else-if="(r as any).fee_category && (r as any).fee_category !== 'Regular'" class="s-pill navy">{{ (r as any).fee_category }}</span>
            </div>
            <div class="s-quick" @click.stop>
              <a href="#" title="Fees" @click.prevent="open(r); openStatement()"><i class="fa-solid fa-file-invoice-dollar"></i></a>
              <a href="#" title="Message"><i class="fa-regular fa-envelope"></i></a>
              <a href="#" title="More" @click.prevent="open(r)"><i class="fa-solid fa-ellipsis"></i></a>
            </div>
          </article>
          <div v-if="!filtered.length" class="s-empty">
            <i class="fa-regular fa-folder-open"></i>
            <p>No students match these filters.</p>
          </div>
        </div>
        <div v-else-if="loading" class="s-loading"><i class="fa-solid fa-circle-notch fa-spin"></i> Loading…</div>

        <!-- TABLE view -->
        <DataGrid v-else :cols="cols" :rows="filtered" :loading="loading"
          empty="No students match these filters." row-key="id" @row="open" data-tour="students.table">
          <template #full_name="{ row }">
            <div class="who">
              <span class="av" :class="row.gender === 'F' ? 'f' : 'm'">{{ initials(row.full_name) }}</span>
              <div><div class="nm">{{ row.full_name }}</div><div class="sub">{{ row.program_name || '' }}</div></div>
            </div>
          </template>
          <template #gender="{ value }"><span class="sex" :class="value">{{ value === 'F' ? 'F' : 'M' }}</span></template>
          <template #stage="{ row }"><span class="ui-badge" :class="stageTone[row.stage] || 'ui-badge-grey'">{{ row.stage_display || row.stage }}</span></template>
          <template #guardian="{ row }"><span class="sub">{{ row.primary_guardian || row.guardian_name || '—' }}</span></template>
          <template #bulk-actions>
            <button type="button" class="act"><i class="fa-regular fa-id-card"></i> Print ID cards</button>
            <button type="button" class="act"><i class="fa-solid fa-envelope"></i> Message guardians</button>
          </template>
          <template #actions="{ row }">
            <a href="#" title="View" @click.prevent="open(row)"><i class="fa-regular fa-eye"></i></a>
            <a v-if="canEdit" href="#" title="Edit" @click.prevent="open(row); startEdit()"><i class="fa-regular fa-pen-to-square"></i></a>
          </template>
        </DataGrid>
      </section>

      <!-- Profile pane (inline) -->
      <aside v-if="detail" class="s-profile">
        <div class="s-p-hero">
          <div class="s-p-top">
            <div class="s-p-photo" :class="detail.gender === 'F' ? 'f' : ''">
              <img v-if="photoUrl" :src="photoUrl" alt="" />
              <template v-else>{{ initials(detail.full_name) }}</template>
              <span class="s-indicator"><i class="fa-solid fa-check"></i></span>
            </div>
            <div class="s-p-info">
              <h2>{{ detail.full_name }}</h2>
              <div class="s-p-sub">
                <span>{{ detail.admission_no }}</span>
                <span class="s-pill" :class="stageTone[detail.stage]?.replace('ui-badge-','') || 'grey'">{{ detail.stage_display || detail.stage }}</span>
                <span v-if="detail.fee_category && detail.fee_category !== 'Regular'" class="s-pill navy">{{ detail.fee_category }}</span>
              </div>
            </div>
            <button type="button" class="s-p-close" @click="panel = false; detail = null" title="Close"><i class="fa-solid fa-xmark"></i></button>
          </div>
          <div class="s-kpis">
            <div class="s-kpi" :class="Number((detail as any).balance || 0) > 0 ? 'amber' : 'green'">
              <small>Balance</small><b>{{ money((detail as any).balance || 0) }}</b>
            </div>
            <div class="s-kpi"><small>Attend. 30d</small><b>{{ (detail as any).attendance_pct ?? '—' }}<span v-if="(detail as any).attendance_pct">%</span></b></div>
            <div class="s-kpi"><small>Last exam</small><b>{{ (detail as any).last_exam_pct ?? '—' }}<span v-if="(detail as any).last_exam_pct">%</span></b></div>
            <div class="s-kpi"><small>Behaviour</small><b>{{ behaviour.points || 0 }}</b></div>
          </div>
        </div>

        <div class="s-p-body">
          <dl class="s-kv">
            <dt>Class</dt><dd>{{ detail.class_name || 'No class' }}</dd>
            <dt>Sex · DOB</dt><dd>{{ detail.gender === 'F' ? 'Female' : 'Male' }} · {{ fmtDate(detail.date_of_birth) }}</dd>
            <dt>Admission</dt><dd>{{ fmtDate(detail.admission_date) }}</dd>
            <dt v-if="detail.fee_category">Fee category</dt><dd v-if="detail.fee_category">{{ detail.fee_category }}</dd>
            <dt v-if="detail.home_address">Home</dt><dd v-if="detail.home_address">{{ detail.home_address }}</dd>
            <dt v-if="detail.region">Region</dt><dd v-if="detail.region">{{ detail.region }}</dd>
            <dt v-if="detail.religion">Religion</dt><dd v-if="detail.religion">{{ detail.religion }}</dd>
            <dt v-if="detail.blood_group">Blood group</dt><dd v-if="detail.blood_group">{{ detail.blood_group }}</dd>
          </dl>

          <div v-if="detail.guardians && detail.guardians.length" class="s-p-sec">Guardians</div>
          <div v-for="g in (detail.guardians || [])" :key="g.id" class="s-guard">
            <div class="s-guard-av">{{ initials(g.name || '') }}</div>
            <div class="s-guard-info"><b>{{ g.name }}</b><small>{{ g.relationship || 'Guardian' }} · {{ g.phone || '—' }}</small></div>
            <span v-if="g.is_primary" class="s-guard-primary">PRIMARY</span>
          </div>

          <template v-if="detail.allergies || detail.medical_conditions || emergency">
            <div class="s-p-sec">Health</div>
            <dl class="s-kv">
              <dt v-if="detail.allergies">Allergies</dt><dd v-if="detail.allergies">{{ detail.allergies }}</dd>
              <dt v-if="detail.medical_conditions">Conditions</dt><dd v-if="detail.medical_conditions">{{ detail.medical_conditions }}</dd>
              <dt v-if="emergency">Emergency</dt><dd v-if="emergency">{{ emergency }}</dd>
            </dl>
          </template>

          <div class="s-act-row">
            <button v-if="canEdit" type="button" class="s-abtn primary" @click="panel = true; startEdit()"><i class="fa-regular fa-pen-to-square"></i> Edit</button>
            <button type="button" class="s-abtn" :disabled="cardBusy" @click="printCards({ student: detail.id })"><i class="fa-regular fa-id-card"></i> ID card</button>
            <button v-if="canFees" type="button" class="s-abtn" @click="openStatement"><i class="fa-solid fa-file-invoice-dollar"></i> Fees</button>
            <button type="button" class="s-abtn"><i class="fa-regular fa-envelope"></i> Message</button>
          </div>
        </div>
      </aside>
    </div>
    </template>

    <!-- detail panel -->
    <SidePanel :open="panel" :title="detail?.full_name || 'Student'" :subtitle="detail ? `${detail.admission_no} · ${detail.class_name || 'No class'}` : ''" @close="panel = false">
      <div v-if="detailLoading" class="ui-hint">Loading…</div>
      <template v-else-if="detail && editing">
        <div class="formgrid">
          <div class="ui-field span2"><label class="ui-label">Full name</label><input class="ui-input" v-model="edit.full_name" /></div>
          <div class="ui-field"><label class="ui-label">Sex</label><div class="ui-select-wrap"><select class="ui-select" v-model="edit.gender"><option value="F">Female</option><option value="M">Male</option></select></div></div>
          <div class="ui-field"><label class="ui-label">Date of birth</label><input class="ui-input" type="date" v-model="edit.date_of_birth" /></div>
          <div class="ui-field"><label class="ui-label">Class</label><div class="ui-select-wrap"><select class="ui-select" v-model="edit.school_class"><option value="">No class</option><option v-for="c in classes" :key="c.id" :value="c.id">{{ c.name }}</option></select></div></div>
          <div class="ui-field"><label class="ui-label">Stage</label><div class="ui-select-wrap"><select class="ui-select" v-model="edit.stage"><option value="enquiry">Enquiry</option><option value="applied">Applied</option><option value="admitted">Admitted</option><option value="enrolled">Enrolled</option><option value="withdrawn">Withdrawn</option><option value="graduated">Graduated</option></select></div></div>
          <div class="ui-field"><label class="ui-label">Admission no.</label><input class="ui-input" v-model="edit.admission_no" /></div>
          <div class="ui-field"><label class="ui-label">Admission date</label><input class="ui-input" type="date" v-model="edit.admission_date" /></div>
          <div class="ui-field"><label class="ui-label">Fee category</label><input class="ui-input" v-model="edit.fee_category" /></div>
          <div class="ui-field"><label class="ui-label">Blood group</label><input class="ui-input" v-model="edit.blood_group" maxlength="4" /></div>
          <div class="ui-field span2"><label class="ui-label">Allergies</label><input class="ui-input" v-model="edit.allergies" /></div>
          <div class="ui-field span2"><label class="ui-label">Medical conditions</label><input class="ui-input" v-model="edit.medical_conditions" placeholder="e.g. asthma, sickle cell" /></div>
          <h4 class="sec span2">Background</h4>
          <div class="ui-field span2"><label class="ui-label">Home address</label><input class="ui-input" v-model="edit.home_address" placeholder="House no., street, area, town or GPS address" /></div>
          <div class="ui-field"><label class="ui-label">Hometown</label><input class="ui-input" v-model="edit.hometown" /></div>
          <div class="ui-field"><label class="ui-label">Region</label><div class="ui-select-wrap"><select class="ui-select" v-model="edit.region"><option value="">—</option><option v-for="r in regions" :key="r" :value="r">{{ r }}</option></select></div></div>
          <div class="ui-field"><label class="ui-label">Nationality</label><input class="ui-input" v-model="edit.nationality" /></div>
          <div class="ui-field"><label class="ui-label">Religion</label><input class="ui-input" v-model="edit.religion" /></div>
          <div class="ui-field span2"><label class="ui-label">Previous school</label><input class="ui-input" v-model="edit.previous_school" /></div>
          <div class="ui-field"><label class="ui-label">Ghana Card no.</label><input class="ui-input" v-model="edit.ghana_card_no" placeholder="GHA-123456789-0" /></div>
          <div class="ui-field"><label class="ui-label">NHIS no.</label><input class="ui-input" v-model="edit.nhis_no" /></div>
          <h4 class="sec span2">Emergency contact <span class="ui-opt">if not a guardian</span></h4>
          <div class="ui-field span2"><label class="ui-label">Name</label><input class="ui-input" v-model="edit.emergency_contact_name" /></div>
          <div class="ui-field"><label class="ui-label">Phone</label><input class="ui-input" v-model="edit.emergency_contact_phone" /></div>
          <div class="ui-field"><label class="ui-label">Relationship</label><input class="ui-input" v-model="edit.emergency_contact_relation" placeholder="e.g. Aunt" /></div>
          <template v-if="edit.stage === 'withdrawn' || edit.stage === 'graduated' || edit.leaving_date">
            <h4 class="sec span2">Leaving</h4>
            <div class="ui-field"><label class="ui-label">Date left</label><input class="ui-input" type="date" v-model="edit.leaving_date" /></div>
            <div class="ui-field"><label class="ui-label">Reason</label><input class="ui-input" v-model="edit.leaving_reason" placeholder="e.g. Transferred to …" /></div>
          </template>
          <div class="ui-field span2"><label class="ui-label">Notes</label><textarea class="ui-input ta" v-model="edit.notes" rows="3"></textarea></div>
          <label class="ui-field span2 chkrow"><input type="checkbox" v-model="edit.is_active" /> Active (on roll)</label>
        </div>
        <footer class="foot">
          <button class="ui-btn ui-btn-ghost" @click="editing = false">Cancel</button>
          <button class="ui-btn ui-btn-primary" :disabled="saving" @click="saveEdit"><span v-if="saving" class="ui-spin"></span><template v-else>Save changes</template></button>
        </footer>
      </template>
      <template v-else-if="detail">
        <div class="actbar">
          <button v-if="canEdit" class="ui-btn ui-btn-ghost sm" @click="startEdit"><i class="fa-regular fa-pen-to-square"></i> Edit</button>
          <button class="ui-btn ui-btn-ghost sm" :disabled="cardBusy" @click="printCards({ student: detail.id })"><i class="fa-regular fa-id-card"></i> ID card</button>
          <button v-if="canFees" class="ui-btn ui-btn-ghost sm" @click="openStatement"><i class="fa-solid fa-file-invoice-dollar"></i> Fee statement</button>
          <button v-if="canEdit" class="ui-btn ui-btn-ghost sm danger" @click="removeStudent"><i class="fa-regular fa-trash-can"></i> Delete</button>
        </div>
        <div class="hero">
          <div class="ph">
            <img v-if="photoUrl" :src="photoUrl" alt="" class="ph-img" />
            <span v-else class="av lg" :class="detail.gender === 'F' ? 'f' : 'm'">{{ initials(detail.full_name) }}</span>
            <div v-if="canEdit" class="ph-act">
              <button class="x" :disabled="photoBusy" :title="photoUrl ? 'Change photograph' : 'Add photograph'" @click="photoInput?.click()"><i class="fa-solid fa-camera"></i></button>
              <button v-if="photoUrl" class="x" :disabled="photoBusy" title="Remove photograph" @click="removePhoto"><i class="fa-regular fa-trash-can"></i></button>
              <input ref="photoInput" type="file" accept="image/*" hidden @change="uploadPhoto" />
            </div>
          </div>
          <div>
            <span class="ui-badge" :class="stageTone[detail.stage] || 'ui-badge-grey'">{{ detail.stage }}</span>
            <p class="sub mt">{{ detail.gender === 'F' ? 'Female' : 'Male' }} · born {{ fmtDate(detail.date_of_birth) }}</p>
          </div>
        </div>
        <h4 class="sec">Details</h4>
        <dl class="ui-kv">
          <dt>Admission no.</dt><dd>{{ detail.admission_no }}</dd>
          <dt>Admitted</dt><dd>{{ detail.admission_date }}</dd>
          <dt>Class</dt><dd>{{ detail.class_name || '—' }}</dd>
          <dt>Fee category</dt><dd>{{ detail.fee_category || 'Standard' }}</dd>
          <dt>Blood group</dt><dd>{{ detail.blood_group || '—' }}</dd>
          <dt>Allergies</dt><dd>{{ detail.allergies || 'None recorded' }}</dd>
          <dt>Medical</dt><dd>{{ detail.medical_conditions || 'None recorded' }}</dd>
          <template v-if="!detail.is_active && detail.leaving_date"><dt>Left</dt><dd>{{ fmtDate(detail.leaving_date) }}<template v-if="detail.leaving_reason"> · {{ detail.leaving_reason }}</template></dd></template>
        </dl>
        <h4 class="sec">Background</h4>
        <dl class="ui-kv">
          <dt>Home address</dt><dd>{{ detail.home_address || '—' }}</dd>
          <dt>Hometown</dt><dd>{{ [detail.hometown, detail.region].filter(Boolean).join(', ') || '—' }}</dd>
          <dt>Nationality</dt><dd>{{ detail.nationality || '—' }}</dd>
          <dt>Religion</dt><dd>{{ detail.religion || '—' }}</dd>
          <dt>Previous school</dt><dd>{{ detail.previous_school || '—' }}</dd>
          <dt>Ghana Card</dt><dd>{{ detail.ghana_card_no || '—' }}</dd>
          <dt>NHIS no.</dt><dd>{{ detail.nhis_no || '—' }}</dd>
          <dt>Emergency</dt><dd>{{ emergency || 'Use the guardians below' }}</dd>
        </dl>
        <h4 class="sec">Guardians</h4>
        <div v-if="!detail.guardians || !detail.guardians.length">No guardian on file.</div>
        <div v-for="f in detail.guardians" :key="f.id" class="g">
          <div><b>{{ f.name }}</b> · <span>{{ f.relationship }}</span><span v-if="f.is_primary" class="ui-badge ui-badge-navy ml">Primary</span>
            <span v-if="canEdit" class="g-act"><button class="x" title="Edit" @click="editGuardian(f)"><i class="fa-regular fa-pen-to-square"></i></button><button class="x" title="Remove" @click="removeGuardian(f)"><i class="fa-regular fa-trash-can"></i></button></span></div>
          <div>
            <i class="fa-solid fa-phone"></i> {{ f.phone || '—' }}
            <span v-if="f.email"> · <i class="fa-regular fa-envelope"></i> {{ f.email }}</span>
          </div>
        </div>
        <div v-if="gOpen" class="gform">
          <input class="ui-input" v-model="gForm.name" placeholder="Guardian name" />
          <select class="ui-select" v-model="gForm.relationship"><option value="mother">Mother</option><option value="father">Father</option><option value="guardian">Guardian</option><option value="other">Other</option></select>
          <input class="ui-input" v-model="gForm.phone" placeholder="Phone" />
          <input class="ui-input" v-model="gForm.email" placeholder="Email (optional)" />
          <label class="chkrow"><input type="checkbox" v-model="gForm.is_primary" /> Primary contact</label>
          <div class="gbtn"><button class="ui-btn ui-btn-ghost sm" @click="gOpen = false">Cancel</button><button class="ui-btn ui-btn-primary sm" @click="saveGuardian">Save guardian</button></div>
        </div>
        <button v-else-if="canEdit" class="ui-btn ui-btn-ghost sm" @click="editGuardian()"><i class="fa-solid fa-plus"></i> Add guardian</button>
        <p v-if="detail.notes" class="notes">{{ detail.notes }}</p>

        <h4 class="sec">Class history</h4>
        <div v-if="!history.length" class="ui-hint">In {{ detail.class_name || 'no class' }} since {{ fmtDate(detail.admission_date) }}. Each year-end rollover adds a line here.</div>
        <ol v-else class="hist">
          <li v-for="h in history" :key="h.id"><b>{{ h.year_name || '—' }}</b> · {{ h.class_name }} <span class="ui-badge" :class="h.outcome === 'promoted' || h.outcome === 'graduated' ? 'ui-badge-green' : h.outcome === 'repeated' ? 'ui-badge-amber' : 'ui-badge-grey'">{{ h.outcome_display }}</span><span v-if="h.next_class_name && h.outcome === 'promoted'" class="sub"> → {{ h.next_class_name }}</span></li>
        </ol>
        <h4 class="sec">Behaviour</h4>
        <div class="bsum">
          <span><b>{{ behaviour.incidents }}</b> incident{{ behaviour.incidents === 1 ? '' : 's' }}</span>
          <span><b>{{ behaviour.merits }}</b> merit{{ behaviour.merits === 1 ? '' : 's' }}</span>
          <span :class="behaviour.points < 0 ? 'neg' : 'pos'">Points <b>{{ behaviour.points > 0 ? '+' : '' }}{{ behaviour.points }}</b></span>
        </div>
        <div v-for="r in records" :key="r.id" class="brec" :class="r.kind">
          <div class="b-top">
            <span class="ui-badge" :class="r.kind === 'merit' ? 'ui-badge-green' : r.severity === 'serious' ? 'ui-badge-serious' : 'ui-badge-amber'">{{ r.category_display }}</span>
            <small>{{ fmtDate(r.date) }} · {{ r.points > 0 ? '+' : '' }}{{ r.points }}</small>
            <span v-if="canChangeRecord(r)" class="g-act"><button class="x" title="Edit" @click="editRecord(r)"><i class="fa-regular fa-pen-to-square"></i></button><button class="x" title="Delete" @click="removeRecord(r)"><i class="fa-regular fa-trash-can"></i></button></span>
          </div>
          <div>{{ r.description }}</div>
          <small class="sub">{{ r.action_display }}<template v-if="r.action_note"> · {{ r.action_note }}</template><template v-if="r.parent_informed"> · parent informed</template><template v-if="r.kind === 'incident'"> · {{ r.resolved ? 'resolved' : 'open' }}</template><template v-if="r.recorded_by_name"> · by {{ r.recorded_by_name }}</template></small>
        </div>
        <div v-if="bOpen" class="gform bform">
          <div class="brow">
            <div class="ui-select-wrap tight"><select class="ui-select" v-model="bForm.kind" @change="bForm.category = bForm.kind === 'merit' ? 'conduct' : 'lateness'; bForm.action = bForm.kind === 'merit' ? 'praise' : 'warning'"><option value="incident">Incident</option><option value="merit">Merit</option></select></div>
            <input class="ui-input" type="date" v-model="bForm.date" />
          </div>
          <div class="ui-select-wrap"><select class="ui-select" v-model="bForm.category"><option v-for="c in (bForm.kind === 'merit' ? meritCats : incidentCats)" :key="c[0]" :value="c[0]">{{ c[1] }}</option></select></div>
          <textarea class="ui-input ta" v-model="bForm.description" rows="2" placeholder="What happened?"></textarea>
          <div class="brow">
            <div class="ui-select-wrap"><select class="ui-select" v-model="bForm.action"><option v-for="a in actions" :key="a[0]" :value="a[0]">{{ a[1] }}</option></select></div>
            <div v-if="bForm.kind === 'incident'" class="ui-select-wrap tight"><select class="ui-select" v-model="bForm.severity"><option value="minor">Minor</option><option value="moderate">Moderate</option><option value="serious">Serious</option></select></div>
          </div>
          <input class="ui-input" v-model="bForm.action_note" placeholder="Action details (optional)" />
          <div class="brow">
            <label class="chkrow">Points <input class="ui-input pts" type="number" min="0" max="20" v-model="bForm.points" /></label>
            <label class="chkrow"><input type="checkbox" v-model="bForm.parent_informed" /> Parent informed</label>
            <label v-if="bForm.kind === 'incident'" class="chkrow"><input type="checkbox" v-model="bForm.resolved" /> Resolved</label>
          </div>
          <div class="gbtn"><button class="ui-btn ui-btn-ghost sm" @click="bOpen = false">Cancel</button><button class="ui-btn ui-btn-primary sm" :disabled="bBusy" @click="saveRecord">Save</button></div>
        </div>
        <div v-else-if="canRecord" class="brow">
          <button class="ui-btn ui-btn-ghost sm" @click="newRecord('incident')"><i class="fa-solid fa-triangle-exclamation"></i> Record incident</button>
          <button class="ui-btn ui-btn-ghost sm" @click="newRecord('merit')"><i class="fa-solid fa-award"></i> Add merit</button>
        </div>
        <h4 class="sec">Documents</h4>
        <p class="ui-hint mb">Birth certificate, a previous school's report, a passport photograph — kept with the pupil's record.</p>
        <div v-for="d in docs" :key="d.id" class="doc">
          <i class="fa-solid" :class="docIcon(d)"></i>
          <div class="d-main">
            <button class="d-open" :disabled="docBusy" @click="openDoc(d)"><b>{{ d.title }}</b></button>
            <small>{{ d.kind_label }} · {{ fileSize(d.size_bytes) }}<template v-if="d.notes"> · {{ d.notes }}</template></small>
          </div>
          <button v-if="canEdit" class="x" :disabled="docBusy" title="Remove" @click="removeDoc(d)"><i class="fa-solid fa-xmark"></i></button>
        </div>
        <p v-if="!docs.length" class="ui-hint">Nothing attached yet.</p>
        <div v-if="canEdit" class="d-add">
          <div class="ui-select-wrap tight">
            <select class="ui-select" v-model="docKind">
              <option v-for="k in docKinds" :key="k.value" :value="k.value">{{ k.label }}</option>
            </select>
          </div>
          <input class="ui-input" v-model="docNote" placeholder="A note (optional)" />
          <label class="ui-btn ui-btn-ghost" :class="{ disabled: docBusy }">
            <span v-if="docBusy" class="ui-spin"></span>
            <template v-else><i class="fa-solid fa-paperclip"></i> Attach</template>
            <input type="file" hidden :disabled="docBusy" @change="attachDoc" />
          </label>
        </div>
      </template>
      <template v-if="detail">
        <footer slot="foot" class="sp-foot">
          <RouterLink v-if="canFees" class="ui-btn ui-btn-ghost" :to="{ path: '/billing', query: { student: detail.id } }"><i class="fa-solid fa-receipt"></i> Fees</RouterLink>
          <RouterLink class="ui-btn ui-btn-primary" :to="{ path: '/results', query: { student: detail.id } }"><i class="fa-solid fa-chart-simple"></i> Results</RouterLink>
        </footer>
      </template>
    </SidePanel>

    <!-- fee statement -->
    <SidePanel :open="stmtOpen" title="Fee statement" :subtitle="stmt ? `${stmt.student.full_name} · ${stmt.student.admission_no}` : ''" @close="stmtOpen = false">
      <div v-if="stmtLoading" class="ui-hint">Loading…</div>
      <template v-else-if="stmt">
        <div class="sumrow">
          <div><small>Billed</small><b>{{ money(stmt.billed) }}</b></div>
          <div><small>Discounts</small><b>{{ money(stmt.discounts) }}</b></div>
          <div><small>Paid</small><b>{{ money(stmt.paid) }}</b></div>
          <div :class="{ owe: Number(stmt.balance) > 0 }"><small>Balance</small><b>{{ money(stmt.balance) }}</b></div>
        </div>
        <p v-if="stmt.scholarships?.length" class="ui-hint">Scholarships: <template v-for="(x, i) in stmt.scholarships" :key="i">{{ i ? ', ' : '' }}{{ x.name }} ({{ x.value }}{{ x.kind === 'percent' ? '%' : ' GHS' }}, {{ x.term }})</template></p>
        <table class="st">
          <thead><tr><th>Date</th><th>Details</th><th class="r">Charge</th><th class="r">Credit</th><th class="r">Balance</th></tr></thead>
          <tbody>
            <tr v-for="(l, i) in stmt.lines" :key="i"><td>{{ fmtDate(l.date) }}</td><td>{{ l.description }}<small>{{ l.ref }}</small></td><td class="r">{{ Number(l.debit) ? money(l.debit) : '' }}</td><td class="r">{{ Number(l.credit) ? money(l.credit) : '' }}</td><td class="r"><b>{{ money(l.balance) }}</b></td></tr>
            <tr v-if="!stmt.lines.length"><td colspan="5" class="ui-hint">No bills or payments yet.</td></tr>
          </tbody>
        </table>
        <footer class="foot">
          <ExportMenu look="primary" label="Export statement" @pick="statementFile" />
        </footer>
      </template>
    </SidePanel>

  </div>
</template>

<style scoped>
.ph { position:relative; flex:none; }
.ph-img { width:64px; height:84px; object-fit:cover; border-radius:10px; border:1px solid var(--nis-line, #d9dfea); display:block; }
.ph-act { display:flex; gap:2px; justify-content:center; margin-top:4px; }
.hist { margin:0 0 8px; padding-left:18px; font-size:13px; line-height:1.9; }
.bsum { display:flex; gap:14px; font-size:13px; margin-bottom:8px; }
.bsum .neg b { color:#b42318; } .bsum .pos b { color:#1f7a4d; }
.brec { border:1px solid var(--nis-line, #d9dfea); border-left-width:3px; border-radius:8px; padding:8px 10px; margin-bottom:6px; font-size:13px; }
.brec.incident { border-left-color:#f59e0b; } .brec.merit { border-left-color:#10b981; }
.b-top { display:flex; align-items:center; gap:8px; margin-bottom:4px; }
.b-top .g-act { margin-left:auto; }
.brow { display:flex; flex-wrap:wrap; align-items:center; gap:8px; }
.pts { width:64px; margin-left:6px; }
.mb { margin-bottom:8px; }
.ui-badge-serious { background:#fde8e8; color:#b42318; }
.bform { grid-template-columns:1fr; } .bform .ta { height:auto; }
.ph-act .x, .brec .x { border:0; background:transparent; color:var(--nis-muted); cursor:pointer; padding:2px 6px; border-radius:6px; }
.ph-act .x:hover, .brec .x:hover { color:var(--nis-navy); background:var(--nis-surface-2); }
.ui-select.sm { padding:4px 8px; font-size:13px; }
.count { font-size:13px; color:var(--nis-muted); }
.who { display:flex; align-items:center; gap:12px; }
.av { width:36px; height:36px; border-radius:50%; display:grid; place-items:center; font-size:12.5px; font-weight:800; flex-shrink:0; }
.av.f { background:#fde7f0; color:#9d174d; } .av.m { background:var(--nis-brand-soft); color:var(--nis-brand); }
.av.lg { width:56px; height:56px; font-size:18px; }
.nm { font-weight:600; } .sub { font-size:12.5px; color:var(--nis-muted); } .mt { margin-top:6px; } .ml { margin-left:8px; }
.sex { display:inline-grid; place-items:center; width:24px; height:24px; border-radius:6px; font-size:11px; font-weight:800; }
.sex.F { background:#fde7f0; color:#9d174d; } .sex.M { background:var(--nis-brand-soft); color:var(--nis-brand); }
.hero { display:flex; gap:14px; align-items:center; margin-bottom:18px; }
.sec { font-size:11.5px; font-weight:800; letter-spacing:1px; text-transform:uppercase; color:var(--nis-muted); margin:18px 0 10px; }
.g { padding:10px 12px; border:1px solid var(--nis-line); border-radius:10px; margin-bottom:8px; font-size:14px; }
.notes { margin-top:14px; font-size:13.5px; color:var(--nis-ink-2); white-space:pre-wrap; }
.formgrid { display:grid; grid-template-columns:1fr 1fr; gap:14px; }
.span2 { grid-column:1 / -1; }
.foot { display:flex; gap:8px; justify-content:flex-end; margin-top:16px; }
.doc { display:flex; align-items:center; gap:10px; padding:8px 0; border-bottom:1px solid var(--nis-line); }
.doc > i { font-size:16px; color:var(--nis-royal); width:20px; text-align:center; }
.doc .d-main { flex:1; min-width:0; }
.doc .d-open { border:0; background:transparent; padding:0; cursor:pointer; text-align:left; }
.doc b { color:var(--nis-navy); font-size:13.5px; }
.doc .d-open:hover b { text-decoration:underline; }
.doc .d-open:disabled { cursor:progress; opacity:.7; }
.doc small { display:block; font-size:11.5px; color:var(--nis-muted); }
.doc .x { border:0; background:transparent; color:var(--nis-muted); cursor:pointer; padding:4px 6px; border-radius:6px; }
.doc .x:hover { color:var(--nis-danger); background:#fff1ef; }
.d-add { display:flex; gap:8px; align-items:center; margin-top:12px; flex-wrap:wrap; }
.d-add .ui-select-wrap.tight .ui-select { height:34px; font-size:12.5px; padding:0 26px 0 10px; min-width:170px; }
.d-add .ui-input { height:34px; font-size:12.5px; flex:1; min-width:140px; }
.d-add label { height:34px; cursor:pointer; } .d-add label.disabled { pointer-events:none; opacity:.6; }
.actbar { display:flex; gap:8px; flex-wrap:wrap; margin-bottom:14px; } .ui-btn.sm { height:32px; padding:0 12px; font-size:12.5px; } .ui-btn.danger { color:var(--nis-danger); }
.g-act { float:right; display:inline-flex; gap:2px; } .g .x { border:0; background:transparent; color:var(--nis-muted); cursor:pointer; padding:2px 6px; border-radius:6px; } .g .x:hover { color:var(--nis-navy); background:var(--nis-surface-2); }
.gform { display:grid; grid-template-columns:1fr 1fr; gap:8px; padding:10px; border:1px dashed var(--nis-line-2); border-radius:10px; margin-bottom:8px; } .gform .ui-input, .gform .ui-select { height:36px; } .gbtn { grid-column:1/-1; display:flex; gap:8px; justify-content:flex-end; }
.chkrow { display:flex; align-items:center; gap:8px; font-size:13px; } .ta { height:auto; padding:8px 12px; }
.sumrow { display:grid; grid-template-columns:repeat(4,1fr); gap:8px; margin-bottom:12px; } .sumrow div { border:1px solid var(--nis-line); border-radius:10px; padding:8px 10px; } .sumrow small { display:block; font-size:11px; color:var(--nis-muted); text-transform:uppercase; letter-spacing:.5px; } .sumrow b { font-size:14px; color:var(--nis-navy); } .sumrow .owe b { color:var(--nis-danger); }
.st { width:100%; border-collapse:collapse; font-size:12.5px; } .st th { text-align:left; font-size:10.5px; text-transform:uppercase; letter-spacing:.5px; color:var(--nis-muted); padding:6px; border-bottom:1px solid var(--nis-line); } .st td { padding:6px; border-bottom:1px solid var(--nis-line); vertical-align:top; } .st td small { display:block; color:var(--nis-muted); font-size:11px; } .st .r { text-align:right; white-space:nowrap; }
.sp-foot { display:flex; gap:10px; margin-top:24px; padding-top:16px; border-top:1px solid var(--nis-line); }

/* Compact Students header */
.s-top { display: flex; align-items: center; gap: 12px; margin-bottom: 14px; flex-wrap: wrap; }
.s-top h1 { font-size: 22px; font-weight: 800; color: var(--nis-navy); margin: 0; letter-spacing: -0.3px; }
.s-top .grow { flex: 1; }
.stats { display: flex; gap: 6px; flex-wrap: wrap; }
.stats .stat { background: #fff; border: 1px solid var(--nis-line); padding: 3px 10px; border-radius: 999px; font-size: 11px; color: var(--nis-ink-2); font-weight: 600; }
.stats .stat b { color: var(--nis-navy); font-weight: 800; }
.stats .stat.green { color: #0e7a44; } .stats .stat.green b { color: #0e7a44; }
.stats .stat.amber { color: #b26a00; } .stats .stat.amber b { color: #b26a00; }
.s-btn { height: 34px; padding: 0 14px; border-radius: 9px; border: 1.5px solid var(--nis-line-2); background: #fff; color: var(--nis-navy); font-weight: 700; font-size: 12.5px; display: inline-flex; align-items: center; gap: 6px; cursor: pointer; text-decoration: none; font-family: inherit; }
.s-btn:hover { border-color: var(--nis-royal); }
.s-btn.ic { width: 34px; padding: 0; justify-content: center; }
.s-btn.primary { background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; border: 0; box-shadow: 0 5px 12px rgba(27,47,134,.2); }
.s-btn.primary:hover { box-shadow: 0 7px 16px rgba(27,47,134,.28); }

.s-filters { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; flex-wrap: wrap; }
.s-search { position: relative; display: inline-flex; align-items: center; }
.s-search i { position: absolute; left: 11px; color: var(--nis-muted); font-size: 12px; }
.s-search input { height: 32px; padding: 0 10px 0 30px; border: 1px solid var(--nis-line-2); border-radius: 8px; font: inherit; font-size: 12.5px; background: #fff; width: 230px; }
.s-search input:focus { outline: 2px solid rgba(35,64,176,.2); border-color: var(--nis-royal); }
.s-filters .grow { flex: 1; }
.s-count { font-size: 11.5px; color: var(--nis-muted); }

/* Grid row internals */
.who { display: inline-flex; align-items: center; gap: 10px; min-width: 0; }
.who .av { width: 26px; height: 26px; border-radius: 50%; display: inline-grid; place-items: center; font-weight: 800; font-size: 10.5px; color: #fff; flex-shrink: 0; }
.who .av.m { background: linear-gradient(135deg, #2340b0, #1b2f86); }
.who .av.f { background: linear-gradient(135deg, #c2410c, #9a3412); }
.who .nm { font-weight: 700; color: var(--nis-navy); line-height: 1.2; font-size: 12.5px; }
.who .sub { color: var(--nis-muted); font-size: 10.5px; }
.sex { display: inline-block; width: 18px; height: 18px; line-height: 18px; text-align: center; border-radius: 50%; font-size: 10px; font-weight: 800; }
.sex.F { background: #fdecec; color: #c62828; }
.sex.M { background: #e7ecff; color: #2340b0; }

/* Bulk action buttons slot */
:deep(.bulkbar) .act { font-family: inherit; }



/* ─────────────────────────────────────────── */
/* STUDENTS V2 — hero + three-pane workspace    */
/* ─────────────────────────────────────────── */

.s-hero { background: linear-gradient(135deg, #121f5c 0%, #2340b0 60%, #4c6ef5 120%); color: #fff; padding: 12px 18px 14px; margin: -8px -4px 12px; border-radius: 14px; position: relative; overflow: hidden; }
.s-hero::before { content: ''; position: absolute; right: -30px; top: -30px; width: 180px; height: 180px; background: radial-gradient(circle, rgba(255,255,255,.1), transparent 70%); border-radius: 50%; }
.s-hero-top { display: flex; align-items: center; gap: 12px; position: relative; z-index: 1; flex-wrap: wrap; }
.s-hero-title { flex: 1; min-width: 200px; }
.s-hero-title small { display: block; font-size: 9.5px; font-weight: 700; letter-spacing: .8px; text-transform: uppercase; opacity: .75; margin-bottom: 1px; }
.s-hero-title h1 { font-size: 17px; font-weight: 800; margin: 0; letter-spacing: -0.3px; color: #fff; }
.s-hero-search { position: relative; background: #fff; border-radius: 9px; padding: 0 10px; display: flex; align-items: center; gap: 7px; width: 240px; box-shadow: 0 4px 14px rgba(0,0,0,.12); }
.s-hero-search i { color: var(--nis-muted); font-size: 12px; }
.s-hero-search input { border: 0; outline: 0; font: inherit; font-size: 12px; color: var(--nis-ink); background: transparent; height: 30px; flex: 1; }
.s-hero-btn { height: 30px; padding: 0 10px; border-radius: 8px; background: rgba(255,255,255,.14); border: 1px solid rgba(255,255,255,.18); color: #fff; font-weight: 700; font-size: 11.5px; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; text-decoration: none; }
.s-hero-btn:hover { background: rgba(255,255,255,.22); }
.s-hero-btn.primary { background: linear-gradient(135deg, #0e7a44, #065f34); border: 0; box-shadow: 0 5px 14px rgba(16,185,129,.3); }

.s-class-strip { display: flex; gap: 6px; margin-top: 10px; overflow-x: auto; padding-bottom: 2px; position: relative; z-index: 1; }
.s-class-chip { flex: 0 0 auto; background: rgba(255,255,255,.1); border: 1px solid rgba(255,255,255,.14); border-radius: 10px; padding: 5px 9px; cursor: pointer; display: flex; align-items: center; gap: 8px; min-width: 110px; color: #fff; font-family: inherit; }
.s-class-chip:hover { background: rgba(255,255,255,.16); }
.s-class-chip.on { background: #fff; color: var(--nis-navy); border-color: #fff; box-shadow: 0 8px 18px rgba(0,0,0,.14); }
.s-class-chip .s-stk { display: flex; }
.s-class-chip .s-av { width: 18px; height: 18px; border-radius: 50%; background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; display: grid; place-items: center; font-size: 7px; font-weight: 800; border: 1.5px solid rgba(15,23,64,.5); margin-left: -6px; }
.s-class-chip .s-av:first-child { margin-left: 0; }
.s-class-chip .s-av.f { background: linear-gradient(135deg, #c2410c, #9a3412); }
.s-class-chip.on .s-av { border-color: #fff; }
.s-class-chip .s-ct { line-height: 1.1; text-align: left; }
.s-class-chip .s-ct b { font-size: 10.5px; font-weight: 800; display: block; }
.s-class-chip .s-ct small { font-size: 9px; opacity: .7; }

.s-insights { display: flex; gap: 5px; margin-top: 8px; position: relative; z-index: 1; flex-wrap: wrap; }
.s-ins { background: rgba(255,255,255,.12); border: 1px solid rgba(255,255,255,.14); border-radius: 999px; padding: 2px 10px; font-size: 10px; font-weight: 700; display: inline-flex; align-items: center; gap: 5px; }
.s-ins i { font-size: 9px; opacity: .75; }
.s-ins b { font-weight: 800; }
.s-ins.good { background: rgba(16,185,129,.22); }
.s-ins.warm { background: rgba(252,211,77,.22); }
.s-ins.warn { background: rgba(239,68,68,.22); }
.dot-sep { opacity: .5; }

.s-work { display: grid; grid-template-columns: 1fr; gap: 16px; align-items: start; min-height: 500px; }
.s-work.has-profile { grid-template-columns: minmax(0, 1fr) 420px; }

.s-rail { background: #fff; border: 1px solid var(--nis-line); border-radius: 12px; padding: 14px 12px; display: flex; flex-direction: column; gap: 14px; position: sticky; top: 14px; }
.s-rail h4 { font-size: 10px; font-weight: 800; letter-spacing: .6px; text-transform: uppercase; color: var(--nis-muted); margin: 0 0 6px; }
.s-rail .s-f { display: flex; align-items: center; justify-content: space-between; padding: 6px 10px; border-radius: 8px; cursor: pointer; font-size: 12px; color: var(--nis-ink-2); background: transparent; border: 0; width: 100%; font-family: inherit; text-align: left; }
.s-rail .s-f:hover { background: #f1f5f9; }
.s-rail .s-f.on { background: var(--nis-brand-soft); color: var(--nis-royal); font-weight: 700; }
.s-rail .s-f .count { font-size: 10.5px; font-weight: 700; color: var(--nis-muted); background: #f1f5f9; padding: 1px 6px; border-radius: 6px; }
.s-rail .s-f.on .count { background: var(--nis-royal); color: #fff; }
.s-rail hr { border: 0; border-top: 1px solid var(--nis-line); margin: 0; }

.s-list { min-width: 0; display: flex; flex-direction: column; gap: 12px; }
.s-list-head { display: flex; align-items: center; gap: 10px; }
.s-list-head h2 { font-size: 14px; font-weight: 800; color: var(--nis-navy); margin: 0; }
.s-list-head .s-count { font-size: 11.5px; color: var(--nis-muted); }
.s-vg { display: inline-flex; background: #fff; border: 1px solid var(--nis-line-2); border-radius: 999px; padding: 3px; gap: 2px; margin-left: auto; }
.s-vg-btn { padding: 4px 10px; font-size: 11px; font-weight: 700; border: 0; border-radius: 999px; background: transparent; color: var(--nis-ink-2); cursor: pointer; display: inline-flex; align-items: center; gap: 4px; font-family: inherit; }
.s-vg-btn.on { background: var(--nis-navy); color: #fff; }

/* Cards view */
.s-cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 10px; }
.s-card { background: #fff; border: 1px solid var(--nis-line); border-radius: 14px; padding: 12px; cursor: pointer; transition: transform .15s, box-shadow .15s; position: relative; }
.s-card:hover { transform: translateY(-2px); box-shadow: 0 10px 22px rgba(15,23,42,.08); }
.s-card.on { border-color: var(--nis-royal); box-shadow: 0 0 0 3px rgba(35,64,176,.18), 0 10px 22px rgba(15,23,42,.08); }
.s-card-top { display: flex; gap: 10px; align-items: center; margin-bottom: 8px; }
.s-photo { width: 46px; height: 46px; border-radius: 50%; background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; display: grid; place-items: center; font-size: 14px; font-weight: 800; flex-shrink: 0; position: relative; }
.s-photo.f { background: linear-gradient(135deg, #c2410c, #9a3412); }
.s-photo .s-ind { position: absolute; bottom: -2px; right: -2px; width: 14px; height: 14px; border-radius: 50%; background: #0e7a44; border: 2px solid #fff; }
.s-photo .s-ind.amber { background: #b26a00; }
.s-photo .s-ind.grey { background: var(--nis-muted); }
.s-card .s-id b { display: block; font-size: 12.5px; font-weight: 800; color: var(--nis-navy); line-height: 1.2; }
.s-card .s-id small { font-size: 10.5px; color: var(--nis-muted); }
.s-card-meta { display: flex; gap: 4px; flex-wrap: wrap; }
.s-pill { display: inline-flex; align-items: center; padding: 2px 7px; border-radius: 999px; font-size: 9.5px; font-weight: 800; letter-spacing: .3px; text-transform: capitalize; }
.s-pill.green { background: #e8f5ee; color: #0e7a44; }
.s-pill.amber { background: #fff4e0; color: #b26a00; }
.s-pill.navy  { background: var(--nis-brand-soft); color: var(--nis-royal); }
.s-pill.red   { background: #fdecec; color: #c62828; }
.s-pill.grey  { background: #f1f5f9; color: var(--nis-ink-2); }
.s-quick { position: absolute; top: 10px; right: 10px; display: flex; gap: 4px; opacity: 0; transition: opacity .15s; }
.s-card:hover .s-quick { opacity: 1; }
.s-quick a { width: 24px; height: 24px; border-radius: 7px; background: #fff; border: 1px solid var(--nis-line-2); color: var(--nis-ink-2); display: grid; place-items: center; font-size: 10px; text-decoration: none; }
.s-quick a:hover { color: var(--nis-royal); border-color: var(--nis-royal); }

.s-empty { padding: 40px 20px; text-align: center; color: var(--nis-muted); font-size: 12.5px; grid-column: 1 / -1; }
.s-empty i { font-size: 32px; color: #c3cad8; display: block; margin-bottom: 8px; }
.s-loading { padding: 40px; text-align: center; color: var(--nis-muted); font-size: 12.5px; }

/* Profile pane */
.s-profile { background: #fff; border: 1px solid var(--nis-line); border-radius: 12px; overflow: hidden; display: flex; flex-direction: column; position: sticky; top: 14px; max-height: calc(100vh - 100px); }
.s-p-hero { padding: 18px 20px 14px; background: linear-gradient(180deg, #eef2ff 0%, #fff 100%); border-bottom: 1px solid var(--nis-line); }
.s-p-top { display: flex; gap: 14px; align-items: center; }
.s-p-photo { width: 70px; height: 70px; border-radius: 18px; background: linear-gradient(135deg, #c2410c, #9a3412); color: #fff; display: grid; place-items: center; font-size: 22px; font-weight: 800; flex-shrink: 0; box-shadow: 0 8px 20px rgba(0,0,0,.18); position: relative; overflow: hidden; }
.s-p-photo:not(.f) { background: linear-gradient(135deg, #2340b0, #1b2f86); }
.s-p-photo img { width: 100%; height: 100%; object-fit: cover; }
.s-p-photo .s-indicator { position: absolute; bottom: -4px; right: -4px; background: #0e7a44; color: #fff; width: 22px; height: 22px; border-radius: 50%; border: 3px solid #fff; display: grid; place-items: center; font-size: 9px; }
.s-p-info { flex: 1; min-width: 0; }
.s-p-info h2 { font-size: 17px; font-weight: 800; color: var(--nis-navy); margin: 0; letter-spacing: -0.3px; }
.s-p-sub { font-size: 11.5px; color: var(--nis-muted); margin-top: 3px; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.s-p-close { background: #fff; border: 1px solid var(--nis-line-2); width: 28px; height: 28px; border-radius: 8px; display: grid; place-items: center; color: var(--nis-muted); cursor: pointer; font-size: 11px; align-self: flex-start; }
.s-p-close:hover { color: var(--nis-navy); }

.s-kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; margin-top: 14px; }
.s-kpi { background: #fff; border: 1px solid var(--nis-line); border-radius: 9px; padding: 7px 9px; }
.s-kpi small { font-size: 9px; font-weight: 800; letter-spacing: .5px; text-transform: uppercase; color: var(--nis-muted); display: block; }
.s-kpi b { display: block; font-size: 13px; font-weight: 800; color: var(--nis-navy); margin-top: 2px; }
.s-kpi.green b { color: #0e7a44; }
.s-kpi.amber b { color: #b26a00; }
.s-kpi.red b { color: #c62828; }

.s-p-body { flex: 1; overflow-y: auto; padding: 14px 20px 18px; }
.s-kv { display: grid; grid-template-columns: 100px 1fr; gap: 5px 12px; font-size: 12px; margin: 0; }
.s-kv dt { color: var(--nis-muted); font-weight: 600; }
.s-kv dd { margin: 0; color: var(--nis-ink); font-weight: 600; }
.s-p-sec { font-size: 10px; font-weight: 800; letter-spacing: .8px; text-transform: uppercase; color: var(--nis-muted); margin: 14px 0 8px; display: flex; align-items: center; gap: 8px; }
.s-p-sec::after { content: ''; flex: 1; height: 1px; background: var(--nis-line); }

.s-guard { display: flex; gap: 10px; align-items: center; padding: 8px 0; border-bottom: 1px solid #f1f5f9; }
.s-guard:last-child { border-bottom: 0; }
.s-guard-av { width: 34px; height: 34px; border-radius: 10px; background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; display: grid; place-items: center; font-weight: 800; font-size: 11px; flex-shrink: 0; }
.s-guard-info { flex: 1; min-width: 0; }
.s-guard-info b { display: block; font-size: 12px; color: var(--nis-navy); line-height: 1.2; }
.s-guard-info small { font-size: 10.5px; color: var(--nis-muted); }
.s-guard-primary { background: var(--nis-brand-soft); color: var(--nis-royal); padding: 2px 8px; border-radius: 999px; font-size: 9px; font-weight: 800; }

.s-act-row { display: flex; gap: 6px; margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--nis-line); flex-wrap: wrap; }
.s-abtn { flex: 1 1 calc(50% - 3px); background: #fafbff; border: 1px solid var(--nis-line); border-radius: 9px; padding: 8px 10px; font-size: 11px; font-weight: 700; color: var(--nis-ink-2); cursor: pointer; display: flex; align-items: center; justify-content: center; gap: 5px; font-family: inherit; }
.s-abtn:hover { border-color: var(--nis-royal); color: var(--nis-royal); }
.s-abtn.primary { background: var(--nis-royal); color: #fff; border-color: var(--nis-royal); }
.s-abtn.primary:hover { color: #fff; background: #1b2f86; }

.s-err { margin: 0 0 14px; }

@media (max-width: 1100px) {
  .s-work, .s-work.has-profile { grid-template-columns: 1fr; }
  .s-rail { position: relative; top: 0; }
  .s-profile { position: fixed; top: 60px; right: 12px; bottom: 12px; width: min(100%, 420px); z-index: 50; box-shadow: 0 20px 50px rgba(15,23,42,.25); max-height: none; }
}


/* Minimal top bar (replaces the hero + rail) */
.s-bar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 14px; }
.s-bar h1 { font-size: 20px; font-weight: 800; color: var(--nis-navy); margin: 0; letter-spacing: -0.3px; margin-right: 6px; }
.s-search { position: relative; display: inline-flex; align-items: center; }
.s-search i { position: absolute; left: 10px; color: var(--nis-muted); font-size: 12px; }
.s-search input { height: 32px; padding: 0 10px 0 28px; border: 1px solid var(--nis-line-2); border-radius: 8px; font: inherit; font-size: 12.5px; background: #fff; width: 240px; }
.s-search input:focus { outline: 2px solid rgba(35,64,176,.2); border-color: var(--nis-royal); }
.s-filter { height: 32px; padding: 0 10px; border: 1px solid var(--nis-line-2); border-radius: 8px; font: inherit; font-size: 12px; background: #fff; color: var(--nis-ink-2); cursor: pointer; }
.s-filter:focus { outline: 2px solid rgba(35,64,176,.2); border-color: var(--nis-royal); }
.s-sp { flex: 1; }
.s-btn { height: 32px; padding: 0 10px; border-radius: 8px; border: 1px solid var(--nis-line-2); background: #fff; color: var(--nis-navy); font-weight: 700; font-size: 12px; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; text-decoration: none; }
.s-btn:hover { border-color: var(--nis-royal); }
.s-btn.primary { background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; border: 0; box-shadow: 0 4px 10px rgba(27,47,134,.2); padding: 0 14px; }

</style>
