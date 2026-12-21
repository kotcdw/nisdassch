<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api } from '@/lib/api'
import { rows, fmtDate } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'
import { useToast, errMsg } from '@/lib/toast'
import PageHeader from '@/components/app/PageHeader.vue'
import Toolbar from '@/components/app/Toolbar.vue'
import SidePanel from '@/components/app/SidePanel.vue'

const toast = useToast(); const auth = useAuthStore()
// Only the Super Admin, Head and Administrator can publish (the API refuses everyone else),
// so readers get a plain news feed without buttons that would only fail.
const canManage = computed(() => !!auth.user && (auth.user.is_super_admin === true || ['superadmin', 'head', 'admin'].includes(auth.user.role)))
const items = ref<any[]>([]); const loading = ref(true); const loadError = ref(''); const q = ref(''); const status = ref(''); const cat = ref('')
const CATS = ['general', 'academic', 'event', 'holiday', 'sports', 'fees', 'pta', 'urgent']
async function load() { loading.value = true; try { items.value = rows((await api.get('/announcements/?page_size=300')).data) } catch (e: any) { loadError.value = errMsg(e) } finally { loading.value = false } }
onMounted(load)
const filtered = computed(() => { const s = q.value.toLowerCase(); return items.value.filter(a => (!s || a.title.toLowerCase().includes(s) || a.summary?.toLowerCase().includes(s)) && (!status.value || a.status === status.value) && (!cat.value || a.category === cat.value)).sort((a, b) => Number(b.is_pinned) - Number(a.is_pinned) || (b.published_at || b.created_at).localeCompare(a.published_at || a.created_at)) })
const VIS: Record<string, string> = { all: 'Everyone (incl. website)', parents: 'Parents & students', guardians: 'Parents only', students: 'Students only', staff: 'Staff only', class: 'Specific classes' }
const classes = ref<any[]>([])
onMounted(async () => { if (!canManage.value) return; try { classes.value = rows((await api.get('/classes/?page_size=200')).data) } catch { /* class targeting hidden */ } })
async function remove(a: any) {
  if (!window.confirm(`Delete "${a.title}"? It disappears for everyone. Archive it instead to keep a record.`)) return
  try { await api.delete(`/announcements/${a.id}/`); toast.success('Announcement deleted'); await load() } catch (e) { toast.error(errMsg(e)) }
}
const catTone: Record<string, string> = { urgent: 'ui-badge-red', fees: 'ui-badge-amber', event: 'ui-badge-navy', holiday: 'ui-badge-green', sports: 'ui-badge-green' }

const panel = ref(false); const saving = ref(false); const editing = ref(0)
const blank = () => ({ title: '', category: 'general', summary: '', body: '', visibility: 'all', status: 'published', is_pinned: false, target_classes: [] as number[] })
const form = reactive<any>(blank())
function openNew() { editing.value = 0; Object.assign(form, blank()); panel.value = true }
function openEdit(a: any) { editing.value = a.id; Object.assign(form, { title: a.title, category: a.category, summary: a.summary, body: a.body, visibility: a.visibility, status: a.status, is_pinned: a.is_pinned, target_classes: [...(a.target_classes || [])] }); panel.value = true }
async function save() {
  if (!form.title.trim() || !form.body.trim()) return toast.error('Title and body are required.')
  if (form.visibility === 'class' && !form.target_classes.length) return toast.error('Pick at least one class.')
  saving.value = true
  try {
    const body = { ...form, author: auth.user?.id, published_at: form.status === 'published' ? new Date().toISOString() : null }
    if (editing.value) await api.patch(`/announcements/${editing.value}/`, body); else await api.post('/announcements/', body)
    toast.success(editing.value ? 'Announcement updated' : 'Announcement published'); panel.value = false; await load()
  } catch (e) { toast.error(errMsg(e)) } finally { saving.value = false }
}
async function togglePin(a: any) { try { await api.patch(`/announcements/${a.id}/`, { is_pinned: !a.is_pinned }); await load() } catch (e) { toast.error(errMsg(e)) } }
async function archive(a: any) { try { await api.patch(`/announcements/${a.id}/`, { status: 'archived' }); toast.success('Archived'); await load() } catch (e) { toast.error(errMsg(e)) } }
</script>

<template>
  <div>
    <PageHeader eyebrow="Communication" title="News & announcements">
      <button v-if="canManage" class="ui-btn ui-btn-primary" data-tour="news.new" @click="openNew"><i class="fa-solid fa-plus"></i> New announcement</button>
    </PageHeader>
    <div v-if="loadError" class="ui-alert ui-alert-danger">{{ loadError }}</div>
    <template v-else>
      <Toolbar v-model="q" placeholder="Search announcements…">
        <select class="pill" v-model="cat"><option value="">All categories</option><option v-for="c in CATS" :key="c" :value="c">{{ c }}</option></select>
        <button v-for="s in (canManage ? ['published','draft','archived'] : [])" :key="s" class="pill" :class="{ on: status === s }" @click="status = status === s ? '' : s">{{ s }}</button>
      </Toolbar>
      <div v-if="loading" class="ui-hint">Loading…</div>
      <div v-else-if="!filtered.length" class="ui-card empty"><i class="fa-regular fa-newspaper"></i><p>No announcements match.</p></div>
      <div v-else class="cards" data-tour="news.cards">
        <article v-for="a in filtered" :key="a.id" class="ui-card card" :class="{ pinned: a.is_pinned, draft: a.status !== 'published' }">
          <header>
            <span class="ui-badge" :class="catTone[a.category] || 'ui-badge-grey'">{{ a.category_display || a.category }}</span>
            <span v-if="a.status !== 'published'" class="ui-badge ui-badge-grey">{{ a.status }}</span>
            <span class="grow"></span>
            <template v-if="canManage">
            <button class="ic" :class="{ on: a.is_pinned }" :title="a.is_pinned ? 'Unpin' : 'Pin'" @click="togglePin(a)"><i class="fa-solid fa-thumbtack"></i></button>
            <button class="ic" title="Edit" @click="openEdit(a)"><i class="fa-regular fa-pen-to-square"></i></button>
            <button v-if="a.status !== 'archived'" class="ic" title="Archive" @click="archive(a)"><i class="fa-solid fa-box-archive"></i></button>
            <button class="ic" title="Delete" @click="remove(a)"><i class="fa-regular fa-trash-can"></i></button>
            </template>
          </header>
          <h3>{{ a.title }}</h3>
          <p>{{ a.summary || a.body?.slice(0, 160) }}</p>
          <footer>{{ a.author_name || '—' }} · {{ fmtDate(a.published_at || a.created_at) }} · {{ a.visibility === 'all' ? 'Everyone' : (VIS[a.visibility] || a.visibility) }}</footer>
        </article>
      </div>
    </template>

    <SidePanel :open="panel" :title="editing ? 'Edit announcement' : 'New announcement'" wide @close="panel = false">
      <div class="formgrid">
        <div class="ui-field span2"><label class="ui-label">Title <em>*</em></label><input class="ui-input" v-model="form.title" /></div>
        <div class="ui-field"><label class="ui-label">Category</label><div class="ui-select-wrap"><select class="ui-select" v-model="form.category"><option v-for="c in CATS" :key="c" :value="c">{{ c }}</option></select></div></div>
        <div class="ui-field"><label class="ui-label">Who sees it</label><div class="ui-select-wrap"><select class="ui-select" v-model="form.visibility"><option v-for="(l, k) in VIS" :key="k" :value="k">{{ l }}</option></select></div></div>
        <div v-if="form.visibility === 'class'" class="ui-field span2"><label class="ui-label">Classes</label>
          <div class="chips"><label v-for="c in classes" :key="c.id" class="chip" :class="{ on: form.target_classes.includes(c.id) }"><input type="checkbox" :value="c.id" v-model="form.target_classes" />{{ c.name }}</label></div></div>
        <div class="ui-field span2"><label class="ui-label">Summary <span class="ui-opt">one line</span></label><input class="ui-input" v-model="form.summary" maxlength="200" /></div>
        <div class="ui-field span2"><label class="ui-label">Body <em>*</em></label><textarea class="ui-textarea" rows="8" v-model="form.body"></textarea></div>
        <div class="ui-field"><label class="ui-label">Status</label><div class="ui-select-wrap"><select class="ui-select" v-model="form.status"><option value="published">Published</option><option value="draft">Draft</option></select></div></div>
        <label class="ui-check self"><input type="checkbox" v-model="form.is_pinned" /><span class="box"><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg></span><span class="txt">Pin to the top</span></label>
      </div>
      <template #footer><button class="ui-btn ui-btn-ghost" @click="panel = false">Cancel</button><button class="ui-btn ui-btn-primary" :disabled="saving" @click="save"><span v-if="saving" class="ui-spin"></span><template v-else>{{ editing ? 'Save changes' : (form.status === 'published' ? 'Publish' : 'Save draft') }}</template></button></template>
    </SidePanel>
  </div>
</template>

<style scoped>
.empty { padding:40px; text-align:center; color:var(--nis-muted); } .empty i { font-size:28px; display:block; margin-bottom:10px; color:#c3cad8; }
.cards { display:grid; grid-template-columns:repeat(auto-fill, minmax(320px, 1fr)); gap:14px; }
.card { padding:16px 18px; display:flex; flex-direction:column; gap:8px; } .card.pinned { border-color:var(--nis-brand); box-shadow:0 0 0 1px var(--nis-brand) inset, var(--nis-shadow-md); } .card.draft { opacity:.75; }
.card header { display:flex; gap:6px; align-items:center; } .grow { flex:1; }
.ic { width:30px; height:30px; border-radius:8px; border:1px solid var(--nis-line); background:#fff; color:var(--nis-muted); cursor:pointer; font-size:12px; } .ic:hover { color:var(--nis-navy); } .ic.on { background:var(--nis-brand-soft); color:var(--nis-brand); border-color:var(--nis-brand); }
.card h3 { font-family:var(--nis-font-display); font-size:17px; font-weight:800; color:var(--nis-navy); line-height:1.25; }
.card p { font-size:13.5px; color:var(--nis-ink-2); line-height:1.5; flex:1; } .card footer { font-size:12px; color:var(--nis-muted); }
.formgrid { display:grid; grid-template-columns:1fr 1fr; gap:12px; } .span2 { grid-column:1/-1; } .self { align-self:end; }
.chips { display:flex; flex-wrap:wrap; gap:6px; } .chip { display:inline-flex; gap:6px; align-items:center; padding:4px 10px; border:1px solid var(--nis-line-2); border-radius:999px; font-size:12.5px; cursor:pointer; } .chip.on { background:var(--nis-brand-soft); border-color:var(--nis-royal); }
</style>
