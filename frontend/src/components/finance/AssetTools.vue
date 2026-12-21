<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '@/lib/api'
import { rows, ghs, fmtDate, today } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'
import { downloadFile, openPdf } from '@/lib/download'
import ExportMenu from '@/components/app/ExportMenu.vue'

const toast = useToast(); const router = useRouter()
type Sub = 'register' | 'depreciation' | 'categories'
// Which screen is shown is chosen in the sidebar (Accounts › Fixed assets).
const props = defineProps<{ view: Sub }>()
const sub = computed(() => props.view)
const FUNDING = [['cash', 'Paid from a school account'], ['payable', 'Bought on credit (owed to supplier)'], ['existing', 'Already owned (opening register)'], ['donated', 'Donated / gift']]
const METHODS = [['cash', 'Cash'], ['momo', 'Mobile Money'], ['bank', 'Bank Transfer'], ['cheque', 'Cheque'], ['card', 'Card']]

const cats = ref<any[]>([]); const accounts = ref<any[]>([]); const suppliers = ref<any[]>([])
async function lookups() {
  const [c, a, s] = await Promise.all([api.get('/finance/asset-categories/'), api.get('/finance/accounts/'), api.get('/finance/suppliers/', { params: { page_size: 500 } })])
  cats.value = rows(c.data); accounts.value = a.data.accounts || []; suppliers.value = rows(s.data)
}

// ───── register
const f = reactive({ status: 'active', category: '', q: '' }); const reg = ref<any>({ results: [], totals: {} }); const busy = ref(false)
function regParams() { const p: any = {}; Object.entries(f).forEach(([k, v]) => { if (v) p[k] = v }); return p }
async function loadRegister() { busy.value = true; try { reg.value = (await api.get('/finance/assets/', { params: regParams() })).data } catch (e) { toast.error(errMsg(e)) } finally { busy.value = false } }
function dl(file: string) { return (file === 'print' ? openPdf('/finance/assets/', regParams()) : downloadFile('/finance/assets/', { ...regParams(), file }, 'asset-register')).catch((e: any) => toast.error(errMsg(e))) }

const blank = () => ({ id: null as number | null, name: '', category: cats.value[0]?.id || '', description: '', serial_no: '', location: '', custodian: '', supplier: '',
  purchase_date: today(), cost: '', residual_value: '0', method: '', useful_life_years: '', rate_percent: '', funding: 'cash', paid_from: '', method_paid: 'cash', opening_depreciation: '0' })
const form = reactive<any>(blank()); const showForm = ref(false); const current = ref<any>(null)
function newAsset() { if (!cats.value.length) { toast.error('Add an asset category first (e.g. Furniture, Computers).'); router.push({ path: '/accounts', query: { tab: 'asset_categories' } }); return } Object.assign(form, blank()); current.value = null; showForm.value = true }
function edit(a: any) {
  current.value = a
  Object.assign(form, blank(), { ...a, supplier: a.supplier || '', paid_from: a.paid_from || '', useful_life_years: a.useful_life_years || '', rate_percent: a.rate_percent ?? '' })
  showForm.value = true
}
async function save() {
  if (!form.name.trim() || !form.category || !(Number(form.cost) > 0)) return toast.error('Give the asset a name, a category and its cost.')
  const body: any = { ...form }
  for (const k of ['supplier', 'paid_from', 'useful_life_years', 'rate_percent']) if (body[k] === '' || body[k] === null) body[k] = null
  delete body.id
  for (const k of ['tag', 'category_name', 'supplier_name', 'status_display', 'funding_display', 'paid_from_name', 'dep_method', 'accumulated', 'book_value', 'months_charged', 'created_at', 'status', 'disposal_date', 'disposal_proceeds', 'disposal_account', 'disposal_note']) delete body[k]
  try {
    if (form.id) { if (current.value?.months_charged) { for (const k of ['cost', 'purchase_date', 'residual_value', 'method', 'useful_life_years', 'rate_percent', 'funding', 'paid_from', 'method_paid', 'opening_depreciation', 'category']) delete body[k] } await api.patch(`/finance/assets/${form.id}/`, body) }
    else await api.post('/finance/assets/', body)
    toast.success('Saved'); showForm.value = false; await loadRegister()
  } catch (e) { toast.error(errMsg(e)) }
}
async function remove() { if (!form.id || !confirm('Delete this asset? Only do this for a mistake; sold or lost assets should be disposed of instead.')) return; try { await api.delete(`/finance/assets/${form.id}/`); showForm.value = false; await loadRegister() } catch (e) { toast.error(errMsg(e)) } }
const disp = reactive({ status: 'disposed', date: today(), proceeds: '', account: '', note: '' })
async function dispose() {
  if (!form.id) return
  if (!confirm(disp.status === 'disposed' ? 'Record this asset as sold / disposed?' : 'Write this asset off?')) return
  try { await api.post(`/finance/assets/${form.id}/dispose/`, { ...disp, proceeds: disp.status === 'written_off' ? 0 : (disp.proceeds || 0), account: disp.account || null }); toast.success('Recorded'); showForm.value = false; await loadRegister() } catch (e) { toast.error(errMsg(e)) }
}
async function reinstate() { if (!form.id) return; try { await api.post(`/finance/assets/${form.id}/reinstate/`, {}); toast.success('Back in use'); showForm.value = false; await loadRegister() } catch (e) { toast.error(errMsg(e)) } }
const locked = computed(() => !!current.value?.months_charged)

// ───── depreciation
const period = ref(''); const dep = ref<any>(null)
async function loadDep() { try { dep.value = (await api.get('/finance/depreciation/', { params: { period: period.value || undefined } })).data; if (!period.value) period.value = String(dep.value.period).slice(0, 7) } catch (e) { toast.error(errMsg(e)) } }
async function runDep() {
  if (!confirm(`Charge depreciation of ${ghs(dep.value?.total)} for ${period.value}? It is posted to the ledger.`)) return
  try { const r = (await api.post('/finance/depreciation/', { period: period.value })).data; toast.success(`Depreciation charged: ${ghs(r.total)}`); await loadDep() } catch (e) { toast.error(errMsg(e)) }
}
async function catchUp() {
  if (!confirm(`Charge every month not yet charged, up to ${period.value}, in order?`)) return
  try { const r = (await api.post('/finance/depreciation/', { period: period.value, catch_up: true })).data; toast.success(`${r.months} month(s) charged: ${ghs(r.total)}`); await loadDep() } catch (e) { toast.error(errMsg(e)) }
}
async function undoRun(r: any) { if (!confirm(`Undo depreciation for ${fmtDate(r.period, { month: 'long', year: 'numeric' })}?`)) return; try { await api.delete(`/finance/depreciation/${r.id}/`); toast.success('Undone'); await loadDep() } catch (e) { toast.error(errMsg(e)) } }

// ───── categories
const nc = reactive({ name: '', method: 'straight_line', useful_life_years: '5', rate_percent: '20', notes: '' })
async function addCat() { if (!nc.name.trim()) return toast.error('Name the category.'); try { await api.post('/finance/asset-categories/', nc); nc.name = ''; await lookups(); toast.success('Category added') } catch (e) { toast.error(errMsg(e)) } }
async function saveCat(c: any) { try { await api.patch(`/finance/asset-categories/${c.id}/`, { name: c.name, method: c.method, useful_life_years: c.useful_life_years, rate_percent: c.rate_percent }); toast.success('Saved') } catch (e) { toast.error(errMsg(e)); lookups() } }
async function delCat(c: any) { if (!confirm(`Delete ${c.name}?`)) return; try { await api.delete(`/finance/asset-categories/${c.id}/`); await lookups() } catch (e) { toast.error(errMsg(e)) } }
const PRESETS = [['Land and buildings', 'straight_line', '40', '2.5'], ['Furniture and fittings', 'straight_line', '10', '10'], ['Computers and ICT', 'straight_line', '4', '25'], ['Motor vehicles', 'reducing_balance', '5', '20'], ['Plant and equipment', 'straight_line', '8', '12.5']]
async function addPresets() {
  const have = new Set(cats.value.map(c => c.name))
  for (const [name, method, life, rate] of PRESETS) if (!have.has(name)) { try { await api.post('/finance/asset-categories/', { name, method, useful_life_years: life, rate_percent: rate }) } catch { /* skip */ } }
  await lookups(); toast.success('Common categories added')
}

async function show(s: Sub) { if (s === 'register') await loadRegister(); if (s === 'depreciation') await loadDep() }
watch(sub, show)
onMounted(async () => { await lookups(); await show(sub.value) })
</script>

<template>
  <div class="as">

    <section v-if="sub === 'register'" class="ui-card pad">
      <div class="head-row">
        <h3 class="ui-h2">Fixed-asset register</h3>
        <div class="row">
          <input class="ui-input sm" v-model="f.q" placeholder="Search name, tag, place" @keyup.enter="loadRegister" />
          <select class="pill" v-model="f.status" @change="loadRegister"><option value="">All</option><option value="active">In use</option><option value="disposed">Sold / disposed</option><option value="written_off">Written off</option></select>
          <select class="pill" v-model="f.category" @change="loadRegister"><option value="">All categories</option><option v-for="c in cats" :key="c.id" :value="c.id">{{ c.name }}</option></select>
          <ExportMenu @pick="dl" />
          <button class="ui-btn ui-btn-primary" @click="newAsset">Add asset</button>
        </div>
      </div>
      <div class="kpis">
        <div class="ui-card kpi"><small>Assets in use</small><b>{{ reg.totals.count || 0 }}</b></div>
        <div class="ui-card kpi"><small>Cost</small><b>{{ ghs(reg.totals.cost) }}</b></div>
        <div class="ui-card kpi"><small>Depreciation to date</small><b>{{ ghs(reg.totals.accumulated) }}</b></div>
        <div class="ui-card kpi total"><small>Book value</small><b>{{ ghs(reg.totals.book_value) }}</b></div>
      </div>
      <div v-if="busy" class="muted">Loading…</div>
      <table v-else>
        <thead><tr><th>Tag</th><th>Asset</th><th>Category</th><th>Location / custodian</th><th>Bought</th><th class="r">Cost</th><th class="r">Depreciation</th><th class="r">Book value</th><th>Status</th></tr></thead>
        <tbody>
          <tr v-for="a in reg.results" :key="a.id" class="click" @click="edit(a)">
            <td>{{ a.tag }}</td><td>{{ a.name }}<small v-if="a.serial_no">S/N {{ a.serial_no }}</small></td><td>{{ a.category_name }}</td>
            <td>{{ a.location }}<small v-if="a.custodian">{{ a.custodian }}</small></td><td>{{ fmtDate(a.purchase_date) }}</td>
            <td class="r">{{ ghs(a.cost) }}</td><td class="r">{{ ghs(a.accumulated) }}</td><td class="r">{{ ghs(a.book_value) }}</td><td>{{ a.status_display }}</td>
          </tr>
          <tr v-if="!reg.results.length"><td colspan="9" class="muted">No assets yet. Add desks, computers, vehicles and buildings the school owns.</td></tr>
        </tbody>
      </table>

      <div v-if="showForm" class="form mt">
        <div class="head-row"><h3 class="ui-h2">{{ form.id ? `${form.tag} ${form.name}` : 'New asset' }}</h3><button class="pill" @click="showForm = false">Close</button></div>
        <p v-if="locked" class="ui-hint">Depreciation has been charged on this asset, so its cost, dates and method are fixed. You can still change where it is and who looks after it.</p>
        <div class="grid">
          <div class="ui-field"><label class="ui-label">Name</label><input class="ui-input" v-model="form.name" /></div>
          <div class="ui-field"><label class="ui-label">Category</label><select class="ui-input" v-model="form.category" :disabled="locked"><option v-for="c in cats" :key="c.id" :value="c.id">{{ c.name }}</option></select></div>
          <div class="ui-field"><label class="ui-label">Serial number</label><input class="ui-input" v-model="form.serial_no" /></div>
          <div class="ui-field"><label class="ui-label">Location</label><input class="ui-input" v-model="form.location" placeholder="e.g. ICT lab" /></div>
          <div class="ui-field"><label class="ui-label">Custodian</label><input class="ui-input" v-model="form.custodian" placeholder="Who looks after it" /></div>
          <div class="ui-field"><label class="ui-label">Supplier</label><select class="ui-input" v-model="form.supplier"><option value="">None</option><option v-for="s in suppliers" :key="s.id" :value="s.id">{{ s.name }}</option></select></div>
          <div class="ui-field"><label class="ui-label">Date bought</label><input class="ui-input" type="date" v-model="form.purchase_date" :disabled="locked" /></div>
          <div class="ui-field"><label class="ui-label">Cost (GHS)</label><input class="ui-input" v-model="form.cost" inputmode="decimal" :disabled="locked" /></div>
          <div class="ui-field"><label class="ui-label">Residual value (GHS)</label><input class="ui-input" v-model="form.residual_value" inputmode="decimal" :disabled="locked" /></div>
          <div class="ui-field"><label class="ui-label">Depreciation method</label><select class="ui-input" v-model="form.method" :disabled="locked"><option value="">As the category</option><option value="straight_line">Straight line</option><option value="reducing_balance">Reducing balance</option></select></div>
          <div class="ui-field"><label class="ui-label">Life in years (straight line)</label><input class="ui-input" v-model="form.useful_life_years" inputmode="decimal" placeholder="As the category" :disabled="locked" /></div>
          <div class="ui-field"><label class="ui-label">Yearly rate % (reducing)</label><input class="ui-input" v-model="form.rate_percent" inputmode="decimal" placeholder="As the category" :disabled="locked" /></div>
          <div class="ui-field span2"><label class="ui-label">How it was paid for</label><select class="ui-input" v-model="form.funding" :disabled="locked"><option v-for="[k, l] in FUNDING" :key="k" :value="k">{{ l }}</option></select>
            <p class="ui-hint">Paid from a school account takes the money out of that account in the cash book, so do not also record it as an expense.</p></div>
          <template v-if="form.funding === 'cash'">
            <div class="ui-field"><label class="ui-label">Paid from</label><select class="ui-input" v-model="form.paid_from" :disabled="locked"><option value="">By payment method</option><option v-for="a in accounts" :key="a.id" :value="a.id">{{ a.name }}</option></select></div>
            <div class="ui-field"><label class="ui-label">Payment method</label><select class="ui-input" v-model="form.method_paid" :disabled="locked"><option v-for="[k, l] in METHODS" :key="k" :value="k">{{ l }}</option></select></div>
          </template>
          <div v-if="form.funding === 'existing'" class="ui-field"><label class="ui-label">Depreciation already built up (GHS)</label><input class="ui-input" v-model="form.opening_depreciation" inputmode="decimal" :disabled="locked" /></div>
          <div class="ui-field span2"><label class="ui-label">Description</label><input class="ui-input" v-model="form.description" /></div>
        </div>
        <div class="row end"><button v-if="form.id && !current?.months_charged" class="pill danger" @click="remove">Delete</button><button class="ui-btn ui-btn-primary" @click="save">Save</button></div>

        <div v-if="form.id && current?.status === 'active'" class="disp mt">
          <h4>Sold, scrapped or lost?</h4>
          <div class="grid">
            <div class="ui-field"><label class="ui-label">What happened</label><select class="ui-input" v-model="disp.status"><option value="disposed">Sold / disposed</option><option value="written_off">Written off (lost, broken, stolen)</option></select></div>
            <div class="ui-field"><label class="ui-label">Date</label><input class="ui-input" type="date" v-model="disp.date" /></div>
            <template v-if="disp.status === 'disposed'">
              <div class="ui-field"><label class="ui-label">Sold for (GHS)</label><input class="ui-input" v-model="disp.proceeds" inputmode="decimal" /></div>
              <div class="ui-field"><label class="ui-label">Money paid into</label><select class="ui-input" v-model="disp.account"><option value="">Cash (by method)</option><option v-for="a in accounts" :key="a.id" :value="a.id">{{ a.name }}</option></select></div>
            </template>
            <div class="ui-field span2"><label class="ui-label">Note</label><input class="ui-input" v-model="disp.note" /></div>
          </div>
          <p class="ui-hint">Book value now {{ ghs(current.book_value) }}. Any difference from the sale price is posted as a gain or loss.</p>
          <button class="ui-btn" @click="dispose">Record</button>
        </div>
        <div v-else-if="form.id && current" class="disp mt">
          <p>{{ current.status_display }} on {{ fmtDate(current.disposal_date) }}<template v-if="Number(current.disposal_proceeds)"> for {{ ghs(current.disposal_proceeds) }}</template>. {{ current.disposal_note }}</p>
          <button class="pill" @click="reinstate">Undo: back in use</button>
        </div>
      </div>
    </section>

    <section v-if="sub === 'depreciation'" class="ui-card pad">
      <div class="head-row">
        <div><h3 class="ui-h2">Monthly depreciation</h3><p class="ui-hint">Run once a month after the month ends. Assets start depreciating the month after they were bought. Straight line spreads (cost less residual value) over the life; reducing balance charges the yearly rate on what is left.</p></div>
        <div class="row"><label class="pill date">Month <input type="month" v-model="period" @change="loadDep" /></label></div>
      </div>
      <template v-if="dep">
        <p v-if="dep.months_behind?.length && !dep.already_run" class="behind">{{ dep.months_behind.length }} earlier month(s) are not charged yet ({{ fmtDate(dep.months_behind[0], { month: 'short', year: 'numeric' }) }} onwards). Months are charged in order.
          <button class="pill" @click="catchUp">Charge all months up to {{ period }}</button></p>
        <p v-if="dep.already_run" class="badge good">Already charged for this month.</p>
        <p v-else-if="dep.later_run" class="ui-hint">A later month has been charged already, so this month cannot be charged now.</p>
        <table v-else>
          <thead><tr><th>Tag</th><th>Asset</th><th>Category</th><th class="r">Book value</th><th class="r">This month</th></tr></thead>
          <tbody><tr v-for="x in dep.preview" :key="x.id"><td>{{ x.tag }}</td><td>{{ x.name }}</td><td>{{ x.category }}</td><td class="r">{{ ghs(x.book_value) }}</td><td class="r">{{ ghs(x.amount) }}</td></tr>
            <tr v-if="!dep.preview.length"><td colspan="5" class="muted">Nothing to charge for this month.</td></tr></tbody>
          <tfoot v-if="dep.preview.length"><tr><td></td><td>Total</td><td></td><td></td><td class="r">{{ ghs(dep.total) }}</td></tr></tfoot>
        </table>
        <div v-if="!dep.already_run && !dep.later_run && !dep.months_behind?.length && dep.preview.length" class="row end mt"><button class="ui-btn ui-btn-primary" @click="runDep">Charge depreciation</button></div>
        <h4 class="mt">Past runs</h4>
        <table>
          <thead><tr><th>Month</th><th class="r">Assets</th><th class="r">Total</th><th>By</th><th></th></tr></thead>
          <tbody><tr v-for="(r, i) in dep.runs" :key="r.id"><td>{{ fmtDate(r.period, { month: 'long', year: 'numeric' }) }}</td><td class="r">{{ r.assets }}</td><td class="r">{{ ghs(r.total) }}</td><td>{{ r.run_by }}</td><td class="r"><button v-if="i === 0" class="pill" @click="undoRun(r)">Undo</button></td></tr>
            <tr v-if="!dep.runs.length"><td colspan="5" class="muted">No runs yet.</td></tr></tbody>
        </table>
      </template>
    </section>

    <section v-if="sub === 'categories'" class="ui-card pad">
      <div class="head-row"><h3 class="ui-h2">Asset categories</h3><button class="pill" @click="addPresets">Add common categories</button></div>
      <table>
        <thead><tr><th>Name</th><th>Method</th><th>Life (years)</th><th>Rate %</th><th class="r">Assets</th><th></th></tr></thead>
        <tbody>
          <tr v-for="c in cats" :key="c.id">
            <td><input class="ui-input" v-model="c.name" /></td>
            <td><select class="ui-input" v-model="c.method"><option value="straight_line">Straight line</option><option value="reducing_balance">Reducing balance</option></select></td>
            <td><input class="ui-input xs" v-model="c.useful_life_years" /></td><td><input class="ui-input xs" v-model="c.rate_percent" /></td>
            <td class="r">{{ c.assets }}</td>
            <td class="r"><button class="pill" @click="saveCat(c)">Save</button> <button v-if="!c.assets" class="pill danger" @click="delCat(c)">Delete</button></td>
          </tr>
        </tbody>
      </table>
      <div class="addrow mt">
        <input class="ui-input" v-model="nc.name" placeholder="New category, e.g. Science lab equipment" />
        <select class="ui-input" v-model="nc.method"><option value="straight_line">Straight line</option><option value="reducing_balance">Reducing balance</option></select>
        <input class="ui-input" v-model="nc.useful_life_years" placeholder="Life (years)" />
        <input class="ui-input" v-model="nc.rate_percent" placeholder="Rate %" />
        <button class="ui-btn ui-btn-primary" @click="addCat">Add</button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.pad { padding:16px 18px; } .mt { margin-top:14px; }
.subtabs { display:flex; flex-wrap:wrap; gap:6px; margin-bottom:12px; }
.subtabs button { height:34px; padding:0 12px; border-radius:999px; border:1.5px solid var(--nis-line-2); background:#fff; font:inherit; font-size:12.5px; font-weight:700; color:var(--nis-ink-2); cursor:pointer; }
.subtabs button.on { background:var(--nis-navy); color:#fff; border-color:var(--nis-navy); }
.row { display:flex; flex-wrap:wrap; gap:8px; align-items:center; } .row.end { justify-content:flex-end; }
.head-row { display:flex; flex-wrap:wrap; gap:10px; justify-content:space-between; align-items:center; margin-bottom:8px; }
h4 { margin:0 0 6px; color:var(--nis-navy); font-size:13px; text-transform:uppercase; letter-spacing:.05em; }
.kpis { display:grid; grid-template-columns:repeat(auto-fill, minmax(180px, 1fr)); gap:12px; margin:10px 0 14px; }
.kpi { padding:12px 14px; } .kpi small { display:block; font-size:11px; color:var(--nis-muted); text-transform:uppercase; font-weight:700; } .kpi b { font-size:20px; color:var(--nis-navy); }
.kpi.total { background:var(--nis-navy); } .kpi.total b, .kpi.total small { color:#fff; }
table { width:100%; border-collapse:collapse; font-size:13px; }
th, td { padding:6px 8px; border-bottom:1px solid var(--nis-line); text-align:left; vertical-align:top; }
thead th { background:var(--nis-surface-2, #f5f7fb); color:var(--nis-navy); font-weight:700; font-size:12px; }
td small { display:block; color:var(--nis-muted); font-size:11px; } tfoot td { font-weight:800; }
.r { text-align:right !important; white-space:nowrap; }
tr.click { cursor:pointer; } tr.click:hover td { background:var(--nis-surface-2, #f5f7fb); }
.muted { color:var(--nis-muted); font-weight:500; font-size:13px; } .danger { color:#b91c1c; }
.form, .disp { padding:14px; border:1px dashed var(--nis-line-2); border-radius:12px; }
.grid { display:grid; grid-template-columns:repeat(auto-fit, minmax(220px, 1fr)); gap:10px; } .span2 { grid-column:span 2; }
.ui-input.sm { width:200px; } .ui-input.xs { width:90px; }
.addrow { display:grid; grid-template-columns:2fr 1fr 110px 110px auto; gap:8px; }
.behind { padding:10px 12px; border-radius:10px; background:#fef3c7; color:#92400e; font-size:13px; display:flex; flex-wrap:wrap; gap:10px; align-items:center; }
.badge { display:inline-block; padding:4px 10px; border-radius:999px; font-size:12px; font-weight:700; } .badge.good { background:#dcfce7; color:#166534; }
.pill { height:36px; padding:0 12px; border-radius:12px; border:1.5px solid var(--nis-line-2); background:#fff; font:inherit; font-size:13px; font-weight:600; color:var(--nis-ink-2); cursor:pointer; display:inline-flex; align-items:center; gap:6px; } select.pill { padding-right:30px; appearance:auto; }
.pill.date { display:inline-flex; align-items:center; gap:6px; } .pill.date input { border:0; background:transparent; font:inherit; }
</style>
