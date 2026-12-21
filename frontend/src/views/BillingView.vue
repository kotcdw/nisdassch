<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useTabQuery } from '@/lib/tabQuery'
import { api } from '@/lib/api'
import { rows, ghs, fmtDate, fmtDateTime, relDays, termLabel } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'
import { downloadFile, openPdf, exportDoc } from '@/lib/download'
import PageHeader from '@/components/app/PageHeader.vue'
import Toolbar from '@/components/app/Toolbar.vue'
import ExportMenu from '@/components/app/ExportMenu.vue'
import DataTable from '@/components/app/DataTable.vue'
import SidePanel from '@/components/app/SidePanel.vue'
import BillingTools from '@/components/finance/BillingTools.vue'
import SiblingTools from '@/components/finance/SiblingTools.vue'

const toast = useToast(); const route = useRoute()
type BTab = 'invoices' | 'debtors' | 'collections' | 'plans' | 'late_fees' | 'optional' | 'siblings'
const BTABS: { id: BTab; label: string; icon: string }[] = [
  { id: 'invoices', label: 'Invoices', icon: 'fa-file-invoice' },
  { id: 'debtors', label: 'Debtors', icon: 'fa-user-clock' },
  { id: 'collections', label: 'Collections & receipts', icon: 'fa-cash-register' },
  { id: 'plans', label: 'Instalment plans', icon: 'fa-calendar-days' },
  { id: 'late_fees', label: 'Late fees', icon: 'fa-hourglass-end' },
  { id: 'optional', label: 'Optional fees', icon: 'fa-bus' },
  { id: 'siblings', label: 'Sibling discount', icon: 'fa-people-roof' },
]
const btab = useTabQuery<BTab>(BTABS.map(t => t.id), 'invoices')
const summary = ref<any>(null); const invoices = ref<any[]>([]); const loading = ref(true); const loadError = ref('')
const q = ref('')
const status = ref<string>(typeof route.query.status === 'string' ? route.query.status : '')
const studentFilter = ref<string>(typeof route.query.student === 'string' ? route.query.student : '')

const STATUS_ORDER = ['overdue', 'partial', 'issued', 'paid', 'draft', 'cancelled']
const STATUS_LABELS: Record<string, string> = { overdue: 'Overdue', partial: 'Partially paid', issued: 'Issued', paid: 'Paid', draft: 'Draft', cancelled: 'Cancelled' }
const METHOD_LABELS: Record<string, string> = { momo: 'Mobile money', cash: 'Cash', bank: 'Bank transfer', cheque: 'Cheque', card: 'Card' }
const METHOD_COLORS: Record<string, string> = { momo: '#1b2f86', cash: '#1f7a4d', bank: '#2340b0', cheque: '#e07b00', card: '#6d28d9' }
const statusLabel = (s?: string) => STATUS_LABELS[s || ''] || s || '—'
const methodLabel = (m?: string) => METHOD_LABELS[m || ''] || m || '—'
const shortMoney = (v: number | string) => {
  const n = Number(v || 0)
  if (n >= 1e6) return `${(n / 1e6).toFixed(1)}m`
  if (n >= 1000) return `${(n / 1000).toFixed(n >= 100000 ? 0 : 1)}k`
  return `${Math.round(n)}`
}

async function load() {
  loading.value = true; loadError.value = ''
  try {
    const [s, i] = await Promise.all([api.get('/billing/summary/'), api.get('/invoices/?page_size=500')])
    summary.value = s.data; invoices.value = rows(i.data)
  } catch (e: any) {
    loadError.value = e?.response?.status === 403 ? 'Billing is only available to the bursar and administrators.' : errMsg(e, 'Could not load billing.')
  } finally { loading.value = false }
}
function onKeydown(e: KeyboardEvent) { if (e.key === 'Escape' && receipt.value) receipt.value = null }
onMounted(() => { load(); if (btab.value === 'debtors') openDebtors(); window.addEventListener('keydown', onKeydown) })
watch(btab, t => { if (t === 'debtors') openDebtors() })
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))

const filtered = computed(() => {
  const s = q.value.toLowerCase().trim()
  return invoices.value.filter(r => (!s || r.number?.toLowerCase().includes(s) || r.student_name?.toLowerCase().includes(s) || r.student_admission?.toLowerCase().includes(s))
    && (!status.value || r.status === status.value) && (!studentFilter.value || String(r.student) === studentFilter.value))
})
const tone: Record<string, string> = { paid: 'ui-badge-green', partial: 'ui-badge-amber', overdue: 'ui-badge-red', issued: 'ui-badge-navy', draft: 'ui-badge-grey', cancelled: 'ui-badge-grey' }
const cols = [
  { key: 'number', label: 'Invoice', width: '116px', sortable: true }, { key: 'student_name', label: 'Student', sortable: true },
  { key: 'due_date', label: 'Due', width: '116px', sortable: true },
  { key: 'total_amount', label: 'Total', align: 'right' as const, width: '128px', sortable: true }, { key: 'balance', label: 'Balance', align: 'right' as const, width: '128px', sortable: true },
  { key: 'status', label: 'Status', width: '104px' },
]
const statusFilters = computed(() => {
  const counts: Record<string, number> = {}
  for (const r of invoices.value) if (r.status) counts[r.status] = (counts[r.status] || 0) + 1
  return STATUS_ORDER.filter(k => counts[k] || status.value === k).map(k => ({ key: k, label: statusLabel(k), count: counts[k] || 0 }))
})
const hasFilters = computed(() => !!(q.value.trim() || status.value || studentFilter.value))
function clearFilters() { q.value = ''; status.value = ''; studentFilter.value = '' }
const studentFilterName = computed(() => {
  if (!studentFilter.value) return ''
  const hit = invoices.value.find(r => String(r.student) === studentFilter.value)
  return hit?.student_name || `Student #${studentFilter.value}`
})

type Tone = 'navy' | 'green' | 'amber' | 'red' | 'grey'
const collectPct = computed(() => Math.min(100, Math.max(0, Number(summary.value?.collection_rate || 0))))
const scopeLabel = computed(() => summary.value?.term ? `${summary.value.term.name} · ${summary.value.term.year}` : 'All terms')

const monthlySeries = computed(() => {
  const byLabel: Record<string, number> = {}
  for (const m of summary.value?.monthly || []) byLabel[m.month] = Number(m.total || 0)
  const out: { label: string; short: string; total: number }[] = []
  const now = new Date()
  for (let i = 5; i >= 0; i--) {
    const d = new Date(now.getFullYear(), now.getMonth() - i, 1)
    const label = d.toLocaleDateString('en-GB', { month: 'short', year: 'numeric' })
    out.push({ label, short: d.toLocaleDateString('en-GB', { month: 'short' }), total: byLabel[label] || 0 })
  }
  return out
})
const maxMonth = computed(() => Math.max(1, ...monthlySeries.value.map(m => m.total)))
const monthlyTotal = computed(() => monthlySeries.value.reduce((a, m) => a + m.total, 0))

const methodRows = computed(() => {
  const d = summary.value?.by_method_30d || {}
  const total = Object.values(d).reduce((a: number, v: any) => a + Number(v || 0), 0)
  return Object.entries(d).map(([key, value]: [string, any]) => ({
    key, label: methodLabel(key), amount: Number(value || 0), pct: total ? Math.round(Number(value || 0) * 100 / total) : 0,
  })).sort((a, b) => b.amount - a.amount)
})
const methodTotal = computed(() => methodRows.value.reduce((a, m) => a + m.amount, 0))
/* detail + payment */
const panel = ref(false); const inv = ref<any>(null)
const pay = reactive({ amount: '', method: 'momo', reference: '', saving: false, toCredit: false })
const canPay = computed(() => !!inv.value && Number(inv.value.balance) > 0 && inv.value.status !== 'cancelled')
const payBalance = computed(() => Number(inv.value?.balance || 0))
const payHint = computed(() => {
  const raw = pay.amount.trim(); if (!raw) return ''
  const n = Number(raw)
  if (!Number.isFinite(n) || n <= 0) return 'Enter an amount greater than zero.'
  if (n > payBalance.value + 0.005 && !pay.toCredit) return `Amount exceeds the outstanding balance of ${ghs(payBalance.value)}. Tick "keep the extra as credit" to accept it.`
  return ''
})
const payInvalid = computed(() => {
  const raw = pay.amount.trim(); if (!raw) return true
  const n = Number(raw)
  return !Number.isFinite(n) || n <= 0 || (n > payBalance.value + 0.005 && !pay.toCredit)
})
const payExcess = computed(() => Math.max(0, Number(pay.amount || 0) - payBalance.value))
const paidPct = (r: any) => {
  const total = Number(r?.total_amount || 0); const paid = Number(r?.amount_paid || 0)
  return total > 0 ? Math.min(100, Math.round(paid * 100 / total)) : 0
}
function setFullAmount() { pay.amount = payBalance.value.toFixed(2) }
function open(r: any) { inv.value = r; pay.amount = Number(r.balance || 0).toFixed(2); pay.method = 'momo'; pay.reference = ''; pay.toCredit = false; momoOpen.value = false; refund.id = 0; cancelForm.open = false; panel.value = true; refreshInvoice() }
async function recordPayment() {
  if (payInvalid.value || pay.saving) return
  pay.saving = true
  try {
    const { data } = await api.post(`/invoices/${inv.value.id}/pay/`, { amount: pay.amount, method: pay.method, reference: pay.reference, excess_to_credit: pay.toCredit })
    toast.success(`Payment of ${ghs(pay.amount)} recorded · receipt ${data.receipt_no || ''}${Number(data.credit_added) > 0 ? ` · ${ghs(data.credit_added)} kept as credit` : ''}`)
    panel.value = false; await load()
  } catch (e) { toast.error(errMsg(e, 'Could not record the payment.')) } finally { pay.saving = false }
}

/* edit / delete a payment */
const payEdit = reactive<any>({ id: 0, amount: '', method: 'cash', reference: '', paid_at: '', busy: false })
function startPayEdit(p: any) { Object.assign(payEdit, { id: p.id, amount: Number(p.amount).toFixed(2), method: p.method, reference: p.reference || '', paid_at: (p.paid_at || '').slice(0, 10), busy: false }) }
async function refreshInvoice() { if (!inv.value) return; try { inv.value = (await api.get(`/invoices/${inv.value.id}/`)).data } catch { /* keep the old copy */ } }
async function savePayEdit() {
  const n = Number(payEdit.amount)
  if (!(n > 0)) return toast.error('Enter an amount above zero.')
  payEdit.busy = true
  try {
    const body: any = { amount: n.toFixed(2), method: payEdit.method, reference: payEdit.reference }
    if (payEdit.paid_at) body.paid_at = `${payEdit.paid_at}T12:00:00`
    await api.patch(`/payments/${payEdit.id}/`, body)
    toast.success('Payment updated'); payEdit.id = 0; await refreshInvoice(); await load()
  } catch (e) { toast.error(errMsg(e, 'Could not update the payment.')) } finally { payEdit.busy = false }
}
async function deletePayment(p: any) {
  if (!window.confirm(`Delete the ${methodLabel(p.method)} payment of ${ghs(p.amount)}? The invoice balance will go up by that amount. The change is kept in the audit log.`)) return
  try { await api.delete(`/payments/${p.id}/`); toast.success('Payment deleted'); await refreshInvoice(); await load() } catch (e) { toast.error(errMsg(e)) }
}

/* refunds, receipts, cancel, credit */
const refund = reactive<any>({ id: 0, max: 0, amount: '', method: 'cash', reference: '', reason: '', busy: false })
function startRefund(p: any) { Object.assign(refund, { id: p.id, max: Number(p.amount) - Number(p.refunded || 0), amount: '', method: p.method === 'credit' ? 'cash' : p.method, reference: '', reason: '', busy: false }) }
async function saveRefund() {
  const n = Number(refund.amount)
  if (!(n > 0) || n > refund.max + 0.005) return toast.error(`Enter an amount between 0 and ${ghs(refund.max)}.`)
  if (!refund.reason.trim()) return toast.error('Give a reason for the refund.')
  refund.busy = true
  try {
    await api.post(`/payments/${refund.id}/refund/`, { amount: n.toFixed(2), method: refund.method, reference: refund.reference, reason: refund.reason })
    toast.success(refund.method === 'credit' ? 'Refund kept as student credit' : 'Refund recorded'); refund.id = 0; await refreshInvoice(); await load()
  } catch (e) { toast.error(errMsg(e)) } finally { refund.busy = false }
}
async function paymentReceipt(p: any, f: string = 'print') {
  try { await exportDoc(`/payments/${p.id}/receipt/`, f, {}, `receipt-${p.receipt_no || p.id}`) } catch (e) { toast.error(errMsg(e, 'Could not open the receipt.')) }
}
const cancelForm = reactive({ open: false, reason: '', busy: false })
async function cancelInvoice() {
  if (!cancelForm.reason.trim()) return toast.error('Give a reason for cancelling.')
  cancelForm.busy = true
  try { await api.post(`/invoices/${inv.value.id}/cancel/`, { reason: cancelForm.reason }); toast.success('Bill cancelled'); cancelForm.open = false; await refreshInvoice(); await load() }
  catch (e) { toast.error(errMsg(e)) } finally { cancelForm.busy = false }
}
const creditBusy = ref(false)
async function useCredit() {
  creditBusy.value = true
  try { const { data } = await api.post(`/invoices/${inv.value.id}/apply-credit/`); toast.success(`${ghs(data.used)} of credit used`); await refreshInvoice(); await load() }
  catch (e) { toast.error(errMsg(e)) } finally { creditBusy.value = false }
}
const deposit = reactive({ open: false, amount: '', method: 'cash', reference: '', note: '', busy: false })
async function saveDeposit() {
  if (!(Number(deposit.amount) > 0)) return toast.error('Enter an amount above zero.')
  deposit.busy = true
  try {
    const { data } = await api.post(`/students/${stmtStudent.value}/credit/`, { kind: 'deposit', amount: deposit.amount, method: deposit.method, reference: deposit.reference, note: deposit.note })
    toast.success(`Advance payment recorded · receipt ${data.entry.receipt_no}${Number(data.used_on_bills) > 0 ? ` · ${ghs(data.used_on_bills)} used on open bills` : ''}`)
    Object.assign(deposit, { open: false, amount: '', reference: '', note: '' }); await openStatement(stmtStudent.value); await load()
  } catch (e) { toast.error(errMsg(e)) } finally { deposit.busy = false }
}
const AGE = [['not_due', 'Not yet due'], ['d0_30', '0–30 days'], ['d31_60', '31–60 days'], ['d61_90', '61–90 days'], ['d90_plus', 'Over 90 days']]

/* debtors list */
const debt = ref<any>(null); const debtBusy = ref(false); const debtClass = ref(''); const debtClasses = ref<any[]>([])
async function openDebtors() {
  if (!debtClasses.value.length) { try { debtClasses.value = rows((await api.get('/classes/?page_size=200')).data) } catch { /* filter stays empty */ } }
  await loadDebtors()
}
async function loadDebtors() {
  debtBusy.value = true
  try { debt.value = (await api.get('/billing/debtors/', { params: debtClass.value ? { class: debtClass.value } : {} })).data } catch (e) { toast.error(errMsg(e)) } finally { debtBusy.value = false }
}
async function debtorsFile(file: string, ageing = false) {
  const params: any = debtClass.value ? { class: debtClass.value } : {}
  if (ageing) params.ageing = 1
  try { if (file === 'print') await openPdf('/billing/debtors/', params); else await downloadFile('/billing/debtors/', { ...params, file }, ageing ? 'debtors-ageing' : 'debtors') } catch (e) { toast.error(errMsg(e)) }
}

/* student account history */
const stmtOpen = ref(false); const stmt = ref<any>(null); const stmtBusy = ref(false); const stmtStudent = ref(0)
async function openStatement(studentId: number) {
  stmtStudent.value = studentId; stmtOpen.value = true; stmt.value = null; stmtBusy.value = true
  try { stmt.value = (await api.get(`/students/${studentId}/statement/`)).data } catch (e) { toast.error(errMsg(e)); stmtOpen.value = false } finally { stmtBusy.value = false }
}
async function statementFile(file: string) {
  try { if (file === 'print') await openPdf(`/students/${stmtStudent.value}/statement/`); else await downloadFile(`/students/${stmtStudent.value}/statement/`, { file }, 'statement') } catch (e) { toast.error(errMsg(e)) }
}

/* bulk billing */
const bulkBusy = ref(false)
async function bulkBill() {
  if (bulkBusy.value) return
  bulkBusy.value = true
  try {
    const { data } = await api.post('/billing/bulk/', {})
    toast.success(`Bulk billing: ${data.created} invoice(s) created · ${data.skipped} already billed`)
    await load()
  } catch (e) { toast.error(errMsg(e, 'Bulk billing failed.')) } finally { bulkBusy.value = false }
}

/* parent MoMo self-pay */
const momoOpen = ref(false); const momoForm = reactive({ phone: '', provider: 'mtn' }); const momoBusy = ref(false)
const momoPhoneValid = computed(() => { const d = momoForm.phone.replace(/\D/g, ''); return d.length >= 9 && d.length <= 13 })
function toggleMomo() {
  if (!momoOpen.value) { momoForm.phone = ''; momoForm.provider = 'mtn' }
  momoOpen.value = !momoOpen.value
}
async function requestMomo() {
  if (momoBusy.value || !momoPhoneValid.value) return
  momoBusy.value = true
  try {
    const { data } = await api.post('/billing/momo/', { invoice: inv.value.id, phone: momoForm.phone, provider: momoForm.provider })
    toast.success(`MoMo collection requested · ${data.hubtel_ref}`)
    momoOpen.value = false
  } catch (e) { toast.error(errMsg(e, 'Could not request the MoMo collection.')) } finally { momoBusy.value = false }
}

/* receipt */
const receipt = ref<any>(null); const receiptBusy = ref(false)
async function openReceipt(r: any) {
  if (!r || receiptBusy.value) return
  receiptBusy.value = true
  try { const { data } = await api.get(`/invoices/${r.id}/receipt/`); receipt.value = data }
  catch (e) { toast.error(errMsg(e, 'Could not load the receipt.')) } finally { receiptBusy.value = false }
}
const pdfBusy = ref(''); const emailBusy = ref(false); const remindersBusy = ref(false)
async function downloadPdf(r: any, kind: 'invoice' | 'receipt', f: string = 'pdf') {
  if (!r || pdfBusy.value) return
  pdfBusy.value = kind
  try {
    await exportDoc(`/invoices/${r.id}/pdf/`, f, { kind }, `${kind}-${r.number}`)
    if (f !== 'print') toast.success(`${kind === 'receipt' ? 'Receipt' : 'Invoice'} ${f === 'docx' ? 'Word file' : 'PDF'} downloaded.`)
  } catch (e) { toast.error(errMsg(e, 'Could not make the document.')) } finally { pdfBusy.value = '' }
}
async function emailReceipt(r: any) {
  if (!r || emailBusy.value) return
  emailBusy.value = true
  try {
    const { data } = await api.post(`/invoices/${r.id}/email/`)
    toast.success(`Receipt queued for ${data.queued} guardian email(s).`)
  } catch (e) { toast.error(errMsg(e, 'Could not queue the receipt email.')) } finally { emailBusy.value = false }
}
async function sendReminders() {
  if (remindersBusy.value) return
  remindersBusy.value = true
  try {
    const { data } = await api.post('/billing/reminders/', {})
    toast.success(`Fee reminders queued for ${data.queued} invoice(s).`)
  } catch (e) { toast.error(errMsg(e, 'Could not queue fee reminders.')) } finally { remindersBusy.value = false }
}
</script>

<template>
  <div class="billing">
    <PageHeader eyebrow="Fees & billing" :title="BTABS.find(t => t.id === btab)?.label || 'Fees & billing'">
      <button class="ui-btn ui-btn-ghost" :disabled="loading" @click="load"><i class="fa-solid fa-rotate" :class="{ 'fa-spin': loading }"></i> Refresh</button>
      <button class="ui-btn ui-btn-ghost" :disabled="remindersBusy || loading" @click="sendReminders"><i class="fa-solid fa-bell"></i> {{ remindersBusy ? 'Sending…' : 'Fee reminders' }}</button>
      <button class="ui-btn ui-btn-primary" :disabled="bulkBusy || loading" @click="bulkBill">
        <span v-if="bulkBusy" class="ui-spin sm"></span>
        <template v-else><i class="fa-solid fa-layer-group"></i> Bulk bill current term</template>
      </button>
    </PageHeader>

    <SiblingTools v-if="btab === 'siblings'" @changed="load" />
    <BillingTools v-else-if="['collections', 'plans', 'late_fees', 'optional'].includes(btab)" :tab="(btab as any)" @changed="load" />

    <div v-if="btab === 'invoices' && loadError" class="ui-alert ui-alert-danger error-row">
      <span>{{ loadError }}</span>
      <button class="ui-btn ui-btn-ghost sm" @click="load"><i class="fa-solid fa-rotate"></i> Try again</button>
    </div>
    <template v-else-if="btab === 'invoices'">
      <div>
        <div class="main">
          <Toolbar v-model="q" placeholder="Search invoices, students…" data-tour="billing.filters">
            <div class="filter-group" role="group" aria-label="Filter by invoice status">
              <button class="pill" :class="{ on: !status }" :aria-pressed="!status" @click="status = ''">All <b>{{ invoices.length }}</b></button>
              <button v-for="f in statusFilters" :key="f.key" class="pill" :class="{ on: status === f.key }" :aria-pressed="status === f.key" @click="status = status === f.key ? '' : f.key">{{ f.label }} <b>{{ f.count }}</b></button>
            </div>
            <button v-if="studentFilter" class="pill on student-chip" title="Clear student filter" @click="studentFilter = ''"><i class="fa-solid fa-user"></i> {{ studentFilterName }} <i class="fa-solid fa-xmark"></i></button>
            <span class="spacer"></span>
            <span class="result-count">{{ filtered.length }} of {{ invoices.length }}</span>
            <button v-if="hasFilters" class="clear-btn" @click="clearFilters">Clear filters</button>
          </Toolbar>
          <DataTable :cols="cols" :rows="filtered" :loading="loading" clickable :empty="hasFilters ? 'No invoices match these filters.' : 'No invoices yet.'" @row="open" data-tour="billing.table">
            <template #number="{ row }"><div class="mono">{{ row.number }}</div><div class="sub term">{{ termLabel(row.term_name) }}</div></template>
            <template #student_name="{ row }"><div class="nm">{{ row.student_name }}</div><div class="sub">{{ row.student_admission }}</div></template>
            <template #due_date="{ row }">
              <div>{{ fmtDate(row.due_date) }}</div>
              <div v-if="Number(row.balance) > 0 && row.status !== 'draft' && row.status !== 'cancelled'" class="sub" :class="{ late: row.status === 'overdue' }">{{ relDays(row.due_date) }}</div>
            </template>
            <template #total_amount="{ value }"><span class="num">{{ ghs(value) }}</span></template>
            <template #balance="{ row }"><span class="num" :class="{ zero: Number(row.balance) === 0, due: Number(row.balance) > 0 && row.status === 'overdue' }">{{ ghs(row.balance) }}</span></template>
            <template #status="{ row }"><span class="ui-badge" :class="tone[row.status]">{{ row.status_display || statusLabel(row.status) }}</span></template>
          </DataTable>
        </div>

      </div>
    </template>


    <!-- DEBTORS -->
    <template v-else-if="btab === 'debtors'">
      <section class="ui-card pad">
        <p v-if="debt" class="ui-hint debt-sum">{{ debt.count }} student(s) owe <b>{{ ghs(debt.total) }}</b>. Click a student for their account history.</p>
      <div class="debt-bar">
        <select class="ui-select" v-model="debtClass" @change="loadDebtors"><option value="">All classes</option><option v-for="c in debtClasses" :key="c.id" :value="String(c.id)">{{ c.name }}</option></select>
        <ExportMenu look="btn" small @pick="f => debtorsFile(f)" />
        <ExportMenu look="btn" small label="Ageing report" @pick="f => debtorsFile(f, true)" />
        <button class="ui-btn ui-btn-ghost sm" :disabled="remindersBusy" @click="sendReminders"><i class="fa-solid fa-bell"></i> Remind all</button>
      </div>
      <div v-if="debt?.ageing && !debtBusy" class="ageing">
        <div v-for="a in AGE" :key="a[0]"><small>{{ a[1] }}</small><b :class="{ due: a[0] === 'd90_plus' && Number(debt.ageing[a[0]]) > 0 }">{{ ghs(debt.ageing[a[0]], { compact: true }) }}</b></div>
      </div>
      <div v-if="debtBusy" class="ui-hint">Loading…</div>
      <table v-else-if="debt?.rows?.length" class="st">
        <thead><tr><th>Student</th><th>Class</th><th>Phone</th><th class="r">Paid</th><th class="r">Owing</th></tr></thead>
        <tbody><tr v-for="r in debt.rows" :key="r.student_id" class="click" @click="openStatement(r.student_id)">
          <td><b>{{ r.student }}</b><small>{{ r.admission_no }}<span v-if="r.overdue" class="late"> · overdue</span></small></td><td>{{ r.class_name }}</td><td>{{ r.phone || '—' }}</td><td class="r">{{ ghs(r.paid) }}</td><td class="r due"><b>{{ ghs(r.owing) }}</b></td></tr></tbody>
      </table>
      <p v-else class="ui-hint">Nobody owes fees{{ debtClass ? ' in this class' : '' }}.</p>
      </section>
    </template>

    <SidePanel :open="panel" :title="inv?.number || 'Invoice'" :subtitle="inv ? `${inv.student_name} · ${inv.student_admission}` : ''" @close="panel = false">
      <template v-if="inv">
        <div class="amounts">
          <div><span>Total</span><b>{{ ghs(inv.total_amount) }}</b></div>
          <div><span>Paid</span><b class="ok">{{ ghs(inv.amount_paid) }}</b><small>{{ paidPct(inv) }}% paid</small></div>
          <div><span>Balance</span><b :class="Number(inv.balance) > 0 ? 'due' : 'ok'">{{ ghs(inv.balance) }}</b><small v-if="inv.due_date && Number(inv.balance) > 0">{{ relDays(inv.due_date) }}</small></div>
        </div>
        <div class="meter sm" role="progressbar" :aria-valuenow="paidPct(inv)" aria-valuemin="0" aria-valuemax="100" aria-label="Invoice payment progress"><span :style="{ width: paidPct(inv) + '%' }"></span></div>

        <dl class="meta-grid">
          <div><dt>Status</dt><dd><span class="ui-badge" :class="tone[inv.status]">{{ inv.status_display || statusLabel(inv.status) }}</span></dd></div>
          <div><dt>Term</dt><dd>{{ termLabel(inv.term_name) }}</dd></div>
          <div><dt>Issued</dt><dd>{{ fmtDate(inv.issue_date) }}</dd></div>
          <div><dt>Due date</dt><dd :class="{ late: inv.status === 'overdue' }">{{ fmtDate(inv.due_date) }}</dd></div>
          <div v-if="Number(inv.discount_amount) > 0"><dt>Discount / waiver<small v-if="Number(inv.sibling_discount) > 0" class="sib"> incl. sibling discount {{ ghs(inv.sibling_discount) }}</small></dt><dd class="ok">- {{ ghs(inv.discount_amount) }}</dd></div>
          <div v-if="inv.due_now !== undefined && inv.status !== 'cancelled'"><dt>Due by today</dt><dd>{{ ghs(inv.due_now) }}<small v-if="Number(inv.overdue_amount) > 0" class="late"> · {{ ghs(inv.overdue_amount) }} behind</small></dd></div>
          <div v-if="Number(inv.student_credit) > 0"><dt>Student credit</dt><dd class="ok">{{ ghs(inv.student_credit) }}</dd></div>
        </dl>
        <div v-if="inv.status === 'cancelled'" class="ui-alert ui-alert-warning">Cancelled{{ inv.cancelled_by_name ? ' by ' + inv.cancelled_by_name : '' }}{{ inv.cancelled_at ? ' on ' + fmtDate(inv.cancelled_at) : '' }}: {{ inv.cancel_reason || 'no reason given' }}</div>
        <div v-else class="inv-actions">
          <button v-if="Number(inv.student_credit) > 0 && Number(inv.balance) > 0" class="ui-btn ui-btn-ghost sm" :disabled="creditBusy" @click="useCredit"><i class="fa-solid fa-wallet"></i> Pay from credit ({{ ghs(Math.min(Number(inv.student_credit), Number(inv.balance))) }})</button>
          <button v-if="Number(inv.amount_paid) <= 0" class="ui-btn ui-btn-ghost sm danger" @click="cancelForm.open = !cancelForm.open; cancelForm.reason = ''"><i class="fa-solid fa-ban"></i> Cancel bill</button>
        </div>
        <div v-if="cancelForm.open" class="pay-edit">
          <b>Cancel this bill</b>
          <input class="ui-input span-all" v-model="cancelForm.reason" placeholder="Reason, e.g. billed twice / pupil left before term" />
          <div class="pe-btn"><button class="ui-btn ui-btn-ghost sm" @click="cancelForm.open = false">Keep it</button><button class="ui-btn ui-btn-primary sm" :disabled="cancelForm.busy" @click="cancelInvoice">Cancel bill</button></div>
        </div>

        <section class="block">
          <h4 class="sec">Fee lines <span>{{ (inv.lines || []).length }}</span></h4>
          <ul v-if="inv.lines?.length" class="ledger">
            <li v-for="l in inv.lines" :key="l.id">
              <div class="ledger-main"><b>{{ l.description }}</b><small v-if="l.quantity > 1">{{ l.quantity }} × {{ ghs(l.amount) }}</small></div>
              <span class="num">{{ ghs(l.line_total ?? l.amount * l.quantity) }}</span>
            </li>
          </ul>
          <p v-else class="ui-hint">No fee lines on this invoice.</p>
        </section>

        <section class="block">
          <h4 class="sec">Payments <span>{{ (inv.payments || []).length }}</span></h4>
          <ul v-if="inv.payments?.length" class="ledger">
            <li v-for="p in inv.payments" :key="p.id">
              <div class="ledger-main">
                <b>{{ p.method_display || methodLabel(p.method) }} <span v-if="p.status && p.status !== 'completed'" class="mini-badge">{{ p.status }}</span></b>
                <small>{{ p.receipt_no }} · {{ fmtDateTime(p.paid_at) }}{{ p.reference ? ' · ' + p.reference : '' }}</small>
                <small v-for="r in (p.refunds || [])" :key="r.id" class="late">Refunded {{ ghs(r.amount) }} ({{ r.method_display }}) · {{ fmtDate(r.refunded_at) }} · {{ r.reason }}</small>
              </div>
              <span class="num" :class="{ ok: p.status === 'completed' }">{{ ghs(p.amount) }}</span>
              <span class="pay-act">
                <ExportMenu small label="Receipt" :formats="['pdf', 'docx', 'print']" @pick="f => paymentReceipt(p, f)" />
                <button v-if="p.status === 'completed' && p.method !== 'credit' && Number(p.amount) - Number(p.refunded || 0) > 0" title="Refund" @click="startRefund(p)"><i class="fa-solid fa-rotate-left"></i></button>
                <button v-if="!(p.refunds || []).length" title="Edit payment" @click="startPayEdit(p)"><i class="fa-regular fa-pen-to-square"></i></button>
                <button v-if="!(p.refunds || []).length" title="Delete payment" @click="deletePayment(p)"><i class="fa-regular fa-trash-can"></i></button>
              </span>
            </li>
          </ul>
          <p v-else class="ui-hint">No payments recorded yet.</p>
          <div v-if="payEdit.id" class="pay-edit">
            <b>Edit payment</b>
            <input class="ui-input" v-model="payEdit.amount" inputmode="decimal" placeholder="Amount" />
            <select class="ui-select" v-model="payEdit.method"><option v-for="(l, k) in METHOD_LABELS" :key="k" :value="k">{{ l }}</option></select>
            <input class="ui-input" v-model="payEdit.reference" placeholder="Reference" />
            <input class="ui-input" type="date" v-model="payEdit.paid_at" />
            <div class="pe-btn"><button class="ui-btn ui-btn-ghost sm" @click="payEdit.id = 0">Cancel</button><button class="ui-btn ui-btn-primary sm" :disabled="payEdit.busy" @click="savePayEdit">Save</button></div>
          </div>
          <div v-if="refund.id" class="pay-edit">
            <b>Refund (up to {{ ghs(refund.max) }})</b>
            <input class="ui-input" v-model="refund.amount" inputmode="decimal" placeholder="Amount" />
            <select class="ui-select" v-model="refund.method"><option value="cash">Cash</option><option value="momo">Mobile money</option><option value="bank">Bank transfer</option><option value="cheque">Cheque</option><option value="credit">Keep as student credit</option></select>
            <input class="ui-input" v-model="refund.reference" placeholder="Reference (optional)" />
            <input class="ui-input" v-model="refund.reason" placeholder="Reason" />
            <div class="pe-btn"><button class="ui-btn ui-btn-ghost sm" @click="refund.id = 0">Cancel</button><button class="ui-btn ui-btn-primary sm" :disabled="refund.busy" @click="saveRefund">Record refund</button></div>
          </div>
          <button class="ui-btn ui-btn-ghost sm mt8" @click="openStatement(inv.student)"><i class="fa-solid fa-clock-rotate-left"></i> Student account history</button>
        </section>

        <section v-if="canPay" class="pay-box">
          <header class="pay-head">
            <h4 class="sec">Record a payment</h4>
            <button type="button" class="link-btn" @click="setFullAmount">Pay full balance · {{ ghs(inv.balance) }}</button>
          </header>
          <div class="formgrid" data-tour="billing.pay">
            <div class="ui-field" :class="{ 'is-invalid': !!payHint }">
              <label class="ui-label" for="pay-amount">Amount (GHS)</label>
              <input id="pay-amount" class="ui-input num" v-model="pay.amount" inputmode="decimal" placeholder="0.00" />
              <p v-if="payHint" class="ui-err">{{ payHint }}</p>
            </div>
            <div class="ui-field">
              <label class="ui-label" for="pay-method">Method</label>
              <div class="ui-select-wrap">
                <select id="pay-method" class="ui-select" v-model="pay.method"><option value="momo">Mobile money</option><option value="cash">Cash</option><option value="bank">Bank transfer</option><option value="cheque">Cheque</option><option value="card">Card</option></select>
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><path d="m6 9 6 6 6-6"/></svg>
              </div>
            </div>
            <div class="ui-field span2">
              <label class="ui-label" for="pay-ref">Reference <span class="ui-opt">optional</span></label>
              <input id="pay-ref" class="ui-input" v-model="pay.reference" placeholder="MoMo / bank transaction reference" />
            </div>
            <label class="chk span2"><input type="checkbox" v-model="pay.toCredit" /> Parent paid more than the balance: keep the extra as credit for the next bill<span v-if="pay.toCredit && payExcess > 0"> ({{ ghs(payExcess) }})</span></label>
          </div>

          <div class="momo-row">
            <button type="button" class="ui-btn ui-btn-ghost sm momo-toggle" :aria-expanded="momoOpen" @click="toggleMomo"><i class="fa-solid fa-mobile-screen-button"></i> Parent MoMo self-pay <i class="fa-solid fa-chevron-down chev" :class="{ open: momoOpen }"></i></button>
            <span class="ui-hint">Send a payment prompt to the parent’s phone.</span>
          </div>

          <div v-if="momoOpen" class="momo-box">
            <div class="formgrid">
              <div class="ui-field">
                <label class="ui-label" for="momo-phone">Parent phone</label>
                <input id="momo-phone" class="ui-input" v-model="momoForm.phone" placeholder="024 123 4567" inputmode="tel" />
              </div>
              <div class="ui-field">
                <label class="ui-label" for="momo-provider">Provider</label>
                <div class="ui-select-wrap">
                  <select id="momo-provider" class="ui-select" v-model="momoForm.provider"><option value="mtn">MTN Mobile Money</option><option value="vodafone">Vodafone Cash</option><option value="airteltigo">AirtelTigo Money</option></select>
                  <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><path d="m6 9 6 6 6-6"/></svg>
                </div>
              </div>
            </div>
            <div class="momo-actions">
              <span class="ui-hint">Collect <b>{{ ghs(inv.balance) }}</b> outstanding</span>
              <button class="ui-btn ui-btn-primary sm" :disabled="momoBusy || !momoPhoneValid" @click="requestMomo">
                <span v-if="momoBusy" class="ui-spin sm"></span><template v-else><i class="fa-solid fa-paper-plane"></i> Request collection</template>
              </button>
            </div>
          </div>
        </section>
      </template>
      <template #footer>
        <button class="ui-btn ui-btn-ghost" :disabled="!inv || receiptBusy" @click="openReceipt(inv)">
          <span v-if="receiptBusy" class="ui-spin sm dark"></span><template v-else><i class="fa-solid fa-receipt"></i> Receipt</template>
        </button>
        <ExportMenu look="btn" label="Export" :formats="['pdf', 'docx', 'print']" :disabled="!inv" :busy="pdfBusy === 'receipt'" @pick="f => downloadPdf(inv, 'receipt', f)" />
        <button class="ui-btn ui-btn-ghost" :disabled="!inv || emailBusy" @click="emailReceipt(inv)" title="Email receipt to guardian"><i class="fa-solid fa-envelope"></i></button>
        <button class="ui-btn ui-btn-ghost" @click="panel = false">Close</button>
        <button v-if="canPay" class="ui-btn ui-btn-green" :disabled="pay.saving || payInvalid" @click="recordPayment">
          <span v-if="pay.saving" class="ui-spin sm"></span><template v-else><i class="fa-solid fa-check"></i> Record payment</template>
        </button>
      </template>
    </SidePanel>

    <Transition name="fade">
      <div v-if="receipt" class="modal-mask" @click.self="receipt = null">
        <div class="modal rc" role="dialog" aria-modal="true" :aria-label="`Receipt ${receipt.invoice.number}`">
          <header class="rc-head">
            <div>
              <span class="ui-eyebrow">Payment receipt</span>
              <h3>{{ receipt.invoice.number }}</h3>
              <p>{{ receipt.invoice.student }} · {{ receipt.invoice.admission_no }}</p>
            </div>
            <div class="rc-head-r">
              <span class="ui-badge" :class="tone[receipt.invoice.status]">{{ statusLabel(receipt.invoice.status) }}</span>
              <button class="rc-x" aria-label="Close receipt" @click="receipt = null"><i class="fa-solid fa-xmark"></i></button>
            </div>
          </header>
          <dl class="rc-meta">
            <div><dt>Term</dt><dd>{{ receipt.invoice.term || '—' }}</dd></div>
            <div><dt>Issued</dt><dd>{{ fmtDate(receipt.invoice.issue_date) }}</dd></div>
            <div><dt>Due</dt><dd>{{ fmtDate(receipt.invoice.due_date) }}</dd></div>
          </dl>
          <div class="rc-totals">
            <div><span>Total billed</span><b>{{ ghs(receipt.invoice.total) }}</b></div>
            <div><span>Paid</span><b class="ok">{{ ghs(receipt.invoice.paid) }}</b></div>
            <div class="bal"><span>Balance</span><b>{{ ghs(receipt.invoice.balance) }}</b></div>
          </div>
          <h4 class="sec">Fee lines</h4>
          <ul class="ledger">
            <li v-for="(l, i) in receipt.lines" :key="i">
              <div class="ledger-main"><b>{{ l.description }}</b><small v-if="l.quantity > 1">{{ l.quantity }} × {{ ghs(l.amount) }}</small></div>
              <span class="num">{{ ghs(l.total) }}</span>
            </li>
          </ul>
          <h4 class="sec">Payments</h4>
          <ul v-if="receipt.payments?.length" class="ledger">
            <li v-for="(p, i) in receipt.payments" :key="i">
              <div class="ledger-main"><b>{{ p.method }}</b><small>{{ fmtDateTime(p.date) }}{{ p.reference ? ' · ' + p.reference : '' }}</small></div>
              <span class="num ok">{{ ghs(p.amount) }}</span>
            </li>
          </ul>
          <p v-else class="ui-hint">No payments recorded.</p>
          <footer class="rc-foot"><button class="ui-btn ui-btn-primary" @click="receipt = null">Close</button></footer>
        </div>
      </div>
    </Transition>


    <!-- account history -->
    <SidePanel :open="stmtOpen" title="Student account history" :subtitle="stmt ? `${stmt.student.full_name} · ${stmt.student.admission_no}` : ''" @close="stmtOpen = false">
      <div v-if="stmtBusy" class="ui-hint">Loading…</div>
      <template v-else-if="stmt">
        <div class="amounts">
          <div><span>Billed</span><b>{{ ghs(stmt.billed) }}</b></div>
          <div><span>Paid + discounts</span><b class="ok">{{ ghs(Number(stmt.paid) + Number(stmt.discounts)) }}</b></div>
          <div><span>Balance</span><b :class="Number(stmt.balance) > 0 ? 'due' : 'ok'">{{ ghs(stmt.balance) }}</b></div>
        </div>
        <div class="inv-actions">
          <span class="ui-hint">Credit on account: <b class="ok">{{ ghs(stmt.credit || 0) }}</b></span>
          <button class="ui-btn ui-btn-ghost sm" @click="deposit.open = !deposit.open"><i class="fa-solid fa-piggy-bank"></i> Advance payment</button>
        </div>
        <div v-if="deposit.open" class="pay-edit">
          <b>Advance payment (kept as credit, used on open bills first)</b>
          <input class="ui-input" v-model="deposit.amount" inputmode="decimal" placeholder="Amount" />
          <select class="ui-select" v-model="deposit.method"><option value="cash">Cash</option><option value="momo">Mobile money</option><option value="bank">Bank transfer</option><option value="cheque">Cheque</option><option value="card">Card</option></select>
          <input class="ui-input" v-model="deposit.reference" placeholder="Reference (optional)" />
          <input class="ui-input" v-model="deposit.note" placeholder="Note (optional)" />
          <div class="pe-btn"><button class="ui-btn ui-btn-ghost sm" @click="deposit.open = false">Cancel</button><button class="ui-btn ui-btn-primary sm" :disabled="deposit.busy" @click="saveDeposit">Save</button></div>
        </div>
        <table class="st">
          <thead><tr><th>Date</th><th>Details</th><th class="r">Charge</th><th class="r">Credit</th><th class="r">Balance</th></tr></thead>
          <tbody>
            <tr v-for="(l, i) in stmt.lines" :key="i"><td>{{ fmtDate(l.date) }}</td><td>{{ l.description }}<small>{{ l.ref }}</small></td><td class="r">{{ Number(l.debit) ? ghs(l.debit) : '' }}</td><td class="r">{{ Number(l.credit) ? ghs(l.credit) : '' }}</td><td class="r"><b>{{ ghs(l.balance) }}</b></td></tr>
            <tr v-if="!stmt.lines.length"><td colspan="5" class="ui-hint">No bills or payments yet.</td></tr>
          </tbody>
        </table>
        <div class="debt-bar mt8">
          <ExportMenu look="primary" small label="Export statement" @pick="statementFile" />
        </div>
      </template>
    </SidePanel>
  </div>
</template>

<style scoped>
.sib { display:block; font-weight:500; color:var(--nis-muted); font-size:11px; }
.b-tabs { display:flex; flex-wrap:wrap; gap:8px; margin-bottom:14px; }
.b-tabs button { display:inline-flex; align-items:center; gap:8px; height:38px; padding:0 14px; border-radius:10px; border:1.5px solid var(--nis-line-2); background:#fff; color:var(--nis-ink-2); font:inherit; font-size:13px; font-weight:700; cursor:pointer; }
.b-tabs button.on { background:var(--nis-navy); color:#fff; border-color:var(--nis-navy); }
.inv-actions { display:flex; flex-wrap:wrap; gap:8px; align-items:center; justify-content:space-between; margin:10px 0; }
.chk { display:flex; gap:8px; align-items:flex-start; font-size:13px; }
.ok { color:var(--nis-green); } .due { color:var(--nis-danger); }
.span-all { grid-column:1/-1; }
.ageing { display:grid; grid-template-columns:repeat(5, 1fr); gap:6px; margin:8px 0 12px; }
.ageing div { background:var(--nis-surface-2, #f5f7fb); border-radius:8px; padding:6px 8px; }
.ageing small { display:block; font-size:10px; color:var(--nis-muted); font-weight:700; text-transform:uppercase; }
.ageing b { font-size:13px; }
.danger { color:#b91c1c; }

.error-row { justify-content:space-between; align-items:center; margin-bottom:16px; }
.collect { padding:14px 18px; margin-bottom:18px; }
.collect-head { display:flex; justify-content:space-between; align-items:baseline; gap:12px; margin-bottom:8px; }
.collect-title { display:flex; align-items:baseline; gap:10px; }
.collect-title b { font-family:var(--nis-font-display); font-size:22px; font-weight:800; color:var(--nis-navy); }
.collect-scope { font-size:12px; color:var(--nis-muted); }
.meter { height:9px; border-radius:999px; background:var(--nis-bg); overflow:hidden; }
.meter span { display:block; height:100%; border-radius:inherit; background:var(--nis-grad-green); transition:width .35s ease; }
.meter.sm { height:6px; margin-bottom:18px; }
.collect-legend { display:flex; gap:20px; flex-wrap:wrap; margin-top:8px; font-size:12.5px; color:var(--nis-muted); }
.collect-legend b { color:var(--nis-ink-2); font-variant-numeric:tabular-nums; }
.dot { display:inline-block; width:8px; height:8px; border-radius:50%; margin-right:6px; vertical-align:middle; }
.dot.paid { background:var(--nis-green); } .dot.due { background:var(--nis-line-2); }

.split { display:grid; grid-template-columns:minmax(0,1fr) 320px; gap:18px; align-items:start; }
.main { min-width:0; }
.side { display:flex; flex-direction:column; gap:14px; min-width:0; }
.ov-grid { display:grid; grid-template-columns:repeat(2, minmax(0,1fr)); gap:18px; margin-top:18px; }
@media (max-width:900px){ .ov-grid { grid-template-columns:1fr; } }
.debt-sum { margin-bottom:10px; }
@media (max-width:1200px){ .split { grid-template-columns:1fr; } .side { display:grid; grid-template-columns:repeat(2, minmax(0,1fr)); gap:14px; } }
@media (max-width:720px){ .side { grid-template-columns:1fr; } }

.filter-group { display:flex; flex-wrap:wrap; gap:8px; }
:deep(.pill b), .pill b { font-weight:700; opacity:.7; font-variant-numeric:tabular-nums; margin-left:2px; }
.pill.on b { opacity:1; }
.student-chip { display:inline-flex; align-items:center; gap:6px; }
.result-count { font-size:12.5px; color:var(--nis-muted); white-space:nowrap; }
.clear-btn { border:0; background:transparent; color:var(--nis-brand); font:inherit; font-size:12.5px; font-weight:700; cursor:pointer; padding:6px 4px; border-radius:6px; }
.clear-btn:hover { text-decoration:underline; }
.clear-btn:focus-visible, .link-btn:focus-visible, .defl-row:focus-visible, .rc-x:focus-visible { outline:2px solid var(--nis-royal); outline-offset:2px; }

.mono { font-family:var(--nis-font-mono); font-size:13px; white-space:nowrap; }
.num { font-variant-numeric:tabular-nums; font-weight:600; white-space:nowrap; }
.num.zero { color:var(--nis-green); }
.num.due { color:var(--nis-danger); }
.nm { font-weight:600; line-height:1.3; }
.sub { font-size:12.5px; color:var(--nis-muted); margin-top:1px; }
.sub.term { white-space:nowrap; }
.late { color:var(--nis-danger); font-weight:600; }

.pad { padding:18px 20px; }
.card-head { display:flex; justify-content:space-between; align-items:flex-start; gap:12px; margin-bottom:12px; }
.sm { font-size:15px; margin-bottom:0; }
.card-sub { font-size:12px; color:var(--nis-muted); margin-top:2px; }
.card-metric { text-align:right; }
.card-metric small { display:block; font-size:10.5px; text-transform:uppercase; letter-spacing:.5px; color:var(--nis-muted); font-weight:700; }
.card-metric b { font-family:var(--nis-font-display); font-size:16px; font-weight:800; color:var(--nis-navy); }
.card-metric.danger b { color:var(--nis-danger); }

.bars { display:flex; align-items:flex-end; gap:10px; padding-top:4px; }
.bar { flex:1; min-width:0; display:flex; flex-direction:column; align-items:center; gap:4px; }
.bar-track { width:100%; max-width:44px; height:104px; display:flex; align-items:flex-end; background:var(--nis-surface-2); border-radius:7px; overflow:hidden; }
.bar .fill { width:100%; background:var(--nis-grad-primary); border-radius:6px 6px 2px 2px; min-height:4px; transition:height .3s ease; }
.bar .fill.zero { min-height:0; }
.bar:hover .fill:not(.zero) { filter:brightness(1.08); }
.bar-lab { font-size:11px; color:var(--nis-muted); font-weight:600; }
.bar-val { font-size:10.5px; color:var(--nis-ink-2); font-weight:700; font-variant-numeric:tabular-nums; }
.empty-side { display:flex; flex-direction:column; align-items:center; gap:6px; padding:18px 8px 8px; text-align:center; color:var(--nis-muted); font-size:13px; }
.empty-side i { font-size:22px; color:var(--nis-line-2); }

.methods { list-style:none; display:flex; flex-direction:column; gap:12px; }
.methods li { display:flex; flex-direction:column; gap:6px; }
.method-top { display:flex; justify-content:space-between; align-items:baseline; gap:10px; font-size:13px; color:var(--nis-ink-2); }
.method-val { display:inline-flex; align-items:baseline; gap:8px; }
.method-val b { font-variant-numeric:tabular-nums; font-size:13px; color:var(--nis-ink); }
.method-val small { font-size:11px; color:var(--nis-muted); font-variant-numeric:tabular-nums; }
.track { height:7px; border-radius:999px; background:var(--nis-bg); overflow:hidden; }
.track span { display:block; height:100%; border-radius:inherit; min-width:2px; }

.defl { list-style:none; display:flex; flex-direction:column; gap:6px; max-height:320px; overflow:auto; margin-right:-6px; padding-right:6px; }
.defl-row { width:100%; display:flex; align-items:center; gap:10px; padding:8px 10px; border:1px solid var(--nis-line); border-radius:10px; background:#fff; text-align:left; cursor:pointer; font:inherit; color:inherit; transition:border-color .15s, background .15s; }
.defl-row:hover { border-color:var(--nis-line-2); background:var(--nis-surface-2); }
.defl-av { width:28px; height:28px; border-radius:50%; display:grid; place-items:center; flex-shrink:0; background:var(--nis-brand-soft); color:var(--nis-brand); font-size:11px; font-weight:800; }
.defl-info { flex:1; min-width:0; display:flex; flex-direction:column; }
.defl-info b { font-size:13px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.defl-info small { font-size:11.5px; color:var(--nis-muted); overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.defl-amt { font-size:12.5px; font-weight:700; color:var(--nis-danger); font-variant-numeric:tabular-nums; white-space:nowrap; }

.amounts { display:grid; grid-template-columns:repeat(3, minmax(0,1fr)); gap:10px; margin-bottom:12px; }
.amounts > div { background:var(--nis-surface-2); border:1px solid var(--nis-line); border-radius:12px; padding:10px 12px; display:flex; flex-direction:column; min-width:0; }
.amounts span { font-size:10.5px; text-transform:uppercase; letter-spacing:.6px; color:var(--nis-muted); font-weight:700; }
.amounts b { font-size:14px; color:var(--nis-navy); margin-top:2px; font-variant-numeric:tabular-nums; line-height:1.3; white-space:nowrap; }
.amounts small { font-size:11px; color:var(--nis-muted); margin-top:2px; }
.amounts .ok { color:var(--nis-green); } .amounts .due { color:var(--nis-danger); }

.meta-grid { display:grid; grid-template-columns:repeat(2, minmax(0,1fr)); gap:12px 16px; margin:0 0 4px; padding:12px 0 2px; border-top:1px solid var(--nis-line); }
.meta-grid dt { font-size:11px; font-weight:700; text-transform:uppercase; letter-spacing:.5px; color:var(--nis-muted); margin-bottom:4px; }
.meta-grid dd { font-size:13.5px; font-weight:600; color:var(--nis-ink); margin:0; }

.block { margin-top:16px; }
.sec { display:flex; align-items:center; gap:8px; font-size:11.5px; font-weight:800; letter-spacing:1px; text-transform:uppercase; color:var(--nis-muted); margin:0 0 8px; }
.sec > span { display:inline-grid; place-items:center; min-width:20px; height:20px; padding:0 6px; border-radius:999px; background:var(--nis-bg); color:var(--nis-muted); font-size:10.5px; letter-spacing:0; }
.ledger { list-style:none; border:1px solid var(--nis-line); border-radius:12px; overflow:hidden; }
.ledger li { display:flex; justify-content:space-between; align-items:flex-start; gap:14px; padding:9px 12px; border-bottom:1px solid var(--nis-line); font-size:13.5px; }
.ledger li:last-child { border-bottom:0; }
.ledger-main { min-width:0; display:flex; flex-direction:column; gap:2px; }
.ledger-main b { font-weight:600; color:var(--nis-ink); overflow-wrap:anywhere; }
.ledger-main small { font-size:12px; color:var(--nis-muted); }
.ledger .num { white-space:nowrap; text-align:right; }
.ledger .num.ok { color:var(--nis-green); }
.mini-badge { display:inline-block; font-size:10px; font-weight:700; text-transform:uppercase; letter-spacing:.4px; padding:1px 6px; border-radius:999px; background:var(--nis-warning-soft); color:var(--nis-warning); margin-left:4px; }

.pay-box { margin-top:18px; padding:14px; border:1px solid var(--nis-line); border-radius:14px; background:var(--nis-surface-2); }
.pay-box .sec { margin-bottom:0; }
.pay-head { display:flex; justify-content:space-between; align-items:center; gap:10px; margin-bottom:12px; flex-wrap:wrap; }
.link-btn { border:0; background:transparent; color:var(--nis-brand); font:inherit; font-size:12.5px; font-weight:700; cursor:pointer; padding:2px 0; border-radius:6px; }
.link-btn:hover { text-decoration:underline; }
.formgrid { display:grid; grid-template-columns:1fr 1fr; gap:12px; }
.span2 { grid-column:1/-1; }
@media (max-width:420px){ .formgrid { grid-template-columns:1fr; } .span2 { grid-column:auto; } }
.momo-row { display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin-top:12px; }
.momo-toggle { height:36px; padding:0 12px; font-size:13px; }
.momo-toggle .chev { font-size:10px; transition:transform .15s; }
.momo-toggle .chev.open { transform:rotate(180deg); }
.momo-box { margin-top:10px; padding:12px; border:1px solid var(--nis-line); border-radius:12px; background:#fff; }
.momo-actions { display:flex; justify-content:space-between; align-items:center; gap:12px; margin-top:12px; flex-wrap:wrap; }
.momo-actions .ui-hint b { color:var(--nis-ink-2); }
.ui-btn.sm { height:36px; padding:0 12px; font-size:13px; }
.ui-spin.sm { width:16px; height:16px; border-width:2px; }
.ui-spin.dark { border-color:rgba(27,47,134,.2); border-top-color:var(--nis-brand); }

.fade-enter-active,.fade-leave-active { transition:opacity .18s ease; }
.fade-enter-from,.fade-leave-to { opacity:0; }
.modal-mask { position:fixed; inset:0; background:rgba(11,22,64,.55); backdrop-filter:blur(2px); display:grid; place-items:center; z-index:300; padding:16px; }
.modal { width:min(600px, 100%); background:#fff; border-radius:16px; padding:22px 24px; box-shadow:0 30px 80px rgba(0,0,0,.4); max-height:85vh; overflow:auto; }
.rc-head { display:flex; justify-content:space-between; align-items:flex-start; gap:16px; margin-bottom:14px; }
.rc-head h3 { font-family:var(--nis-font-display); font-size:22px; font-weight:800; color:var(--nis-navy); margin-top:2px; }
.rc-head p { font-size:13px; color:var(--nis-muted); margin-top:2px; }
.rc-head-r { display:flex; align-items:center; gap:8px; flex-shrink:0; }
.rc-x { width:32px; height:32px; border-radius:50%; border:1px solid var(--nis-line); background:var(--nis-bg); color:var(--nis-muted); cursor:pointer; }
.rc-x:hover { color:var(--nis-navy); }
.rc-meta { display:grid; grid-template-columns:repeat(3, minmax(0,1fr)); gap:10px; margin:0 0 12px; padding:12px 0; border-top:1px solid var(--nis-line); border-bottom:1px solid var(--nis-line); }
.rc-meta dt { font-size:10.5px; font-weight:700; text-transform:uppercase; letter-spacing:.5px; color:var(--nis-muted); margin-bottom:3px; }
.rc-meta dd { font-size:13.5px; font-weight:600; color:var(--nis-ink); margin:0; }
.rc-totals { display:grid; grid-template-columns:repeat(3, minmax(0,1fr)); gap:10px; margin-bottom:14px; }
.rc-totals > div { background:var(--nis-surface-2); border:1px solid var(--nis-line); border-radius:12px; padding:10px 12px; display:flex; flex-direction:column; }
.rc-totals span { font-size:10.5px; text-transform:uppercase; letter-spacing:.6px; color:var(--nis-muted); font-weight:700; }
.rc-totals b { font-size:16px; color:var(--nis-navy); margin-top:2px; font-variant-numeric:tabular-nums; }
.rc-totals .ok { color:var(--nis-green); }
.rc-totals .bal b { color:var(--nis-danger); }
.rc .sec { margin-top:14px; }
.rc-foot { display:flex; justify-content:flex-end; margin-top:18px; }
@media (max-width:520px){ .amounts, .rc-totals, .rc-meta { grid-template-columns:1fr; } .modal { padding:18px; } }
.pay-act { display:inline-flex; gap:2px; margin-left:6px; } .pay-act button { border:0; background:transparent; color:var(--nis-muted); cursor:pointer; padding:3px 6px; border-radius:6px; } .pay-act button:hover { color:var(--nis-navy); background:var(--nis-surface-2); }
.pay-edit { display:grid; grid-template-columns:1fr 1fr; gap:8px; padding:10px; margin-top:8px; border:1px dashed var(--nis-line-2); border-radius:10px; } .pay-edit b { grid-column:1/-1; font-size:13px; } .pay-edit .ui-input, .pay-edit .ui-select { height:36px; } .pe-btn { grid-column:1/-1; display:flex; justify-content:flex-end; gap:8px; }
.mt8 { margin-top:10px; }
.debt-bar { display:flex; gap:8px; flex-wrap:wrap; align-items:center; margin-bottom:12px; } .debt-bar .ui-select { height:34px; max-width:200px; }
.st { width:100%; border-collapse:collapse; font-size:12.5px; } .st th { text-align:left; font-size:10.5px; text-transform:uppercase; letter-spacing:.5px; color:var(--nis-muted); padding:6px; border-bottom:1px solid var(--nis-line); } .st td { padding:6px; border-bottom:1px solid var(--nis-line); vertical-align:top; } .st td small { display:block; color:var(--nis-muted); font-size:11px; } .st .r { text-align:right; white-space:nowrap; } .st .due b { color:var(--nis-danger); } .st .late { color:var(--nis-danger); } .st tr.click { cursor:pointer; } .st tr.click:hover td { background:var(--nis-surface-2); }
</style>
