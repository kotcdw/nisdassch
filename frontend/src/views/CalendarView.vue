<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api } from '@/lib/api'
import { rows, fmtDate, today } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'
import { useToast, errMsg } from '@/lib/toast'
import PageHeader from '@/components/app/PageHeader.vue'
import SidePanel from '@/components/app/SidePanel.vue'

const toast = useToast(); const auth = useAuthStore()
// Everyone can read the calendar; only the Super Admin, Head and Administrator can change it.
const canEdit = computed(() => !!auth.user && (auth.user.is_super_admin === true || ['superadmin', 'head', 'admin'].includes(auth.user.role)))
const events = ref<any[]>([]); const loading = ref(true); const loadError = ref('')
const cur = ref(new Date()); cur.value.setDate(1)
const TYPES: Record<string, string> = { academic: '#1b2f86', holiday: '#1f7a4d', exam: '#b42318', sports: '#e07b00', pta: '#7c3aed', trip: '#0e7490', event: '#2340b0', other: '#5b6478' }
async function load() { loading.value = true; try { events.value = rows((await api.get('/events/?page_size=500')).data) } catch (e: any) { loadError.value = errMsg(e) } finally { loading.value = false } }
onMounted(load)
const monthLabel = computed(() => cur.value.toLocaleDateString('en-GB', { month: 'long', year: 'numeric' }))
const grid = computed(() => {
  const y = cur.value.getFullYear(), m = cur.value.getMonth()
  const first = new Date(y, m, 1); const start = new Date(first); start.setDate(1 - ((first.getDay() + 6) % 7))
  const days = []; for (let i = 0; i < 42; i++) { const d = new Date(start); d.setDate(start.getDate() + i); const iso = d.toISOString().slice(0, 10); days.push({ d, iso, inMonth: d.getMonth() === m, isToday: iso === today(), evs: events.value.filter(e => e.start_date <= iso && (e.end_date || e.start_date) >= iso) }) }
  return days
})
const upcoming = computed(() => events.value.filter(e => (e.end_date || e.start_date) >= today()).sort((a, b) => a.start_date.localeCompare(b.start_date)).slice(0, 8))
function shift(n: number) { const d = new Date(cur.value); d.setMonth(d.getMonth() + n); cur.value = d }

const panel = ref(false); const saving = ref(false); const editing = ref(0)
const blank = () => ({ title: '', event_type: 'event', start_date: today(), end_date: '', all_day: true, start_time: '', end_time: '', location: '', description: '', is_published: true })
const form = reactive<any>(blank())
function openNew(iso?: string) { if (!canEdit.value) return; editing.value = 0; Object.assign(form, blank(), iso ? { start_date: iso } : {}); panel.value = true }
function openEdit(e: any) { if (!canEdit.value) return; editing.value = e.id; Object.assign(form, { title: e.title, event_type: e.event_type, start_date: e.start_date, end_date: e.end_date || '', all_day: e.all_day, start_time: e.start_time || '', end_time: e.end_time || '', location: e.location, description: e.description, is_published: e.is_published }); panel.value = true }
async function save() {
  if (!form.title.trim()) return toast.error('Give the event a title.')
  saving.value = true
  try {
    const body = { ...form, end_date: form.end_date || form.start_date, start_time: form.all_day ? null : form.start_time || null, end_time: form.all_day ? null : form.end_time || null, created_by: auth.user?.id }
    if (editing.value) await api.patch(`/events/${editing.value}/`, body); else await api.post('/events/', body)
    toast.success('Event saved'); panel.value = false; await load()
  } catch (e) { toast.error(errMsg(e)) } finally { saving.value = false }
}
async function remove() { try { await api.delete(`/events/${editing.value}/`); toast.success('Event removed'); panel.value = false; await load() } catch (e) { toast.error(errMsg(e)) } }
</script>

<template>
  <div>
    <PageHeader eyebrow="School life" title="Calendar" subtitle="Term dates, exams, holidays and events">
      <button v-if="canEdit" class="ui-btn ui-btn-primary" @click="openNew()"><i class="fa-solid fa-plus"></i> Add event</button>
    </PageHeader>
    <div v-if="loadError" class="ui-alert ui-alert-danger">{{ loadError }}</div>
    <div v-else-if="loading" class="ui-card loading"><i class="fa-solid fa-circle-notch fa-spin"></i> Loading calendar…</div>
    <div v-else class="split">
      <section class="ui-card cal" data-tour="cal.grid">
        <header class="cal-h">
          <button class="nav" @click="shift(-1)"><i class="fa-solid fa-chevron-left"></i></button>
          <h2>{{ monthLabel }}</h2>
          <button class="nav" @click="shift(1)"><i class="fa-solid fa-chevron-right"></i></button>
          <button class="ui-btn ui-btn-ghost sm" @click="cur = new Date(new Date().setDate(1))">Today</button>
        </header>
        <div class="dow"><span v-for="d in ['Mon','Tue','Wed','Thu','Fri','Sat','Sun']" :key="d">{{ d }}</span></div>
        <div class="days">
          <div v-for="c in grid" :key="c.iso" class="day" :class="{ out: !c.inMonth, today: c.isToday }" @dblclick="openNew(c.iso)">
            <span class="n">{{ c.d.getDate() }}</span>
            <button v-for="e in c.evs.slice(0, 3)" :key="e.id" class="ev" :style="{ '--c': TYPES[e.event_type] || TYPES.other }" @click="openEdit(e)" :title="e.title">{{ e.title }}</button>
            <span v-if="c.evs.length > 3" class="more">+{{ c.evs.length - 3 }} more</span>
          </div>
        </div>
      </section>
      <aside class="side">
        <div class="ui-card pad" data-tour="cal.upcoming">
          <h3 class="ui-h2 sm">Coming up</h3>
          <p v-if="loading" class="ui-hint">Loading…</p>
          <p v-else-if="!upcoming.length" class="ui-hint">Nothing scheduled. Double-click a day to add an event.</p>
          <ul class="up">
            <li v-for="e in upcoming" :key="e.id" @click="openEdit(e)">
              <div class="date" :style="{ '--c': TYPES[e.event_type] || TYPES.other }"><b>{{ new Date(e.start_date).getDate() }}</b><small>{{ new Date(e.start_date).toLocaleDateString('en-GB', { month: 'short' }) }}</small></div>
              <div><b>{{ e.title }}</b><small>{{ e.event_type }}{{ e.location ? ' · ' + e.location : '' }}{{ e.end_date && e.end_date !== e.start_date ? ' · until ' + fmtDate(e.end_date) : '' }}</small></div>
            </li>
          </ul>
        </div>
        <div class="ui-card pad legend"><span v-for="(c, k) in TYPES" :key="k"><i :style="{ background: c }"></i>{{ k }}</span></div>
      </aside>
    </div>

    <SidePanel :open="panel" :title="editing ? 'Edit event' : 'Add event'" @close="panel = false">
      <div class="formgrid">
        <div class="ui-field span2"><label class="ui-label">Title <em>*</em></label><input class="ui-input" v-model="form.title" /></div>
        <div class="ui-field"><label class="ui-label">Type</label><div class="ui-select-wrap"><select class="ui-select" v-model="form.event_type"><option v-for="(c, k) in TYPES" :key="k" :value="k">{{ k }}</option></select></div></div>
        <div class="ui-field"><label class="ui-label">Location</label><input class="ui-input" v-model="form.location" /></div>
        <div class="ui-field"><label class="ui-label">Starts</label><input class="ui-input" type="date" v-model="form.start_date" /></div>
        <div class="ui-field"><label class="ui-label">Ends <span class="ui-opt">optional</span></label><input class="ui-input" type="date" v-model="form.end_date" :min="form.start_date" /></div>
        <label class="ui-check span2"><input type="checkbox" v-model="form.all_day" /><span class="box"><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg></span><span class="txt">All day</span></label>
        <template v-if="!form.all_day"><div class="ui-field"><label class="ui-label">From</label><input class="ui-input" type="time" v-model="form.start_time" /></div><div class="ui-field"><label class="ui-label">To</label><input class="ui-input" type="time" v-model="form.end_time" /></div></template>
        <div class="ui-field span2"><label class="ui-label">Description</label><textarea class="ui-textarea" rows="3" v-model="form.description"></textarea></div>
        <label class="ui-check span2"><input type="checkbox" v-model="form.is_published" /><span class="box"><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg></span><span class="txt">Visible to parents</span></label>
      </div>
      <template #footer>
        <button v-if="editing" class="ui-btn ui-btn-ghost danger" @click="remove"><i class="fa-regular fa-trash-can"></i></button><span class="grow"></span>
        <button class="ui-btn ui-btn-ghost" @click="panel = false">Cancel</button><button class="ui-btn ui-btn-primary" :disabled="saving" @click="save"><span v-if="saving" class="ui-spin"></span><template v-else>Save</template></button>
      </template>
    </SidePanel>
  </div>
</template>

<style scoped>
.loading { display:flex; align-items:center; justify-content:center; gap:10px; padding:48px 16px; color:var(--nis-muted); font-size:14px; }
.split { display:grid; grid-template-columns:minmax(0,1fr) 300px; gap:18px; align-items:start; } @media (max-width:1200px){ .split { grid-template-columns:1fr; } }
.cal { padding:14px 16px 16px; }
.cal-h { display:flex; align-items:center; gap:10px; margin-bottom:10px; } .cal-h h2 { font-family:var(--nis-font-display); font-size:20px; color:var(--nis-navy); min-width:190px; text-align:center; }
.nav { width:34px; height:34px; border-radius:50%; border:1px solid var(--nis-line-2); background:#fff; color:var(--nis-ink-2); cursor:pointer; } .ui-btn.sm { height:34px; padding:0 12px; font-size:13px; margin-left:auto; }
.dow { display:grid; grid-template-columns:repeat(7,1fr); font-size:11px; font-weight:700; text-transform:uppercase; letter-spacing:.6px; color:var(--nis-muted); text-align:center; padding-bottom:6px; }
.days { display:grid; grid-template-columns:repeat(7, minmax(0,1fr)); gap:4px; }
.day { min-width:0; min-height:92px; border:1px solid var(--nis-line); border-radius:10px; padding:6px; display:flex; flex-direction:column; gap:3px; background:#fff; }
.day.out { background:var(--nis-surface-2); opacity:.6; } .day.today { border-color:var(--nis-royal); box-shadow:0 0 0 2px rgba(35,64,176,.12) inset; }
.n { font-size:12px; font-weight:700; color:var(--nis-ink-2); } .today .n { color:var(--nis-royal); }
.ev { display:block; width:100%; min-width:0; text-align:left; font-size:11px; font-weight:600; padding:2px 6px; border-radius:6px; border:0; cursor:pointer; background:color-mix(in srgb, var(--c) 14%, white); color:var(--c); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; border-left:3px solid var(--c); }
.more { font-size:10.5px; color:var(--nis-muted); }
.side { display:flex; flex-direction:column; gap:14px; } .pad { padding:16px 18px; } .sm { font-size:15px; margin-bottom:10px; }
.up { list-style:none; display:flex; flex-direction:column; gap:8px; } .up li { display:flex; gap:12px; align-items:center; cursor:pointer; padding:6px; border-radius:10px; } .up li:hover { background:var(--nis-bg); }
.date { width:44px; height:44px; border-radius:10px; background:color-mix(in srgb, var(--c) 12%, white); color:var(--c); display:flex; flex-direction:column; align-items:center; justify-content:center; flex-shrink:0; } .date b { font-size:16px; line-height:1; } .date small { font-size:10px; text-transform:uppercase; font-weight:700; }
.up b { display:block; font-size:13.5px; } .up small { font-size:12px; color:var(--nis-muted); }
.legend { display:flex; flex-wrap:wrap; gap:8px 14px; font-size:12px; color:var(--nis-ink-2); text-transform:capitalize; } .legend i { display:inline-block; width:10px; height:10px; border-radius:3px; margin-right:6px; }
.formgrid { display:grid; grid-template-columns:1fr 1fr; gap:12px; } .span2 { grid-column:1/-1; } .grow { flex:1; } .danger { color:var(--nis-danger); border-color:#f5c2c0; }
</style>
