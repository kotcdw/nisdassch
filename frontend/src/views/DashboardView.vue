<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { api } from '@/lib/api'
import { ghs, fmtDateTime } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/components/app/PageHeader.vue'

const auth = useAuthStore()
const HONORIFICS = new Set(['mr', 'mrs', 'ms', 'miss', 'dr', 'rev', 'pastor', 'elder', 'sir', 'madam', 'prof'])
const firstName = computed(() => {
  const parts = (auth.user?.full_name || '').split(/\s+/).filter(w => !HONORIFICS.has(w.replace(/\.$/, '').toLowerCase()))
  return parts[0] || 'there'
})

const d = ref<any>(null)
const loading = ref(true)
const refreshing = ref(false)
const loadError = ref('')
const forbidden = ref(false)
const now = ref(new Date())
let clock: number | undefined

async function load() {
  if (refreshing.value) return
  refreshing.value = true; loadError.value = ''
  try {
    const { data } = await api.get('/dashboard/analytics/')
    d.value = data; forbidden.value = false
  } catch (e: any) {
    const status = e?.response?.status
    forbidden.value = status === 403
    if (forbidden.value) {
      loadError.value = 'The dashboard is only available to staff accounts. Please sign in with a staff account.'
    } else if (status === 404) {
      loadError.value = 'The dashboard analytics route is missing on the running Django server. Restart the server, then try again.'
    } else if (!e?.response) {
      loadError.value = 'Could not reach the API server. Check that Django is running, then try again.'
    } else {
      loadError.value = 'Could not load the dashboard right now. Please try again.'
    }
  } finally {
    loading.value = false; refreshing.value = false
  }
}
onMounted(() => {
  load()
  clock = window.setInterval(() => (now.value = new Date()), 60_000)
})
onBeforeUnmount(() => window.clearInterval(clock))

const fmt = (n: any) => Number(n || 0).toLocaleString(undefined, { maximumFractionDigits: 0 })
const currentTermLabel = computed(() => d.value?.current_term ? `${d.value.current_term.name} · ${d.value.current_term.year}` : 'No active term')
const subtitle = computed(() => `${now.value.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })} · ${now.value.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit', hour12: false })} · ${currentTermLabel.value}`)


const alertRows = computed(() => (d.value?.insights || []).slice(0, 3))

const tabs = computed(() => {
  const data = d.value; if (!data) return []
  const list: any[] = [{ id: 'students', label: 'Students', icon: 'fa-users' }]
  if (data.billing) list.push({ id: 'finance', label: 'Fees & income', icon: 'fa-receipt' })
  list.push({ id: 'school', label: 'School', icon: 'fa-school' }, { id: 'notice', label: 'Notice board', icon: 'fa-bullhorn' })
  if (data.enquiries) list.push({ id: 'enquiries', label: 'Enquiries', icon: 'fa-inbox' })
  if (data.hr) list.push({ id: 'staff', label: 'Staff', icon: 'fa-id-badge' })
  return list
})
const activeTab = ref('students')
watch(tabs, list => { if (list.length && !list.some(t => t.id === activeTab.value)) activeTab.value = list[0].id })

/* school */
const schoolCells = computed(() => {
  const data = d.value; if (!data) return []
  const s = data.setup
  return [
    { label: 'Profile complete', value: `${s.profile_complete}%`, sub: s.profile_complete < 100 ? 'Missing fields in settings' : 'All fields complete' },
    { label: 'Academic years', value: fmt(s.years), sub: s.current_year ? `${s.current_year} current` : 'None current' },
    { label: 'Terms', value: fmt(s.terms), sub: data.current_term ? `${data.current_term.name} current` : 'No current term' },
    { label: 'Programmes', value: fmt(s.programmes), sub: 'Learning levels' },
    { label: 'Classes', value: `${s.active_classes} / ${s.classes}`, sub: 'Active / total' },
    { label: 'Subjects', value: fmt(s.subjects), sub: 'On the timetable' },
    { label: 'Periods', value: fmt(s.periods), sub: 'Daily time slots' },
    { label: 'Grade bands', value: fmt(s.grade_bands), sub: 'Grading scale' },
    { label: 'Fee items', value: `${s.active_fee_items} / ${s.fee_items}`, sub: 'Active / total' },
    { label: 'Seats used', value: `${s.capacity_utilization_pct}%`, sub: `${fmt(s.enrolled_active)} of ${fmt(s.total_capacity)} seats` },
    { label: 'Term progress', value: s.term_progress ? `${s.term_progress.pct}%` : '—', sub: s.term_progress ? `${s.term_progress.days_remaining} day${s.term_progress.days_remaining === 1 ? '' : 's'} remaining` : 'No current term' },
    { label: 'Term dates', value: data.current_term ? data.current_term.start_date.slice(0, 10) : '—', sub: data.current_term ? `Ends ${data.current_term.end_date.slice(0, 10)}` : '' },
  ]
})

/* students */
const studentCells = computed(() => {
  const s = d.value?.students; if (!s) return []
  return [
    { label: 'Active students', value: fmt(s.active), sub: `${fmt(s.total)} total records` },
    { label: 'New this month', value: fmt(s.new_this_month), sub: `${fmt(s.new_this_term)} this term` },
    { label: 'Unassigned', value: fmt(s.unassigned), sub: s.unassigned ? 'Need a class' : 'All assigned' },
    { label: 'Inactive', value: fmt(s.inactive), sub: 'Not currently enrolled' },
  ]
})
const studentClasses = computed(() => (d.value?.students?.by_class || []).filter((c: any) => c.is_active))

/* finance */
const paymentPeriods = computed(() => {
  const b = d.value?.billing; if (!b) return []
  const p = b.periods
  const out: any[] = [
    { label: 'Today', value: ghs(p.today.amount), sub: `${p.today.count} payment${p.today.count === 1 ? '' : 's'}` },
    { label: 'This week', value: ghs(p.week.amount), sub: `${p.week.count} payment${p.week.count === 1 ? '' : 's'}` },
    { label: 'This month', value: ghs(p.month.amount), sub: `${p.month.count} payment${p.month.count === 1 ? '' : 's'}` },
  ]
  if (p.term) out.push({ label: 'This term', value: ghs(p.term.amount), sub: p.term.label })
  return out
})
const financeCells = computed(() => {
  const s = d.value?.billing?.summary; if (!s) return []
  return [
    { label: 'Billed', value: ghs(s.billed), sub: `${fmt(s.invoices)} invoices` },
    { label: 'Collected', value: ghs(s.collected), sub: `${s.collection_rate}% of billed` },
    { label: 'Outstanding', value: ghs(s.outstanding), sub: 'Unpaid balance' },
    { label: 'Overdue', value: `${fmt(s.overdue_count)} invoice${s.overdue_count === 1 ? '' : 's'}`, sub: ghs(s.overdue_amount) },
  ]
})
const methodRows = computed(() => {
  const inc = d.value?.income; if (!inc) return []
  const map: Record<string, any> = {}
  const add = (rows: any[], field: string) => {
    for (const r of rows || []) {
      if (!map[r.key]) map[r.key] = { key: r.key, label: r.label, today: 0, month: 0, term: 0 }
      map[r.key][field] = r.amount
    }
  }
  add(inc.by_method_today || [], 'today'); add(inc.by_method_month || [], 'month'); add(inc.by_method_term || [], 'term')
  return Object.values(map).sort((a, b) => b.term - a.term || b.month - a.month)
})
const categoryRows = computed(() => d.value?.income?.by_category_month || [])
const termRows = computed(() => d.value?.billing?.by_term || [])
const expensePeriods = computed(() => {
  const ep = d.value?.billing?.expenses?.periods; if (!ep) return []
  const out: any[] = []
  const add = (p: any) => p && out.push({ label: p.label, value: ghs(p.amount), sub: `${p.count} expense${p.count === 1 ? '' : 's'}` })
  add(ep.today); add(ep.week); add(ep.month); add(ep.term)
  return out
})
const latestExpenses = computed(() => d.value?.billing?.expenses?.latest || [])
const financeNet = computed(() => {
  const ip = d.value?.billing?.periods; const ep = d.value?.billing?.expenses?.periods
  if (!ip || !ep) return []
  const pair = (inc: any, exp: any, label: string) => ({
    label,
    income: Number(inc?.amount || 0),
    expenses: Number(exp?.amount || 0),
    net: Number(inc?.amount || 0) - Number(exp?.amount || 0),
  })
  const out = [pair(ip.today, ep.today, 'Today'), pair(ip.week, ep.week, 'This week'), pair(ip.month, ep.month, 'This month')]
  if (ip.term) out.push(pair(ip.term, ep.term, 'This term'))
  return out
})
const scholarshipPills = computed(() => d.value?.scholarships?.students || [])
const billCells = computed(() => {
  const bi = d.value?.bill_items; const sc = d.value?.scholarships; if (!bi) return []
  return [
    { label: 'Fee items', value: `${bi.active} active`, sub: `${bi.total} total · ${bi.general} general · ${bi.class_specific} class-specific` },
    { label: 'Catalog value', value: ghs(bi.catalog_total), sub: 'Total of all fee items' },
    { label: 'Scholarships', value: fmt(sc?.count || 0), sub: `${fmt(sc?.standard || 0)} on standard fees` },
  ]
})

/* notice board */
const noticeCells = computed(() => {
  const n = d.value?.notice_board; if (!n) return []
  return [
    { label: 'Published', value: fmt(n.published), sub: `${fmt(n.published_this_month)} this month` },
    { label: 'Drafts', value: fmt(n.draft), sub: 'Waiting to publish' },
    { label: 'Archived', value: fmt(n.archived), sub: `${fmt(n.total)} total` },
    { label: 'Pinned', value: fmt(n.pinned), sub: n.expiring_soon ? `${n.expiring_soon} expiring soon` : 'Always on top' },
  ]
})
const recentAnnouncements = computed(() => (d.value?.notice_board?.recent || []).slice(0, 4))
const audienceRows = computed(() => d.value?.notice_board?.by_visibility || [])
const noticeCategories = computed(() => d.value?.notice_board?.by_category || [])

/* enquiries */
const enquiryCells = computed(() => {
  const e = d.value?.enquiries; if (!e) return []
  return [
    { label: 'Open enquiries', value: fmt(e.open), sub: `${fmt(e.total)} total enquiries` },
    { label: 'New this week', value: fmt(e.new_this_week), sub: `${fmt(e.new_this_month)} this month` },
    { label: 'Enrolled', value: fmt(e.enrolled), sub: 'Converted to students' },
    { label: 'Conversion rate', value: `${e.conversion_rate}%`, sub: `${fmt(e.enrolled)} of ${fmt(e.total)}` },
  ]
})
const enquiryStatusRows = computed(() => d.value?.enquiries?.by_status || [])
const recentEnquiries = computed(() => (d.value?.enquiries?.recent || []).slice(0, 4))

/* staff */
const hrCells = computed(() => {
  const h = d.value?.hr; if (!h) return []
  return [
    { label: 'Total staff', value: fmt(h.total_staff), sub: 'Staff profiles' },
    { label: 'Active', value: fmt(h.active), sub: 'Currently on duty' },
    { label: 'On leave', value: fmt(h.on_leave), sub: `${fmt(h.on_leave_today)} approved leave today` },
    { label: 'Exited', value: fmt(h.exited), sub: 'No longer on staff' },
    { label: 'Pending leave', value: fmt(h.pending_leave), sub: `${fmt(h.leave_total)} requests total` },
    { label: 'Monthly payroll', value: ghs(h.monthly_payroll_total, { compact: true }), sub: `${fmt(h.payroll_runs)} payroll runs` },
  ]
})
const hrRoleRows = computed(() => d.value?.hr?.by_role || [])
const hrDeptRows = computed(() => d.value?.hr?.by_department || [])
</script>

<template>
  <div v-if="loading && !d" class="py-24 text-center text-slate-500">
    <i class="fa-solid fa-circle-notch fa-spin text-2xl mb-3"></i>
    <div>Loading dashboard…</div>
  </div>

  <div v-else-if="loadError && !d" class="ui-card error-card">
    <div class="error-text"><i class="fa-solid fa-triangle-exclamation"></i> {{ loadError }}</div>
    <div class="error-actions">
      <button class="ui-btn ui-btn-primary" @click="load"><i class="fa-solid fa-rotate"></i> Try again</button>
      <RouterLink v-if="forbidden" to="/" class="ui-btn ui-btn-ghost">← Back to public website</RouterLink>
    </div>
  </div>

  <div v-else-if="d" class="simple-dash">
    <PageHeader eyebrow="Dashboard" :title="`Welcome back, ${firstName}`" :subtitle="subtitle">
      <button class="ui-btn ui-btn-ghost" :disabled="refreshing" @click="load">
        <i class="fa-solid fa-rotate" :class="{ 'fa-spin': refreshing }"></i> Refresh
      </button>
    </PageHeader>

    <div v-if="alertRows.length" class="alerts">
      <div v-for="(a, i) in alertRows" :key="i" class="alert-row" :class="a.tone">
        <i class="fa-solid" :class="a.icon"></i>
        <span class="alert-text"><b>{{ a.title }}</b><template v-if="a.detail"> — {{ a.detail }}</template></span>
        <RouterLink v-if="a.link" :to="a.link" class="alert-link">{{ a.link_label || 'Open' }} →</RouterLink>
      </div>
    </div>

    <div class="tabs" role="tablist" aria-label="Dashboard sections" data-tour="dash.modules">
      <button v-for="t in tabs" :key="t.id" type="button" role="tab" :aria-selected="activeTab === t.id" :class="{ on: activeTab === t.id }" @click="activeTab = t.id">
        <i class="fa-solid" :class="t.icon"></i> {{ t.label }}
      </button>
    </div>

    <!-- Students -->
    <section v-if="activeTab === 'students'" class="ui-card panel" role="tabpanel">
      <header class="panel-head">
        <div><span class="ui-eyebrow">Students</span><h2 class="ui-h2">Student overview</h2></div>
        <RouterLink to="/students" class="panel-link">Open students →</RouterLink>
      </header>
      <div class="cells">
        <div v-for="c in studentCells" :key="c.label" class="cell"><span>{{ c.label }}</span><b>{{ c.value }}</b><small v-if="c.sub">{{ c.sub }}</small></div>
      </div>
      <div class="two-col">
        <div>
          <h3 class="list-title">Gender</h3>
          <ul class="simple-list"><li v-for="g in d.students.by_gender" :key="g.key"><span>{{ g.label }}</span><b>{{ g.count }}</b></li></ul>
        </div>
        <div>
          <h3 class="list-title">Admission stage</h3>
          <ul class="simple-list"><li v-for="s in d.students.by_stage" :key="s.key"><span>{{ s.label }}</span><b>{{ s.count }}</b></li></ul>
        </div>
      </div>
      <div class="list-block">
        <h3 class="list-title">Enrolment by class</h3>
        <div class="pill-grid">
          <span v-for="c in studentClasses" :key="c.id" class="data-pill"><b>{{ c.name }}</b> {{ c.total }}/{{ c.capacity }}</span>
        </div>
        <p v-if="!studentClasses.length" class="empty-line">No active classes configured.</p>
      </div>
    </section>

    <!-- Fees & income -->
    <section v-else-if="activeTab === 'finance'" class="ui-card panel" role="tabpanel">
      <header class="panel-head">
        <div><span class="ui-eyebrow">Finance</span><h2 class="ui-h2">Fees & income</h2></div>
        <div class="panel-link-row">
          <RouterLink to="/help#billing" class="panel-help" title="How billing works">
            <i class="fa-regular fa-circle-question"></i>
          </RouterLink>
          <RouterLink to="/billing" class="panel-link">Open billing →</RouterLink>
        </div>
      </header>
      <div class="cells">
        <div v-for="c in paymentPeriods" :key="c.label" class="cell"><span>{{ c.label }}</span><b class="money">{{ c.value }}</b><small v-if="c.sub">{{ c.sub }}</small></div>
      </div>
      <div class="cells gap-top-sm">
        <div v-for="c in financeCells" :key="c.label" class="cell"><span>{{ c.label }}</span><b class="money">{{ c.value }}</b><small v-if="c.sub">{{ c.sub }}</small></div>
      </div>
      <!-- Income · Expenses · Net per period (pulled over from the old Accounts overview) -->
      <div v-if="financeNet.length" class="net-strip gap-top-sm">
        <div v-for="n in financeNet" :key="n.label" class="net-card">
          <small>{{ n.label }}</small>
          <div class="nr"><span>Income</span><b class="in">{{ ghs(n.income, { compact: true }) }}</b></div>
          <div class="nr"><span>Expenses</span><b class="out">{{ ghs(n.expenses, { compact: true }) }}</b></div>
          <div class="nr net"><span>Net</span><b :class="n.net < 0 ? 'out' : 'in'">{{ ghs(n.net, { compact: true }) }}</b></div>
        </div>
      </div>

      <div class="two-col">
        <div>
          <h3 class="list-title">Payments by method</h3>
          <ul class="simple-list">
            <li v-for="m in methodRows" :key="m.key"><span>{{ m.label }}<small> · {{ ghs(m.today) }} today</small></span><span class="right-sub"><b>{{ ghs(m.month) }}</b><small>this month · {{ ghs(m.term) }} term</small></span></li>
          </ul>
          <p v-if="!methodRows.length" class="empty-line">No payments recorded yet.</p>
        </div>
        <div>
          <h3 class="list-title">Income by fee category <small>· this month</small></h3>
          <ul class="simple-list">
            <li v-for="c in categoryRows" :key="c.key"><span>{{ c.label }}</span><b>{{ ghs(c.amount) }}</b></li>
          </ul>
          <p v-if="!categoryRows.length" class="empty-line">No income recorded this month.</p>
        </div>
      </div>
      <div class="two-col">
        <div>
          <h3 class="list-title">Income per term</h3>
          <ul class="simple-list">
            <li v-for="t in termRows" :key="t.id"><span>{{ t.short }}<small> · billed {{ ghs(t.billed, { compact: true }) }}</small></span><b>{{ ghs(t.income, { compact: true }) }}</b></li>
          </ul>
          <p v-if="!termRows.length" class="empty-line">No terms configured.</p>
        </div>
        <div>
          <h3 class="list-title">Latest expenses</h3>
          <ul class="simple-list">
            <li v-for="x in latestExpenses" :key="x.id">
              <span><b>{{ x.type }}</b><small v-if="x.payee"> · {{ x.payee }}</small><small> · {{ x.date }}</small></span>
              <b class="exp-out">{{ ghs(x.amount) }}</b>
            </li>
          </ul>
          <p v-if="!latestExpenses.length" class="empty-line">No approved expenses yet.</p>
        </div>
        <div>
          <h3 class="list-title">Bill items & scholarships</h3>
          <ul class="simple-list">
            <li v-for="c in billCells" :key="c.label"><span>{{ c.label }}<small v-if="c.sub"> · {{ c.sub }}</small></span><b>{{ c.value }}</b></li>
          </ul>
          <div v-if="scholarshipPills.length" class="pill-grid scholar gap-top-sm">
            <span v-for="s in scholarshipPills" :key="s.id" class="data-pill"><b>{{ s.name }}</b> {{ s.fee_category }}</span>
          </div>
        </div>
      </div>
    </section>

    <!-- School -->
    <section v-else-if="activeTab === 'school'" class="ui-card panel" role="tabpanel" data-tour="dash.setup">
      <header class="panel-head">
        <div><span class="ui-eyebrow">Configuration</span><h2 class="ui-h2">School settings</h2></div>
        <RouterLink to="/settings" class="panel-link">Open settings →</RouterLink>
      </header>
      <div class="cells">
        <div v-for="c in schoolCells" :key="c.label" class="cell"><span>{{ c.label }}</span><b>{{ c.value }}</b><small v-if="c.sub">{{ c.sub }}</small></div>
      </div>
    </section>

    <!-- Notice board -->
    <section v-else-if="activeTab === 'notice'" class="ui-card panel" role="tabpanel">
      <header class="panel-head">
        <div><span class="ui-eyebrow">Communication</span><h2 class="ui-h2">Notice board</h2></div>
        <RouterLink to="/news" class="panel-link">Open announcements →</RouterLink>
      </header>
      <div class="cells">
        <div v-for="c in noticeCells" :key="c.label" class="cell"><span>{{ c.label }}</span><b>{{ c.value }}</b><small v-if="c.sub">{{ c.sub }}</small></div>
      </div>
      <div class="two-col">
        <div>
          <h3 class="list-title">Who sees announcements</h3>
          <ul class="simple-list"><li v-for="v in audienceRows" :key="v.key"><span>{{ v.label }}</span><b>{{ v.count }}</b></li></ul>
          <div class="pill-grid gap-top-sm">
            <span v-for="c in noticeCategories" :key="c.key" class="data-pill"><b>{{ c.label }}</b> {{ c.count }}</span>
          </div>
        </div>
        <div>
          <h3 class="list-title">Recent announcements</h3>
          <ul class="simple-list">
            <li v-for="a in recentAnnouncements" :key="a.id">
              <span>{{ a.title }}<small> · {{ a.visibility_display }} · {{ a.published_at ? fmtDateTime(a.published_at) : 'Not published' }}</small></span>
              <b>{{ a.status_display }}</b>
            </li>
          </ul>
          <p v-if="!recentAnnouncements.length" class="empty-line">No announcements yet.</p>
        </div>
      </div>
    </section>

    <!-- Enquiries -->
    <section v-else-if="activeTab === 'enquiries'" class="ui-card panel" role="tabpanel">
      <header class="panel-head">
        <div><span class="ui-eyebrow">Admissions</span><h2 class="ui-h2">Enquiries manager</h2></div>
        <RouterLink to="/enquiries" class="panel-link">Open enquiries →</RouterLink>
      </header>
      <div class="cells">
        <div v-for="c in enquiryCells" :key="c.label" class="cell"><span>{{ c.label }}</span><b>{{ c.value }}</b><small v-if="c.sub">{{ c.sub }}</small></div>
      </div>
      <div class="two-col">
        <div>
          <h3 class="list-title">Enquiries by status</h3>
          <ul class="simple-list"><li v-for="s in enquiryStatusRows" :key="s.key"><span>{{ s.label }}</span><b>{{ s.count }}</b></li></ul>
        </div>
        <div>
          <h3 class="list-title">Recent enquiries</h3>
          <ul class="simple-list">
            <li v-for="e in recentEnquiries" :key="e.id">
              <span>{{ e.student_name }}<small> · {{ e.desired_class || 'No class' }} · {{ e.source }} · {{ fmtDateTime(e.created_at) }}</small></span>
              <b>{{ e.status_display }}</b>
            </li>
          </ul>
          <p v-if="!recentEnquiries.length" class="empty-line">No enquiries yet.</p>
        </div>
      </div>
    </section>

    <!-- Staff -->
    <section v-else-if="activeTab === 'staff'" class="ui-card panel" role="tabpanel">
      <header class="panel-head">
        <div><span class="ui-eyebrow">People</span><h2 class="ui-h2">Staff & HR</h2></div>
        <RouterLink to="/hr" class="panel-link">Open staff & HR →</RouterLink>
      </header>
      <div class="cells">
        <div v-for="c in hrCells" :key="c.label" class="cell"><span>{{ c.label }}</span><b class="money">{{ c.value }}</b><small v-if="c.sub">{{ c.sub }}</small></div>
      </div>
      <div class="two-col">
        <div>
          <h3 class="list-title">Roles of HR</h3>
          <ul class="simple-list"><li v-for="r in hrRoleRows" :key="r.key"><span>{{ r.label }}</span><b>{{ r.count }}</b></li></ul>
        </div>
        <div>
          <h3 class="list-title">By department</h3>
          <ul class="simple-list"><li v-for="dep in hrDeptRows" :key="dep.label"><span>{{ dep.label }}</span><b>{{ dep.count }}</b></li></ul>
          <p v-if="!hrDeptRows.length" class="empty-line">No staff profiles yet.</p>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
/* Simple dashboard layout */
.simple-dash { display:flex; flex-direction:column; gap:16px; }
.error-card { display:flex; flex-direction:column; gap:14px; padding:20px; }
.error-text { color:var(--nis-danger); font-size:14px; }
.error-actions { display:flex; gap:10px; flex-wrap:wrap; }

.alerts { display:flex; flex-direction:column; background:#fff; border:1px solid var(--nis-line); border-radius:14px; overflow:hidden; }
.alert-row { display:flex; align-items:center; gap:10px; padding:10px 14px; font-size:13px; color:var(--nis-ink-2); border-bottom:1px solid var(--nis-line); }
.alert-row:last-child { border-bottom:0; }
.alert-row > i { width:18px; text-align:center; flex-shrink:0; font-size:13px; }
.alert-text { flex:1; min-width:0; line-height:1.4; }
.alert-text b { color:var(--nis-ink); }
.alert-link { font-size:12px; font-weight:700; color:var(--nis-brand); text-decoration:none; white-space:nowrap; }
.alert-link:hover { text-decoration:underline; }
.alert-row.danger { background:#fff8f8; }
.alert-row.danger > i, .alert-row.danger .alert-link { color:var(--nis-danger); }
.alert-row.warn { background:#fffbf5; }
.alert-row.warn > i, .alert-row.warn .alert-link { color:var(--nis-warning); }
.alert-row.info > i { color:var(--nis-brand); }
.alert-row.good > i { color:var(--nis-green); }

.tabs { display:flex; gap:6px; flex-wrap:wrap; }
.tabs button { display:inline-flex; align-items:center; gap:7px; height:38px; padding:0 14px; border-radius:10px; border:1.5px solid var(--nis-line); background:#fff; color:var(--nis-ink-2); font:inherit; font-size:13px; font-weight:600; cursor:pointer; }
.tabs button:hover { border-color:var(--nis-line-2); }
.tabs button.on { background:var(--nis-brand); border-color:var(--nis-brand); color:#fff; }
.tabs button i { font-size:12px; }

.panel { padding:18px 20px; }
.panel-head { display:flex; justify-content:space-between; align-items:flex-start; gap:12px; margin-bottom:14px; flex-wrap:wrap; }
.panel-link { font-size:12.5px; font-weight:700; color:var(--nis-brand); text-decoration:none; padding:4px 2px; white-space:nowrap; }
.panel-link:hover { text-decoration:underline; }

.cells { display:grid; grid-template-columns:repeat(auto-fit, minmax(175px, 1fr)); gap:10px; }
.cells.gap-top-sm { margin-top:10px; }
.cell { background:var(--nis-surface-2); border:1px solid var(--nis-line); border-radius:12px; padding:10px 12px; display:flex; flex-direction:column; min-width:0; }
.cell span { font-size:10px; font-weight:800; text-transform:uppercase; letter-spacing:.4px; color:var(--nis-muted); line-height:1.3; white-space:normal; }
.cell b { font-family:var(--nis-font-display); font-size:19px; color:var(--nis-navy); line-height:1.25; margin-top:2px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.cell b.money { font-size:15.5px; }
.cell small { font-size:11px; color:var(--nis-muted); margin-top:1px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }

.two-col { display:grid; grid-template-columns:repeat(2, minmax(0, 1fr)); gap:18px; margin-top:16px; }
@media (max-width:800px){ .two-col { grid-template-columns:1fr; } }
.list-title { font-family:var(--nis-font-display); font-size:15px; font-weight:800; color:var(--nis-navy); margin-bottom:8px; }
.list-title small { font-family:var(--nis-font-body); font-size:11px; font-weight:500; color:var(--nis-muted); }
.list-block { margin-top:16px; }
.simple-list { list-style:none; display:flex; flex-direction:column; }
.simple-list li { display:flex; justify-content:space-between; align-items:baseline; gap:12px; padding:7px 0; border-bottom:1px solid var(--nis-line); font-size:13px; color:var(--nis-ink-2); }
.simple-list li:last-child { border-bottom:0; }
.simple-list li > span:first-child { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.simple-list li > span small { color:var(--nis-muted); font-size:11px; }
.simple-list li b { font-variant-numeric:tabular-nums; white-space:nowrap; color:var(--nis-ink); }
.right-sub { display:flex; flex-direction:column; align-items:flex-end; gap:1px; min-width:0; }
.right-sub small { font-size:11px; color:var(--nis-muted); font-weight:500; }
.pill-grid { display:flex; flex-wrap:wrap; gap:6px; }
.gap-top-sm { margin-top:10px; }
.data-pill { display:inline-flex; align-items:center; gap:5px; font-size:12px; color:var(--nis-ink-2); background:var(--nis-surface-2); border:1px solid var(--nis-line); border-radius:999px; padding:4px 10px; }
.data-pill b { color:var(--nis-ink); }
.pill-grid.scholar .data-pill { background:var(--nis-green-soft); border-color:#bfe3cf; }
.empty-line { font-size:12.5px; color:var(--nis-muted); padding:8px 0 2px; }
@media (max-width:640px){
  .cell b { font-size:18px; }
  .alert-row { align-items:flex-start; flex-wrap:wrap; }
}

/* Income · Expenses · Net strip (moved from Accounts overview) */
.net-strip { display:grid; grid-template-columns:repeat(auto-fit, minmax(170px, 1fr)); gap:10px; }
.net-card { background:#fff; border:1px solid var(--nis-line); border-radius:12px; padding:11px 13px; }
.net-card small { font-size:10.5px; font-weight:800; letter-spacing:.6px; text-transform:uppercase; color:var(--nis-muted); display:block; margin-bottom:6px; }
.net-card .nr { display:flex; justify-content:space-between; align-items:baseline; font-size:12.5px; color:var(--nis-ink-2); margin-top:4px; }
.net-card .nr b { font-weight:800; font-size:12.5px; }
.net-card .nr.net { border-top:1px dashed var(--nis-line); padding-top:5px; margin-top:7px; }
.net-card .nr b.in { color:#0e7a44; }
.net-card .nr b.out { color:#c62828; }
.exp-out { color:#c62828; font-weight:800; }
.gap-top-sm { margin-top:12px; }


/* Fit the viewport (noScroll route) — fill the shell's h-full area */
.simple-dash { display:flex; flex-direction:column; height:100%; min-height:0; gap:12px; padding:0; }
.simple-dash .tabs { flex-shrink:0; }
.simple-dash .panel { flex:1 1 auto; min-height:0; overflow:auto; }


.panel-link-row { display: inline-flex; align-items: center; gap: 10px; }
.panel-help { width: 28px; height: 28px; border-radius: 50%; display: grid; place-items: center; color: var(--nis-muted); font-size: 13px; background: #f1f5f9; border: 1px solid var(--nis-line); text-decoration: none; transition: color .15s, border-color .15s, background .15s; }
.panel-help:hover { color: var(--nis-royal); border-color: var(--nis-royal); background: #eef2fd; }
</style>
