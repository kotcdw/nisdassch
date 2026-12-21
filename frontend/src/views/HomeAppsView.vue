<script setup lang="ts">
import { computed, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

interface App {
  title: string
  subtitle: string
  to: string
  icon: string
  gradient: string
}

const apps: App[] = [
  { title: 'Attendance', subtitle: "Mark today's roll", to: '/attendance', icon: 'fa-clipboard-check', gradient: 'linear-gradient(145deg,#ff7657,#ef3b4f)' },
  { title: 'Class List', subtitle: 'Students by class', to: '/students', icon: 'fa-users', gradient: 'linear-gradient(145deg,#42d98a,#10a85c)' },
  { title: 'Timetable', subtitle: "This week's schedule", to: '/timetable', icon: 'fa-calendar-week', gradient: 'linear-gradient(145deg,#f472c8,#c026d3)' },
  { title: 'Messaging', subtitle: 'SMS parents & staff', to: '/messaging', icon: 'fa-comment-sms', gradient: 'linear-gradient(145deg,#38bdf8,#1d6fe2)' },
  { title: 'Exams', subtitle: 'Papers & schedules', to: '/exams', icon: 'fa-file-pen', gradient: 'linear-gradient(145deg,#fbbf24,#f97316)' },
  { title: 'Homework', subtitle: 'Assign & track', to: '/homework', icon: 'fa-book-open', gradient: 'linear-gradient(145deg,#84d94a,#2f9e44)' },
  { title: 'Results', subtitle: 'Broadsheet & reports', to: '/results', icon: 'fa-graduation-cap', gradient: 'linear-gradient(145deg,#a78bfa,#6d28d9)' },
  { title: 'Calendar', subtitle: 'Terms & events', to: '/calendar', icon: 'fa-calendar-days', gradient: 'linear-gradient(145deg,#fb923c,#dc5a12)' },
  { title: 'News', subtitle: 'Announcements', to: '/news', icon: 'fa-bullhorn', gradient: 'linear-gradient(145deg,#4ade80,#15803d)' },
  { title: 'Enquiries', subtitle: 'Admissions & leads', to: '/enquiries', icon: 'fa-inbox', gradient: 'linear-gradient(145deg,#facc15,#e08a00)' },
  { title: 'Events', subtitle: 'School events', to: '/calendar', icon: 'fa-calendar-check', gradient: 'linear-gradient(145deg,#60a5fa,#1d4ed8)' },
  { title: 'Analytics', subtitle: 'Trends & insights', to: '/analytics', icon: 'fa-chart-line', gradient: 'linear-gradient(145deg,#2dd4bf,#0f766e)' },
  { title: 'Family Portal', subtitle: 'Parents & students', to: '/portal', icon: 'fa-house-user', gradient: 'linear-gradient(145deg,#38bdf8,#0369a1)' },
  { title: 'Billing', subtitle: 'Fees & invoices', to: '/billing', icon: 'fa-file-invoice-dollar', gradient: 'linear-gradient(145deg,#4ade80,#15803d)' },
  { title: 'Accounts', subtitle: 'Income, expenses & canteen', to: '/accounts', icon: 'fa-wallet', gradient: 'linear-gradient(145deg,#fbbf24,#b45309)' },
  { title: 'HR & Staff', subtitle: 'Team & payroll', to: '/hr', icon: 'fa-id-badge', gradient: 'linear-gradient(145deg,#818cf8,#4338ca)' },
  { title: 'Reports & Exports', subtitle: 'Excel, PDF & CSV', to: '/reports', icon: 'fa-file-csv', gradient: 'linear-gradient(145deg,#2dd4bf,#0d9488)' },
  { title: 'Audit Trail', subtitle: 'Activity history', to: '/audit', icon: 'fa-shield-halved', gradient: 'linear-gradient(145deg,#64748b,#334155)' },
  { title: 'Bulk Import', subtitle: 'Students from CSV', to: '/import', icon: 'fa-file-arrow-up', gradient: 'linear-gradient(145deg,#60a5fa,#2563eb)' },
  { title: 'Integrations', subtitle: 'GES, WAEC, GRA, SSNIT', to: '/integrations', icon: 'fa-plug', gradient: 'linear-gradient(145deg,#22d3ee,#0e7490)' },
  { title: 'Settings', subtitle: 'Years, classes, terms', to: '/settings', icon: 'fa-gears', gradient: 'linear-gradient(145deg,#fb7185,#be123c)' },
  { title: 'SIONAI', subtitle: 'AI & lesson notes', to: '/ai', icon: 'fa-robot', gradient: 'linear-gradient(145deg,#c084fc,#7e22ce)' },
  { title: 'Library', subtitle: 'Catalogue & copies', to: '/operations?tab=library', icon: 'fa-book', gradient: 'linear-gradient(145deg,#34d399,#047857)' },
  { title: 'Inventory', subtitle: 'Assets & supplies', to: '/operations?tab=inventory', icon: 'fa-boxes-stacked', gradient: 'linear-gradient(145deg,#f59e0b,#b45309)' },
]

// Show only the apps this account can open; the rest would just bounce back.
const router = useRouter(); const auth = useAuthStore()
const allowed = computed(() => apps.filter(a => { const m = router.resolve(a.to).meta.module as string | undefined; return !m || auth.can(m) }))

const query = ref('')
const hasQuery = computed(() => query.value.trim().length > 0)
const filtered = computed(() => {
  const s = query.value.trim().toLowerCase()
  if (!s) return allowed.value
  return allowed.value.filter(a => `${a.title} ${a.subtitle}`.toLowerCase().includes(s))
})
</script>

<template>
  <div class="launcher">
    <label class="search-wrap" data-tour="home.filters">
      <i class="fa-solid fa-magnifying-glass"></i>
      <input v-model="query" type="search" placeholder="Search apps…" aria-label="Search apps" autocomplete="off" />
      <button v-if="query" type="button" class="search-clear" aria-label="Clear search" @click="query = ''">
        <i class="fa-solid fa-xmark"></i>
      </button>
    </label>

    <div v-if="filtered.length" class="grid" :class="{ filtered: hasQuery }" data-tour="home.grid">
      <RouterLink v-for="app in filtered" :key="`${app.title}-${app.subtitle}`" :to="app.to" class="app-tile" :title="app.subtitle">
        <span class="app-icon" :style="{ background: app.gradient }"><i class="fa-solid" :class="app.icon"></i></span>
        <span class="app-label">{{ app.title }}</span>
      </RouterLink>
    </div>

    <div v-else class="empty-state">
      <span class="empty-icon"><i class="fa-solid fa-magnifying-glass"></i></span>
      <b>No apps found</b>
      <span>Nothing matches “{{ query.trim() }}”. Try a different name.</span>
      <button type="button" class="ui-btn ui-btn-ghost sm" @click="query = ''">Clear search</button>
    </div>
  </div>
</template>

<style scoped>
/* reference-style app launcher */
.launcher {
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: clamp(10px, 1.5vh, 16px);
  padding-bottom: clamp(44px, 6.5vh, 56px);
  overflow: hidden;
  font-family: var(--nis-font-body);
}

.search-wrap {
  flex-shrink: 0;
  height: clamp(42px, 5.8vh, 52px);
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 0 16px;
  background: #fff;
  border: 1px solid var(--nis-line);
  border-radius: 12px;
  box-shadow: var(--nis-shadow-sm);
  cursor: text;
  transition: border-color .15s, box-shadow .15s;
}
.search-wrap:focus-within { border-color: var(--nis-royal); box-shadow: var(--nis-ring); }
.search-wrap > i { color: var(--nis-muted); font-size: clamp(12px, 1.6vh, 14px); }
.search-wrap input {
  flex: 1; min-width: 0; border: 0; outline: 0; background: transparent;
  font: inherit; font-size: clamp(12px, 1.65vh, 14px); color: var(--nis-ink);
}
.search-wrap input::placeholder { color: var(--nis-placeholder); }
.search-wrap input::-webkit-search-cancel-button { display: none; }
.search-clear {
  width: 26px; height: 26px; border-radius: 50%; border: 0; flex-shrink: 0;
  background: var(--nis-bg); color: var(--nis-muted); cursor: pointer;
  display: grid; place-items: center; font-size: 10.5px;
}
.search-clear:hover { background: #e7ebf2; color: var(--nis-navy); }

.grid {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  grid-template-rows: repeat(5, minmax(0, 1fr));
  gap: clamp(7px, 1.05vh, 12px);
}
.grid.filtered {
  flex: none;
  grid-template-rows: none;
  grid-auto-rows: clamp(104px, 15vh, 128px);
}

.app-tile {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: clamp(7px, 1.15vh, 11px);
  padding: 8px 6px;
  min-width: 0;
  min-height: 0;
  background: #fff;
  border: 1px solid #edf0f6;
  border-radius: 12px;
  box-shadow: 0 1px 2px rgba(18,31,92,.04);
  text-decoration: none;
  transition: transform .14s, box-shadow .14s, border-color .14s;
}
.app-tile:hover {
  transform: translateY(-2px);
  border-color: #d4dcf0;
  box-shadow: 0 10px 22px rgba(18,31,92,.12);
}
.app-icon {
  width: clamp(40px, 6.2vh, 56px);
  height: clamp(40px, 6.2vh, 56px);
  border-radius: clamp(11px, 1.5vh, 15px);
  display: grid;
  place-items: center;
  color: #fff;
  font-size: clamp(16px, 2.3vh, 22px);
  box-shadow: 0 7px 16px rgba(18,31,92,.18);
  flex-shrink: 0;
}
.app-label {
  max-width: 100%;
  font-size: clamp(10.5px, 1.45vh, 12.5px);
  font-weight: 700;
  color: var(--nis-navy);
  line-height: 1.2;
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.empty-state {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  background: #fff;
  border: 1px dashed var(--nis-line-2);
  border-radius: 14px;
  color: var(--nis-muted);
  padding: 24px;
  text-align: center;
}
.empty-icon {
  width: 48px; height: 48px; border-radius: 14px; display: grid; place-items: center;
  background: var(--nis-brand-soft); color: var(--nis-brand); font-size: 18px;
}
.empty-state b { font-size: 15px; color: var(--nis-navy); }
.empty-state span { font-size: 12.5px; max-width: 300px; line-height: 1.45; }
.empty-state .ui-btn { height: 34px; font-size: 12.5px; padding: 0 12px; margin-top: 4px; }

@media (max-width: 1100px) {
  .launcher { overflow-y: auto; }
  .grid { flex: none; grid-template-columns: repeat(4, minmax(0, 1fr)); grid-template-rows: none; grid-auto-rows: 116px; }
}
@media (max-height: 650px) {
  .grid { gap: 6px; }
  .app-icon { width: 34px; height: 34px; font-size: 14px; border-radius: 9px; }
  .app-tile { gap: 4px; padding: 4px; }
  .app-label { font-size: 10px; }
}
</style>
