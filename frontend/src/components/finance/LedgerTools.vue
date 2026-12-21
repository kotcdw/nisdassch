<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api } from '@/lib/api'
import { useTabQuery } from '@/lib/tabQuery'
import { rows, ghs, fmtDate, today } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'
import { downloadFile, openPdf } from '@/lib/download'
import ExportMenu from '@/components/app/ExportMenu.vue'

const toast = useToast()
type Sub = 'tb' | 'bs' | 'pl' | 'journals' | 'chart' | 'ledger'
const SUBS: { id: Sub; label: string }[] = [
  { id: 'tb', label: 'Trial balance' }, { id: 'bs', label: 'Balance sheet' }, { id: 'pl', label: 'Income & expenditure (accrual)' },
  { id: 'journals', label: 'Journals' }, { id: 'chart', label: 'Chart of accounts' }, { id: 'ledger', label: 'Account ledger' },
]
const sub = useTabQuery<Sub>(SUBS.map(s => s.id), 'tb', 'sub')
const TYPES = [['asset', 'Assets'], ['liability', 'Liabilities'], ['equity', 'Equity / fund'], ['income', 'Income'], ['expense', 'Expenses']]
const SOURCES: Record<string, string> = { manual: 'Manual', invoice: 'Bill', late_fee: 'Late fee', payment: 'Fee payment', refund: 'Refund', credit: 'Student credit',
  income: 'Income', canteen: 'Canteen', expense: 'Expense', transfer: 'Transfer', opening: 'Opening balance', payroll: 'Payroll', asset: 'Fixed asset', depreciation: 'Depreciation' }

const accounts = ref<any[]>([])
async function loadAccounts() { accounts.value = (await api.get('/finance/gl/accounts/')).data }
const activeAccounts = computed(() => accounts.value.filter(a => a.is_active))

function dl(url: string, params: any, file: string, name: string) {
  return (file === 'print' ? openPdf(url, params) : downloadFile(url, { ...params, file }, name)).catch((e: any) => toast.error(errMsg(e)))
}

// ───── trial balance
const asAt = ref(today()); const tb = ref<any>(null); const busy = ref(false)
async function loadTB() { busy.value = true; try { tb.value = (await api.get('/finance/gl/trial-balance/', { params: { date_to: asAt.value || undefined } })).data } catch (e) { toast.error(errMsg(e)) } finally { busy.value = false } }
async function rebuild() {
  if (!confirm('Re-post every automatic journal from the bills, payments, income, expenses, payroll and assets? Manual journals are kept.')) return
  try { const r = (await api.post('/finance/gl/rebuild/')).data; toast.success(`Ledger re-posted: ${r.journals} journals${r.balanced ? ', in balance' : ''}`); await Promise.all([loadTB(), loadAccounts()]) } catch (e) { toast.error(errMsg(e)) }
}

// ───── balance sheet
const bs = ref<any>(null)
async function loadBS() { try { bs.value = (await api.get('/finance/gl/balance-sheet/', { params: { date_to: asAt.value || undefined } })).data } catch (e) { toast.error(errMsg(e)) } }

// ───── P&L
const terms = ref<any[]>([]); const pr = reactive({ term: '', date_from: '', date_to: '' }); const pl = ref<any>(null)
const termName = (t: any) => `${t.name_display || t.name} ${t.academic_year_name || ''}`.trim()
function plParams() { const p: any = {}; if (pr.date_from || pr.date_to) { if (pr.date_from) p.date_from = pr.date_from; if (pr.date_to) p.date_to = pr.date_to } else if (pr.term) p.term = pr.term; return p }
async function loadPL() { try { pl.value = (await api.get('/finance/gl/profit-loss/', { params: plParams() })).data } catch (e) { toast.error(errMsg(e)) } }

// ───── journals
const jf = reactive({ date_from: '', date_to: '', source: '', q: '', account: '' }); const journals = ref<any>({ count: 0, results: [] }); const open = ref<number | null>(null)
async function loadJournals() {
  const p: any = { limit: 200 }; Object.entries(jf).forEach(([k, v]) => { if (v) p[k] = v })
  try { journals.value = (await api.get('/finance/gl/journals/', { params: p })).data } catch (e) { toast.error(errMsg(e)) }
}
const blankLine = () => ({ account: '', debit: '', credit: '', description: '' })
const nj = reactive<any>({ show: false, date: today(), memo: '', reference: '', lines: [blankLine(), blankLine()] })
const njDr = computed(() => nj.lines.reduce((s: number, l: any) => s + (Number(l.debit) || 0), 0))
const njCr = computed(() => nj.lines.reduce((s: number, l: any) => s + (Number(l.credit) || 0), 0))
const njOk = computed(() => njDr.value > 0 && Math.abs(njDr.value - njCr.value) < 0.005)
async function saveJournal() {
  if (!nj.memo.trim()) return toast.error('Say what the journal is for.')
  if (!njOk.value) return toast.error('Debits and credits must be equal.')
  try {
    await api.post('/finance/gl/journals/', { date: nj.date, memo: nj.memo, reference: nj.reference, lines: nj.lines.filter((l: any) => l.account && (Number(l.debit) || Number(l.credit))) })
    toast.success('Journal posted'); Object.assign(nj, { show: false, memo: '', reference: '', lines: [blankLine(), blankLine()] }); await loadJournals()
  } catch (e) { toast.error(errMsg(e)) }
}
async function reverseJ(j: any) { if (!confirm(`Reverse ${j.number}? A new journal with the opposite amounts is posted today.`)) return; try { await api.post(`/finance/gl/journals/${j.id}/reverse/`, {}); toast.success('Reversed'); await loadJournals() } catch (e) { toast.error(errMsg(e)) } }
async function deleteJ(j: any) { if (!confirm(`Delete ${j.number}?`)) return; try { await api.delete(`/finance/gl/journals/${j.id}/`); await loadJournals() } catch (e) { toast.error(errMsg(e)) } }
const TEMPLATES = [
  { label: 'Pay salaries from bank', dr: 'Net salaries payable', memo: 'Salaries paid' },
  { label: 'Pay PAYE to GRA', dr: 'PAYE payable (GRA)', memo: 'PAYE paid to GRA' },
  { label: 'Pay SSNIT', dr: 'SSNIT payable', memo: 'SSNIT contributions paid' },
  { label: 'Pay a supplier we owe', dr: 'Accounts payable (suppliers)', memo: 'Supplier paid' },
]
function useTemplate(t: any) {
  const dr = accounts.value.find(a => a.name === t.dr)
  Object.assign(nj, { show: true, memo: t.memo, lines: [{ ...blankLine(), account: dr?.id || '' }, blankLine()] })
  toast.push('Fill in the amount and choose the bank or cash account on the credit line.')
}

// ───── chart
const na = reactive({ code: '', name: '', type: 'expense', description: '' })
async function addAccount() {
  if (!na.code.trim() || !na.name.trim()) return toast.error('Give the account a code and a name.')
  try { await api.post('/finance/gl/accounts/', na); Object.assign(na, { code: '', name: '', description: '' }); toast.success('Account added'); await loadAccounts() } catch (e) { toast.error(errMsg(e)) }
}
async function saveAccount(a: any) { try { await api.patch(`/finance/gl/accounts/${a.id}/`, { code: a.code, name: a.name, is_active: a.is_active }); toast.success('Saved') } catch (e) { toast.error(errMsg(e)); loadAccounts() } }
async function delAccount(a: any) { if (!confirm(`Delete ${a.code} ${a.name}?`)) return; try { await api.delete(`/finance/gl/accounts/${a.id}/`); await loadAccounts() } catch (e) { toast.error(errMsg(e)) } }
const byType = computed(() => TYPES.map(([t, label]) => ({ t, label, list: accounts.value.filter(a => a.type === t) })))

// ───── account ledger
const lf = reactive({ account: '', date_from: '', date_to: '' }); const led = ref<any>(null)
async function loadLedger() {
  if (!lf.account) { led.value = null; return }
  const p: any = {}; if (lf.date_from) p.date_from = lf.date_from; if (lf.date_to) p.date_to = lf.date_to
  try { led.value = (await api.get(`/finance/gl/accounts/${lf.account}/ledger/`, { params: p })).data } catch (e) { toast.error(errMsg(e)) }
}
function openLedger(id: number) { lf.account = String(id); sub.value = 'ledger' }

async function show(s: Sub) {
  if (s === 'tb') await loadTB()
  if (s === 'bs') await loadBS()
  if (s === 'pl') {
    if (!terms.value.length) { terms.value = rows((await api.get('/terms/')).data); pr.term = String((terms.value.find((t: any) => t.is_current) || {}).id || '') }
    await loadPL()
  }
  if (s === 'journals') await loadJournals()
  if (s === 'ledger') await loadLedger()
}
watch(sub, show)
onMounted(async () => { await loadAccounts(); await show(sub.value) })
</script>

<template>
  <div class="lt">

    <!-- TRIAL BALANCE -->
    <section v-if="sub === 'tb'" class="ui-card pad">
      <div class="head-row">
        <div><h3 class="ui-h2">Trial balance</h3><p class="ui-hint">Every bill, payment, refund, advance, income, expense, transfer, payroll run and asset is posted here automatically as debits and credits.</p></div>
        <div class="row">
          <label class="pill date">As at <input type="date" v-model="asAt" @change="loadTB" /></label>
          <ExportMenu @pick="f => dl('/finance/gl/trial-balance/', { date_to: asAt }, f, 'trial-balance')" />
          <button class="pill" @click="rebuild">Re-post from records</button>
        </div>
      </div>
      <div v-if="busy" class="muted">Loading…</div>
      <template v-else-if="tb">
        <p :class="['badge', tb.balanced ? 'good' : 'bad']">{{ tb.balanced ? 'In balance: debits equal credits' : 'Out of balance: press "Re-post from records"' }}</p>
        <table>
          <thead><tr><th>Code</th><th>Account</th><th>Type</th><th class="r">Debit</th><th class="r">Credit</th></tr></thead>
          <tbody><tr v-for="r in tb.rows" :key="r.id" class="click" @click="openLedger(r.id)"><td>{{ r.code }}</td><td>{{ r.name }}</td><td class="cap">{{ r.type }}</td><td class="r">{{ Number(r.debit) ? ghs(r.debit) : '' }}</td><td class="r">{{ Number(r.credit) ? ghs(r.credit) : '' }}</td></tr></tbody>
          <tfoot><tr><td></td><td>Totals</td><td></td><td class="r">{{ ghs(tb.total_debit) }}</td><td class="r">{{ ghs(tb.total_credit) }}</td></tr></tfoot>
        </table>
        <h4 class="mt">Checks against the records</h4>
        <div v-for="c in tb.checks" :key="c.check" class="kv"><span>{{ c.check }}</span><span :class="c.ok ? 'in' : 'out'">{{ ghs(c.ledger) }} / {{ ghs(c.records) }} {{ c.ok ? '✓' : '✗' }}</span></div>
      </template>
    </section>

    <!-- BALANCE SHEET -->
    <section v-if="sub === 'bs'" class="ui-card pad">
      <div class="head-row">
        <h3 class="ui-h2">Balance sheet <small class="muted">statement of financial position</small></h3>
        <div class="row">
          <label class="pill date">As at <input type="date" v-model="asAt" @change="loadBS" /></label>
          <ExportMenu @pick="f => dl('/finance/gl/balance-sheet/', { date_to: asAt }, f, 'balance-sheet')" />
        </div>
      </div>
      <div v-if="bs" class="stmt">
        <div>
          <h4>What the school owns</h4>
          <div v-for="r in bs.assets" :key="r.id" class="kv click" @click="openLedger(r.id)"><span>{{ r.code }} {{ r.name }}</span><span>{{ ghs(r.amount) }}</span></div>
          <div class="kv tot"><span>Total assets</span><span>{{ ghs(bs.total_assets) }}</span></div>
        </div>
        <div>
          <h4>What the school owes</h4>
          <div v-for="r in bs.liabilities" :key="r.id" class="kv click" @click="openLedger(r.id)"><span>{{ r.code }} {{ r.name }}</span><span>{{ ghs(r.amount) }}</span></div>
          <div class="kv tot"><span>Total liabilities</span><span>{{ ghs(bs.total_liabilities) }}</span></div>
          <h4 class="mt">Fund / equity</h4>
          <div v-for="r in bs.equity" :key="r.id" class="kv click" @click="openLedger(r.id)"><span>{{ r.code }} {{ r.name }}</span><span>{{ ghs(r.amount) }}</span></div>
          <div class="kv"><span>Surplus / (deficit) to date</span><span>{{ ghs(bs.surplus) }}</span></div>
          <div class="kv tot"><span>Total fund</span><span>{{ ghs(bs.total_equity) }}</span></div>
          <div class="kv grand"><span>Liabilities + fund</span><span>{{ ghs(Number(bs.total_liabilities) + Number(bs.total_equity)) }}</span></div>
          <p :class="['badge', bs.balanced ? 'good' : 'bad']">{{ bs.balanced ? 'Assets = liabilities + fund' : 'Does not balance' }}</p>
        </div>
      </div>
    </section>

    <!-- P&L -->
    <section v-if="sub === 'pl'" class="ui-card pad">
      <div class="head-row">
        <div><h3 class="ui-h2">Income &amp; expenditure (accrual)</h3><p class="ui-hint">Fees count when billed (less discounts), not when paid; depreciation and payroll are included. The "Income &amp; expenditure" page under Statements shows the cash view.</p></div>
        <div class="row">
          <select class="pill" v-model="pr.term" @change="pr.date_from = pr.date_to = ''; loadPL()"><option value="">All dates</option><option v-for="t in terms" :key="t.id" :value="String(t.id)">{{ termName(t) }}</option></select>
          <label class="pill date">From <input type="date" v-model="pr.date_from" @change="loadPL" /></label>
          <label class="pill date">To <input type="date" v-model="pr.date_to" @change="loadPL" /></label>
          <ExportMenu @pick="f => dl('/finance/gl/profit-loss/', plParams(), f, 'income-expenditure-accrual')" />
        </div>
      </div>
      <div v-if="pl" class="stmt">
        <div><h4>Income</h4>
          <div v-for="r in pl.income" :key="r.id" class="kv click" @click="openLedger(r.id)"><span>{{ r.code }} {{ r.name }}</span><span>{{ ghs(r.amount) }}</span></div>
          <div class="kv tot"><span>Total income</span><span>{{ ghs(pl.total_income) }}</span></div></div>
        <div><h4>Expenditure</h4>
          <div v-for="r in pl.expenses" :key="r.id" class="kv click" @click="openLedger(r.id)"><span>{{ r.code }} {{ r.name }}</span><span>{{ ghs(r.amount) }}</span></div>
          <div class="kv tot"><span>Total expenditure</span><span>{{ ghs(pl.total_expenses) }}</span></div>
          <div class="kv grand"><span>Surplus / (deficit)</span><span :class="Number(pl.surplus) < 0 ? 'out' : 'in'">{{ ghs(pl.surplus) }}</span></div></div>
      </div>
    </section>

    <!-- JOURNALS -->
    <section v-if="sub === 'journals'" class="ui-card pad">
      <div class="head-row">
        <h3 class="ui-h2">Journals <small class="muted">{{ journals.count }}</small></h3>
        <div class="row">
          <input class="ui-input sm" v-model="jf.q" placeholder="Search" @keyup.enter="loadJournals" />
          <select class="pill" v-model="jf.source" @change="loadJournals"><option value="">All kinds</option><option v-for="(l, k) in SOURCES" :key="k" :value="k">{{ l }}</option></select>
          <label class="pill date">From <input type="date" v-model="jf.date_from" @change="loadJournals" /></label>
          <label class="pill date">To <input type="date" v-model="jf.date_to" @change="loadJournals" /></label>
          <button class="ui-btn ui-btn-primary" @click="nj.show = !nj.show">New journal</button>
        </div>
      </div>
      <div v-if="nj.show" class="njform">
        <div class="row"><span class="muted">Quick start:</span><button v-for="t in TEMPLATES" :key="t.label" class="pill" @click="useTemplate(t)">{{ t.label }}</button></div>
        <div class="row mt">
          <input class="ui-input sm" type="date" v-model="nj.date" />
          <input class="ui-input grow" v-model="nj.memo" placeholder="What is this for? e.g. Bank charges for November" />
          <input class="ui-input sm" v-model="nj.reference" placeholder="Reference" />
        </div>
        <table class="mt">
          <thead><tr><th>Account</th><th>Line note</th><th class="r">Debit</th><th class="r">Credit</th><th></th></tr></thead>
          <tbody>
            <tr v-for="(l, i) in nj.lines" :key="i">
              <td><select class="ui-input" v-model="l.account"><option value="">Choose…</option><option v-for="a in activeAccounts" :key="a.id" :value="a.id">{{ a.code }} {{ a.name }}</option></select></td>
              <td><input class="ui-input" v-model="l.description" /></td>
              <td><input class="ui-input num" v-model="l.debit" inputmode="decimal" @input="l.debit && (l.credit = '')" /></td>
              <td><input class="ui-input num" v-model="l.credit" inputmode="decimal" @input="l.credit && (l.debit = '')" /></td>
              <td><button v-if="nj.lines.length > 2" class="pill" @click="nj.lines.splice(i, 1)">Remove</button></td>
            </tr>
          </tbody>
          <tfoot><tr><td><button class="pill" @click="nj.lines.push(blankLine())">Add line</button></td><td>Totals</td><td class="r">{{ ghs(njDr) }}</td><td class="r">{{ ghs(njCr) }}</td><td></td></tr></tfoot>
        </table>
        <div class="row end mt"><span :class="njOk ? 'in' : 'out'">{{ njOk ? 'Balanced' : `Difference ${ghs(njDr - njCr)}` }}</span><button class="ui-btn ui-btn-primary" :disabled="!njOk" @click="saveJournal">Post journal</button></div>
      </div>
      <table class="mt">
        <thead><tr><th>Date</th><th>No.</th><th>Details</th><th>Kind</th><th class="r">Amount</th><th></th></tr></thead>
        <tbody>
          <template v-for="j in journals.results" :key="j.id">
            <tr class="click" @click="open = open === j.id ? null : j.id">
              <td>{{ fmtDate(j.date) }}</td><td>{{ j.number }}</td><td>{{ j.memo }}<small v-if="j.reference">{{ j.reference }}</small></td>
              <td>{{ SOURCES[j.source] || j.source }}{{ j.kind === 'cancel' ? ' (cancelled)' : j.kind === 'disposal' ? ' (disposal)' : '' }}</td>
              <td class="r">{{ ghs(j.total) }}</td>
              <td class="r" @click.stop><template v-if="j.is_manual"><button v-if="!j.reversed && !j.reversal_of" class="pill" @click="reverseJ(j)">Reverse</button> <button class="pill danger" @click="deleteJ(j)">Delete</button></template></td>
            </tr>
            <tr v-if="open === j.id" class="sub"><td></td><td colspan="5">
              <table class="inner"><tr v-for="l in j.lines" :key="l.id"><td>{{ l.code }} {{ l.account_name }}<small v-if="l.student">{{ l.student }}</small></td><td>{{ l.description }}</td><td class="r">{{ Number(l.debit) ? ghs(l.debit) : '' }}</td><td class="r">{{ Number(l.credit) ? ghs(l.credit) : '' }}</td></tr></table>
              <small v-if="j.created_by">Posted by {{ j.created_by }}</small>
            </td></tr>
          </template>
          <tr v-if="!journals.results.length"><td colspan="6" class="muted">No journals for these filters.</td></tr>
        </tbody>
      </table>
      <p v-if="journals.count > journals.results.length" class="ui-hint">Showing the latest {{ journals.results.length }} of {{ journals.count }}. Narrow the dates to see older ones.</p>
    </section>

    <!-- CHART -->
    <section v-if="sub === 'chart'" class="ui-card pad">
      <div class="head-row"><div><h3 class="ui-h2">Chart of accounts</h3><p class="ui-hint">System accounts (marked "auto") are made and posted to by NISDAS; you can rename them but not delete them. Each bank/cash account, income type, expense type and asset category gets its own account automatically.</p></div></div>
      <div class="addrow">
        <input class="ui-input" v-model="na.code" placeholder="Code, e.g. 5160" />
        <input class="ui-input" v-model="na.name" placeholder="Name, e.g. Bank charges" />
        <select class="ui-input" v-model="na.type"><option v-for="[t, l] in TYPES" :key="t" :value="t">{{ l }}</option></select>
        <button class="ui-btn ui-btn-primary" @click="addAccount">Add account</button>
      </div>
      <div v-for="g in byType" :key="g.t" class="mt">
        <h4>{{ g.label }}</h4>
        <table>
          <thead><tr><th style="width:110px">Code</th><th>Name</th><th class="r">Balance</th><th>Active</th><th></th></tr></thead>
          <tbody>
            <tr v-for="a in g.list" :key="a.id" :class="{ off: !a.is_active }">
              <td><input class="ui-input xs" v-model="a.code" /></td>
              <td><input class="ui-input" v-model="a.name" /><small v-if="a.is_system">auto</small></td>
              <td class="r click" @click="openLedger(a.id)">{{ ghs(a.balance) }}</td>
              <td><input type="checkbox" v-model="a.is_active" /></td>
              <td class="r"><button class="pill" @click="saveAccount(a)">Save</button> <button v-if="!a.is_system" class="pill danger" @click="delAccount(a)">Delete</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- LEDGER -->
    <section v-if="sub === 'ledger'" class="ui-card pad">
      <div class="head-row">
        <h3 class="ui-h2">Account ledger</h3>
        <div class="row">
          <select class="pill" v-model="lf.account" @change="loadLedger"><option value="">Choose an account…</option><option v-for="a in accounts" :key="a.id" :value="String(a.id)">{{ a.code }} {{ a.name }}</option></select>
          <label class="pill date">From <input type="date" v-model="lf.date_from" @change="loadLedger" /></label>
          <label class="pill date">To <input type="date" v-model="lf.date_to" @change="loadLedger" /></label>
          <template v-if="lf.account">
            <ExportMenu @pick="f => dl(`/finance/gl/accounts/${lf.account}/ledger/`, { date_from: lf.date_from || undefined, date_to: lf.date_to || undefined }, f, 'ledger')" />
          </template>
        </div>
      </div>
      <table v-if="led">
        <thead><tr><th>Date</th><th>No.</th><th>Details</th><th class="r">Debit</th><th class="r">Credit</th><th class="r">Balance</th></tr></thead>
        <tbody>
          <tr class="sub"><td></td><td></td><td>Opening balance</td><td></td><td></td><td class="r">{{ ghs(led.opening) }}</td></tr>
          <tr v-for="(l, i) in led.lines" :key="i"><td>{{ fmtDate(l.date) }}</td><td>{{ l.number }}</td><td>{{ l.memo }}<small v-if="l.description || l.student">{{ [l.description, l.student].filter(Boolean).join(' · ') }}</small></td>
            <td class="r">{{ Number(l.debit) ? ghs(l.debit) : '' }}</td><td class="r">{{ Number(l.credit) ? ghs(l.credit) : '' }}</td><td class="r">{{ ghs(l.balance) }}</td></tr>
        </tbody>
        <tfoot><tr><td></td><td></td><td>Totals / closing</td><td class="r">{{ ghs(led.total_debit) }}</td><td class="r">{{ ghs(led.total_credit) }}</td><td class="r">{{ ghs(led.closing) }}</td></tr></tfoot>
      </table>
      <p v-else class="muted">Choose an account, or click any line in the trial balance.</p>
    </section>
  </div>
</template>

<style scoped>
.pad { padding:16px 18px; } .mt { margin-top:14px; }
.subtabs { display:flex; flex-wrap:wrap; gap:6px; margin-bottom:12px; }
.subtabs button { height:34px; padding:0 12px; border-radius:999px; border:1.5px solid var(--nis-line-2); background:#fff; font:inherit; font-size:12.5px; font-weight:700; color:var(--nis-ink-2); cursor:pointer; }
.subtabs button.on { background:var(--nis-navy); color:#fff; border-color:var(--nis-navy); }
.row { display:flex; flex-wrap:wrap; gap:8px; align-items:center; } .row.end { justify-content:flex-end; } .grow { flex:1; min-width:220px; }
.head-row { display:flex; flex-wrap:wrap; gap:10px; justify-content:space-between; align-items:center; margin-bottom:8px; }
h4 { margin:0 0 6px; color:var(--nis-navy); font-size:13px; text-transform:uppercase; letter-spacing:.05em; }
table { width:100%; border-collapse:collapse; font-size:13px; }
th, td { padding:6px 8px; border-bottom:1px solid var(--nis-line); text-align:left; vertical-align:top; }
thead th { background:var(--nis-surface-2, #f5f7fb); color:var(--nis-navy); font-weight:700; font-size:12px; }
td small { display:block; color:var(--nis-muted); font-size:11px; }
tfoot td { font-weight:800; } tr.sub td { color:var(--nis-muted); background:#fafbfe; }
table.inner td { border-bottom:1px dashed var(--nis-line); }
.r { text-align:right !important; white-space:nowrap; } .cap { text-transform:capitalize; }
.in { color:#15803d; font-weight:700; } .out { color:#b91c1c; font-weight:700; }
.click { cursor:pointer; } tr.click:hover td, .kv.click:hover { background:var(--nis-surface-2, #f5f7fb); }
.off { opacity:.55; } .danger { color:#b91c1c; } .muted { color:var(--nis-muted); font-weight:500; font-size:13px; }
.badge { display:inline-block; padding:4px 10px; border-radius:999px; font-size:12px; font-weight:700; margin:4px 0 10px; } .badge.good { background:#dcfce7; color:#166534; } .badge.bad { background:#fee2e2; color:#991b1b; }
.stmt { display:grid; grid-template-columns:repeat(auto-fit, minmax(320px, 1fr)); gap:24px; margin-top:10px; }
.kv { display:flex; justify-content:space-between; gap:10px; font-size:13px; padding:6px 0; border-bottom:1px solid var(--nis-line); }
.kv.tot { font-weight:800; border-bottom:2px solid var(--nis-line-2); } .kv.grand { font-size:16px; font-weight:800; border-bottom:0; padding-top:10px; }
.njform { margin-top:10px; padding:12px; border:1px dashed var(--nis-line-2); border-radius:12px; }
.ui-input.sm { width:150px; } .ui-input.xs { width:90px; } .ui-input.num { width:120px; text-align:right; }
.addrow { display:grid; grid-template-columns:140px 1fr 160px auto; gap:8px; margin-top:6px; }
.pill { height:36px; padding:0 12px; border-radius:12px; border:1.5px solid var(--nis-line-2); background:#fff; font:inherit; font-size:13px; font-weight:600; color:var(--nis-ink-2); cursor:pointer; display:inline-flex; align-items:center; gap:6px; } select.pill { padding-right:30px; appearance:auto; }
.pill.date { display:inline-flex; align-items:center; gap:6px; } .pill.date input { border:0; background:transparent; font:inherit; }
</style>
