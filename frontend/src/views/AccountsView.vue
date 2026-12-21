<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '@/lib/api'
import { rows, ghs, fmtDate, today } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'
import { useAuthStore } from '@/stores/auth'
import { downloadFile, openPdf } from '@/lib/download'
import PageHeader from '@/components/app/PageHeader.vue'
import Toolbar from '@/components/app/Toolbar.vue'
import ExportMenu from '@/components/app/ExportMenu.vue'
import SidePanel from '@/components/app/SidePanel.vue'
import DataTable from '@/components/app/DataTable.vue'
import AccountsTools from '@/components/finance/AccountsTools.vue'
import LedgerTools from '@/components/finance/LedgerTools.vue'
import AssetTools from '@/components/finance/AssetTools.vue'
import { useTabQuery } from '@/lib/tabQuery'
import { pendingApprovals } from '@/lib/navBadges'

type Tab = 'income' | 'expenses' | 'approvals' | 'canteen' | 'canteen_report' | 'banks' | 'transfers' | 'reconcile' | 'cashbook' | 'budgets' | 'suppliers' | 'statement' | 'books' | 'assets' | 'depreciation' | 'asset_categories' | 'reports' | 'types' | 'settings'
const TABS: { id: Tab; label: string; icon: string }[] = [
  { id: 'income', label: 'Income', icon: 'fa-circle-arrow-down' },
  { id: 'expenses', label: 'Expenses', icon: 'fa-circle-arrow-up' },
  { id: 'approvals', label: 'Approvals', icon: 'fa-stamp' },
  { id: 'canteen', label: 'Canteen collections', icon: 'fa-utensils' },
  { id: 'canteen_report', label: 'Canteen report', icon: 'fa-chart-simple' },
  { id: 'banks', label: 'Cash & bank accounts', icon: 'fa-building-columns' },
  { id: 'transfers', label: 'Transfers', icon: 'fa-right-left' },
  { id: 'reconcile', label: 'Bank reconciliation', icon: 'fa-check-double' },
  { id: 'cashbook', label: 'Cash book', icon: 'fa-book' },
  { id: 'budgets', label: 'Budgets', icon: 'fa-bullseye' },
  { id: 'suppliers', label: 'Suppliers', icon: 'fa-truck-field' },
  { id: 'statement', label: 'Income & expenditure', icon: 'fa-scale-balanced' },
  { id: 'books', label: 'Ledger & balance sheet', icon: 'fa-book' },
  { id: 'assets', label: 'Asset register', icon: 'fa-couch' },
  { id: 'depreciation', label: 'Depreciation', icon: 'fa-arrow-trend-down' },
  { id: 'asset_categories', label: 'Asset categories', icon: 'fa-layer-group' },
  { id: 'reports', label: 'Finance reports', icon: 'fa-chart-column' },
  { id: 'types', label: 'Income & expense types', icon: 'fa-tags' },
  { id: 'settings', label: 'Period lock & approval', icon: 'fa-lock' },
]
const TOOL_TABS = ['approvals', 'banks', 'transfers', 'reconcile', 'cashbook', 'budgets', 'suppliers', 'statement', 'settings']
const ASSET_TABS = ['assets', 'depreciation', 'asset_categories']
const METHODS = [['cash', 'Cash'], ['momo', 'Mobile Money'], ['bank', 'Bank Transfer'], ['cheque', 'Cheque'], ['card', 'Card']]

const toast = useToast()
const auth = useAuthStore(); const route = useRoute(); const router = useRouter()
const tab = useTabQuery<Tab>(TABS.map(t => t.id), 'income')

// Respect module-level least privilege. A role granted ONLY the 'canteen'
// module (e.g. canteen clerk) sees only the two canteen tabs; everyone with
// 'finance' sees all tabs.
const visibleTabs = computed(() => {
  if (auth.can('finance')) return TABS
  if (auth.canteen.read) return TABS.filter(t => t.id === 'canteen' || t.id === 'canteen_report')
  return []
})

// The sidebar's Accounts menu picks the page; the header says which one is open.
const LEDGER_TITLES: Record<string, string> = { tb: 'Trial balance', bs: 'Balance sheet', pl: 'Income & expenditure (accrual)', journals: 'Journals', chart: 'Chart of accounts', ledger: 'Account ledger' }
const SUBTITLES: Partial<Record<Tab, string>> = {
  income: 'Money received other than school fees.', expenses: 'Money the school has spent.',
  approvals: 'Expenses waiting for the head or an administrator to approve.', canteen: 'Canteen money recorded each day.',
  canteen_report: 'Canteen takings by day and by class.', transfers: 'Money moved between accounts, e.g. banking the day\'s cash.',
  reconcile: 'Compare a bank statement with the books.', cashbook: 'Every movement in one account with a running balance.',
  depreciation: 'Charge monthly depreciation on fixed assets.', asset_categories: 'Kinds of assets and how they depreciate.',
  banks: 'Cash, bank and mobile money accounts and their balances.', budgets: 'Budgets against actual spending.',
  suppliers: 'People and businesses the school pays.', statement: 'Cash-basis income and expenditure for a period.',
  books: 'Double-entry ledger.', assets: 'School property and its depreciation.', reports: 'Finance reports by period and type.',
  types: 'The income and expense categories used when recording.', settings: 'Close past periods and set the approval limit.',
}
const pageTitle = computed(() => tab.value === 'income' ? 'Income'
  : tab.value === 'books' ? (LEDGER_TITLES[String(route.query.sub || 'tb')] || 'Ledger & balance sheet')
  : TABS.find(t => t.id === tab.value)?.label || 'Accounts')
const pageSubtitle = computed(() => SUBTITLES[tab.value] || '')

// ── shared lookups ──
const incomeTypes = ref<any[]>([]); const expenseTypes = ref<any[]>([]); const classes = ref<any[]>([])
const suppliers = ref<any[]>([]); const accounts = ref<any[]>([]); const pendingCount = ref(0)
async function loadTypes() {
  const [i, e, s, a, p] = await Promise.all([api.get('/finance/income-types/'), api.get('/finance/expense-types/'),
    api.get('/finance/suppliers/'), api.get('/finance/accounts/'), api.get('/finance/expenses/', { params: { status: 'pending', page_size: 1 } })])
  incomeTypes.value = rows(i.data); expenseTypes.value = rows(e.data); suppliers.value = rows(s.data)
  accounts.value = a.data?.accounts || []; pendingCount.value = Number(p.data?.count ?? rows(p.data).length); pendingApprovals.value = pendingCount.value
}
const STATUS_TONE: Record<string, string> = { approved: 'ui-badge-green', pending: 'ui-badge-amber', rejected: 'ui-badge-grey' }

const loadError = ref('')

// ── entries (income / expenses / canteen) ──
const range = reactive({ date_from: '', date_to: '', type: '' })
const q = ref('')
const incomes = ref<any[]>([]); const expenses = ref<any[]>([]); const canteen = ref<any[]>([]); const loading = ref(false)
async function loadEntries() {
  loading.value = true
  const params: any = { page_size: 1000 }
  if (range.date_from) params.date_from = range.date_from
  if (range.date_to) params.date_to = range.date_to
  try {
    if (tab.value === 'income') incomes.value = rows((await api.get('/finance/income/', { params: { ...params, type: range.type || undefined } })).data)
    if (tab.value === 'expenses') expenses.value = rows((await api.get('/finance/expenses/', { params: { ...params, type: range.type || undefined } })).data)
    if (tab.value === 'canteen') canteen.value = rows((await api.get('/finance/canteen/', { params })).data)
    if (tab.value === 'canteen_report') await loadCanteenReport()
  } catch (e) { toast.error(errMsg(e)) } finally { loading.value = false }
}
const match = (r: any, ...keys: string[]) => { const s = q.value.trim().toLowerCase(); return !s || keys.some(k => String(r[k] || '').toLowerCase().includes(s)) }
const incomeRows = computed(() => incomes.value.filter(r => match(r, 'type_name', 'received_from', 'reference', 'description')))
const expenseRows = computed(() => expenses.value.filter(r => match(r, 'type_name', 'paid_to', 'reference', 'description')))
const canteenRows = computed(() => canteen.value.filter(r => match(r, 'class_name', 'student_name', 'notes')))
const total = (list: any[]) => list.reduce((a, r) => a + Number(r.amount || 0), 0)
const canteenReport = ref<any>(null)
async function loadCanteenReport() {
  const params: any = {}; if (range.date_from) params.date_from = range.date_from; if (range.date_to) params.date_to = range.date_to
  canteenReport.value = (await api.get('/finance/canteen-report/', { params })).data
}

const incomeCols = [
  { key: 'date', label: 'Date', width: '120px', sortable: true }, { key: 'type_name', label: 'Type', sortable: true },
  { key: 'received_from', label: 'Received from' }, { key: 'method_display', label: 'Method', width: '130px' },
  { key: 'reference', label: 'Reference', width: '130px' }, { key: 'amount', label: 'Amount', align: 'right' as const, width: '130px', sortable: true },
]
const expenseCols = [
  { key: 'date', label: 'Date', width: '120px', sortable: true }, { key: 'type_name', label: 'Type', sortable: true },
  { key: 'paid_to', label: 'Paid to' }, { key: 'method_display', label: 'Method', width: '130px' },
  { key: 'status', label: 'Status', width: '150px' }, { key: 'amount', label: 'Amount', align: 'right' as const, width: '130px', sortable: true },
]
const canteenCols = [
  { key: 'date', label: 'Date', width: '120px', sortable: true }, { key: 'class_name', label: 'Class', sortable: true },
  { key: 'student_name', label: 'Student' }, { key: 'pupils', label: 'Pupils paid', align: 'right' as const, width: '110px' },
  { key: 'notes', label: 'Notes' }, { key: 'amount', label: 'Amount', align: 'right' as const, width: '130px', sortable: true },
]

// ── entry form ──
const panel = ref(false); const saving = ref(false); const editing = ref(0)
const form = reactive<any>({})
function blankEntry() {
  if (tab.value === 'income') return { income_type: incomeTypes.value.find(t => t.is_active)?.id || '', amount: '', date: today(), received_from: '', account: null, method: 'cash', reference: '', description: '' }
  if (tab.value === 'expenses') return { expense_type: expenseTypes.value.find(t => t.is_active)?.id || '', amount: '', date: today(), paid_to: '', supplier: null, account: null, method: 'cash', reference: '', description: '' }
  return { date: today(), school_class: '', student: null, pupils: 0, amount: '', account: null, method: 'cash', notes: '' }
}
const endpoint = computed(() => tab.value === 'income' ? '/finance/income/' : tab.value === 'expenses' ? '/finance/expenses/' : '/finance/canteen/')
const entryWord = computed(() => tab.value === 'income' ? 'income' : tab.value === 'expenses' ? 'expense' : 'canteen collection')
function openNewReset() { receiptFile.value = null }
function openNew() {
  openNewReset()
  if (tab.value === 'income' && !incomeTypes.value.length) { toast.error('Create an income type first (e.g. Uniform sales).'); tab.value = 'types'; return }
  if (tab.value === 'expenses' && !expenseTypes.value.length) { toast.error('Create an expense type first (e.g. Furniture).'); tab.value = 'types'; return }
  editing.value = 0; for (const k of Object.keys(form)) delete form[k]; Object.assign(form, blankEntry()); panel.value = true
}
function openEdit(r: any) {
  receiptFile.value = null; editing.value = r.id; for (const k of Object.keys(form)) delete form[k]; Object.assign(form, { ...r }); panel.value = true }
async function saveEntry() {
  if (!form.amount || Number(form.amount) <= 0) return toast.error('Enter an amount above zero.')
  if (tab.value === 'income' && !form.income_type) return toast.error('Pick the income type.')
  if (tab.value === 'expenses' && !form.expense_type) return toast.error('Pick the expense type.')
  saving.value = true
  try {
    const body = { ...form, school_class: form.school_class || null, supplier: form.supplier || null, account: form.account || null }
    delete body.has_receipt; delete body.status
    let saved: any
    if (editing.value) saved = (await api.patch(`${endpoint.value}${editing.value}/`, body)).data; else saved = (await api.post(endpoint.value, body)).data
    if (tab.value === 'expenses' && receiptFile.value && saved?.id) await uploadReceipt(saved.id)
    toast.success(saved?.status === 'pending' ? 'Saved · waiting for the head or an administrator to approve it' : editing.value ? 'Saved' : `${entryWord.value[0].toUpperCase()}${entryWord.value.slice(1)} recorded`)
    panel.value = false; await loadEntries(); loadTypes()
  } catch (e) { toast.error(errMsg(e)) } finally { saving.value = false }
}
// expense receipt attachment
const receiptFile = ref<File | null>(null)
function pickReceipt(e: Event) { receiptFile.value = (e.target as HTMLInputElement).files?.[0] || null }
async function uploadReceipt(id: number) {
  const fd = new FormData(); fd.append('file', receiptFile.value as File)
  try { await api.post(`/finance/expenses/${id}/receipt/`, fd); receiptFile.value = null } catch (e) { toast.error(errMsg(e, 'The receipt could not be attached.')) }
}
async function viewReceipt() {
  try {
    const res = await api.get(`/finance/expenses/${editing.value}/receipt/`, { responseType: 'blob' })
    const href = URL.createObjectURL(res.data); window.open(href, '_blank'); setTimeout(() => URL.revokeObjectURL(href), 60000)
  } catch (e) { toast.error(errMsg(e)) }
}
async function removeReceipt() {
  if (!confirm('Remove the attached receipt?')) return
  try { await api.delete(`/finance/expenses/${editing.value}/receipt/`); form.has_receipt = false; toast.success('Receipt removed') } catch (e) { toast.error(errMsg(e)) }
}
function onSupplier() { const s = suppliers.value.find(x => x.id === form.supplier); if (s && !form.paid_to) form.paid_to = s.name }

async function removeEntry() {
  if (!editing.value || !confirm(`Delete this ${entryWord.value}? This cannot be undone.`)) return
  try { await api.delete(`${endpoint.value}${editing.value}/`); toast.success('Deleted'); panel.value = false; await loadEntries() } catch (e) { toast.error(errMsg(e)) }
}

// ── types ──
const newIncomeType = reactive({ name: '', description: '' }); const newExpenseType = reactive({ name: '', description: '' })
async function addType(kind: 'income' | 'expense') {
  const f = kind === 'income' ? newIncomeType : newExpenseType
  if (!f.name.trim()) return toast.error('Give the type a name.')
  try { await api.post(`/finance/${kind}-types/`, { ...f, is_active: true }); f.name = ''; f.description = ''; toast.success('Type added'); await loadTypes() } catch (e) { toast.error(errMsg(e)) }
}
async function patchType(kind: 'income' | 'expense', t: any, fields: string[]) {
  const body: any = {}; fields.forEach(f => (body[f] = t[f]))
  try { await api.patch(`/finance/${kind}-types/${t.id}/`, body); toast.success('Saved') } catch (e) { toast.error(errMsg(e)); await loadTypes() }
}
async function deleteType(kind: 'income' | 'expense', t: any) {
  if (!confirm(`Delete the type "${t.name}"?`)) return
  try { await api.delete(`/finance/${kind}-types/${t.id}/`); toast.success('Deleted'); await loadTypes() } catch (e) { toast.error(errMsg(e)) }
}

// ── reports ──
const rep = reactive({ kind: 'income', group: 'month', date_from: '', date_to: '' })
const report = ref<any>(null); const repBusy = ref(false)
function repParams() { const p: any = { kind: rep.kind, group: rep.group }; if (rep.date_from) p.date_from = rep.date_from; if (rep.date_to) p.date_to = rep.date_to; return p }
async function runReport() { repBusy.value = true; try { report.value = (await api.get('/finance/report/', { params: repParams() })).data } catch (e) { toast.error(errMsg(e)) } finally { repBusy.value = false } }
function quick(which: string) {
  const d = new Date(); const iso = (x: Date) => x.toISOString().slice(0, 10)
  if (which === 'today') { rep.date_from = rep.date_to = iso(d); rep.group = 'day' }
  if (which === 'week') { const s = new Date(d); s.setDate(d.getDate() - ((d.getDay() + 6) % 7)); rep.date_from = iso(s); rep.date_to = iso(d); rep.group = 'day' }
  if (which === 'month') { rep.date_from = iso(new Date(d.getFullYear(), d.getMonth(), 1)); rep.date_to = iso(d); rep.group = 'day' }
  if (which === 'all') { rep.date_from = ''; rep.date_to = ''; rep.group = 'overall' }
  runReport()
}
async function exportReport(file: string) {
  try { if (file === 'print') await openPdf('/finance/report/', repParams()); else await downloadFile('/finance/report/', { ...repParams(), file }, `${rep.kind}-report`) } catch (e) { toast.error(errMsg(e)) }
}
async function exportEntries(kind: string, file: string) {
  const p: any = { file }; if (range.date_from) p.date_from = range.date_from; if (range.date_to) p.date_to = range.date_to
  try { if (file === 'print') await openPdf(`/finance/export/${kind}/`, p); else await downloadFile(`/finance/export/${kind}/`, p, kind) } catch (e) { toast.error(errMsg(e)) }
}
async function exportCanteen(file: string) {
  const p: any = { file }; if (range.date_from) p.date_from = range.date_from; if (range.date_to) p.date_to = range.date_to
  try { if (file === 'print') await openPdf('/finance/canteen-report/', p); else await downloadFile('/finance/canteen-report/', p, 'canteen-report') } catch (e) { toast.error(errMsg(e)) }
}

watch(tab, t => { q.value = ''; range.type = ''; if (t === 'expenses' || t === 'approvals') loadTypes(); if (['income', 'expenses', 'canteen', 'canteen_report'].includes(t)) loadEntries(); if (t === 'reports' && !report.value) runReport() })
onMounted(async () => {
  try { await loadTypes(); classes.value = rows((await api.get('/classes/?page_size=200')).data) } catch (e: any) { loadError.value = errMsg(e) }
  if (['income', 'expenses', 'canteen', 'canteen_report'].includes(tab.value)) loadEntries()
  if (tab.value === 'reports') runReport()
})
</script>

<template>
  <div>
    <PageHeader eyebrow="Accounts" :title="pageTitle" :subtitle="pageSubtitle">
      <button v-if="['income','expenses','canteen'].includes(tab) && (tab !== 'canteen' || auth.canteen.write)" class="ui-btn ui-btn-primary" @click="openNew"><i class="fa-solid fa-plus"></i> {{ tab === 'income' ? 'Add income' : tab === 'expenses' ? 'Add expense' : 'Record canteen money' }}</button>
    </PageHeader>
    <div v-if="loadError" class="ui-alert ui-alert-danger">{{ loadError }}</div>

    <AccountsTools v-if="TOOL_TABS.includes(tab)" :tab="(tab as any)" @changed="loadTypes()" />
    <LedgerTools v-if="tab === 'books'" />
    <AssetTools v-if="ASSET_TABS.includes(tab)" :view="tab === 'depreciation' ? 'depreciation' : tab === 'asset_categories' ? 'categories' : 'register'" />

    <!-- ENTRY LISTS -->
    <template v-if="['income','expenses','canteen'].includes(tab)">
      <Toolbar v-model="q" placeholder="Search…">
        <select v-if="tab === 'income'" class="pill" v-model="range.type" @change="loadEntries"><option value="">All types</option><option v-for="t in incomeTypes" :key="t.id" :value="t.id">{{ t.name }}</option></select>
        <select v-if="tab === 'expenses'" class="pill" v-model="range.type" @change="loadEntries"><option value="">All types</option><option v-for="t in expenseTypes" :key="t.id" :value="t.id">{{ t.name }}</option></select>
        <label class="pill date">From <input type="date" v-model="range.date_from" @change="loadEntries" /></label>
        <label class="pill date">To <input type="date" v-model="range.date_to" @change="loadEntries" /></label>
        <button v-if="range.date_from || range.date_to" class="pill" @click="range.date_from = ''; range.date_to = ''; loadEntries()">Clear dates</button>
        <span class="grow"></span>
        <ExportMenu @pick="f => exportEntries(tab === 'expenses' ? 'expense' : tab, f)" />
      </Toolbar>
      <DataTable v-if="tab === 'income'" :cols="incomeCols" :rows="incomeRows" :loading="loading" clickable empty="No income recorded for these dates." @row="openEdit">
        <template #date="{ value }">{{ fmtDate(value) }}</template>
        <template #amount="{ value }"><b>{{ ghs(value) }}</b></template>
      </DataTable>
      <DataTable v-if="tab === 'expenses'" :cols="expenseCols" :rows="expenseRows" :loading="loading" clickable empty="No expenses recorded for these dates." @row="openEdit">
        <template #date="{ value }">{{ fmtDate(value) }}</template>
        <template #status="{ row }"><span class="ui-badge" :class="STATUS_TONE[row.status]">{{ row.status === 'pending' ? 'Waiting' : row.status_display }}</span> <i v-if="row.has_receipt" class="fa-solid fa-paperclip" title="Receipt attached"></i></template>
        <template #amount="{ value }"><b>{{ ghs(value) }}</b></template>
      </DataTable>
      <DataTable v-if="tab === 'canteen'" :cols="canteenCols" :rows="canteenRows" :loading="loading" clickable empty="No canteen money recorded for these dates." @row="openEdit">
        <template #date="{ value }">{{ fmtDate(value) }}</template>
        <template #amount="{ value }"><b>{{ ghs(value) }}</b></template>
      </DataTable>
      <p class="ui-hint total-line">Total shown: <b>{{ ghs(total(tab === 'income' ? incomeRows : tab === 'expenses' ? expenseRows : canteenRows)) }}</b></p>
    </template>

    <!-- CANTEEN REPORT -->
    <template v-if="tab === 'canteen_report'">
      <Toolbar>
        <label class="pill date">From <input type="date" v-model="range.date_from" @change="loadCanteenReport" /></label>
        <label class="pill date">To <input type="date" v-model="range.date_to" @change="loadCanteenReport" /></label>
        <button v-if="range.date_from || range.date_to" class="pill" @click="range.date_from = ''; range.date_to = ''; loadCanteenReport()">Clear dates</button>
        <span class="grow"></span>
        <ExportMenu label="Export report" @pick="exportCanteen" />
      </Toolbar>
      <div v-if="!canteenReport" class="ui-hint">Loading…</div>
      <div v-if="canteenReport" class="kpis">
        <div class="ui-card kpi"><small>Today</small><b>{{ ghs(canteenReport.today) }}</b></div>
        <div class="ui-card kpi"><small>This week</small><b>{{ ghs(canteenReport.week) }}</b></div>
        <div class="ui-card kpi"><small>This month</small><b>{{ ghs(canteenReport.month) }}</b></div>
        <div class="ui-card kpi"><small>{{ range.date_from || range.date_to ? 'Selected dates' : 'Last 30 days' }}</small><b>{{ ghs(canteenReport.total) }}</b></div>
      </div>
      <div v-if="canteenReport" class="grid2">
        <section class="ui-card pad">
          <h3 class="ui-h2">Canteen by day</h3>
          <p v-if="!canteenReport.by_day.length" class="ui-hint">No canteen money recorded for these dates.</p>
          <div v-for="d in canteenReport.by_day" :key="d.date" class="kv"><span>{{ fmtDate(d.date) }} · {{ d.pupils || 0 }} pupils</span><b>{{ ghs(d.total) }}</b></div>
        </section>
        <section class="ui-card pad">
          <h3 class="ui-h2">Canteen by class</h3>
          <p v-if="!canteenReport.by_class.length" class="ui-hint">No canteen money recorded for these dates.</p>
          <div v-for="c in canteenReport.by_class" :key="c.class_name" class="kv"><span>{{ c.class_name }} · {{ c.pupils || 0 }} pupils</span><b>{{ ghs(c.total) }}</b></div>
        </section>
      </div>
    </template>

    <!-- REPORTS -->
    <template v-if="tab === 'reports'">
      <section class="ui-card pad">
        <div class="rep-form">
          <div class="ui-field"><label class="ui-label">Report</label><div class="ui-select-wrap"><select class="ui-select" v-model="rep.kind" @change="runReport"><option value="income">Income (fees, other income, canteen)</option><option value="expense">Expenses</option></select></div></div>
          <div class="ui-field"><label class="ui-label">Group by</label><div class="ui-select-wrap"><select class="ui-select" v-model="rep.group" @change="runReport"><option value="day">Day</option><option value="week">Week</option><option value="month">Month</option><option value="overall">Overall</option></select></div></div>
          <div class="ui-field"><label class="ui-label">From</label><input class="ui-input" type="date" v-model="rep.date_from" @change="runReport" /></div>
          <div class="ui-field"><label class="ui-label">To</label><input class="ui-input" type="date" v-model="rep.date_to" @change="runReport" /></div>
        </div>
        <div class="quick">
          <button class="pill" @click="quick('today')">Today</button><button class="pill" @click="quick('week')">This week</button>
          <button class="pill" @click="quick('month')">This month</button><button class="pill" @click="quick('all')">Overall</button>
          <span class="grow"></span>
          <ExportMenu @pick="exportReport" />
        </div>
      </section>
      <div v-if="repBusy" class="ui-hint">Working…</div>
      <div v-else-if="report" class="ui-card rep-table">
        <table>
          <thead><tr><th>Period</th><th v-for="t in report.types" :key="t" class="r">{{ t }}</th><th class="r">Total</th></tr></thead>
          <tbody>
            <tr v-if="!report.rows.length"><td :colspan="report.types.length + 2" class="ui-hint">Nothing recorded for these dates.</td></tr>
            <tr v-for="r in report.rows" :key="r.key"><td>{{ r.label }}</td><td v-for="t in report.types" :key="t" class="r">{{ Number(r.by_type[t]) ? ghs(r.by_type[t]) : '—' }}</td><td class="r"><b>{{ ghs(r.total) }}</b></td></tr>
          </tbody>
          <tfoot v-if="report.rows.length"><tr><td>Total</td><td v-for="t in report.types" :key="t" class="r">{{ ghs(report.rows.reduce((a: number, r: any) => a + Number(r.by_type[t] || 0), 0)) }}</td><td class="r">{{ ghs(report.total) }}</td></tr></tfoot>
        </table>
      </div>
    </template>

    <!-- TYPES -->
    <template v-if="tab === 'types'">
      <div class="grid2">
        <section v-for="kind in (['income', 'expense'] as const)" :key="kind" class="ui-card pad">
          <h3 class="ui-h2">{{ kind === 'income' ? 'Income types' : 'Expense types' }}</h3>
          <p class="ui-hint">{{ kind === 'income' ? 'e.g. Uniform sales, Books sales, Donations, Hall rental.' : 'e.g. Student desks, Utilities, Repairs, Stationery.' }}</p>
          <table class="types">
            <thead><tr><th>Name</th><th>Description</th><th>Entries</th><th>Active</th><th></th></tr></thead>
            <tbody>
              <tr v-for="t in (kind === 'income' ? incomeTypes : expenseTypes)" :key="t.id">
                <td><input class="ui-input xs" v-model="t.name" @blur="patchType(kind, t, ['name'])" /></td>
                <td><input class="ui-input xs" v-model="t.description" @blur="patchType(kind, t, ['description'])" /></td>
                <td>{{ t.entries }}</td>
                <td><input type="checkbox" v-model="t.is_active" @change="patchType(kind, t, ['is_active'])" /></td>
                <td><button class="ui-btn ui-btn-ghost xs" title="Delete" :disabled="t.entries > 0" @click="deleteType(kind, t)"><i class="fa-regular fa-trash-can"></i></button></td>
              </tr>
            </tbody>
          </table>
          <div class="add-row">
            <input class="ui-input" :placeholder="kind === 'income' ? 'New income type' : 'New expense type'" v-model="(kind === 'income' ? newIncomeType : newExpenseType).name" @keyup.enter="addType(kind)" />
            <input class="ui-input" placeholder="Description (optional)" v-model="(kind === 'income' ? newIncomeType : newExpenseType).description" />
            <button class="ui-btn ui-btn-primary" @click="addType(kind)"><i class="fa-solid fa-plus"></i> Add</button>
          </div>
        </section>
      </div>
    </template>

    <SidePanel :open="panel" :title="(editing ? 'Edit ' : 'New ') + entryWord" @close="panel = false">
      <div class="formgrid">
        <div v-if="tab === 'income'" class="ui-field span2"><label class="ui-label">Income type <em>*</em></label><div class="ui-select-wrap"><select class="ui-select" v-model="form.income_type"><option v-for="t in incomeTypes.filter(x => x.is_active || x.id === form.income_type)" :key="t.id" :value="t.id">{{ t.name }}</option></select></div></div>
        <div v-if="tab === 'expenses'" class="ui-field span2"><label class="ui-label">Expense type <em>*</em></label><div class="ui-select-wrap"><select class="ui-select" v-model="form.expense_type"><option v-for="t in expenseTypes.filter(x => x.is_active || x.id === form.expense_type)" :key="t.id" :value="t.id">{{ t.name }}</option></select></div></div>
        <div v-if="tab === 'canteen'" class="ui-field span2"><label class="ui-label">Class</label><div class="ui-select-wrap"><select class="ui-select" v-model="form.school_class"><option value="">Whole school / not set</option><option v-for="c in classes" :key="c.id" :value="c.id">{{ c.name }}</option></select></div></div>
        <div class="ui-field"><label class="ui-label">Amount (GHS) <em>*</em></label><input class="ui-input" type="number" min="0" step="0.01" v-model="form.amount" /></div>
        <div class="ui-field"><label class="ui-label">Date</label><input class="ui-input" type="date" v-model="form.date" /></div>
        <div v-if="tab === 'income'" class="ui-field span2"><label class="ui-label">Received from</label><input class="ui-input" v-model="form.received_from" placeholder="e.g. Parent of Ama Mensah" /></div>
        <div v-if="tab === 'expenses'" class="ui-field"><label class="ui-label">Supplier <span class="ui-opt">optional</span></label><div class="ui-select-wrap"><select class="ui-select" v-model="form.supplier" @change="onSupplier"><option :value="null">Not a listed supplier</option><option v-for="s in suppliers.filter(x => x.is_active || x.id === form.supplier)" :key="s.id" :value="s.id">{{ s.name }}</option></select></div></div>
        <div v-if="tab === 'expenses'" class="ui-field"><label class="ui-label">Paid to</label><input class="ui-input" v-model="form.paid_to" placeholder="e.g. Kofi Carpentry Works" /></div>
        <div v-if="tab === 'canteen'" class="ui-field"><label class="ui-label">Pupils who paid</label><input class="ui-input" type="number" min="0" v-model.number="form.pupils" /></div>
        <div class="ui-field"><label class="ui-label">Method</label><div class="ui-select-wrap"><select class="ui-select" v-model="form.method"><option v-for="m in METHODS" :key="m[0]" :value="m[0]">{{ m[1] }}</option></select></div></div>
        <div v-if="accounts.length" class="ui-field"><label class="ui-label">{{ tab === 'expenses' ? 'Paid from' : 'Paid into' }}</label><div class="ui-select-wrap"><select class="ui-select" v-model="form.account"><option :value="null">By method (automatic)</option><option v-for="a in accounts.filter(x => x.is_active || x.id === form.account)" :key="a.id" :value="a.id">{{ a.name }}</option></select></div></div>
        <div v-if="tab !== 'canteen'" class="ui-field"><label class="ui-label">Reference <span class="ui-opt">receipt / cheque no.</span></label><input class="ui-input" v-model="form.reference" /></div>
        <div v-if="tab !== 'canteen'" class="ui-field span2"><label class="ui-label">Description</label><input class="ui-input" v-model="form.description" /></div>
        <div v-else class="ui-field span2"><label class="ui-label">Notes</label><input class="ui-input" v-model="form.notes" /></div>
        <div v-if="tab === 'expenses'" class="ui-field span2"><label class="ui-label">Receipt / invoice from supplier <span class="ui-opt">PDF, JPG or PNG, up to 5 MB</span></label>
          <div class="rcpt"><input type="file" accept=".pdf,.jpg,.jpeg,.png" @change="pickReceipt" />
            <template v-if="editing && form.has_receipt"><button type="button" class="ui-btn ui-btn-ghost xs" @click="viewReceipt"><i class="fa-solid fa-paperclip"></i> View attached</button><button type="button" class="ui-btn ui-btn-ghost xs danger" @click="removeReceipt">Remove</button></template></div></div>
        <div v-if="tab === 'expenses' && editing && form.status && form.status !== 'approved'" class="ui-alert span2" :class="form.status === 'pending' ? 'ui-alert-warning' : 'ui-alert-danger'">{{ form.status === 'pending' ? 'Waiting for the head or an administrator to approve.' : `Rejected${form.approved_by_name ? ' by ' + form.approved_by_name : ''}: ${form.decision_note}` }} Not counted in totals until approved.</div>
        <p v-if="editing && form.recorded_by_name" class="ui-hint span2">Recorded by {{ form.recorded_by_name }}<template v-if="form.approved_by_name && form.status === 'approved'"> · approved by {{ form.approved_by_name }}</template>.</p>
      </div>
      <template #footer>
        <button v-if="editing" class="ui-btn ui-btn-ghost danger" @click="removeEntry"><i class="fa-regular fa-trash-can"></i> Delete</button>
        <span class="grow"></span>
        <button class="ui-btn ui-btn-ghost" @click="panel = false">Cancel</button>
        <button class="ui-btn ui-btn-primary" :disabled="saving" @click="saveEntry"><span v-if="saving" class="ui-spin"></span><template v-else>{{ editing ? 'Save changes' : 'Save' }}</template></button>
      </template>
    </SidePanel>
  </div>
</template>

<style scoped>
.acc-tabs { display:flex; flex-wrap:wrap; gap:8px; margin-bottom:16px; }
.acc-tabs button { display:inline-flex; align-items:center; gap:8px; height:38px; padding:0 14px; border-radius:10px; border:1.5px solid var(--nis-line-2); background:#fff; color:var(--nis-ink-2); font:inherit; font-size:13px; font-weight:700; cursor:pointer; }
.acc-tabs button.on { background:var(--nis-navy); color:#fff; border-color:var(--nis-navy); }
.periods { display:grid; grid-template-columns:repeat(auto-fill, minmax(220px, 1fr)); gap:12px; margin-bottom:14px; }
.period { padding:14px 16px; display:flex; flex-direction:column; gap:6px; }
.period small { font-size:11px; text-transform:uppercase; letter-spacing:.06em; color:var(--nis-muted); font-weight:700; }
.row { display:flex; justify-content:space-between; font-size:13px; } .row.sub { font-size:11px; color:var(--nis-muted); } .row.net { border-top:1px solid var(--nis-line); padding-top:6px; }
.in { color:#15803d; } .out { color:#b91c1c; }
.grid2 { display:grid; grid-template-columns:repeat(auto-fit, minmax(340px, 1fr)); gap:14px; margin-top:14px; }
.pad { padding:16px 18px; } .mt { margin-top:14px; }
.bars { display:flex; align-items:flex-end; gap:6px; height:170px; padding-top:8px; }
.bar-col { flex:1; display:flex; flex-direction:column; align-items:center; gap:4px; height:100%; }
.bar-pair { flex:1; width:100%; display:flex; align-items:flex-end; justify-content:center; gap:2px; }
.b { width:40%; border-radius:3px 3px 0 0; min-height:1px; } .b.in { background:#22c55e; } .b.out { background:#ef4444; }
.bar-col small { font-size:10px; color:var(--nis-muted); }
.legend { display:flex; gap:8px; align-items:center; margin-top:6px; } .dot { width:10px; height:10px; border-radius:3px; display:inline-block; } .dot.in { background:#22c55e; } .dot.out { background:#ef4444; }
.hbar { display:grid; grid-template-columns:140px 1fr 110px; gap:8px; align-items:center; font-size:13px; margin:6px 0; }
.hbar div { background:var(--nis-line); border-radius:4px; height:10px; overflow:hidden; } .hbar i { display:block; height:100%; background:#ef4444; }
.hbar b { text-align:right; }
.kv { display:flex; justify-content:space-between; gap:10px; font-size:13px; padding:6px 0; border-bottom:1px solid var(--nis-line); } .kv em { color:var(--nis-muted); font-style:normal; }
.kpis { display:grid; grid-template-columns:repeat(auto-fill, minmax(180px, 1fr)); gap:12px; margin-bottom:12px; }
.kpi { padding:12px 14px; } .kpi small { display:block; font-size:11px; color:var(--nis-muted); text-transform:uppercase; font-weight:700; } .kpi b { font-size:20px; color:var(--nis-navy); }
.pill.date { display:inline-flex; align-items:center; gap:6px; } .pill.date input { border:0; background:transparent; font:inherit; }
.grow { flex:1; }
.total-line { text-align:right; margin-top:8px; }
.head-row { display:flex; justify-content:space-between; align-items:center; }
.rep-form { display:grid; grid-template-columns:repeat(auto-fit, minmax(180px, 1fr)); gap:12px; }
.quick { display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; align-items:center; }
.rep-table { margin-top:14px; overflow:auto; }
.rep-table table, .types { width:100%; border-collapse:collapse; font-size:13px; }
.rep-table th, .rep-table td, .types th, .types td { padding:8px 10px; border-bottom:1px solid var(--nis-line); text-align:left; }
.rep-table thead th, .types thead th { background:var(--nis-surface-2, #f5f7fb); color:var(--nis-navy); font-weight:700; }
.rep-table tfoot td { font-weight:800; }
.r { text-align:right !important; }
.add-row { display:grid; grid-template-columns:1fr 1fr auto; gap:8px; margin-top:12px; }
.formgrid { display:grid; grid-template-columns:1fr 1fr; gap:12px; } .span2 { grid-column:1/-1; }
.danger { color:#b91c1c; }
.count { background:#f59e0b; color:#fff; border-radius:999px; font-size:11px; padding:0 7px; margin-left:4px; }
.rcpt { display:flex; flex-wrap:wrap; gap:8px; align-items:center; font-size:13px; }
.pill { height:38px; padding:0 14px; border-radius:12px; border:1.5px solid var(--nis-line-2); background:#fff; font:inherit; font-size:13px; font-weight:600; color:var(--nis-ink-2); cursor:pointer; display:inline-flex; align-items:center; gap:6px; } select.pill { padding-right:30px; appearance:auto; }
</style>
