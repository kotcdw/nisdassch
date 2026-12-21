<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { pendingApprovals, refreshPendingApprovals } from '@/lib/navBadges'

const auth = useAuthStore()
const route = useRoute()
const isFamily = computed(() => ['parent', 'student'].includes(auth.user?.role || ''))
// Same rule as the pages and the API's is_school_admin: these roles may change records.
const canChange = computed(() => !!auth.user && (auth.user.is_super_admin === true || ['superadmin', 'head', 'admin'].includes(auth.user.role)))

type Badge = 'approvals'
/** One page in a dropdown. `module` overrides the parent's when a page needs a different grant. */
interface NavLink { label: string; icon: string; to: string; module?: string; badge?: Badge
  /** Only the Super Admin, Head and Administrator (who can change records) see this page. */
  adminOnly?: boolean }
/** A labelled block inside a dropdown; `to` makes the label itself a link. */
interface NavSection { title?: string; to?: string; links: NavLink[] }
interface NavItem {
  label: string; icon: string; to: string; module: string
  /** Pages of this module, shown as an expandable dropdown. */
  sections?: NavSection[]
  /** Query values a page uses when the address leaves them out (for highlighting). */
  defaults?: Record<string, string>
}
interface NavGroup { label: string; items: NavItem[] }

const acc = (tab: string, sub?: string) => `/accounts?tab=${tab}${sub ? `&sub=${sub}` : ''}`

// School settings, Integrations and Bulk import are not here any more —
// they live on the user profile, with the rest of the account tools.
const ALL_GROUPS: NavGroup[] = [
  { label: 'Students', items: [
    { label: 'Students', icon: 'users', to: '/students', module: 'students', defaults: { tab: 'list' }, sections: [
      { links: [
        { label: 'All students', icon: 'users', to: '/students?tab=list' },
        { label: 'Add student', icon: 'user-plus', to: '/students?tab=add', adminOnly: true },
        { label: 'Import CSV', icon: 'file-import', to: '/students?tab=import', adminOnly: true },
        { label: 'ID cards', icon: 'id-card', to: '/students?tab=idcards' },
        { label: 'Year-end rollover', icon: 'arrow-up-wide-short', to: '/students?tab=rollover', adminOnly: true },
      ]},
    ]},
    { label: 'Enquiries & admissions', icon: 'inbox', to: '/enquiries', module: 'enquiries' },
  ]},
  { label: 'Academics', items: [
    { label: 'Attendance', icon: 'check', to: '/attendance', module: 'attendance' },
    { label: 'Timetable', icon: 'calendar', to: '/timetable', module: 'timetable' },
    { label: 'Homework', icon: 'book', to: '/homework', module: 'homework' },
    { label: 'Exams', icon: 'file-pen', to: '/exams', module: 'exams' },
    { label: 'Results', icon: 'graduation-cap', to: '/results', module: 'results' },
  ]},
  { label: 'Finance', items: [
    { label: 'Fees & billing', icon: 'receipt', to: '/billing', module: 'billing', defaults: { tab: 'invoices' }, sections: [
      { links: [
        { label: 'Fees overview', icon: 'chart-pie', to: '/billing?tab=overview' },
      ]},
      { title: 'Bills & payments', links: [
        { label: 'Invoices', icon: 'file-invoice', to: '/billing?tab=invoices' },
        { label: 'Debtors', icon: 'user-clock', to: '/billing?tab=debtors' },
        { label: 'Collections & receipts', icon: 'cash-register', to: '/billing?tab=collections' },
      ]},
      { title: 'Fee rules', links: [
        { label: 'Instalment plans', icon: 'calendar-days', to: '/billing?tab=plans' },
        { label: 'Late fees', icon: 'hourglass-end', to: '/billing?tab=late_fees' },
        { label: 'Optional fees', icon: 'bus', to: '/billing?tab=optional' },
        { label: 'Sibling discount', icon: 'people-roof', to: '/billing?tab=siblings' },
      ]},
    ]},
    { label: 'Accounts', icon: 'wallet', to: '/accounts', module: 'finance', defaults: { tab: 'dashboard', sub: 'tb' }, sections: [
      { links: [
        { label: 'Overview', icon: 'gauge-high', to: acc('dashboard') },
      ]},
      { title: 'Day to day', links: [
        { label: 'Income', icon: 'circle-arrow-down', to: acc('income') },
        { label: 'Expenses', icon: 'circle-arrow-up', to: acc('expenses') },
        { label: 'Approvals', icon: 'stamp', to: acc('approvals'), badge: 'approvals' },
      ]},
      { title: 'Canteen', links: [
        { label: 'Canteen collections', icon: 'utensils', to: acc('canteen') },
      ]},
      { title: 'Cash & bank', links: [
        { label: 'Accounts & balances', icon: 'building-columns', to: acc('banks') },
        { label: 'Transfers', icon: 'right-left', to: acc('transfers') },
        { label: 'Bank reconciliation', icon: 'check-double', to: acc('reconcile') },
        { label: 'Cash book', icon: 'book', to: acc('cashbook') },
      ]},
      { title: 'Planning', links: [
        { label: 'Budgets', icon: 'bullseye', to: acc('budgets') },
        { label: 'Suppliers', icon: 'truck-field', to: acc('suppliers') },
      ]},
      { title: 'Fixed assets', links: [
        { label: 'Asset register', icon: 'couch', to: acc('assets') },
        { label: 'Depreciation', icon: 'arrow-trend-down', to: acc('depreciation') },
        { label: 'Asset categories', icon: 'layer-group', to: acc('asset_categories') },
      ]},
      { title: 'Ledger & balance sheet', to: acc('books'), links: [
        { label: 'Trial balance', icon: 'list-check', to: acc('books', 'tb') },
        { label: 'Balance sheet', icon: 'scale-unbalanced', to: acc('books', 'bs') },
        { label: 'Income & expenditure (accrual)', icon: 'chart-line', to: acc('books', 'pl') },
        { label: 'Journals', icon: 'book-open', to: acc('books', 'journals') },
        { label: 'Chart of accounts', icon: 'sitemap', to: acc('books', 'chart') },
        { label: 'Account ledger', icon: 'book', to: acc('books', 'ledger') },
      ]},
      { title: 'Setup', links: [
        { label: 'Income & expense types', icon: 'tags', to: acc('types') },
        { label: 'Period lock & approval', icon: 'lock', to: acc('settings') },
      ]},
    ]},
  ]},
  { label: 'Canteen', items: [
    { label: 'Canteen collections', icon: 'utensils', to: '/accounts?tab=canteen', module: 'canteen', defaults: { tab: 'canteen' }, sections: [
      { links: [
        { label: 'Daily collections', icon: 'utensils', to: '/accounts?tab=canteen' },
        { label: 'Canteen report', icon: 'chart-simple', to: '/accounts?tab=canteen_report' },
      ]},
      { title: 'Help', links: [
        { label: 'What a canteen clerk can do', icon: 'circle-question', to: '/help#canteen' },
      ]},
    ]},
  ]},
  { label: 'Operations', items: [
    { label: 'Library', icon: 'book', to: '/operations?tab=library', module: 'operations', defaults: { tab: 'library' } },
    { label: 'Inventory', icon: 'boxes-stacked', to: '/operations?tab=inventory', module: 'operations', defaults: { tab: 'library' } },
  ]},
  { label: 'Communication', items: [
    { label: 'News & announcements', icon: 'megaphone', to: '/news', module: 'news' },
    { label: 'Calendar', icon: 'calendar', to: '/calendar', module: 'calendar' },
    { label: 'Messaging / SMS', icon: 'envelope', to: '/messaging', module: 'messaging', defaults: { tab: 'campaigns' }, sections: [
      { links: [
        { label: 'Campaigns', icon: 'paper-plane', to: '/messaging?tab=campaigns' },
        { label: 'Templates', icon: 'file-lines', to: '/messaging?tab=templates' },
        { label: 'Delivery log', icon: 'list-check', to: '/messaging?tab=log' },
        { label: 'Usage', icon: 'gauge', to: '/messaging?tab=usage' },
      ]},
    ]},
  ]},
  { label: 'Administration', items: [
    { label: 'Staff & HR', icon: 'id-badge', to: '/hr', module: 'hr', defaults: { tab: 'staff' }, sections: [
      { links: [
        { label: 'Staff', icon: 'users', to: '/hr?tab=staff' },
        { label: 'Leave', icon: 'calendar-check', to: '/hr?tab=leave' },
        { label: 'Payroll', icon: 'money-bill-wave', to: '/hr?tab=payroll' },
      ]},
    ]},
    { label: 'Reports', icon: 'file-csv', to: '/reports', module: 'reports' },
    { label: 'Audit trail', icon: 'shield-halved', to: '/audit', module: 'audit' },
  ]},
  { label: 'SIONAI', items: [
    { label: 'AI Hub', icon: 'robot', to: '/ai', module: 'ai', defaults: {}, sections: [
      { links: [
        { label: 'Chat with SIONAI', icon: 'comments', to: '/ai/chat' },
        { label: 'New lesson note', icon: 'feather', to: '/ai/lesson/builder' },
        { label: 'My lesson notes', icon: 'folder-open', to: '/ai/plans' },
      ]},
    ]},
  ]},
]

// Only what this account's role has been granted: a page drops out when its
// module is not granted, a section with no pages left drops out, and so do an
// empty dropdown and an empty group.
const groups = computed<NavGroup[]>(() =>
  ALL_GROUPS
    .map(g => ({ ...g, items: g.items
      .filter(it => auth.can(it.module))
      .map(it => !it.sections ? it : { ...it, sections: it.sections
        .map(s => ({ ...s, links: s.links.filter(l => auth.can(l.module || it.module) && (!l.adminOnly || canChange.value)) }))
        .filter(s => s.links.length > 0) })
      .filter(it => !it.sections || it.sections.length > 0) }))
    .filter(g => g.items.length > 0))

const open = ref<Record<string, boolean>>(Object.fromEntries(ALL_GROUPS.map(g => [g.label, true])))

const pathOf = (to: string) => to.split('?')[0]
const queryOf = (to: string) => new URLSearchParams(to.split('?')[1] || '')

// Accordion: only one module's dropdown is open at a time. Opening another
// closes the first, and moving to another module (from the sidebar or from a
// link anywhere in the app) closes the old one and opens the one you are in.
const dropdownFor = (path: string) =>
  ALL_GROUPS.flatMap(g => g.items).find(it => it.sections && pathOf(it.to) === path)?.to ?? null
const openKey = ref<string | null>(dropdownFor(route.path))
watch(() => route.path, p => { openKey.value = dropdownFor(p) })
function toggle(it: NavItem) { openKey.value = openKey.value === it.to ? null : it.to }
const isExpanded = (it: NavItem) => openKey.value === it.to

/** A link is active when the path matches and every query value it names matches (with the page's defaults filled in). */
function linkActive(to: string, defaults: Record<string, string> = {}) {
  if (route.path !== pathOf(to)) return false
  for (const [k, v] of queryOf(to)) {
    const cur = route.query[k]
    if ((typeof cur === 'string' && cur ? cur : defaults[k]) !== v) return false
  }
  return true
}
const itemActive = (it: NavItem) => it.sections ? route.path === pathOf(it.to) : linkActive(it.to, it.defaults)

const badgeValue = (b?: Badge) => (b === 'approvals' ? pendingApprovals.value : 0)
const itemBadge = (it: NavItem) => (it.sections || []).flatMap(s => s.links).reduce((n, l) => n + badgeValue(l.badge), 0)

function refreshBadges() { if (auth.can('finance')) refreshPendingApprovals() }
onMounted(refreshBadges)
watch(() => route.fullPath, refreshBadges)
watch(() => auth.user?.id, () => { if (auth.can('finance')) refreshPendingApprovals(true) })
</script>

<template>
  <aside class="w-72 bg-slate-900 text-slate-200 flex-shrink-0 flex flex-col" data-tour="nav.sidebar">
    <div class="h-16 flex items-center gap-3.5 px-5 border-b border-white/10">
      <img src="/img/app-logo.png" alt="NISDAS" class="h-11 w-11 rounded-full ring-2 ring-white/15" />
      <div class="min-w-0">
        <div class="font-bold tracking-wide leading-tight text-[14.5px]">Naylor International</div>
        <div class="text-[10px] text-slate-400 uppercase tracking-[0.16em]">S.D.A School</div>
      </div>
    </div>

    <nav class="sb-scroll flex-1 overflow-y-auto px-3 py-4">
      <template v-if="isFamily">
        <RouterLink to="/portal" class="nav-item" active-class="nav-active">
          <i class="fa-solid fa-house-user w-5 text-center text-[14px]"></i> My portal
        </RouterLink>
      </template>
      <template v-else>
        <RouterLink :to="auth.can('analytics') ? '/analytics?tab=overview' : '/dashboard'" class="nav-item"
          :class="{ 'nav-active': route.path === '/dashboard' || route.path === '/analytics' }">
          <i class="fa-solid fa-table-columns w-5 text-center text-[14px]"></i> Dashboard
        </RouterLink>
        <RouterLink to="/home" class="nav-item" active-class="nav-active">
          <i class="fa-solid fa-grip w-5 text-center text-[14px]"></i> Home
        </RouterLink>

        <div v-for="g in groups" :key="g.label" class="mt-5">
          <button @click="open[g.label] = !open[g.label]"
            class="flex w-full items-center justify-between px-3.5 py-2 text-[10.5px] font-bold tracking-[0.16em] text-slate-400 uppercase transition hover:text-slate-200">
            <span>{{ g.label }}</span>
            <i :class="['fa-solid text-[9px]', open[g.label] ? 'fa-chevron-up' : 'fa-chevron-down']"></i>
          </button>
          <div v-show="open[g.label]" class="mt-1 space-y-0.5">
            <template v-for="it in g.items" :key="it.to">
              <!-- Module with several pages: an expandable dropdown -->
              <div v-if="it.sections">
                <button type="button" class="nav-item w-full" :class="{ 'nav-parent-on': itemActive(it) }"
                  :aria-expanded="isExpanded(it)" :aria-controls="`nav-sub-${it.module}`" @click="toggle(it)">
                  <i :class="`fa-solid fa-${it.icon} w-5 text-center text-[14px]`"></i>
                  <span class="flex-1 text-left">{{ it.label }}</span>
                  <span v-if="!isExpanded(it) && itemBadge(it)" class="nav-badge">{{ itemBadge(it) }}</span>
                  <i :class="['fa-solid text-[10px] text-slate-400 transition-transform', isExpanded(it) ? 'fa-chevron-up' : 'fa-chevron-down']"></i>
                </button>
                <div v-show="isExpanded(it)" :id="`nav-sub-${it.module}`" class="nav-sub">
                  <template v-for="(s, si) in it.sections" :key="si">
                    <RouterLink v-if="s.title && s.to" :to="s.to" class="nav-sec nav-sec-link">{{ s.title }}</RouterLink>
                    <div v-else-if="s.title" class="nav-sec">{{ s.title }}</div>
                    <RouterLink v-for="l in s.links" :key="l.to" :to="l.to" class="nav-subitem"
                      :class="{ 'nav-active': linkActive(l.to, it.defaults) }">
                      <i :class="`fa-solid fa-${l.icon} w-4 text-center text-[12px] opacity-80`"></i>
                      <span class="flex-1 leading-snug">{{ l.label }}</span>
                      <span v-if="badgeValue(l.badge)" class="nav-badge">{{ badgeValue(l.badge) }}</span>
                    </RouterLink>
                  </template>
                </div>
              </div>
              <RouterLink v-else :to="it.to" class="nav-item" :class="{ 'nav-active': itemActive(it) }">
                <i :class="`fa-solid fa-${it.icon} w-5 text-center text-[14px]`"></i> {{ it.label }}
              </RouterLink>
            </template>
          </div>
        </div>
      </template>
    </nav>
  </aside>
</template>

<style scoped>
.nav-item {
  @apply flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-[14.5px] font-medium text-slate-300 transition;
}
.nav-item:hover { background: rgba(255,255,255,.07); color: #fff; }

/* Active item: NISDAS royal blue (on-brand), stays interactive on hover */
.nav-active,
.nav-active:hover {
  background: linear-gradient(135deg, #2340b0, #1b2f86);
  color: #fff;
  box-shadow: 0 6px 14px rgba(0,0,0,.25), inset 0 1px 0 rgba(255,255,255,.12);
}
.nav-active:hover { background: #1b2f86; }

/* Dropdown parent while one of its pages is open */
.nav-parent-on { color: #fff; background: rgba(255,255,255,.05); }

/* Dropdown pages */
.nav-sub { @apply mt-0.5 mb-1.5 ml-[22px] space-y-px border-l border-white/10 pl-2.5; }
.nav-subitem {
  @apply flex items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-[13px] font-medium text-slate-300 transition;
}
.nav-subitem:hover { background: rgba(255,255,255,.07); color: #fff; }
.nav-sec {
  @apply block px-2.5 pt-2.5 pb-1 text-[10px] font-bold uppercase tracking-[0.12em] text-slate-500;
}
.nav-sec-link:hover { color: #cbd5e1; }
.nav-badge {
  @apply inline-flex min-w-[20px] items-center justify-center rounded-full px-1.5 text-[11px] font-bold leading-5;
  background: #f59e0b; color: #1f2937;
}

/* ───────── Professional sidebar scrollbar ─────────
   • 6px thin, transparent track, pill thumb
   • invisible at rest, fades in on hover / while scrolling
   • gutter reserved so content never shifts when it appears
*/
.sb-scroll {
  scrollbar-gutter: stable;
  /* Firefox */
  scrollbar-width: thin;
  scrollbar-color: transparent transparent;
  transition: scrollbar-color .2s;
}
.sb-scroll:hover,
.sb-scroll:focus-within {
  scrollbar-color: rgba(255,255,255,.22) transparent;
}

/* Chrome / Edge / Safari */
.sb-scroll::-webkit-scrollbar { width: 6px; }
.sb-scroll::-webkit-scrollbar-track { background: transparent; }
.sb-scroll::-webkit-scrollbar-thumb {
  background: transparent;
  border-radius: 999px;
}
.sb-scroll:hover::-webkit-scrollbar-thumb,
.sb-scroll:focus-within::-webkit-scrollbar-thumb {
  background: rgba(255,255,255,.22);
}
.sb-scroll::-webkit-scrollbar-thumb:hover { background: rgba(255,255,255,.38); }
.sb-scroll::-webkit-scrollbar-thumb:active { background: rgba(255,255,255,.5); }
.sb-scroll::-webkit-scrollbar-button { display: none; height: 0; }
</style>
