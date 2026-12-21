<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api } from '@/lib/api'
import { useTabQuery } from '@/lib/tabQuery'
import { rows, fmtDate, fmtDateTime, ghs, initials } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'
import { useToast, errMsg } from '@/lib/toast'
import PageHeader from '@/components/app/PageHeader.vue'
import Toolbar from '@/components/app/Toolbar.vue'
import DataTable from '@/components/app/DataTable.vue'
import SidePanel from '@/components/app/SidePanel.vue'
import ExportMenu from '@/components/app/ExportMenu.vue'
import { exportDoc } from '@/lib/download'

const toast = useToast(); const auth = useAuthStore()
const staff = ref<any[]>([]); const leave = ref<any[]>([]); const depts = ref<any[]>([]); const payroll = ref<any[]>([])
const loading = ref(true); const loadError = ref('')
const tab = useTabQuery(['staff', 'leave', 'payroll'] as const, 'staff')
const q = ref(''); const dept = ref('')

async function load() {
  loading.value = true; loadError.value = ''
  try {
    const [s, l, d, p] = await Promise.all([
      api.get('/staff/?page_size=300'), api.get('/leave-requests/?page_size=300'),
      api.get('/departments/'), api.get('/payroll-runs/?page_size=100'),
    ])
    staff.value = rows(s.data); leave.value = rows(l.data); depts.value = rows(d.data); payroll.value = rows(p.data)
  } catch (e: any) {
    loadError.value = e?.response?.status === 403 ? 'HR records are only available to administrators.' : errMsg(e)
  } finally { loading.value = false }
}
onMounted(load)

const filtered = computed(() => {
  const s = q.value.toLowerCase().trim()
  return staff.value.filter(r =>
    (!s || r.full_name?.toLowerCase().includes(s) || r.job_title?.toLowerCase().includes(s) || r.staff_no?.toLowerCase().includes(s)) &&
    (!dept.value || String(r.department) === dept.value))
})
const filteredLeave = computed(() => {
  const s = q.value.toLowerCase().trim()
  return leave.value.filter(l => !s || l.staff_name?.toLowerCase().includes(s) || l.leave_type_display?.toLowerCase().includes(s))
})
const pending = computed(() => leave.value.filter(l => l.status === 'pending'))
const sTone: Record<string, string> = { active: 'ui-badge-green', leave: 'ui-badge-amber', exited: 'ui-badge-grey' }
const lTone: Record<string, string> = { pending: 'ui-badge-amber', approved: 'ui-badge-green', rejected: 'ui-badge-red', cancelled: 'ui-badge-grey' }
const cols = [
  { key: 'full_name', label: 'Staff member', sortable: true }, { key: 'job_title', label: 'Role', sortable: true },
  { key: 'department_name', label: 'Department', width: '160px' }, { key: 'date_joined', label: 'Joined', width: '130px', sortable: true },
  { key: 'status', label: 'Status', width: '110px' },
]
const lcols = [
  { key: 'staff_name', label: 'Staff member', sortable: true }, { key: 'leave_type_display', label: 'Type', width: '130px' },
  { key: 'start_date', label: 'Dates', width: '220px', sortable: true }, { key: 'reason', label: 'Reason' },
  { key: 'status', label: 'Status', width: '160px' },
]
const pcols = [
  { key: 'period', label: 'Payroll period', sortable: true }, { key: 'total_gross', label: 'Gross', width: '126px', align: 'right' as const },
  { key: 'total_ssnit', label: 'SSNIT', width: '108px', align: 'right' as const }, { key: 'total_paye', label: 'PAYE', width: '104px', align: 'right' as const },
  { key: 'total_net', label: 'Net pay', width: '126px', align: 'right' as const }, { key: 'processed_by_name', label: 'Processed by', width: '150px' },
]
const payrollRows = computed(() => payroll.value.map(r => ({
  ...r,
  period: new Date(r.year, r.month - 1, 1).toLocaleDateString('en-GB', { month: 'long', year: 'numeric' }),
})))
const days = (a: string, b: string) => Math.round((new Date(b).getTime() - new Date(a).getTime()) / 86400000) + 1
async function decide(l: any, s: 'approved' | 'rejected') {
  try { await api.patch(`/leave-requests/${l.id}/`, { status: s, decided_at: new Date().toISOString() }); toast.success(`Leave ${s}`); await load() }
  catch (e) { toast.error(errMsg(e)) }
}

const panel = ref(false); const cur = ref<any>(null)
function open(s: any) { cur.value = s; panel.value = true; assignEdit.value = false; loadAssign(s) }

/* add / edit / delete staff */
const ROLES: Record<string, string> = { teacher: 'Teacher', bursar: 'Bursar / Accounts', admin: 'Administrator', head: 'Headmaster / Head', superadmin: 'Super Administrator' }
const customRoles = ref<any[]>([]); const allClasses = ref<any[]>([]); const subjects = ref<any[]>([])
async function loadLookups() {
  if (allClasses.value.length) return
  const [cr, c, sb] = await Promise.allSettled([api.get('/users/custom-roles/'), api.get('/classes/?page_size=300'), api.get('/subjects/?page_size=300')])
  if (cr.status === 'fulfilled') customRoles.value = rows(cr.value.data)
  if (c.status === 'fulfilled') allClasses.value = rows(c.value.data)
  if (sb.status === 'fulfilled') subjects.value = rows(sb.value.data)
}
const formOpen = ref(false); const formSaving = ref(false)
const blankStaff = () => ({ id: 0, full_name: '', email: '', phone: '', role: 'teacher', custom_role: '' as any, job_title: '', department: '' as any, date_joined: '', date_of_birth: '',
  status: 'active', monthly_salary: '', bank_name: '', bank_account: '', ssnit_number: '', tin_number: '', emergency_contact: '', address: '', password: '' })
const sf = reactive<any>(blankStaff())
async function openForm(s?: any) {
  await loadLookups()
  Object.assign(sf, blankStaff(), s ? { ...s, custom_role: s.custom_role || '', department: s.department || '', monthly_salary: s.monthly_salary ?? '', date_joined: s.date_joined || '', date_of_birth: s.date_of_birth || '', password: '' } : {})
  formOpen.value = true
}
async function saveStaff() {
  if (sf.full_name.trim().length < 2) return toast.error('Enter the full name.')
  if (!/^\S+@\S+\.\S+$/.test(sf.email.trim())) return toast.error('Enter a valid email address. It is used to sign in.')
  formSaving.value = true
  try {
    const body: any = { full_name: sf.full_name.trim(), email: sf.email.trim(), phone: sf.phone, role: sf.role, custom_role: sf.custom_role || null, job_title: sf.job_title,
      department: sf.department || null, date_joined: sf.date_joined || null, date_of_birth: sf.date_of_birth || null, status: sf.status,
      monthly_salary: sf.monthly_salary === '' ? null : sf.monthly_salary, bank_name: sf.bank_name, bank_account: sf.bank_account, ssnit_number: sf.ssnit_number,
      tin_number: sf.tin_number, emergency_contact: sf.emergency_contact, address: sf.address }
    if (sf.password) body.password = sf.password
    const { data } = sf.id ? await api.patch(`/staff/${sf.id}/`, body) : await api.post('/staff/', body)
    toast.success(sf.id ? 'Staff record updated' : `${data.full_name} added (${data.staff_no})`)
    formOpen.value = false; await load()
    if (panel.value && cur.value?.id === data.id) cur.value = data
  } catch (e) { toast.error(errMsg(e, 'Could not save the staff record.')) } finally { formSaving.value = false }
}
async function removeStaff() {
  const s = cur.value; if (!s) return
  if (!window.confirm(`Delete the staff record of ${s.full_name}? Their sign-in is switched off and their classes and subjects are unassigned. Staff with payslips cannot be deleted; set them to Exited instead.`)) return
  try { await api.delete(`/staff/${s.id}/`); toast.success('Staff record deleted'); panel.value = false; await load() } catch (e) { toast.error(errMsg(e)) }
}

/* classes & subjects */
const assign = ref<any>({ class_teacher_of: [], loads: [] }); const assignEdit = ref(false); const assignBusy = ref(false)
const draftClasses = ref<number[]>([]); const draftLoads = ref<any[]>([])
async function loadAssign(s: any) {
  assign.value = { class_teacher_of: [], loads: [] }
  try { assign.value = (await api.get(`/staff/${s.id}/assignments/`)).data } catch { /* shown as none */ }
}
async function startAssign() {
  await loadLookups()
  draftClasses.value = [...assign.value.class_teacher_of]
  draftLoads.value = assign.value.loads.map((l: any) => ({ school_class: l.school_class, subject: l.subject, periods_per_week: l.periods_per_week }))
  assignEdit.value = true
}
function toggleClass(id: number) { draftClasses.value = draftClasses.value.includes(id) ? draftClasses.value.filter(x => x !== id) : [...draftClasses.value, id] }
async function saveAssign() {
  if (!cur.value) return
  assignBusy.value = true
  try {
    const loads = draftLoads.value.filter(l => l.school_class && l.subject)
    assign.value = (await api.put(`/staff/${cur.value.id}/assignments/`, { class_teacher_of: draftClasses.value, loads })).data
    assignEdit.value = false; toast.success('Classes and subjects saved'); await load()
  } catch (e) { toast.error(errMsg(e)) } finally { assignBusy.value = false }
}
const className = (id: number) => allClasses.value.find(c => c.id === id)?.name || `Class ${id}`

/* Payroll run */
const runOpen = ref(false); const running = ref(false)
const runForm = reactive({ month: new Date().getMonth() + 1, year: new Date().getFullYear() })
const activeStaff = computed(() => staff.value.filter(s => s.status === 'active'))
const grossTotal = computed(() => activeStaff.value.reduce((a, s) => a + Number(s.monthly_salary || 0), 0))
const alreadyRun = computed(() => payroll.value.some(p => Number(p.month) === Number(runForm.month) && Number(p.year) === Number(runForm.year)))
function openRun() { runOpen.value = true }
async function runPayroll() {
  if (alreadyRun.value) return toast.error('Payroll has already been processed for that month.')
  running.value = true
  try {
    const { data } = await api.post('/payroll-runs/process/', { month: Number(runForm.month), year: Number(runForm.year) })
    toast.success(`${new Date(runForm.year, runForm.month - 1, 1).toLocaleDateString('en-GB', { month: 'long', year: 'numeric' })} payroll processed · ${data.payslips || 0} payslip(s) created.`)
    runOpen.value = false; await load()
  } catch (e) { toast.error(errMsg(e, 'Could not process payroll.')) } finally { running.value = false }
}
/* One payroll run: its payslips, printing and e-mail */
const runPanel = ref(false); const curRun = ref<any>(null); const slips = ref<any[]>([]); const slipsLoading = ref(false)
const pdfBusy = ref(''); const mailBusy = ref(false)
async function openRunDetail(r: any) {
  curRun.value = r; runPanel.value = true; slipsLoading.value = true; slips.value = []
  try { const { data } = await api.get('/payslips/', { params: { run: r.id, page_size: 500 } }); slips.value = rows(data) }
  catch (e) { toast.error(errMsg(e, 'Could not load payslips.')) } finally { slipsLoading.value = false }
}
async function savePdf(url: string, filename: string, key: string, format: string = 'pdf') {
  if (pdfBusy.value) return
  pdfBusy.value = key
  try { await exportDoc(url, format, {}, filename) }
  catch (e) { toast.error(errMsg(e, 'Could not make the payslip.')) } finally { pdfBusy.value = '' }
}
const runFile = (r: any) => `payslips-${r.year}-${String(r.month).padStart(2, '0')}`
async function emailSlips() {
  if (!curRun.value || mailBusy.value) return
  mailBusy.value = true
  try {
    const { data } = await api.post(`/payroll-runs/${curRun.value.id}/payslips/email/`)
    const missed = (data.skipped || []).length
    toast.success(`${data.queued} payslip(s) sent by e-mail.` + (missed ? ` ${missed} staff have no e-mail address: ${data.skipped.join(', ')}.` : ''))
    await openRunDetail(curRun.value)
  } catch (e) { toast.error(errMsg(e, 'Could not send payslips.')) } finally { mailBusy.value = false }
}
const queryPlaceholder = computed(() => tab.value === 'staff' ? 'Search staff…' : tab.value === 'leave' ? 'Search leave requests…' : 'Payroll is listed by month')
</script>

<template>
  <div>
    <PageHeader eyebrow="Staff & HR" :title="tab === 'staff' ? 'Staff' : tab === 'leave' ? 'Leave requests' : 'Payroll'"
      :subtitle="tab === 'leave' && pending.length ? `${pending.length} waiting for a decision` : undefined">
      <button v-if="tab === 'staff'" class="ui-btn ui-btn-primary" @click="openForm()"><i class="fa-solid fa-user-plus"></i> Add staff</button>
      <button v-if="tab === 'payroll'" class="ui-btn ui-btn-primary" @click="openRun"><i class="fa-solid fa-plus"></i> Run payroll</button>
    </PageHeader>

    <div v-if="loadError" class="ui-alert ui-alert-danger">{{ loadError }}</div>
    <template v-else>
      <Toolbar v-if="tab !== 'payroll'" v-model="q" :placeholder="queryPlaceholder">
        <select v-if="tab === 'staff'" class="pill" v-model="dept">
          <option value="">All departments</option>
          <option v-for="d in depts" :key="d.id" :value="String(d.id)">{{ d.name }}</option>
        </select>
        <span class="spacer"></span>
        <span class="count">{{ tab === 'staff' ? filtered.length : filteredLeave.length }} shown</span>
      </Toolbar>

      <template v-if="tab === 'staff'">
        <DataTable :cols="cols" :rows="filtered" :loading="loading" clickable empty="No staff profiles yet." @row="open" data-tour="hr.table">
          <template #full_name="{ row }">
            <div class="who"><span class="av">{{ initials(row.full_name || '?') }}</span><div><b>{{ row.full_name }}</b><div class="sub">{{ row.staff_no }} · {{ row.email }}</div></div></div>
          </template>
          <template #date_joined="{ value }">{{ fmtDate(value) }}</template>
          <template #status="{ row }"><span class="ui-badge" :class="sTone[row.status]">{{ row.status_display || row.status }}</span></template>
        </DataTable>
      </template>

      <template v-else-if="tab === 'leave'">
        <DataTable :cols="lcols" :rows="filteredLeave" :loading="loading" empty="No leave requests.">
          <template #staff_name="{ row }"><b>{{ row.staff_name }}</b></template>
          <template #start_date="{ row }">{{ fmtDate(row.start_date) }} – {{ fmtDate(row.end_date) }}<div class="sub">{{ days(row.start_date, row.end_date) }} day(s)</div></template>
          <template #status="{ row }">
            <div v-if="row.status === 'pending'" class="acts">
              <button class="ok" title="Approve" @click.stop="decide(row, 'approved')"><i class="fa-solid fa-check"></i></button>
              <button class="no" title="Reject" @click.stop="decide(row, 'rejected')"><i class="fa-solid fa-xmark"></i></button>
              <span class="ui-badge ui-badge-amber">Pending</span>
            </div>
            <span v-else class="ui-badge" :class="lTone[row.status]">{{ row.status_display || row.status }}</span>
          </template>
        </DataTable>
      </template>

      <template v-else>
        <div class="pay-summary">
          <div class="ui-card pay-cell"><span>Active staff</span><b>{{ activeStaff.length }}</b><small>of {{ staff.length }} total</small></div>
          <div class="ui-card pay-cell"><span>Monthly gross</span><b class="money">{{ ghs(grossTotal) }}</b><small>Active salary total</small></div>
          <div class="ui-card pay-cell"><span>Payroll runs</span><b>{{ payroll.length }}</b><small>Processed periods</small></div>
        </div>
        <DataTable :cols="pcols" :rows="payrollRows" :loading="loading" clickable empty="No payroll has been processed yet." @row="openRunDetail">
          <template #period="{ row }"><b>{{ row.period }}</b><div class="sub">{{ fmtDateTime(row.processed_at) }} · {{ row.processed_by_name || 'System' }}</div></template>
          <template #total_gross="{ value }"><b>{{ ghs(value) }}</b></template>
          <template #total_ssnit="{ value }">{{ ghs(value) }}</template>
          <template #total_paye="{ value }">{{ ghs(value) }}</template>
          <template #total_net="{ value }"><b class="net">{{ ghs(value) }}</b></template>
          <template #processed_by_name="{ value }">{{ value || '—' }}</template>
        </DataTable>
      </template>
    </template>

    <SidePanel :open="panel" :title="cur?.full_name || ''" :subtitle="cur ? `${cur.job_title} · ${cur.department_name || 'No department'}` : ''" @close="panel = false">
      <template v-if="cur">
        <div class="actbar">
          <button class="ui-btn ui-btn-ghost sm" @click="openForm(cur)"><i class="fa-regular fa-pen-to-square"></i> Edit</button>
          <button class="ui-btn ui-btn-ghost sm danger" @click="removeStaff"><i class="fa-regular fa-trash-can"></i> Delete</button>
        </div>
        <dl class="ui-kv">
          <dt>Sign-in role</dt><dd>{{ cur.role_label || cur.role }}<template v-if="cur.user_active === false"> · sign-in off</template></dd>
          <dt>Staff no.</dt><dd>{{ cur.staff_no }}</dd>
          <dt>Status</dt><dd><span class="ui-badge" :class="sTone[cur.status]">{{ cur.status_display || cur.status }}</span></dd>
          <dt>Email</dt><dd>{{ cur.email }}</dd><dt>Phone</dt><dd>{{ cur.phone || '—' }}</dd>
          <dt>Joined</dt><dd>{{ fmtDate(cur.date_joined) }}</dd><dt>Date of birth</dt><dd>{{ fmtDate(cur.date_of_birth) }}</dd>
          <dt>Emergency contact</dt><dd>{{ cur.emergency_contact || '—' }}</dd><dt>Address</dt><dd>{{ cur.address || '—' }}</dd>
        </dl>
        <h4 class="sec">Classes & subjects <button v-if="!assignEdit" class="link" @click="startAssign">Change</button></h4>
        <template v-if="!assignEdit">
          <p class="ui-hint" v-if="!assign.class_teacher_of.length && !assign.loads.length">Not assigned to any class or subject yet.</p>
          <p v-if="assign.class_teacher_of.length" class="asg"><b>Class teacher of:</b> {{ cur.class_teacher_of?.join(', ') || assign.class_teacher_of.map(className).join(', ') }}</p>
          <div v-for="l in assign.loads" :key="l.id" class="lv">{{ l.subject_name }} · {{ l.class_name }} <span class="sub">({{ l.periods_per_week }} periods a week)</span></div>
        </template>
        <div v-else class="asg-edit">
          <label class="ui-label">Class teacher of</label>
          <div class="chips"><label v-for="c in allClasses" :key="c.id" class="chip" :class="{ on: draftClasses.includes(c.id) }"><input type="checkbox" :checked="draftClasses.includes(c.id)" @change="toggleClass(c.id)" />{{ c.name }}</label></div>
          <label class="ui-label">Subjects taught</label>
          <div v-for="(l, i) in draftLoads" :key="i" class="load-row">
            <select class="ui-select" v-model="l.subject"><option :value="undefined">Subject</option><option v-for="sb in subjects" :key="sb.id" :value="sb.id">{{ sb.name }}</option></select>
            <select class="ui-select" v-model="l.school_class"><option :value="undefined">Class</option><option v-for="c in allClasses" :key="c.id" :value="c.id">{{ c.name }}</option></select>
            <input class="ui-input" type="number" min="1" max="20" v-model.number="l.periods_per_week" title="Periods a week" />
            <button class="x" title="Remove" @click="draftLoads.splice(i, 1)"><i class="fa-solid fa-xmark"></i></button>
          </div>
          <button class="ui-btn ui-btn-ghost sm" @click="draftLoads.push({ subject: undefined, school_class: undefined, periods_per_week: 4 })"><i class="fa-solid fa-plus"></i> Add subject</button>
          <p class="ui-hint">If another teacher already takes that subject in that class, it moves to this teacher.</p>
          <div class="asg-btn"><button class="ui-btn ui-btn-ghost sm" @click="assignEdit = false">Cancel</button><button class="ui-btn ui-btn-primary sm" :disabled="assignBusy" @click="saveAssign">Save</button></div>
        </div>
        <h4 class="sec">Payroll</h4>
        <dl class="ui-kv">
          <dt>Monthly salary</dt><dd>{{ ghs(cur.monthly_salary) }}</dd><dt>Bank</dt><dd>{{ cur.bank_name || '—' }}</dd>
          <dt>Account</dt><dd>{{ cur.bank_account ? '•••• ' + String(cur.bank_account).slice(-4) : '—' }}</dd><dt>SSNIT</dt><dd>{{ cur.ssnit_number || '—' }}</dd>
        </dl>
        <h4 class="sec">Leave history</h4>
        <p v-if="!leave.filter(l => l.staff === cur.id).length" class="ui-hint">No leave taken.</p>
        <div v-for="l in leave.filter(l => l.staff === cur.id)" :key="l.id" class="lv">
          <span class="ui-badge" :class="lTone[l.status]">{{ l.status }}</span> {{ l.leave_type_display }} · {{ fmtDate(l.start_date) }} – {{ fmtDate(l.end_date) }}
        </div>
      </template>
    </SidePanel>

    <SidePanel :open="formOpen" :title="sf.id ? `Edit ${sf.full_name}` : 'Add a staff member'" subtitle="Creates or updates their sign-in account too" @close="formOpen = false">
      <div class="formgrid">
        <div class="ui-field span2"><label class="ui-label">Full name <em>*</em></label><input class="ui-input" v-model="sf.full_name" /></div>
        <div class="ui-field"><label class="ui-label">Email (sign-in) <em>*</em></label><input class="ui-input" type="email" v-model="sf.email" /></div>
        <div class="ui-field"><label class="ui-label">Phone</label><input class="ui-input" v-model="sf.phone" /></div>
        <div class="ui-field"><label class="ui-label">Role</label><div class="ui-select-wrap"><select class="ui-select" v-model="sf.role" :disabled="!!sf.custom_role"><option v-for="(l, k) in ROLES" :key="k" :value="k" :disabled="k === 'superadmin' && !auth.user?.is_super_admin">{{ l }}</option></select></div></div>
        <div class="ui-field"><label class="ui-label">Custom role <span class="ui-opt">optional</span></label><div class="ui-select-wrap"><select class="ui-select" v-model="sf.custom_role"><option value="">None</option><option v-for="r in customRoles" :key="r.id" :value="r.id">{{ r.name }} ({{ r.base_role_label }})</option></select></div></div>
        <div class="ui-field"><label class="ui-label">Job title</label><input class="ui-input" v-model="sf.job_title" placeholder="e.g. JHS Maths teacher" /></div>
        <div class="ui-field"><label class="ui-label">Department</label><div class="ui-select-wrap"><select class="ui-select" v-model="sf.department"><option value="">None</option><option v-for="d in depts" :key="d.id" :value="d.id">{{ d.name }}</option></select></div></div>
        <div class="ui-field"><label class="ui-label">Date joined</label><input class="ui-input" type="date" v-model="sf.date_joined" /></div>
        <div class="ui-field"><label class="ui-label">Date of birth</label><input class="ui-input" type="date" v-model="sf.date_of_birth" /></div>
        <div class="ui-field"><label class="ui-label">Status</label><div class="ui-select-wrap"><select class="ui-select" v-model="sf.status"><option value="active">Active</option><option value="leave">On leave</option><option value="exited">Exited</option></select></div></div>
        <div class="ui-field"><label class="ui-label">Monthly salary (GHS)</label><input class="ui-input" v-model="sf.monthly_salary" inputmode="decimal" /></div>
        <div class="ui-field"><label class="ui-label">Bank</label><input class="ui-input" v-model="sf.bank_name" /></div>
        <div class="ui-field"><label class="ui-label">Account number</label><input class="ui-input" v-model="sf.bank_account" /></div>
        <div class="ui-field"><label class="ui-label">SSNIT number</label><input class="ui-input" v-model="sf.ssnit_number" /></div>
        <div class="ui-field"><label class="ui-label">TIN</label><input class="ui-input" v-model="sf.tin_number" /></div>
        <div class="ui-field span2"><label class="ui-label">Emergency contact</label><input class="ui-input" v-model="sf.emergency_contact" /></div>
        <div class="ui-field span2"><label class="ui-label">Address</label><input class="ui-input" v-model="sf.address" /></div>
        <div class="ui-field span2"><label class="ui-label">{{ sf.id ? 'New password' : 'First password' }} <span class="ui-opt">optional</span></label><input class="ui-input" type="password" v-model="sf.password" autocomplete="new-password" :placeholder="sf.id ? 'Leave blank to keep the current password' : 'Leave blank if they will not sign in yet'" /></div>
      </div>
      <template #footer>
        <button class="ui-btn ui-btn-ghost" @click="formOpen = false">Cancel</button>
        <button class="ui-btn ui-btn-primary" :disabled="formSaving" @click="saveStaff"><span v-if="formSaving" class="ui-spin"></span><template v-else>{{ sf.id ? 'Save changes' : 'Add staff' }}</template></button>
      </template>
    </SidePanel>

    <SidePanel :open="runPanel" :title="curRun ? `Payslips · ${curRun.period}` : ''" subtitle="Print or e-mail payslips for this month" @close="runPanel = false">
      <template v-if="curRun">
        <dl class="ui-kv">
          <dt>Gross</dt><dd>{{ ghs(curRun.total_gross) }}</dd>
          <dt>SSNIT (staff 5.5%)</dt><dd>{{ ghs(curRun.total_ssnit) }}</dd>
          <dt>SSNIT (employer 13%)</dt><dd>{{ ghs(curRun.total_employer_ssnit) }}</dd>
          <dt>PAYE</dt><dd>{{ ghs(curRun.total_paye) }}</dd>
          <dt>Net pay</dt><dd><b>{{ ghs(curRun.total_net) }}</b></dd>
        </dl>
        <h4 class="sec">Payslips</h4>
        <p v-if="slipsLoading" class="ui-hint">Loading payslips…</p>
        <p v-else-if="!slips.length" class="ui-hint">No payslips in this run.</p>
        <div v-for="s in slips" :key="s.id" class="slip">
          <div><b>{{ s.staff_name }}</b><div class="sub">{{ s.staff_no || '—' }} · net {{ ghs(s.net) }}<template v-if="s.emailed_at"> · e-mailed {{ fmtDate(s.emailed_at) }}</template></div></div>
          <ExportMenu look="btn" small label="Payslip" :formats="['pdf', 'docx', 'print']" :disabled="!!pdfBusy && pdfBusy !== 's' + s.id" :busy="pdfBusy === 's' + s.id"
            @pick="f => savePdf(`/payslips/${s.id}/pdf/`, `payslip-${curRun.year}-${String(curRun.month).padStart(2, '0')}-${s.staff_no || s.id}`, 's' + s.id, f)" />
        </div>
      </template>
      <template #footer>
        <button class="ui-btn ui-btn-ghost" :disabled="mailBusy || !slips.length" @click="emailSlips">
          <span v-if="mailBusy" class="ui-spin"></span><template v-else><i class="fa-solid fa-envelope"></i> E-mail to staff</template>
        </button>
        <ExportMenu look="primary" label="All payslips" :formats="['pdf', 'docx', 'print']" :disabled="!slips.length || (!!pdfBusy && pdfBusy !== 'run')" :busy="pdfBusy === 'run'"
          @pick="f => savePdf(`/payroll-runs/${curRun.id}/payslips.pdf/`, runFile(curRun), 'run', f)" />
      </template>
    </SidePanel>

    <SidePanel :open="runOpen" title="Run payroll" subtitle="Process monthly gross for active staff" @close="runOpen = false">
      <div class="run-form">
        <div class="ui-field">
          <label class="ui-label">Month</label>
          <div class="ui-select-wrap">
            <select class="ui-select" v-model.number="runForm.month">
              <option v-for="(m, i) in ['January','February','March','April','May','June','July','August','September','October','November','December']" :key="m" :value="i + 1">{{ m }}</option>
            </select>
          </div>
        </div>
        <div class="ui-field">
          <label class="ui-label">Year</label>
          <input class="ui-input" type="number" v-model.number="runForm.year" min="2020" max="2099" />
        </div>
        <div class="run-total">
          <span>Active staff</span><b>{{ activeStaff.length }}</b>
          <span>Total gross</span><b>{{ ghs(grossTotal) }}</b>
        </div>
        <div v-if="alreadyRun" class="ui-alert ui-alert-warning"><i class="fa-solid fa-triangle-exclamation"></i><span>Payroll for this month has already been processed.</span></div>
        <p class="ui-hint">Gross is calculated from active staff salaries. SSNIT (5.5% from staff, 13% from the school, split into Tier 1 and Tier 2) and Ghana PAYE bands are applied automatically, and a payslip is created for each staff member. Open a month afterwards to print or e-mail the payslips.</p>
      </div>
      <template #footer>
        <button class="ui-btn ui-btn-ghost" @click="runOpen = false">Cancel</button>
        <button class="ui-btn ui-btn-primary" :disabled="running || alreadyRun || !activeStaff.length" @click="runPayroll">
          <span v-if="running" class="ui-spin"></span><template v-else><i class="fa-solid fa-check"></i> Process payroll</template>
        </button>
      </template>
    </SidePanel>
  </div>
</template>

<style scoped>
.actbar { display:flex; gap:8px; margin-bottom:14px; } .ui-btn.sm { height:32px; padding:0 12px; font-size:12.5px; } .ui-btn.danger { color:var(--nis-danger); }
.formgrid { display:grid; grid-template-columns:1fr 1fr; gap:12px; } .span2 { grid-column:1/-1; }
.link { border:0; background:transparent; color:var(--nis-royal); font:inherit; font-size:11.5px; font-weight:700; cursor:pointer; text-transform:none; letter-spacing:0; margin-left:8px; }
.asg { font-size:13.5px; margin-bottom:6px; } .asg-edit { display:flex; flex-direction:column; gap:8px; } .asg-btn { display:flex; justify-content:flex-end; gap:8px; }
.chips { display:flex; flex-wrap:wrap; gap:6px; } .chip { display:inline-flex; gap:6px; align-items:center; padding:4px 10px; border:1px solid var(--nis-line-2); border-radius:999px; font-size:12.5px; cursor:pointer; } .chip.on { background:var(--nis-brand-soft); border-color:var(--nis-royal); }
.load-row { display:grid; grid-template-columns:1.3fr 1fr 70px 30px; gap:6px; } .load-row .ui-select, .load-row .ui-input { height:36px; } .load-row .x { border:0; background:transparent; color:var(--nis-muted); cursor:pointer; }
.slip { display:flex; justify-content:space-between; align-items:center; gap:10px; padding:8px 0; border-bottom:1px solid var(--nis-line-2); }
.seg { display:flex; border:1.5px solid var(--nis-line-2); border-radius:12px; overflow:hidden; background:#fff; }
.seg button { height:40px; padding:0 14px; border:0; background:transparent; font:inherit; font-size:13.5px; font-weight:700; color:var(--nis-muted); cursor:pointer; display:flex; gap:7px; align-items:center; }
.seg button i { font-size:12px; }
.seg button.on { background:var(--nis-brand-soft); color:var(--nis-brand); }
.seg b { background:var(--nis-warning); color:#fff; border-radius:999px; padding:0 7px; font-size:11px; }
.who { display:flex; align-items:center; gap:12px; }
.av { width:36px; height:36px; border-radius:50%; display:grid; place-items:center; font-size:12.5px; font-weight:800; background:var(--nis-brand-soft); color:var(--nis-brand); }
.sub { font-size:12.5px; color:var(--nis-muted); }
.acts { display:flex; gap:6px; align-items:center; }
.acts button { width:30px; height:30px; border-radius:8px; border:0; color:#fff; cursor:pointer; }
.ok { background:var(--nis-green); } .no { background:var(--nis-danger); }
.sec { font-size:11.5px; font-weight:800; letter-spacing:1px; text-transform:uppercase; color:var(--nis-muted); margin:18px 0 10px; }
.lv { font-size:13.5px; padding:6px 0; border-bottom:1px dashed var(--nis-line); }
.pay-summary { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:12px; margin-bottom:14px; }
.pay-cell { padding:12px 16px; display:flex; flex-direction:column; }
.pay-cell span { font-size:10.5px; font-weight:800; text-transform:uppercase; letter-spacing:.6px; color:var(--nis-muted); }
.pay-cell b { font-family:var(--nis-font-display); font-size:22px; color:var(--nis-navy); line-height:1.25; margin-top:2px; }
.pay-cell b.money { font-size:19px; }
.pay-cell small { font-size:11.5px; color:var(--nis-muted); }
.net { color:var(--nis-green) !important; }
.run-form { display:flex; flex-direction:column; gap:14px; }
.run-total { display:grid; grid-template-columns:1fr auto; gap:6px 12px; background:var(--nis-surface-2); border:1px solid var(--nis-line); border-radius:12px; padding:12px 14px; font-size:13.5px; }
.run-total span { color:var(--nis-muted); } .run-total b { color:var(--nis-navy); text-align:right; }
@media (max-width:720px){ .pay-summary { grid-template-columns:1fr; } }
</style>
