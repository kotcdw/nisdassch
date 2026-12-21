<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api } from '@/lib/api'
import { rows, ghs, fmtDate, today } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'
import { useAuthStore } from '@/stores/auth'
import { downloadFile, openPdf } from '@/lib/download'
import ExportMenu from '@/components/app/ExportMenu.vue'

const props = defineProps<{ tab: 'approvals' | 'banks' | 'transfers' | 'reconcile' | 'cashbook' | 'budgets' | 'suppliers' | 'statement' | 'settings' }>()
const emit = defineEmits<{ (e: 'changed'): void }>()
const toast = useToast()
const auth = useAuthStore() as any
const isAdmin = computed(() => !!(auth.user?.is_school_admin ?? ['superadmin', 'head', 'admin'].includes(auth.user?.role)))
const terms = ref<any[]>([]); const years = ref<any[]>([]); const expenseTypes = ref<any[]>([])
const termName = (t: any) => `${t.name_display || t.name} ${t.academic_year_name || ''}`.trim()
async function lookups() {
  if (terms.value.length) return
  const [t, y, e] = await Promise.all([api.get('/terms/'), api.get('/academic-years/'), api.get('/finance/expense-types/')])
  terms.value = rows(t.data); years.value = rows(y.data); expenseTypes.value = rows(e.data)
}

// ───────── approvals ─────────
const pending = ref<any[]>([]); const decisionNote = reactive<Record<number, string>>({})
async function loadPending() { pending.value = rows((await api.get('/finance/expenses/', { params: { status: 'pending', page_size: 500 } })).data) }
async function decide(e: any, action: 'approve' | 'reject') {
  if (action === 'reject' && !(decisionNote[e.id] || '').trim()) return toast.error('Write why it is rejected.')
  try { await api.post(`/finance/expenses/${e.id}/decision/`, { action, note: decisionNote[e.id] || '' }); toast.success(action === 'approve' ? 'Approved' : 'Rejected'); await loadPending(); emit('changed') } catch (err) { toast.error(errMsg(err)) }
}
async function viewReceipt(id: number) {
  try { const res = await api.get(`/finance/expenses/${id}/receipt/`, { responseType: 'blob' }); const h = URL.createObjectURL(res.data); window.open(h, '_blank'); setTimeout(() => URL.revokeObjectURL(h), 60000) } catch (e) { toast.error(errMsg(e)) }
}

// ───────── cash & bank ─────────
const accts = ref<any>({ accounts: [], unassigned: 0, total: 0 })
const newAcct = reactive({ name: '', kind: 'bank', bank_name: '', account_number: '', opening_balance: '', opening_date: today(), methods: '' })
async function loadAccounts() { accts.value = (await api.get('/finance/accounts/')).data }
async function addAccount() {
  if (!newAcct.name.trim()) return toast.error('Name the account.')
  try { await api.post('/finance/accounts/', { ...newAcct, opening_balance: newAcct.opening_balance || 0 }); Object.assign(newAcct, { name: '', bank_name: '', account_number: '', opening_balance: '', methods: '' }); await loadAccounts(); emit('changed'); toast.success('Account added') } catch (e) { toast.error(errMsg(e)) }
}
async function patchAccount(a: any, fields: string[]) { const b: any = {}; fields.forEach(f => (b[f] = a[f])); try { await api.patch(`/finance/accounts/${a.id}/`, b); toast.success('Saved'); await loadAccounts() } catch (e) { toast.error(errMsg(e)); loadAccounts() } }
const book = reactive<any>({ account: '', date_from: '', date_to: '', data: null })
async function loadBook() {
  if (!book.account) { book.data = null; return }
  const p: any = {}; if (book.date_from) p.date_from = book.date_from; if (book.date_to) p.date_to = book.date_to
  try { book.data = (await api.get(`/finance/accounts/${book.account}/book/`, { params: p })).data } catch (e) { toast.error(errMsg(e)) }
}
async function bookFile(file: string) {
  const p: any = {}; if (book.date_from) p.date_from = book.date_from; if (book.date_to) p.date_to = book.date_to
  try { if (file === 'print') await openPdf(`/finance/accounts/${book.account}/book/`, p); else await downloadFile(`/finance/accounts/${book.account}/book/`, { ...p, file }, 'cash-book') } catch (e) { toast.error(errMsg(e)) }
}
const transfers = ref<any[]>([]); const tr = reactive({ from_account: '', to_account: '', amount: '', date: today(), reference: '', note: '' })
async function loadTransfers() { transfers.value = rows((await api.get('/finance/transfers/', { params: { page_size: 20 } })).data) }
async function addTransfer() {
  if (!tr.from_account || !tr.to_account || !(Number(tr.amount) > 0)) return toast.error('Choose both accounts and an amount.')
  try { await api.post('/finance/transfers/', tr); Object.assign(tr, { amount: '', reference: '', note: '' }); toast.success('Transfer recorded'); await Promise.all([loadTransfers(), loadAccounts()]); loadBook() } catch (e) { toast.error(errMsg(e)) }
}
async function delTransfer(t: any) { if (!confirm('Delete this transfer?')) return; try { await api.delete(`/finance/transfers/${t.id}/`); await Promise.all([loadTransfers(), loadAccounts()]) } catch (e) { toast.error(errMsg(e)) } }
const recs = ref<any[]>([]); const rec = reactive({ account: '', statement_date: today(), statement_balance: '', notes: '' })
async function loadRecs() { recs.value = rows((await api.get('/finance/reconciliations/')).data) }
async function addRec() {
  if (!rec.account || rec.statement_balance === '') return toast.error('Choose the account and enter the balance on the statement.')
  try {
    const { data } = await api.post('/finance/reconciliations/', rec)
    const diff = Number(data.difference)
    if (Math.abs(diff) < 0.005) toast.success('Balanced: the statement agrees with the books.')
    else toast.error(`Difference of ${ghs(diff)}: look for missing or wrong entries.`)
    rec.statement_balance = ''; rec.notes = ''; await loadRecs()
  } catch (e) { toast.error(errMsg(e)) }
}

// ───────── budgets ─────────
const bud = reactive({ period: 'term', term: '', year: '' }); const budget = ref<any>(null); const newBud = reactive({ expense_type: '', amount: '' })
async function loadBudget() {
  const p: any = bud.period === 'term' ? { term: bud.term } : { year: bud.year }
  if (!p.term && !p.year) return
  try { budget.value = (await api.get('/finance/budget-report/', { params: p })).data } catch (e) { toast.error(errMsg(e)) }
}
async function setBudget(row: any, amount: string) {
  const n = Number(amount); if (!(n >= 0)) return toast.error('Enter an amount.')
  try {
    if (row.budget_id) await api.patch(`/finance/budgets/${row.budget_id}/`, { amount: n.toFixed(2) })
    else await api.post('/finance/budgets/', { expense_type: row.expense_type, amount: n.toFixed(2), ...(bud.period === 'term' ? { term: bud.term } : { academic_year: bud.year }) })
    toast.success('Budget saved'); await loadBudget()
  } catch (e) { toast.error(errMsg(e)) }
}
async function addBudget() {
  if (!newBud.expense_type || newBud.amount === '') return toast.error('Choose the expense type and amount.')
  await setBudget({ expense_type: Number(newBud.expense_type), budget_id: null }, newBud.amount); newBud.expense_type = ''; newBud.amount = ''
}
async function budgetFile(file: string) {
  const p: any = bud.period === 'term' ? { term: bud.term } : { year: bud.year }
  try { if (file === 'print') await openPdf('/finance/budget-report/', p); else await downloadFile('/finance/budget-report/', { ...p, file }, 'budget') } catch (e) { toast.error(errMsg(e)) }
}
const budgetTypesLeft = computed(() => expenseTypes.value.filter(t => !(budget.value?.rows || []).some((r: any) => r.expense_type === t.id && r.budget_id)))

// ───────── suppliers ─────────
const sups = ref<any[]>([]); const sup = reactive<any>({ id: 0, name: '', contact_person: '', phone: '', email: '', address: '', tin: '', notes: '', is_active: true }); const supOpen = ref(false)
async function loadSups() { sups.value = rows((await api.get('/finance/suppliers/')).data) }
function editSup(s: any) { Object.assign(sup, { id: 0, name: '', contact_person: '', phone: '', email: '', address: '', tin: '', notes: '', is_active: true }, s || {}); supOpen.value = true }
async function saveSup() {
  if (!sup.name.trim()) return toast.error('Enter the supplier name.')
  try { const body = { ...sup }; delete body.total_paid; if (sup.id) await api.patch(`/finance/suppliers/${sup.id}/`, body); else await api.post('/finance/suppliers/', body); supOpen.value = false; toast.success('Supplier saved'); await loadSups(); emit('changed') } catch (e) { toast.error(errMsg(e)) }
}
async function delSup() { if (!confirm(`Delete ${sup.name}?`)) return; try { await api.delete(`/finance/suppliers/${sup.id}/`); supOpen.value = false; await loadSups() } catch (e) { toast.error(errMsg(e)) } }

// ───────── statement ─────────
const st = reactive({ term: '', date_from: '', date_to: '', payroll: true }); const stmt = ref<any>(null)
function stParams() { const p: any = { payroll: st.payroll ? 1 : 0 }; if (st.date_from || st.date_to) { if (st.date_from) p.date_from = st.date_from; if (st.date_to) p.date_to = st.date_to } else if (st.term) p.term = st.term; return p }
async function loadStmt() { try { stmt.value = (await api.get('/finance/statement/', { params: stParams() })).data } catch (e) { toast.error(errMsg(e)) } }
async function stFile(file: string) { try { if (file === 'print') await openPdf('/finance/statement/', stParams()); else await downloadFile('/finance/statement/', { ...stParams(), file }, 'income-expenditure') } catch (e) { toast.error(errMsg(e)) } }

// ───────── settings ─────────
const fs = reactive<any>({ lock_date: '', approval_threshold: '0' })
async function loadSettings() { Object.assign(fs, (await api.get('/finance/settings/')).data); fs.lock_date = fs.lock_date || '' }
async function saveSettings() {
  try { Object.assign(fs, (await api.patch('/finance/settings/', { lock_date: fs.lock_date || null, approval_threshold: fs.approval_threshold || 0 })).data); fs.lock_date = fs.lock_date || ''; toast.success('Saved') } catch (e) { toast.error(errMsg(e)) }
}

async function init() {
  try {
    await lookups()
    const cur = terms.value.find(t => t.is_current) || terms.value[0]
    if (props.tab === 'approvals') await loadPending()
    if (props.tab === 'banks') await loadAccounts()
    if (props.tab === 'transfers') await Promise.all([loadAccounts(), loadTransfers()])
    if (props.tab === 'reconcile') await Promise.all([loadAccounts(), loadRecs()])
    if (props.tab === 'cashbook') { await loadAccounts(); if (!book.account && accts.value.accounts.length) { book.account = String(accts.value.accounts[0].id); loadBook() } }
    if (props.tab === 'budgets') { if (!bud.term && cur) bud.term = String(cur.id); if (!bud.year && years.value.length) bud.year = String((years.value.find(y => y.is_current) || years.value[0]).id); await loadBudget() }
    if (props.tab === 'suppliers') await loadSups()
    if (props.tab === 'statement') { if (!st.term && cur) st.term = String(cur.id); await loadStmt() }
    if (props.tab === 'settings') await loadSettings()
  } catch (e) { toast.error(errMsg(e)) }
}
watch(() => props.tab, init)
onMounted(init)
</script>

<template>
  <div class="at">
    <!-- APPROVALS -->
    <section v-if="tab === 'approvals'" class="ui-card pad">
      <h3 class="ui-h2">Expenses waiting for approval</h3>
      <p class="ui-hint">Expenses at or above the approval limit (set under "Period lock &amp; approval") recorded by the bursar wait here. They are not counted in any total until approved.</p>
      <p v-if="!pending.length" class="ui-hint">Nothing is waiting.</p>
      <div v-for="e in pending" :key="e.id" class="appr">
        <div class="appr-main">
          <b>{{ e.type_name }} · {{ ghs(e.amount) }}</b>
          <small>{{ fmtDate(e.date) }}<template v-if="e.supplier_name || e.paid_to"> · {{ e.supplier_name || e.paid_to }}</template> · {{ e.method_display }} · recorded by {{ e.recorded_by_name || '—' }}</small>
          <small v-if="e.description">{{ e.description }}</small>
          <button v-if="e.has_receipt" class="ui-btn ui-btn-ghost xs" @click="viewReceipt(e.id)"><i class="fa-solid fa-paperclip"></i> Receipt</button>
        </div>
        <div v-if="isAdmin" class="appr-act">
          <input class="ui-input" v-model="decisionNote[e.id]" placeholder="Note (needed to reject)" />
          <button class="ui-btn ui-btn-ghost" @click="decide(e, 'reject')">Reject</button>
          <button class="ui-btn ui-btn-green" @click="decide(e, 'approve')"><i class="fa-solid fa-check"></i> Approve</button>
        </div>
        <span v-else class="ui-badge ui-badge-amber">Waiting for the head</span>
      </div>
    </section>

    <!-- CASH & BANK -->
    <template v-if="tab === 'banks'">
      <div class="kpis">
        <div v-for="a in accts.accounts" :key="a.id" class="ui-card kpi" :class="{ off: !a.is_active }"><small>{{ a.kind_display }}</small><b>{{ ghs(a.balance) }}</b><em>{{ a.name }}{{ a.account_number ? ' · ' + a.account_number : '' }}</em></div>
        <div v-if="Number(accts.unassigned)" class="ui-card kpi"><small>Not linked</small><b>{{ ghs(accts.unassigned) }}</b><em>money whose method has no account yet</em></div>
        <div class="ui-card kpi total"><small>All money held</small><b>{{ ghs(accts.total) }}</b></div>
      </div>
        <section class="ui-card pad">
          <h3 class="ui-h2">Accounts</h3>
          <p class="ui-hint">Each payment method lands in an account (e.g. cash → Cash box; bank, momo → GCB current account). Balances start from the opening balance on the opening date.</p>
          <table class="mini">
            <thead><tr><th>Name</th><th>Methods</th><th class="r">Opening</th><th>On</th><th>Active</th></tr></thead>
            <tbody><tr v-for="a in accts.accounts" :key="a.id">
              <td><input class="ui-input xs" v-model="a.name" :disabled="!isAdmin" @blur="patchAccount(a, ['name'])" /></td>
              <td><input class="ui-input xs" v-model="a.methods" :disabled="!isAdmin" placeholder="cash,momo" @blur="patchAccount(a, ['methods'])" /></td>
              <td><input class="ui-input xs r" v-model="a.opening_balance" :disabled="!isAdmin" @blur="patchAccount(a, ['opening_balance'])" /></td>
              <td><input class="ui-input xs" type="date" v-model="a.opening_date" :disabled="!isAdmin" @change="patchAccount(a, ['opening_date'])" /></td>
              <td><input type="checkbox" v-model="a.is_active" :disabled="!isAdmin" @change="patchAccount(a, ['is_active'])" /></td>
            </tr>
            <tr v-if="!accts.accounts.length"><td colspan="5" class="ui-hint">No accounts yet. Add the cash box and each bank or MoMo account.</td></tr></tbody>
          </table>
          <div v-if="isAdmin" class="add6">
            <input class="ui-input" v-model="newAcct.name" placeholder="e.g. GCB current account" />
            <select class="ui-select" v-model="newAcct.kind"><option value="cash">Cash</option><option value="bank">Bank</option><option value="momo">MoMo wallet</option></select>
            <input class="ui-input" v-model="newAcct.methods" placeholder="Methods: bank,momo" />
            <input class="ui-input" v-model="newAcct.opening_balance" placeholder="Opening GHS" inputmode="decimal" />
            <input class="ui-input" type="date" v-model="newAcct.opening_date" title="Opening date" />
            <button class="ui-btn ui-btn-primary" @click="addAccount"><i class="fa-solid fa-plus"></i> Add</button>
          </div>
          <p v-else class="ui-hint">Only the head or an administrator can add accounts.</p>
        </section>
    </template>

    <!-- TRANSFERS -->
    <section v-if="tab === 'transfers'" class="ui-card pad">
          <h3 class="ui-h2">Move money between accounts</h3>
          <p class="ui-hint">e.g. banking the day's cash.</p>
          <div class="add6">
            <select class="ui-select" v-model="tr.from_account"><option value="">From…</option><option v-for="a in accts.accounts" :key="a.id" :value="a.id">{{ a.name }}</option></select>
            <select class="ui-select" v-model="tr.to_account"><option value="">To…</option><option v-for="a in accts.accounts" :key="a.id" :value="a.id">{{ a.name }}</option></select>
            <input class="ui-input" v-model="tr.amount" placeholder="Amount" inputmode="decimal" />
            <input class="ui-input" type="date" v-model="tr.date" />
            <input class="ui-input" v-model="tr.reference" placeholder="Deposit slip no." />
            <button class="ui-btn ui-btn-primary" @click="addTransfer">Move</button>
          </div>
          <table class="mini"><tbody>
            <tr v-for="t in transfers" :key="t.id"><td>{{ fmtDate(t.date) }}</td><td>{{ t.from_name }} → {{ t.to_name }}<small v-if="t.reference">{{ t.reference }}</small></td><td class="r">{{ ghs(t.amount) }}</td><td><button class="ui-btn ui-btn-ghost xs" title="Delete" @click="delTransfer(t)"><i class="fa-regular fa-trash-can"></i></button></td></tr>
            <tr v-if="!transfers.length"><td class="ui-hint">No transfers yet.</td></tr>
          </tbody></table>
    </section>

    <!-- BANK RECONCILIATION -->
    <section v-if="tab === 'reconcile'" class="ui-card pad">
          <h3 class="ui-h2">Reconcile with a bank statement</h3>
          <p class="ui-hint">Enter the closing balance on the bank statement; NISDAS compares it with the books on that date.</p>
          <div class="add6">
            <select class="ui-select" v-model="rec.account"><option value="">Account…</option><option v-for="a in accts.accounts" :key="a.id" :value="a.id">{{ a.name }}</option></select>
            <input class="ui-input" type="date" v-model="rec.statement_date" />
            <input class="ui-input" v-model="rec.statement_balance" placeholder="Statement balance" inputmode="decimal" />
            <input class="ui-input" v-model="rec.notes" placeholder="Notes" />
            <button class="ui-btn ui-btn-primary" @click="addRec">Check</button>
          </div>
          <table class="mini"><thead v-if="recs.length"><tr><th>Date</th><th>Account</th><th class="r">Statement</th><th class="r">Books</th><th class="r">Difference</th></tr></thead><tbody>
            <tr v-for="r in recs" :key="r.id"><td>{{ fmtDate(r.statement_date) }}</td><td>{{ r.account_name }}<small>{{ r.done_by_name }}{{ r.notes ? ' · ' + r.notes : '' }}</small></td><td class="r">{{ ghs(r.statement_balance) }}</td><td class="r">{{ ghs(r.book_balance) }}</td><td class="r" :class="Math.abs(Number(r.difference)) < 0.005 ? 'in' : 'out'"><b>{{ Math.abs(Number(r.difference)) < 0.005 ? 'Balanced' : ghs(r.difference) }}</b></td></tr>
          </tbody></table>
    </section>

    <!-- CASH BOOK -->
    <template v-if="tab === 'cashbook'">
      <section class="ui-card pad">
        <div class="head-row">
          <h3 class="ui-h2">Cash book</h3>
          <div class="row">
            <select class="pill" v-model="book.account" @change="loadBook"><option value="">Choose an account…</option><option v-for="a in accts.accounts" :key="a.id" :value="String(a.id)">{{ a.name }}</option></select>
            <label class="pill date">From <input type="date" v-model="book.date_from" @change="loadBook" /></label>
            <label class="pill date">To <input type="date" v-model="book.date_to" @change="loadBook" /></label>
            <ExportMenu v-if="book.account" @pick="bookFile" />
          </div>
        </div>
        <table v-if="book.data" class="mini">
          <thead><tr><th>Date</th><th>Details</th><th class="r">In</th><th class="r">Out</th><th class="r">Balance</th></tr></thead>
          <tbody>
            <tr class="sub"><td></td><td>Opening balance</td><td></td><td></td><td class="r"><b>{{ ghs(book.data.opening) }}</b></td></tr>
            <tr v-for="(l, i) in book.data.lines" :key="i"><td>{{ fmtDate(l.date) }}</td><td>{{ l.description }}<small v-if="l.ref">{{ l.ref }}</small></td><td class="r in">{{ Number(l.money_in) ? ghs(l.money_in) : '' }}</td><td class="r out">{{ Number(l.money_out) ? ghs(l.money_out) : '' }}</td><td class="r">{{ ghs(l.balance) }}</td></tr>
          </tbody>
          <tfoot><tr><td></td><td>Closing balance</td><td class="r">{{ ghs(book.data.money_in) }}</td><td class="r">{{ ghs(book.data.money_out) }}</td><td class="r">{{ ghs(book.data.closing) }}</td></tr></tfoot>
        </table>
        <p v-else class="ui-hint">Choose an account to see every movement with a running balance.</p>
      </section>
    </template>

    <!-- BUDGETS -->
    <section v-if="tab === 'budgets'" class="ui-card pad">
      <div class="head-row">
        <h3 class="ui-h2">Budget against actual spending</h3>
        <div class="row">
          <select class="pill" v-model="bud.period" @change="loadBudget"><option value="term">Per term</option><option value="year">Whole year</option></select>
          <select v-if="bud.period === 'term'" class="pill" v-model="bud.term" @change="loadBudget"><option v-for="t in terms" :key="t.id" :value="String(t.id)">{{ termName(t) }}</option></select>
          <select v-else class="pill" v-model="bud.year" @change="loadBudget"><option v-for="y in years" :key="y.id" :value="String(y.id)">{{ y.name }}</option></select>
          <ExportMenu @pick="budgetFile" />
        </div>
      </div>
      <template v-if="budget">
        <div class="kpis">
          <div class="ui-card kpi"><small>Budget</small><b>{{ ghs(budget.budget) }}</b></div>
          <div class="ui-card kpi"><small>Spent</small><b>{{ ghs(budget.actual) }}</b></div>
          <div class="ui-card kpi"><small>Remaining</small><b :class="Number(budget.remaining) < 0 ? 'out' : 'in'">{{ ghs(budget.remaining) }}</b></div>
        </div>
        <table class="mini">
          <thead><tr><th>Expense type</th><th class="r">Budget</th><th class="r">Spent</th><th class="r">Remaining</th><th style="width:30%">Used</th></tr></thead>
          <tbody>
            <tr v-for="r in budget.rows" :key="r.expense_type">
              <td>{{ r.name }}</td>
              <td class="r"><input class="ui-input xs r bud" :value="Number(r.budget).toFixed(2)" :disabled="!isAdmin" @change="setBudget(r, ($event.target as HTMLInputElement).value)" /></td>
              <td class="r">{{ ghs(r.actual) }}</td>
              <td class="r" :class="r.over ? 'out' : ''">{{ ghs(r.remaining) }}</td>
              <td><div class="meter"><i :class="{ over: r.over }" :style="{ width: Math.min(100, r.used_pct ?? (Number(r.actual) > 0 ? 100 : 0)) + '%' }"></i></div><small>{{ r.used_pct === null ? (Number(r.actual) > 0 ? 'no budget set' : '') : r.used_pct + '%' }}</small></td>
            </tr>
            <tr v-if="!budget.rows.length"><td colspan="5" class="ui-hint">No budget or spending for this period yet.</td></tr>
          </tbody>
        </table>
        <div v-if="isAdmin" class="add4">
          <select class="ui-select" v-model="newBud.expense_type"><option value="">Add a budget line…</option><option v-for="t in budgetTypesLeft" :key="t.id" :value="t.id">{{ t.name }}</option></select>
          <input class="ui-input" v-model="newBud.amount" placeholder="Amount (GHS)" inputmode="decimal" />
          <button class="ui-btn ui-btn-primary" @click="addBudget"><i class="fa-solid fa-plus"></i> Add</button>
        </div>
        <p v-else class="ui-hint">Only the head or an administrator can set budgets.</p>
      </template>
    </section>

    <!-- SUPPLIERS -->
    <section v-if="tab === 'suppliers'" class="ui-card pad">
      <div class="head-row"><h3 class="ui-h2">Suppliers</h3><button class="ui-btn ui-btn-primary" @click="editSup(null)"><i class="fa-solid fa-plus"></i> Add supplier</button></div>
      <table class="mini">
        <thead><tr><th>Name</th><th>Contact</th><th>Phone</th><th>TIN</th><th class="r">Paid so far</th></tr></thead>
        <tbody>
          <tr v-for="s in sups" :key="s.id" class="click" :class="{ off: !s.is_active }" @click="editSup(s)"><td><b>{{ s.name }}</b></td><td>{{ s.contact_person }}</td><td>{{ s.phone }}</td><td>{{ s.tin }}</td><td class="r">{{ ghs(s.total_paid) }}</td></tr>
          <tr v-if="!sups.length"><td colspan="5" class="ui-hint">No suppliers yet.</td></tr>
        </tbody>
      </table>
      <div v-if="supOpen" class="supform">
        <b class="span2">{{ sup.id ? 'Edit supplier' : 'New supplier' }}</b>
        <input class="ui-input" v-model="sup.name" placeholder="Name *" />
        <input class="ui-input" v-model="sup.contact_person" placeholder="Contact person" />
        <input class="ui-input" v-model="sup.phone" placeholder="Phone" />
        <input class="ui-input" v-model="sup.email" placeholder="Email" />
        <input class="ui-input" v-model="sup.tin" placeholder="TIN" />
        <input class="ui-input" v-model="sup.address" placeholder="Address" />
        <input class="ui-input span2" v-model="sup.notes" placeholder="Notes" />
        <label class="chk"><input type="checkbox" v-model="sup.is_active" /> Active</label>
        <div class="row end span2">
          <button v-if="sup.id" class="ui-btn ui-btn-ghost danger" @click="delSup">Delete</button><span class="grow"></span>
          <button class="ui-btn ui-btn-ghost" @click="supOpen = false">Cancel</button><button class="ui-btn ui-btn-primary" @click="saveSup">Save</button>
        </div>
      </div>
    </section>

    <!-- INCOME & EXPENDITURE -->
    <section v-if="tab === 'statement'" class="ui-card pad">
      <div class="head-row">
        <h3 class="ui-h2">Income &amp; expenditure statement</h3>
        <div class="row">
          <select class="pill" v-model="st.term" @change="st.date_from = ''; st.date_to = ''; loadStmt()"><option value="">All dates</option><option v-for="t in terms" :key="t.id" :value="String(t.id)">{{ termName(t) }}</option></select>
          <label class="pill date">From <input type="date" v-model="st.date_from" @change="loadStmt" /></label>
          <label class="pill date">To <input type="date" v-model="st.date_to" @change="loadStmt" /></label>
          <label class="pill"><input type="checkbox" v-model="st.payroll" @change="loadStmt" /> Include payroll</label>
          <ExportMenu @pick="stFile" />
        </div>
      </div>
      <p class="ui-hint">Cash basis: money actually received and paid out in the period. Payroll comes from HR payroll runs (gross pay plus employer SSNIT); untick it if salaries are also entered as expenses.</p>
      <div v-if="stmt" class="stmt">
        <div>
          <h4>Income</h4>
          <div v-for="r in stmt.income" :key="r.name" class="kv"><span>{{ r.name }}</span><b :class="{ out: Number(r.amount) < 0 }">{{ ghs(r.amount) }}</b></div>
          <div class="kv tot"><span>Total income</span><b class="in">{{ ghs(stmt.total_income) }}</b></div>
          <h4 class="mt">Expenditure</h4>
          <div v-for="r in stmt.expenses" :key="r.name" class="kv"><span>{{ r.name }}</span><b>{{ ghs(r.amount) }}</b></div>
          <div class="kv tot"><span>Total expenditure</span><b class="out">{{ ghs(stmt.total_expenses) }}</b></div>
          <div class="kv grand"><span>{{ Number(stmt.surplus) < 0 ? 'Deficit' : 'Surplus' }}</span><b :class="Number(stmt.surplus) < 0 ? 'out' : 'in'">{{ ghs(stmt.surplus) }}</b></div>
          <p v-if="stmt.pending_expenses" class="ui-hint">{{ stmt.pending_expenses }} expense(s) waiting for approval are not included.</p>
        </div>
        <div>
          <h4>Money held at the end of the period</h4>
          <div v-for="a in stmt.accounts" :key="a.name" class="kv"><span>{{ a.name }}<em v-if="a.kind"> · {{ a.kind }}</em></span><b>{{ ghs(a.balance) }}</b></div>
          <p v-if="!stmt.accounts.length" class="ui-hint">Set up accounts under "Cash &amp; bank" to see balances here.</p>
          <template v-if="stmt.fees_billed">
            <h4 class="mt">Fees for this term</h4>
            <div class="kv"><span>Billed (after discounts)</span><b>{{ ghs(stmt.fees_billed.billed) }}</b></div>
            <div class="kv"><span>Paid</span><b class="in">{{ ghs(stmt.fees_billed.paid) }}</b></div>
            <div class="kv"><span>Still owing</span><b class="out">{{ ghs(stmt.fees_billed.owing) }}</b></div>
          </template>
        </div>
      </div>
    </section>

    <!-- SETTINGS -->
    <section v-if="tab === 'settings'" class="ui-card pad narrow">
      <h3 class="ui-h2">Period lock &amp; expense approval</h3>
      <div class="ui-field"><label class="ui-label">Books closed up to</label><input class="ui-input" type="date" v-model="fs.lock_date" :disabled="!isAdmin" />
        <p class="ui-hint">Once a month or term is checked, close it: nobody can add, change or delete income, expenses, canteen money, payments or transfers dated on or before this day. Clear it to reopen.</p></div>
      <div class="ui-field"><label class="ui-label">Approval needed from (GHS)</label><input class="ui-input" v-model="fs.approval_threshold" inputmode="decimal" :disabled="!isAdmin" />
        <p class="ui-hint">Expenses of this amount or more, recorded by anyone other than the head or an administrator, wait in "Approvals". 0 switches approval off.</p></div>
      <button v-if="isAdmin" class="ui-btn ui-btn-primary" @click="saveSettings">Save</button>
      <p v-else class="ui-hint">Only the head or an administrator can change these.</p>
    </section>
  </div>
</template>

<style scoped>
.pad { padding:16px 18px; } .mt { margin-top:14px; } .narrow { max-width:640px; }
.row { display:flex; flex-wrap:wrap; gap:8px; align-items:center; } .row.end { justify-content:flex-end; } .grow { flex:1; }
.head-row { display:flex; flex-wrap:wrap; gap:10px; justify-content:space-between; align-items:center; margin-bottom:8px; }
.kpis { display:grid; grid-template-columns:repeat(auto-fill, minmax(190px, 1fr)); gap:12px; margin:10px 0 14px; }
.kpi { padding:12px 14px; } .kpi small { display:block; font-size:11px; color:var(--nis-muted); text-transform:uppercase; font-weight:700; } .kpi b { font-size:20px; color:var(--nis-navy); } .kpi em { display:block; font-size:12px; color:var(--nis-muted); font-style:normal; }
.kpi.total { background:var(--nis-navy); } .kpi.total b, .kpi.total small { color:#fff; }
.off { opacity:.55; }
.grid2 { display:grid; grid-template-columns:repeat(auto-fit, minmax(420px, 1fr)); gap:14px; }
table { width:100%; border-collapse:collapse; font-size:13px; }
th, td { padding:6px 8px; border-bottom:1px solid var(--nis-line); text-align:left; vertical-align:top; }
thead th { background:var(--nis-surface-2, #f5f7fb); color:var(--nis-navy); font-weight:700; font-size:12px; }
td small { display:block; color:var(--nis-muted); font-size:11px; }
tfoot td { font-weight:800; } tr.sub td { color:var(--nis-muted); }
.mini { margin-top:10px; }
.r { text-align:right !important; white-space:nowrap; }
.in { color:#15803d; } .out { color:#b91c1c; }
.add6 { display:grid; grid-template-columns:repeat(auto-fit, minmax(110px, 1fr)); gap:8px; margin-top:10px; }
.add4 { display:grid; grid-template-columns:2fr 1fr auto; gap:8px; margin-top:12px; }
.bud { width:110px; display:inline-block; }
.meter { height:8px; background:var(--nis-line); border-radius:4px; overflow:hidden; } .meter i { display:block; height:100%; background:#22c55e; } .meter i.over { background:#ef4444; }
.appr { display:flex; flex-wrap:wrap; gap:12px; justify-content:space-between; align-items:center; border:1px solid var(--nis-line); border-radius:12px; padding:12px; margin-top:10px; }
.appr-main { display:flex; flex-direction:column; gap:3px; } .appr-main small { color:var(--nis-muted); }
.appr-act { display:flex; gap:8px; align-items:center; } .appr-act .ui-input { width:220px; }
.supform { display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-top:14px; padding:12px; border:1px dashed var(--nis-line-2); border-radius:12px; } .span2 { grid-column:1/-1; }
.chk { display:flex; gap:6px; align-items:center; font-size:13px; }
tr.click { cursor:pointer; } tr.click:hover td { background:var(--nis-surface-2, #f5f7fb); }
.stmt { display:grid; grid-template-columns:repeat(auto-fit, minmax(320px, 1fr)); gap:24px; margin-top:10px; }
.stmt h4 { margin:0 0 6px; color:var(--nis-navy); font-size:13px; text-transform:uppercase; letter-spacing:.05em; }
.kv { display:flex; justify-content:space-between; gap:10px; font-size:13px; padding:6px 0; border-bottom:1px solid var(--nis-line); } .kv em { color:var(--nis-muted); font-style:normal; }
.kv.tot { font-weight:800; border-bottom:2px solid var(--nis-line-2); } .kv.grand { font-size:16px; font-weight:800; border-bottom:0; padding-top:10px; }
.pill.date { display:inline-flex; align-items:center; gap:6px; } .pill.date input { border:0; background:transparent; font:inherit; }
.danger { color:#b91c1c; }
.pill { height:38px; padding:0 14px; border-radius:12px; border:1.5px solid var(--nis-line-2); background:#fff; font:inherit; font-size:13px; font-weight:600; color:var(--nis-ink-2); cursor:pointer; display:inline-flex; align-items:center; gap:6px; } select.pill { padding-right:30px; appearance:auto; }
.mini .ui-input.xs { min-width:90px; }
</style>
