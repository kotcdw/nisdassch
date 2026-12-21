<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { api } from '@/lib/api'
import { errMsg, useToast } from '@/lib/toast'
import { exportDoc } from '@/lib/download'
import { useTabQuery } from '@/lib/tabQuery'
import PageHeader from '@/components/app/PageHeader.vue'
import ExportMenu, { type ExportFormat } from '@/components/app/ExportMenu.vue'
import KpiCard from '@/components/dashboard/KpiCard.vue'
import DashCard from '@/components/dashboard/DashCard.vue'
import DashChart from '@/components/dashboard/DashChart.vue'
import BarList from '@/components/dashboard/BarList.vue'
import PillToggle from '@/components/dashboard/PillToggle.vue'
import { fold, money, moneyShort, count, type Pt } from '@/components/dashboard/palette'

/**
 * Intelligent & Analytics Dashboard. One page per dashboard, picked from the
 * sidebar dropdown (?tab=). Every figure comes from /analytics/dashboard/<tab>/;
 * the server only answers for the dashboards this user's role may open.
 */
const SECTIONS = ['overview', 'settings', 'students', 'fees', 'bills', 'notices', 'income', 'enquiries', 'staff'] as const
type Section = typeof SECTIONS[number]
const tab = useTabQuery(SECTIONS, 'overview')
const toast = useToast()

const meta = ref<any>(null)
const d = ref<any>(null)
const loading = ref(true)
const refreshing = ref(false)
const loadError = ref('')
const term = ref<number | null>(null)
const range = ref<'term' | '30d' | '7d'>('term')
const period = ref<string>('month')
const query = ref('')
const enqStatus = ref('all')
const noticeAud = ref('all')
const exporting = ref(false)

const C = { blue: '#257de0', orange: '#f47230', aqua: '#00a38a', gold: '#c98a00', pink: '#d9548b', green: '#008a17', violet: '#6a4ce2', navy: '#1b2f86', red: '#d64545' }
const NAV_ICON: Record<string, string> = { overview: 'gauge-high', settings: 'sliders', students: 'user-graduate', fees: 'receipt', bills: 'award', notices: 'bullhorn', income: 'wallet', enquiries: 'inbox', staff: 'id-badge' }
const kpiColor = [C.blue, C.aqua, C.gold, C.violet, C.orange, C.green, C.navy, C.pink]

const allowed = computed<string[]>(() => (meta.value?.sections || []).map((s: any) => s.key))
const sectionInfo = computed(() => (meta.value?.sections || []).find((s: any) => s.key === tab.value))
const may = (s: string) => allowed.value.includes(s)

async function loadMeta() {
  const { data } = await api.get('/analytics/dashboard/')
  meta.value = data
  if (term.value == null) term.value = data.term
}
const params = () => ({ term: term.value ?? undefined, range: range.value, period: period.value })
let seq = 0
async function load(initial = false) {
  const my = ++seq
  if (initial || !d.value) loading.value = true; else refreshing.value = true
  loadError.value = ''
  try {
    if (!meta.value) await loadMeta()
    if (meta.value && !may(tab.value)) {
      d.value = null
      loadError.value = 'Your role cannot open this dashboard.'
      return
    }
    const { data } = await api.get(`/analytics/dashboard/${tab.value}/`, { params: params() })
    if (my === seq) d.value = data
  } catch (e: any) {
    if (my !== seq) return
    loadError.value = e?.response?.status === 403 ? (e.response.data?.detail || 'Your role cannot open this dashboard.') : errMsg(e, 'Could not load the dashboard.')
  } finally { if (my === seq) { loading.value = false; refreshing.value = false } }
}
onMounted(() => load(true))
watch(tab, () => { d.value = null; query.value = ''; load(true) })
watch([term, range, period], () => load())

async function onExport(fmt: ExportFormat) {
  exporting.value = true
  try { await exportDoc(`/analytics/dashboard/${tab.value}/`, fmt, params(), `dashboard-${tab.value}`) }
  catch (e: any) { toast.error(errMsg(e, 'Could not export the dashboard.')) }
  finally { exporting.value = false }
}

const q = computed(() => query.value.trim().toLowerCase())
const match = (...xs: any[]) => !q.value || xs.join(' ').toLowerCase().includes(q.value)
const labels = (pts: Pt[] = []) => pts.map(p => p.name)
const values = (pts: Pt[] = [], key = 'value') => pts.map(p => Number(p[key] ?? 0))
const sum = (pts: Pt[] = []) => pts.reduce((a, p) => a + Number(p.value || 0), 0)
const fx = (s: Section) => `/analytics?tab=${s}`
const short = (n: number) => moneyShort(n)

const periodOpts = [{ value: 'day', label: 'Day' }, { value: 'week', label: 'Week' }, { value: 'month', label: 'Month' }, { value: 'term', label: 'Term' }]
const noticePeriodOpts = periodOpts.slice(1)
const periodWord: Record<string, string> = { day: 'today by hour', week: 'this week by day', month: 'this month by week', term: 'this term by month' }

// tables the page filters itself (search box and the pill filters)
const recentPayments = computed(() => (tab.value === 'fees' ? d.value?.recent || [] : []).filter((r: any) => match(r.student, r.class, r.method, r.receipt)))
const billItems = computed(() => (d.value?.items || []).filter((r: any) => match(r.name)))
const noticeRows = computed(() => (tab.value === 'notices' ? d.value?.recent || [] : [])
  .filter((r: any) => (noticeAud.value === 'all' || r.audience === noticeAud.value) && match(r.title, r.audience, r.category)))
const noticeAudOpts = computed(() => [{ value: 'all', label: 'All audiences' },
  ...[...new Set<string>((tab.value === 'notices' ? d.value?.recent || [] : []).map((r: any) => r.audience))].map(a => ({ value: a, label: a }))])
const enqRows = computed(() => (tab.value === 'enquiries' ? d.value?.recent || [] : [])
  .filter((r: any) => (enqStatus.value === 'all' || r.status_key === enqStatus.value) && match(r.name, r.parent, r.class, r.source, r.status)))
const enqOpts = computed(() => [{ value: 'all', label: 'All' }, ...(d.value?.statuses || []).map((s: any) => ({ value: s.key, label: s.name }))])
const staffRows = computed(() => (d.value?.directory || []).filter((r: any) => match(r.name, r.role, r.title, r.department, r.status)))
const incomeTypes = computed(() => (tab.value === 'income' ? d.value?.types || [] : []).filter((r: any) => match(r.name)))
const TONES: Record<string, string> = { Active: 'ok', 'Paid in full': 'ok', Enrolled: 'ok', 'On leave': 'warn', 'Part-payment': 'warn', Stopped: 'bad', New: 'bad', Closed: 'mute', Declined: 'mute' }
const tone = (s: string) => TONES[s] || 'info'
const termName = computed(() => meta.value?.terms?.find((t: any) => t.id === term.value)?.label || '')
</script>

<template>
  <div class="dash">
    <PageHeader eyebrow="Intelligent & Analytics Dashboard" :title="tab === 'overview' ? 'School at a glance' : (sectionInfo?.label || 'Analytics')">
      <label class="srch">
        <i class="fa-solid fa-magnifying-glass"></i>
        <input v-model="query" placeholder="Search tables…" aria-label="Search the tables on this dashboard" />
        <button v-if="query" type="button" @click="query = ''">Clear</button>
      </label>
      <select v-model.number="term" class="sel navy" aria-label="Term" data-tour="an.filters">
        <option v-for="t in meta?.terms || []" :key="t.id" :value="t.id">{{ t.label }}{{ t.current ? ' (current)' : '' }}</option>
      </select>
      <select v-model="range" class="sel" aria-label="Date range">
        <option value="term">This term</option><option value="30d">Last 30 days</option><option value="7d">Last 7 days</option>
      </select>
      <button class="ui-btn ui-btn-ghost icon" :disabled="refreshing || loading" title="Refresh" aria-label="Refresh" @click="load()">
        <i class="fa-solid fa-rotate" :class="{ 'fa-spin': refreshing }"></i>
      </button>
      <ExportMenu look="primary" :busy="exporting" :disabled="!d" @pick="onExport" />
    </PageHeader>

    <nav v-if="meta?.sections?.length" class="dnav" aria-label="Dashboards">
      <router-link v-for="s in meta.sections" :key="s.key" :to="fx(s.key)" :title="s.hint" :class="{ on: tab === s.key }" :aria-current="tab === s.key ? 'page' : undefined">
        <i :class="'fa-solid fa-' + (NAV_ICON[s.key] || 'chart-line')"></i>
        <span>{{ s.label }}</span>
      </router-link>
    </nav>


    <div v-if="loadError && !d" class="ui-card err">
      <div><i class="fa-solid fa-triangle-exclamation"></i> {{ loadError }}</div>
      <button class="ui-btn ui-btn-primary" @click="load(true)"><i class="fa-solid fa-rotate"></i> Try again</button>
    </div>
    <div v-else-if="loading && !d" class="loading"><i class="fa-solid fa-circle-notch fa-spin"></i> Loading the dashboard…</div>

    <template v-else-if="d">
      <!-- ───────────── Overview ───────────── -->
      <template v-if="tab === 'overview'">
        <div class="kpis">
          <KpiCard label="Total students" :value="d.students.total" :foot="d.students.foot" icon="user-graduate" :color="C.blue" :to="fx('students')" />
          <KpiCard v-if="d.staff" label="Active staff" :value="d.staff.kpis[1].value" :foot="`${d.staff.kpis[0].value} on the staff list · ${d.staff.kpis[3].value} stopped`" icon="id-badge" :color="C.navy" :to="fx('staff')" />
          <KpiCard v-if="d.income" :label="d.income.kpis[0].label" :value="d.income.kpis[0].value" money :delta="d.income.kpis[0].delta" :foot="d.income.kpis[0].foot" icon="wallet" :color="C.gold" :to="fx('income')" />
          <KpiCard v-if="d.income" label="Income this month" :value="d.income.kpis[2].value" money :foot="'All income types · ' + d.income.kpis[2].foot" icon="arrow-trend-up" :color="C.violet" :to="fx('income')" />
          <KpiCard v-if="d.fees" label="Paid on term bills" :value="d.fees.kpis[1].value" money :foot="`Outstanding ${money(d.fees.kpis[2].value)}`" icon="receipt" :color="C.aqua" :to="fx('fees')" />
          <KpiCard v-if="d.fees" label="Collection rate" :value="d.fees.rate" suffix="%" :foot="`Billed ${money(d.fees.kpis[0].value)}`" icon="circle-check" :color="C.green" :to="fx('fees')" />
          <KpiCard v-if="d.enquiries" label="Enquiries awaiting response" :value="d.enquiries.kpis[3].value" :foot="`Conversion ${d.enquiries.kpis[2].value}%`" icon="inbox" :color="C.pink" :to="fx('enquiries')" />
          <KpiCard v-if="d.notices" label="Notices live now" :value="d.notices.kpis[3].value" :foot="d.notices.kpis[3].foot" icon="bullhorn" :color="C.orange" :to="fx('notices')" />
        </div>
        <div class="g3">
          <DashCard v-if="d.fees" title="Fees collected" :sub="`Payments received ${periodWord[d.fees.period]}`" :span="d.income ? 2 : 3">
            <template #action><PillToggle v-model="period" :options="periodOpts" label="Chart period" /></template>
            <DashChart type="area" money :height="260" :labels="labels(d.fees.series)" :datasets="[{ label: 'Collected', data: values(d.fees.series), color: '#00a38a' }]" aria-label="Fees collected over time" />
          </DashCard>
          <DashCard v-if="d.income" title="Income by type" :sub="d.filters.range_label" :span="d.fees ? 1 : 3">
            <p v-if="!d.income.types.length" class="empty">No income recorded in this period.</p>
            <DashChart v-else type="doughnut" money :height="260" :labels="labels(fold(d.income.types))" :datasets="[{ label: 'Income', data: values(fold(d.income.types)) }]"
              :center="short(sum(d.income.types))" center-sub="total income" aria-label="Income by type" />
          </DashCard>
        </div>
        <div class="g4">
          <router-link :to="fx('students')" class="mini">
            <h4>Students by programme <i class="fa-solid fa-arrow-up-right-from-square"></i></h4>
            <DashChart type="bar" per-bar :height="130" :labels="labels(d.students.by_programme)" :datasets="[{ label: 'Students', data: values(d.students.by_programme) }]" />
          </router-link>
          <router-link v-if="d.notices" :to="fx('notices')" class="mini">
            <h4>Notices by audience <i class="fa-solid fa-arrow-up-right-from-square"></i></h4>
            <p v-if="!d.notices.audiences.length" class="empty">No notices in this period.</p>
            <DashChart v-else type="bar" per-bar :height="130" :labels="labels(d.notices.audiences)" :datasets="[{ label: 'Notices', data: values(d.notices.audiences) }]" />
          </router-link>
          <router-link v-if="d.enquiries" :to="fx('enquiries')" class="mini">
            <h4>Enquiries by source <i class="fa-solid fa-arrow-up-right-from-square"></i></h4>
            <p v-if="!d.enquiries.sources.length" class="empty">No enquiries in this period.</p>
            <DashChart v-else type="bar" per-bar :height="130" :labels="labels(d.enquiries.sources)" :datasets="[{ label: 'Enquiries', data: values(d.enquiries.sources) }]" />
          </router-link>
          <router-link v-if="d.staff" :to="fx('staff')" class="mini">
            <h4>Staff by status <i class="fa-solid fa-arrow-up-right-from-square"></i></h4>
            <DashChart type="bar" per-bar :height="130" :labels="labels(d.staff.status)" :datasets="[{ label: 'Staff', data: values(d.staff.status) }]" />
          </router-link>
        </div>
      </template>

      <!-- ───────────── School settings ───────────── -->
      <template v-else-if="tab === 'settings'">
        <div class="kpis">
          <KpiCard v-for="(x, i) in d.kpis" :key="x.key" v-bind="x" :icon="['calendar-days','chalkboard','book','clock','house','chair','building','circle-check'][i]" :color="kpiColor[i]" />
        </div>
        <div class="g5">
          <DashCard title="Settings completion checklist" sub="Worked out from what is set up in the system" :span="3">
            <div class="chk">
              <div v-for="g in d.checklist" :key="g.group">
                <div class="chk-h"><b>{{ g.group }} settings</b><span>{{ g.pct }}%</span></div>
                <div class="bar"><div :style="{ width: g.pct + '%' }"></div></div>
                <div class="chk-items">
                  <span v-for="it in g.items" :key="it.label" :class="{ done: it.done }">
                    <i :class="it.done ? 'fa-solid fa-circle-check' : 'fa-regular fa-circle'"></i> {{ it.label }}
                  </span>
                </div>
              </div>
            </div>
            <div v-if="d.term_progress.total" class="termprog">
              <div class="chk-h"><b>Term progress</b><span>{{ d.term_progress.done }} of {{ d.term_progress.total }} school days</span></div>
              <div class="bar gold"><div :style="{ width: (d.term_progress.done * 100 / d.term_progress.total) + '%' }"></div></div>
            </div>
          </DashCard>
          <DashCard title="Configuration summary" sub="How the school is set up" :span="2">
            <dl class="dl"><div v-for="row in d.summary" :key="row[0]"><dt>{{ row[0] }}</dt><dd>{{ row[1] }}</dd></div></dl>
          </DashCard>
          <DashCard title="Classes by programme" :span="3"><BarList :items="d.classes_by_programme" :cols="2" empty="No classes set up." /></DashCard>
          <DashCard title="User accounts by role" :span="2"><BarList :items="d.users_by_role" /></DashCard>
        </div>
      </template>

      <!-- ───────────── Students ───────────── -->
      <template v-else-if="tab === 'students'">
        <div class="kpis five">
          <KpiCard v-for="(x, i) in d.kpis" :key="x.key" v-bind="x" :icon="['user-graduate','user-plus','clipboard-check','bed','user-xmark'][i]" :color="kpiColor[i]" />
        </div>
        <div class="g3">
          <DashCard title="Girls and boys">
            <DashChart type="doughnut" :height="240" :labels="labels(d.gender)" :datasets="[{ label: 'Students', data: values(d.gender) }]" :center="count(sum(d.gender))" center-sub="students" />
          </DashCard>
          <DashCard title="Enrolment by class" sub="Active students against class places" :span="2">
            <p v-if="!d.by_class.length" class="empty">No active classes set up.</p>
            <DashChart v-else type="bar" :height="240" :labels="labels(d.by_class)"
              :datasets="[{ label: 'Students', data: values(d.by_class) }, { label: 'Places', data: values(d.by_class, 'capacity'), color: '#c3cbd8' }]" />
          </DashCard>
          <DashCard title="Admissions trend" sub="New admissions per month" :span="2">
            <DashChart type="line" :height="220" :labels="labels(d.admissions_trend)" :datasets="[{ label: 'Admissions', data: values(d.admissions_trend), color: '#f47230' }]" />
          </DashCard>
          <DashCard title="Day and boarding">
            <div class="split">
              <div><b>{{ count(d.day_boarding.day) }}</b><span>Day</span></div>
              <div><b>{{ count(d.day_boarding.boarding) }}</b><span>Boarding</span></div>
            </div>
            <BarList :items="d.houses" empty="No boarding allocations." />
          </DashCard>
          <DashCard title="Age groups" :span="2">
            <DashChart type="bar" :height="200" :labels="labels(d.ages)" :datasets="[{ label: 'Students', data: values(d.ages), color: '#1b2f86' }]" />
          </DashCard>
          <DashCard title="Region of origin"><BarList :items="d.regions" empty="No regions recorded on student profiles." /></DashCard>
        </div>
      </template>

      <!-- ───────────── Fees ───────────── -->
      <template v-else-if="tab === 'fees'">
        <div class="kpis">
          <KpiCard v-for="(x, i) in d.kpis" :key="x.key" v-bind="x" :icon="['file-invoice','receipt','hourglass-half','wallet'][i]" :color="[C.navy, C.aqua, C.red, C.gold][i]" />
        </div>
        <div class="g3">
          <DashCard title="Payments over time" :sub="`Fee money received ${periodWord[d.period]}`" :span="2">
            <template #action><PillToggle v-model="period" :options="periodOpts" label="Chart period" /></template>
            <DashChart type="bar" money :height="250" :labels="labels(d.series)" :datasets="[{ label: 'Collected', data: values(d.series), color: '#00a38a' }]" />
            <div class="per">
              <button v-for="p in periodOpts" :key="p.value" type="button" :class="{ on: period === p.value }" @click="period = p.value">
                <b>{{ money(d.per[p.value]) }}</b><span>This {{ p.label.toLowerCase() }}</span>
              </button>
            </div>
          </DashCard>
          <DashCard title="Payment methods" :sub="d.filters.range_label">
            <p v-if="!d.methods.length" class="empty">No payments in this period.</p>
            <template v-else>
              <DashChart type="doughnut" money :height="210" :labels="labels(fold(d.methods))" :datasets="[{ label: 'Collected', data: values(fold(d.methods)) }]" />
              <ul class="mlist"><li v-for="m in d.methods" :key="m.key"><span>{{ m.name }} <small>· {{ m.count }}</small></span><b>{{ money(m.value) }}</b></li></ul>
            </template>
          </DashCard>
        </div>
        <DashCard title="Recent payments" :sub="q ? `Filtered by “${query}”` : `Latest fee payments · ${d.filters.range_label.toLowerCase()}`">
          <div class="tbl"><table>
            <thead><tr><th>Student</th><th>Class</th><th class="r">Amount</th><th>Method</th><th>Receipt</th><th>Date</th><th>Bill</th></tr></thead>
            <tbody><tr v-for="(r, i) in recentPayments" :key="i">
              <td><b>{{ r.student }}</b></td><td>{{ r.class }}</td><td class="r"><b>{{ money(r.amount) }}</b></td>
              <td><span class="badge info">{{ r.method }}</span></td><td>{{ r.receipt }}</td><td>{{ r.date }}</td>
              <td><span class="badge" :class="tone(r.status)">{{ r.status }}</span></td>
            </tr></tbody>
          </table><p v-if="!recentPayments.length" class="empty">No payments to show.</p></div>
        </DashCard>
      </template>

      <!-- ───────────── Bill items & scholarships ───────────── -->
      <template v-else-if="tab === 'bills'">
        <div class="kpis five">
          <KpiCard v-for="(x, i) in d.kpis" :key="x.key" v-bind="x" :icon="['tags','file-invoice-dollar','award','hand-holding-dollar','people-roof'][i]" :color="kpiColor[i]" />
        </div>
        <div class="g5">
          <DashCard title="Bill items" :sub="`Billed this term, before discounts · ${d.filters.term_label}`" :span="3">
            <div class="tbl"><table>
              <thead><tr><th>Bill item</th><th class="r">Students billed</th><th class="r">Value</th></tr></thead>
              <tbody><tr v-for="r in billItems" :key="r.name"><td><b>{{ r.name }}</b></td><td class="r">{{ count(r.students) }}</td><td class="r"><b>{{ money(r.value) }}</b></td></tr></tbody>
            </table><p v-if="!billItems.length" class="empty">No bills for this term yet.</p></div>
          </DashCard>
          <div class="stack s2">
            <DashCard title="Billed value by category"><BarList :items="d.categories" money empty="No bills for this term yet." /></DashCard>
            <DashCard title="Scholarships by type">
              <p v-if="!d.scholarship_types.length" class="empty">No scholarships or bursaries recorded.</p>
              <DashChart v-else type="doughnut" :height="220" :labels="labels(fold(d.scholarship_types))" :datasets="[{ label: 'Awards', data: values(fold(d.scholarship_types)) }]"
                :center="count(sum(d.scholarship_types))" center-sub="awards" />
            </DashCard>
            <DashCard title="Recipients by programme"><BarList :items="d.scholarship_levels" color="#c98a00" empty="No recipients yet." /></DashCard>
          </div>
        </div>
      </template>

      <!-- ───────────── Notice board ───────────── -->
      <template v-else-if="tab === 'notices'">
        <div class="kpis">
          <KpiCard v-for="(x, i) in d.kpis" :key="x.key" v-bind="x" :icon="['bullhorn','children','briefcase','thumbtack'][i]" :color="[C.orange, C.aqua, C.navy, C.blue][i]" />
        </div>
        <div class="g3">
          <DashCard title="Notices posted" :sub="`Published ${periodWord[d.period]}`" :span="2">
            <template #action><PillToggle :model-value="d.period" :options="noticePeriodOpts" label="Chart period" @update:model-value="period = $event" /></template>
            <DashChart type="bar" :height="240" :labels="labels(d.series)" :datasets="[{ label: 'Notices', data: values(d.series), color: '#f47230' }]" />
          </DashCard>
          <DashCard title="By audience and category" :sub="d.filters.range_label">
            <BarList :items="d.audiences" empty="No notices in this period." />
            <template v-if="d.categories.length"><hr class="hr" /><BarList :items="d.categories" /></template>
          </DashCard>
        </div>
        <DashCard title="Recent notices">
          <template #action><PillToggle v-model="noticeAud" :options="noticeAudOpts" label="Audience" /></template>
          <div class="tbl"><table>
            <thead><tr><th>Notice</th><th>Audience</th><th>Category</th><th>Posted</th><th>On the board</th></tr></thead>
            <tbody><tr v-for="(r, i) in noticeRows" :key="i">
              <td><b>{{ r.title }}</b> <i v-if="r.pinned" class="fa-solid fa-thumbtack pin" title="Pinned"></i></td>
              <td><span class="badge info">{{ r.audience }}</span></td><td><span class="badge" :class="r.category === 'Urgent' ? 'bad' : 'mute'">{{ r.category }}</span></td>
              <td>{{ r.date }}</td><td><span class="badge" :class="r.live ? 'ok' : 'mute'">{{ r.live ? 'Live' : 'Expired' }}</span></td>
            </tr></tbody>
          </table><p v-if="!noticeRows.length" class="empty">No notices to show.</p></div>
        </DashCard>
      </template>

      <!-- ───────────── Income & expenses ───────────── -->
      <template v-else-if="tab === 'income'">
        <div class="kpis">
          <KpiCard v-for="(x, i) in d.kpis" :key="x.key" v-bind="x" :icon="['sun','calendar-week','calendar','building-columns'][i]" :color="[C.gold, C.aqua, C.blue, C.navy][i]" />
        </div>

        <!-- Period cards: income · expenses · net for today / week / month / term -->
        <div v-if="d.periods?.length" class="periods">
          <div v-for="p in d.periods" :key="p.key" class="period">
            <small>{{ p.label }}</small>
            <div class="pr"><span>Income</span><b class="in">{{ money(p.income) }}</b></div>
            <div class="pr"><span>Expenses</span><b class="out">{{ money(p.expenses) }}</b></div>
            <div class="pr net"><span>Net</span><b :class="p.net < 0 ? 'out' : 'in'">{{ money(p.net) }}</b></div>
          </div>
        </div>

        <div class="g5">
          <DashCard title="Income types" :sub="`Share of income · ${d.filters.range_label.toLowerCase()}`" :span="2">
            <p v-if="!d.types.length" class="empty">No income recorded in this period.</p>
            <DashChart v-else type="doughnut" money :height="270" :labels="labels(fold(d.types))" :datasets="[{ label: 'Income', data: values(fold(d.types)) }]"
              :center="short(d.window_total)" center-sub="received" />
          </DashCard>
          <DashCard title="Income vs expenses, month by month" :sub="d.filters.term_label" :span="3">
            <DashChart type="bar" money :height="270" :labels="labels(d.monthly)"
              :datasets="[
                { label: 'Income', data: values(d.monthly, 'now'), color: '#00a38a' },
                { label: 'Expenses', data: d.monthly.map((m: any) => m.expenses), color: '#dc2626' }
              ]" />
          </DashCard>
        </div>

        <div class="g5">
          <DashCard title="Expense types" :sub="`Share of expenses · ${d.filters.range_label.toLowerCase()}`" :span="2">
            <p v-if="!d.expense_types?.length" class="empty">No expenses recorded in this period.</p>
            <DashChart v-else type="doughnut" money :height="270" :labels="labels(fold(d.expense_types))" :datasets="[{ label: 'Expenses', data: values(fold(d.expense_types)) }]"
              :center="short(d.window_expenses_total)" center-sub="spent" />
          </DashCard>
          <DashCard title="Income by type" :span="3">
            <div class="tbl"><table>
              <thead><tr><th>Income type</th><th class="r">Amount</th><th>Share</th></tr></thead>
              <tbody><tr v-for="t in incomeTypes" :key="t.name"><td><b>{{ t.name }}</b></td><td class="r" :class="{ neg: t.value < 0 }">{{ money(t.value) }}</td>
                <td><span class="share"><span :style="{ width: Math.max(0, t.share) + '%' }"></span></span> {{ t.share }}%</td></tr></tbody>
            </table><p v-if="!incomeTypes.length" class="empty">No income to show.</p></div>
          </DashCard>
        </div>

        <div class="g3">
          <DashCard title="Latest expenses" sub="Most recent approved expenses" :span="2">
            <div class="tbl"><table>
              <thead><tr><th>Date</th><th>Type</th><th>Paid to</th><th class="r">Amount</th></tr></thead>
              <tbody><tr v-for="(r, i) in (d.latest_expenses || [])" :key="i">
                <td>{{ r.date }}</td><td><b>{{ r.type }}</b></td><td>{{ r.payee || '—' }}</td><td class="r neg">{{ money(r.amount) }}</td>
              </tr></tbody>
            </table><p v-if="!(d.latest_expenses || []).length" class="empty">No expenses yet.</p></div>
          </DashCard>
          <DashCard title="Latest non-fee income" sub="Receipts other than tuition">
            <ul class="lst">
              <li v-for="(r, i) in (d.latest_income || [])" :key="i">
                <span><b>{{ r.type }}</b><small v-if="r.received_from"> · {{ r.received_from }}</small><small> · {{ r.date }}</small></span>
                <b class="in">{{ money(r.amount) }}</b>
              </li>
            </ul>
            <p v-if="!(d.latest_income || []).length" class="empty">No non-fee income yet.</p>
          </DashCard>
        </div>
      </template>

      <!-- ───────────── Enquiries ───────────── -->
      <template v-else-if="tab === 'enquiries'">
        <div class="kpis five">
          <KpiCard v-for="(x, i) in d.kpis" :key="x.key" v-bind="x" :icon="['inbox','calendar-week','user-check','clock','person-walking'][i]" :color="[C.violet, C.blue, C.aqua, C.red, C.gold][i]" />
        </div>
        <div class="g3">
          <DashCard title="Status funnel" :sub="d.filters.range_label"><BarList :items="d.funnel" /></DashCard>
          <DashCard title="By source">
            <p v-if="!d.sources.length" class="empty">No enquiries in this period.</p>
            <DashChart v-else type="doughnut" :height="240" :labels="labels(fold(d.sources))" :datasets="[{ label: 'Enquiries', data: values(fold(d.sources)) }]" :center="count(sum(d.sources))" center-sub="enquiries" />
          </DashCard>
          <DashCard title="Class wanted"><BarList :items="d.classes" color="#257de0" empty="No enquiries in this period." /></DashCard>
        </div>
        <DashCard title="Recent enquiries">
          <template #action><PillToggle v-model="enqStatus" :options="enqOpts" label="Status" /></template>
          <div class="tbl"><table>
            <thead><tr><th>Child</th><th>Parent</th><th>Class wanted</th><th>Source</th><th>Status</th><th>Received</th></tr></thead>
            <tbody><tr v-for="(r, i) in enqRows" :key="i"><td><b>{{ r.name }}</b></td><td>{{ r.parent }}</td><td>{{ r.class || '—' }}</td>
              <td><span class="badge info">{{ r.source }}</span></td><td><span class="badge" :class="tone(r.status)">{{ r.status }}</span></td><td>{{ r.date }}</td></tr></tbody>
          </table><p v-if="!enqRows.length" class="empty">No enquiries to show.</p></div>
        </DashCard>
      </template>

      <!-- ───────────── Staff / HR ───────────── -->
      <template v-else-if="tab === 'staff'">
        <div class="kpis five">
          <KpiCard v-for="(x, i) in d.kpis" :key="x.key" v-bind="x" :icon="['users','user-check','umbrella-beach','user-slash','calendar-check'][i]" :color="[C.navy, C.aqua, C.gold, C.red, C.violet][i]" />
        </div>
        <div class="g5">
          <DashCard title="HR roles" sub="Working staff by role" :span="3">
            <BarList :items="d.roles" :cols="2" empty="No staff accounts yet." />
            <template v-if="d.titles.length"><hr class="hr" /><h4 class="sub">Job titles</h4><BarList :items="d.titles" :cols="2" color="#1b2f86" /></template>
          </DashCard>
          <div class="stack s2">
            <DashCard title="Teaching and non-teaching">
              <DashChart type="doughnut" :height="200" :labels="labels(d.teaching)" :datasets="[{ label: 'Staff', data: values(d.teaching) }]" :center="count(sum(d.teaching))" center-sub="working" />
            </DashCard>
            <DashCard title="By department"><BarList :items="d.departments" color="#257de0" /></DashCard>
            <DashCard v-if="d.leave_types.length" title="Leave by type" :sub="d.filters.range_label"><BarList :items="d.leave_types" color="#c98a00" /></DashCard>
          </div>
        </div>
        <DashCard title="Staff list" sub="Search above to filter by name, role or department">
          <div class="tbl"><table>
            <thead><tr><th>Name</th><th>Staff no.</th><th>Role</th><th>Job title</th><th>Department</th><th>Status</th></tr></thead>
            <tbody><tr v-for="(r, i) in staffRows" :key="i"><td><b>{{ r.name }}</b></td><td>{{ r.staff_no || '—' }}</td><td>{{ r.role }}</td><td>{{ r.title || '—' }}</td>
              <td>{{ r.department || '—' }}</td><td><span class="badge" :class="tone(r.status)">{{ r.status }}</span></td></tr></tbody>
          </table><p v-if="!staffRows.length" class="empty">No staff to show.</p></div>
        </DashCard>
      </template>

      <p class="foot">Figures in Ghana cedis from the school's live records{{ termName ? ` · ${termName}` : '' }}. Fee and income money is counted on the day it is received.</p>
    </template>
  </div>
</template>

<style scoped>
.dash { --gap:16px; }
.srch { display:flex; align-items:center; gap:8px; background:#fff; border:1.5px solid var(--nis-line-2); border-radius:999px; padding:0 12px; height:40px; min-width:180px; }
.srch i { color:var(--nis-placeholder); font-size:13px; }
.srch input { border:0; outline:none; font:inherit; font-size:14px; width:100%; background:transparent; }
.srch button { border:0; background:none; color:var(--nis-green); font-weight:800; font-size:12px; cursor:pointer; }
.sel { font:inherit; font-size:13.5px; font-weight:800; height:40px; border-radius:999px; padding:0 14px; border:1.5px solid var(--nis-line-2); background:#fff; color:var(--nis-ink); cursor:pointer; }
.sel.navy { background:var(--nis-navy); border-color:var(--nis-navy); color:#fff; }
.icon { width:40px; height:40px; padding:0; justify-content:center; }
.dnav { display:flex; flex-wrap:wrap; gap:6px; margin:-8px 0 16px; }
.dnav a { display:inline-flex; align-items:center; gap:6px; padding:5px 12px; border-radius:999px; background:#fff; border:1px solid var(--nis-line); text-decoration:none; color:var(--nis-ink-2); font-size:12.5px; font-weight:700; white-space:nowrap; transition:background .15s; }
.dnav a:hover { background:var(--nis-surface-2); }
.dnav a i { color:#c98a00; font-size:12px; }
.dnav a.on { background:var(--nis-navy); border-color:var(--nis-navy); color:#fff; }
.dnav a.on i { color:#7fd6c4; }
@media print { .dnav { display:none; } }
.err { padding:20px; display:flex; flex-direction:column; gap:14px; align-items:flex-start; color:var(--nis-danger); }
.loading { padding:64px 16px; text-align:center; color:var(--nis-muted); }
.kpis { display:grid; grid-template-columns:repeat(4, minmax(0,1fr)); gap:var(--gap); margin-bottom:var(--gap); }
.kpis.five { grid-template-columns:repeat(5, minmax(0,1fr)); }
@media (max-width:1200px){ .kpis, .kpis.five { grid-template-columns:repeat(3, minmax(0,1fr)); } }
@media (max-width:760px){ .kpis, .kpis.five { grid-template-columns:repeat(2, minmax(0,1fr)); } }
.g3 { display:grid; grid-template-columns:repeat(3, minmax(0,1fr)); gap:var(--gap); margin-bottom:var(--gap); }
.g4 { display:grid; grid-template-columns:repeat(4, minmax(0,1fr)); gap:var(--gap); margin-bottom:var(--gap); }
.g5 { display:grid; grid-template-columns:repeat(5, minmax(0,1fr)); gap:var(--gap); margin-bottom:var(--gap); }
.stack { display:flex; flex-direction:column; gap:var(--gap); min-width:0; } .stack.s2 { grid-column:span 2; }
@media (max-width:1000px){ .g3, .g5 { grid-template-columns:1fr; } .g4 { grid-template-columns:repeat(2, minmax(0,1fr)); } .stack.s2 { grid-column:auto; } }
@media (max-width:600px){ .g4 { grid-template-columns:1fr; } }
.mini { display:block; background:#fff; border:1px solid var(--nis-line); border-radius:16px; padding:14px 16px; text-decoration:none; color:inherit; transition:transform .15s, box-shadow .15s; min-width:0; }
.mini:hover { transform:translateY(-2px); box-shadow:0 10px 24px rgba(18,31,92,.10); }
.mini h4 { display:flex; justify-content:space-between; font-size:13.5px; font-weight:800; color:var(--nis-navy); margin:0 0 8px; }
.mini h4 i { font-size:10px; color:var(--nis-green); }
.empty { font-size:13px; color:var(--nis-muted); padding:8px 0; }
.chk { display:flex; flex-direction:column; gap:18px; }
.chk-h { display:flex; justify-content:space-between; font-size:13.5px; margin-bottom:6px; } .chk-h span { font-weight:800; color:var(--nis-green); }
.bar { height:8px; border-radius:99px; background:#eef1f6; overflow:hidden; margin-bottom:8px; } .bar div { height:100%; background:#00a38a; border-radius:99px; transition:width .7s; }
.bar.gold div { background:#c98a00; }
.chk-items { display:flex; flex-wrap:wrap; gap:8px; }
.chk-items span { font-size:12px; font-weight:700; padding:6px 10px; border-radius:999px; border:1px solid var(--nis-line-2); color:var(--nis-muted); background:#fff; }
.chk-items span.done { background:#e6f6f2; border-color:#b5e3d8; color:#0b6b5c; }
.chk-items span.done i { color:#00a38a; }
.termprog { margin-top:20px; padding-top:16px; border-top:1px solid var(--nis-line); }
.dl { margin:0; } .dl div { display:flex; justify-content:space-between; gap:12px; padding:9px 0; border-bottom:1px solid #eef1f6; font-size:13px; }
.dl dt { font-weight:700; color:var(--nis-ink); flex-shrink:0; } .dl dd { margin:0; color:var(--nis-muted); text-align:right; }
.split { display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-bottom:14px; }
.split div { background:var(--nis-surface-2); border-radius:12px; padding:12px; text-align:center; }
.split b { display:block; font-size:20px; color:var(--nis-navy); } .split span { font-size:11px; font-weight:800; color:var(--nis-muted); text-transform:uppercase; }
.per { display:grid; grid-template-columns:repeat(4, minmax(0,1fr)); gap:10px; margin-top:12px; }
@media (max-width:600px){ .per { grid-template-columns:repeat(2, minmax(0,1fr)); } }
.per button { font:inherit; border:1px solid var(--nis-line); background:var(--nis-surface-2); border-radius:12px; padding:10px 6px; cursor:pointer; text-align:center; }
.per button.on { border-color:#00a38a; background:#e6f6f2; }
.per b { display:block; font-size:14px; color:var(--nis-navy); font-variant-numeric:tabular-nums; } .per span { font-size:10.5px; font-weight:800; color:var(--nis-muted); text-transform:uppercase; }
.mlist { list-style:none; padding:0; margin:8px 0 0; display:flex; flex-direction:column; gap:6px; }
.mlist li { display:flex; justify-content:space-between; font-size:13px; } .mlist small { color:var(--nis-muted); }
.tbl { overflow-x:auto; }
.tbl table { width:100%; border-collapse:collapse; font-size:13px; min-width:560px; }
.tbl th { text-align:left; font-size:11px; text-transform:uppercase; letter-spacing:.4px; color:var(--nis-muted); font-weight:800; padding:0 12px 8px 0; border-bottom:1px solid var(--nis-line); }
.tbl td { padding:10px 12px 10px 0; border-bottom:1px solid #eef1f6; vertical-align:top; }
.tbl tr:hover td { background:var(--nis-surface-2); }
.r { text-align:right !important; } .neg { color:var(--nis-danger); }
.badge { display:inline-block; font-size:11px; font-weight:800; padding:2px 9px; border-radius:999px; white-space:nowrap; }
.badge.ok { background:#e6f4ec; color:#19633e; } .badge.warn { background:#fff4e5; color:#8a4b00; } .badge.bad { background:#fde8e7; color:#b42318; }
.badge.info { background:#eaf2fd; color:#1d5fae; } .badge.mute { background:#eef1f6; color:#3a4459; }
.pin { color:#f47230; font-size:11px; }
.share { display:inline-block; width:70px; height:8px; background:#eef1f6; border-radius:99px; overflow:hidden; vertical-align:middle; }
.share span { display:block; height:100%; background:#c98a00; }
.hr { border:0; border-top:1px solid var(--nis-line); margin:16px 0; }
.sub { font-size:13px; font-weight:800; color:var(--nis-navy); margin:0 0 10px; }
.foot { text-align:center; font-size:11.5px; color:var(--nis-muted); margin:8px 0 4px; }
@media print { .srch, .sel, .icon { display:none !important; } }

/* Income & expenses tab additions */
.periods { display:grid; grid-template-columns:repeat(auto-fit, minmax(170px, 1fr)); gap:12px; margin-bottom:16px; }
.period { background:#fff; border:1px solid var(--nis-line); border-radius:12px; padding:12px 14px; box-shadow:0 1px 2px rgba(15,23,42,.04); }
.period small { font-size:10.5px; font-weight:800; letter-spacing:.6px; text-transform:uppercase; color:var(--nis-muted); }
.period .pr { display:flex; justify-content:space-between; align-items:baseline; margin-top:6px; font-size:12.5px; color:var(--nis-ink-2); }
.period .pr b { font-weight:800; font-size:13px; }
.period .pr.net { border-top:1px dashed var(--nis-line); padding-top:6px; margin-top:8px; }
.period .pr b.in { color:#0e7a44; }
.period .pr b.out { color:#c62828; }
.lst { list-style:none; padding:0; margin:0; }
.lst li { display:flex; justify-content:space-between; align-items:baseline; gap:10px; padding:8px 0; border-bottom:1px solid #f1f5f9; font-size:12.5px; }
.lst li:last-child { border-bottom:0; }
.lst li small { color:var(--nis-muted); font-weight:500; margin-left:4px; }
.lst li b.in { color:#0e7a44; font-weight:800; }
.tbl .neg { color:#c62828; }


/* Fit the viewport: shell gives us h-full, so we claim it and scroll internally */
.dash { display:flex; flex-direction:column; height:100%; min-height:0; }
.dash > :not(nav):not(:first-child) { min-height:0; }
.dash .dnav { flex-shrink:0; }
.dash > .kpis,
.dash > .g5,
.dash > .g3,
.dash > .kpis.five,
.dash > .periods { flex-shrink:0; }
/* Tighter gaps on the overview so everything packs in */
.dash .kpis { gap:8px; margin-bottom:10px; }
.dash .g5, .dash .g3 { gap:10px; margin-bottom:10px; }
.dash .periods { gap:8px; margin-bottom:10px; }

</style>
