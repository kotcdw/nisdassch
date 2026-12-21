<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '@/lib/api'
import { rows, ghs, fmtDate } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'
import PageHeader from '@/components/app/PageHeader.vue'
import Toolbar from '@/components/app/Toolbar.vue'
import DataTable from '@/components/app/DataTable.vue'
import SidePanel from '@/components/app/SidePanel.vue'

type TabId = 'library' | 'loans' | 'inventory' | 'stock_moves'
type RefKind = 'books' | 'students' | 'items'
type FieldDef = {
  key: string; label: string; type?: 'text' | 'number' | 'date' | 'select' | 'checkbox' | 'ref'
  options?: { value: string; label: string }[]; ref?: RefKind; required?: boolean; placeholder?: string
}
type TabCfg = {
  id: TabId; label: string; icon: string; endpoint: string; eyebrow: string
  title: string; subtitle?: string; addLabel: string
  cols: { key: string; label: string; width?: string; sortable?: boolean; align?: 'left' | 'right' | 'center' }[]
  fields: FieldDef[]
  toRow: (r: any) => any
}

const configs: Record<TabId, TabCfg> = {
  library: {
    id: 'library', label: 'Library', icon: 'fa-book', endpoint: '/library-books/',
    eyebrow: 'Operations', title: 'Library catalogue', addLabel: 'Add book',
    cols: [
      { key: 'title', label: 'Title', sortable: true }, { key: 'author', label: 'Author', sortable: true },
      { key: 'category', label: 'Category', width: '140px' }, { key: 'copies', label: 'Available / total', width: '140px' },
      { key: 'shelf_location', label: 'Shelf', width: '110px' }, { key: 'status', label: 'Status', width: '106px' },
    ],
    fields: [
      { key: 'title', label: 'Book title', required: true, placeholder: 'e.g. Gateway to English' },
      { key: 'author', label: 'Author', placeholder: 'Author or publisher' },
      { key: 'isbn', label: 'ISBN', placeholder: 'Optional' },
      { key: 'category', label: 'Category', placeholder: 'Textbook, fiction, reference…' },
      { key: 'total_copies', label: 'Total copies', type: 'number' },
      { key: 'available_copies', label: 'Available copies', type: 'number' },
      { key: 'shelf_location', label: 'Shelf location', placeholder: 'e.g. B2' },
      { key: 'is_active', label: 'Active in catalogue', type: 'checkbox' },
    ],
    toRow: r => ({ ...r, copies: `${r.available_copies ?? 0} / ${r.total_copies ?? 0}`, status: r.is_active ? 'Active' : 'Inactive' }),
  },
  inventory: {
    id: 'inventory', label: 'Inventory', icon: 'fa-boxes-stacked', endpoint: '/inventory-items/',
    eyebrow: 'Operations', title: 'Inventory & assets', addLabel: 'Add item',
    cols: [
      { key: 'name', label: 'Item', sortable: true }, { key: 'category', label: 'Category', width: '140px' },
      { key: 'stock_display', label: 'Quantity', width: '120px' }, { key: 'reorder_level', label: 'Reorder at', width: '110px' },
      { key: 'location', label: 'Location', width: '130px' }, { key: 'status', label: 'Status', width: '106px' },
    ],
    fields: [
      { key: 'name', label: 'Item name', required: true, placeholder: 'e.g. Exercise books (A4)' },
      { key: 'category', label: 'Category', placeholder: 'Stationery, furniture, equipment…' },
      { key: 'quantity', label: 'Quantity in stock', type: 'number' },
      { key: 'unit', label: 'Unit', placeholder: 'pcs, boxes, reams…' },
      { key: 'reorder_level', label: 'Reorder level', type: 'number' },
      { key: 'location', label: 'Store location', placeholder: 'e.g. Main store' },
      { key: 'is_active', label: 'Item is active', type: 'checkbox' },
    ],
    toRow: r => ({ ...r, stock_display: `${r.quantity ?? 0} ${r.unit || ''}`.trim(), status: r.is_active ? 'Active' : 'Inactive', low: r.low_stock }),
  },
  loans: {
    id: 'loans', label: 'Loans', icon: 'fa-book-open', endpoint: '/library-loans/',
    eyebrow: 'Operations', title: 'Library loans', subtitle: 'Issue books to students and record returns.', addLabel: 'Issue book',
    cols: [
      { key: 'book_title', label: 'Book', sortable: true }, { key: 'student_name', label: 'Student', sortable: true },
      { key: 'due_on', label: 'Due', width: '120px' }, { key: 'returned_display', label: 'Returned', width: '120px' },
      { key: 'fine_display', label: 'Fine', width: '110px' }, { key: 'status', label: 'Status', width: '110px' },
    ],
    fields: [
      { key: 'book', label: 'Book', type: 'ref', ref: 'books', required: true },
      { key: 'student', label: 'Student', type: 'ref', ref: 'students', required: true },
      { key: 'borrowed_on', label: 'Borrowed on', type: 'date' },
      { key: 'due_on', label: 'Due on', type: 'date', required: true },
      { key: 'returned_on', label: 'Returned on', type: 'date' },
      { key: 'fine_amount', label: 'Fine (GHS)', type: 'number' },
      { key: 'notes', label: 'Notes', placeholder: 'Optional note' },
    ],
    toRow: r => ({ ...r, returned_display: r.returned_on ? fmtDate(r.returned_on) : 'Not returned', fine_display: ghs(r.fine_amount), status: r.returned_on ? 'Returned' : (r.is_overdue ? 'Overdue' : 'On loan'), status_class: r.returned_on ? 'ui-badge-green' : (r.is_overdue ? 'ui-badge-amber' : 'ui-badge-navy') }),
  },
  stock_moves: {
    id: 'stock_moves', label: 'Stock moves', icon: 'fa-arrow-right-arrow-left', endpoint: '/stock-movements/',
    eyebrow: 'Operations', title: 'Stock movements', subtitle: 'Record stock in, stock out and adjustments.', addLabel: 'Record movement',
    cols: [
      { key: 'item_name', label: 'Item', sortable: true }, { key: 'kind_display', label: 'Type', width: '130px' },
      { key: 'quantity', label: 'Qty', width: '90px', align: 'right' }, { key: 'reference', label: 'Reference', width: '150px' },
      { key: 'note', label: 'Note' }, { key: 'status', label: 'Recorded', width: '110px' },
    ],
    fields: [
      { key: 'item', label: 'Item', type: 'ref', ref: 'items', required: true },
      { key: 'kind', label: 'Movement type', type: 'select', options: [{ value: 'in', label: 'Stock in' }, { value: 'out', label: 'Stock out' }, { value: 'adjust', label: 'Adjustment' }] },
      { key: 'quantity', label: 'Quantity', type: 'number', required: true },
      { key: 'reference', label: 'Reference', placeholder: 'Invoice, supplier or requisition' },
      { key: 'note', label: 'Note', placeholder: 'Optional' },
    ],
    toRow: r => ({ ...r, status: 'Recorded', status_class: 'ui-badge-navy' }),
  },
}

const route = useRoute()
const router = useRouter()
const toast = useToast()

const allTabs: TabId[] = ['library', 'loans', 'inventory', 'stock_moves']
const activeId = computed<TabId>(() => {
  const q = String(route.query.tab || '').toLowerCase() as TabId
  return allTabs.includes(q) ? q : 'library'
})
const cfg = computed(() => configs[activeId.value])

const items = ref<any[]>([])
const loading = ref(true)
const loadError = ref('')
const q = ref('')
const refs = reactive<Record<RefKind, any[]>>({ books: [], students: [], items: [] })
const refsLoaded = reactive<Record<RefKind, boolean>>({ books: false, students: false, items: false })
const refEndpoints: Record<RefKind, string> = {
  books: '/library-books/', students: '/students/', items: '/inventory-items/',
}
async function loadRef(kind: RefKind) {
  if (refsLoaded[kind]) return
  try { refs[kind] = rows((await api.get(refEndpoints[kind], { params: { page_size: 500 } })).data); refsLoaded[kind] = true } catch { refs[kind] = [] }
}
function refOptions(kind?: RefKind) {
  if (!kind) return []
  return refs[kind].map((r: any) => ({
    id: r.id,
    label: kind === 'students' ? `${r.full_name} (${r.admission_no})` : (r.name || r.title || String(r.id)),
  }))
}
async function load() {
  loading.value = true; loadError.value = ''
  try {
    const needed = [...new Set(cfg.value.fields.filter(f => f.type === 'ref' && f.ref).map(f => f.ref as RefKind))]
    await Promise.all(needed.map(loadRef))
    const { data } = await api.get(cfg.value.endpoint, { params: { page_size: 500 } })
    items.value = rows(data)
  } catch (e: any) {
    loadError.value = e?.response?.status === 403 ? 'Operations records are only available to staff accounts.' : errMsg(e, 'Could not load records.')
    items.value = []
  } finally { loading.value = false }
}

watch(activeId, () => { q.value = ''; load() }, { immediate: true })

const filtered = computed(() => {
  const s = q.value.toLowerCase().trim()
  const list = items.value.map(cfg.value.toRow)
  if (!s) return list
  return list.filter(r => JSON.stringify(r).toLowerCase().includes(s))
})
const activeCount = computed(() => items.value.filter(r => r.is_active !== false).length)

function setTab(id: TabId) {
  router.replace({ path: '/operations', query: { ...route.query, tab: id } })
}

const panel = ref(false); const editing = ref<any>(null); const saving = ref(false)
const form = reactive<Record<string, any>>({})
const panelTitle = computed(() => editing.value ? `Edit ${cfg.value.label.toLowerCase()} record` : cfg.value.addLabel)

function defaults() {
  const out: Record<string, any> = {}
  cfg.value.fields.forEach(f => {
    if (f.type === 'checkbox') out[f.key] = true
    else if (f.type === 'number') out[f.key] = 0
    else if (f.type === 'select') out[f.key] = f.options?.[0]?.value || ''
    else if (f.type === 'ref') out[f.key] = ''
    else out[f.key] = ''
  })
  if (cfg.value.id === 'library') { out.total_copies = 1; out.available_copies = 1 }
  if (cfg.value.id === 'inventory') { out.unit = 'pcs' }
  return out
}
function openAdd() { editing.value = null; Object.assign(form, defaults()); panel.value = true }
function openEdit(row: any) {
  editing.value = row
  const base = defaults()
  cfg.value.fields.forEach(f => { if (row[f.key] !== undefined && row[f.key] !== null) base[f.key] = row[f.key] })
  Object.assign(form, base); panel.value = true
}
async function save() {
  const required = cfg.value.fields.filter(f => f.required)
  for (const f of required) {
    if (!String(form[f.key] ?? '').trim()) { toast.error(`${f.label} is required.`); return }
  }
  saving.value = true
  try {
    const payload: Record<string, any> = {}
    cfg.value.fields.forEach(f => {
      const v = form[f.key]
      if (f.type === 'number') payload[f.key] = v === '' || v == null ? 0 : Number(v)
      else if (f.type === 'checkbox') payload[f.key] = !!v
      else if (f.type === 'ref') payload[f.key] = v === '' || v == null ? null : Number(v)
      else if (f.type === 'date') payload[f.key] = v ? String(v) : null
      else payload[f.key] = String(v ?? '').trim()
    })
    if (editing.value) await api.patch(`${cfg.value.endpoint}${editing.value.id}/`, payload)
    else await api.post(cfg.value.endpoint, payload)
    toast.success(`${cfg.value.label} record ${editing.value ? 'updated' : 'added'}.`)
    panel.value = false; await load()
  } catch (e: any) {
    const d = e?.response?.data
    const first = d && typeof d === 'object' ? Object.values(d)[0] : null
    toast.error(Array.isArray(first) ? String(first[0]) : (typeof first === 'string' ? first : errMsg(e, 'Could not save the record.')))
  } finally { saving.value = false }
}
</script>

<template>
  <div>
    <PageHeader eyebrow="Operations" title="School operations" :subtitle="cfg.subtitle">
      <button class="ui-btn ui-btn-ghost" :disabled="loading" @click="load"><i class="fa-solid fa-rotate" :class="{ 'fa-spin': loading }"></i> Refresh</button>
      <button class="ui-btn ui-btn-primary" @click="openAdd"><i class="fa-solid fa-plus"></i> {{ cfg.addLabel }}</button>
    </PageHeader>

    <div class="ops-tabs" role="tablist" aria-label="Operations modules">
      <button v-for="t in Object.values(configs)" :key="t.id" type="button" role="tab" :aria-selected="activeId === t.id" :class="{ on: activeId === t.id }" @click="setTab(t.id)">
        <i class="fa-solid" :class="t.icon"></i> {{ t.label }}
      </button>
    </div>

    <div v-if="loadError" class="ui-alert ui-alert-danger">{{ loadError }}</div>
    <template v-else>
      <Toolbar v-model="q" :placeholder="`Search ${cfg.label.toLowerCase()}…`">
        <span class="spacer"></span>
        <span class="chip"><b>{{ items.length }}</b> records</span>
        <span class="chip green"><b>{{ activeCount }}</b> active</span>
      </Toolbar>
      <DataTable :cols="cfg.cols" :rows="filtered" :loading="loading" clickable dense :empty="`No ${cfg.label.toLowerCase()} records yet. Add the first one to get started.`" @row="openEdit">
        <template #status="{ row }">
          <span class="ui-badge" :class="row.status_class || (row.is_active === false ? 'ui-badge-grey' : 'ui-badge-green')">{{ row.status }}</span>
        </template>
        <template #stock_display="{ row }">
          <span :class="{ low: row.low }">{{ row.stock_display }}</span>
          <span v-if="row.low" class="low-tag">Low stock</span>
        </template>
        <template #empty-action>
          <button class="ui-btn ui-btn-ghost sm" @click="openAdd"><i class="fa-solid fa-plus"></i> {{ cfg.addLabel }}</button>
        </template>
      </DataTable>
    </template>

    <SidePanel :open="panel" :title="panelTitle" :subtitle="editing ? 'Update the details and save.' : cfg.subtitle" @close="panel = false">
      <form class="op-form" @submit.prevent="save">
        <template v-for="f in cfg.fields" :key="f.key">
          <label v-if="f.type === 'checkbox'" class="ui-check">
            <input v-model="form[f.key]" type="checkbox" />
            <span class="box"><i class="fa-solid fa-check"></i></span>
            <span class="txt">{{ f.label }}</span>
          </label>
          <div v-else class="ui-field">
            <label class="ui-label" :for="`op-${f.key}`">{{ f.label }} <em v-if="f.required">*</em></label>
            <select v-if="f.type === 'select'" :id="`op-${f.key}`" class="ui-select" v-model="form[f.key]">
              <option v-for="o in f.options" :key="o.value" :value="o.value">{{ o.label }}</option>
            </select>
            <select v-else-if="f.type === 'ref'" :id="`op-${f.key}`" class="ui-select" v-model="form[f.key]">
              <option value="">Select…</option>
              <option v-for="o in refOptions(f.ref)" :key="o.id" :value="o.id">{{ o.label }}</option>
            </select>
            <input v-else :id="`op-${f.key}`" class="ui-input" :type="f.type === 'number' || f.type === 'date' ? f.type : 'text'" :min="f.type === 'number' ? 0 : undefined" :placeholder="f.placeholder" v-model="form[f.key]" />
          </div>
        </template>
      </form>
      <template #footer>
        <button class="ui-btn ui-btn-ghost" type="button" @click="panel = false">Cancel</button>
        <button class="ui-btn ui-btn-primary" type="button" :disabled="saving" @click="save">
          <i class="fa-solid fa-floppy-disk"></i> {{ saving ? 'Saving…' : editing ? 'Save changes' : cfg.addLabel }}
        </button>
      </template>
    </SidePanel>
  </div>
</template>

<style scoped>
.ops-tabs { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; }
.ops-tabs button { display: inline-flex; align-items: center; gap: 8px; height: 38px; padding: 0 14px; border-radius: 10px; border: 1.5px solid var(--nis-line-2); background: #fff; color: var(--nis-ink-2); font: inherit; font-size: 13px; font-weight: 700; cursor: pointer; transition: background .12s, color .12s, border-color .12s; }
.ops-tabs button:hover { background: var(--nis-bg); }
.ops-tabs button.on { background: var(--nis-brand); border-color: var(--nis-brand); color: #fff; }
.chip { display: inline-flex; align-items: center; gap: 5px; height: 28px; padding: 0 10px; border-radius: 999px; background: var(--nis-bg); color: var(--nis-muted); font-size: 12px; font-weight: 600; }
.chip b { color: var(--nis-navy); font-weight: 800; }
.chip.green { background: var(--nis-green-soft); color: var(--nis-green); }
.chip.green b { color: var(--nis-green); }
.op-form { display: flex; flex-direction: column; gap: 14px; }
.op-form .ui-check { padding: 10px 12px; }
.low { color: var(--nis-danger); font-weight: 700; }
.low-tag { display: inline-block; margin-left: 8px; font-size: 10px; font-weight: 800; letter-spacing: .4px; text-transform: uppercase; color: var(--nis-warning); background: var(--nis-warning-soft); padding: 2px 6px; border-radius: 999px; }
</style>
