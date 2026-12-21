<script setup lang="ts" generic="T extends Record<string, any>">
import { computed, ref } from 'vue'

export interface Col {
  key: string
  label: string
  width?: string
  align?: 'left' | 'right' | 'center'
  sortable?: boolean
  mono?: boolean
}

const props = withDefaults(defineProps<{
  cols: Col[]
  rows: T[]
  loading?: boolean
  empty?: string
  rowKey?: string
  pageSize?: number
  selectable?: boolean
}>(), { rowKey: 'id', pageSize: 25, empty: 'Nothing here yet.', selectable: true })

const emit = defineEmits<{
  (e: 'row', row: T): void
  (e: 'edit', row: T): void
  (e: 'delete', row: T): void
  (e: 'bulk', action: string, rows: T[]): void
}>()

const page = ref(1)
const sortKey = ref('')
const sortDir = ref<1 | -1>(1)
const selected = ref(new Set<any>())

const sorted = computed(() => {
  if (!sortKey.value) return props.rows
  return [...props.rows].sort((a, b) => {
    const x = a[sortKey.value], y = b[sortKey.value]
    if (x == null) return 1; if (y == null) return -1
    return (typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y))) * sortDir.value
  })
})
const pages = computed(() => Math.max(1, Math.ceil(sorted.value.length / props.pageSize)))
const view = computed(() => {
  if (page.value > pages.value) page.value = pages.value
  return sorted.value.slice((page.value - 1) * props.pageSize, page.value * props.pageSize)
})

function sort(c: Col) {
  if (!c.sortable) return
  if (sortKey.value === c.key) sortDir.value = sortDir.value === 1 ? -1 : 1
  else { sortKey.value = c.key; sortDir.value = 1 }
}

function toggleRow(r: T) {
  const k = r[props.rowKey]
  if (selected.value.has(k)) selected.value.delete(k)
  else selected.value.add(k)
  selected.value = new Set(selected.value)
}
function toggleAll() {
  if (selected.value.size === view.value.length) selected.value = new Set()
  else selected.value = new Set(view.value.map(r => r[props.rowKey]))
}
const allChecked = computed(() => view.value.length > 0 && selected.value.size === view.value.length)
const selectedRows = computed(() => props.rows.filter(r => selected.value.has(r[props.rowKey])))
const bulkCount = computed(() => selectedRows.value.length)
function clearSel() { selected.value = new Set() }
function bulk(action: string) { emit('bulk', action, selectedRows.value); clearSel() }

defineExpose({ clearSel })
</script>

<template>
  <div class="dg">
    <div v-if="selectable && bulkCount > 0" class="bulkbar">
      <i class="fa-solid fa-check-double"></i>
      <b>{{ bulkCount }} selected</b>
      <slot name="bulk-actions" :count="bulkCount" :rows="selectedRows" :bulk="bulk" :clear="clearSel">
        <button type="button" class="act" @click="bulk('export')"><i class="fa-solid fa-download"></i> Export</button>
      </slot>
      <button type="button" class="close" @click="clearSel" title="Clear"><i class="fa-solid fa-xmark"></i></button>
    </div>

    <div class="scroll">
      <table>
        <thead>
          <tr>
            <th v-if="selectable" class="chk-col">
              <span class="chk" :class="{ on: allChecked }" @click="toggleAll">
                <i v-if="allChecked" class="fa-solid fa-check"></i>
              </span>
            </th>
            <th v-for="c in cols" :key="c.key"
              :style="{ width: c.width, textAlign: c.align || 'left' }"
              :class="{ sortable: c.sortable, sorted: sortKey === c.key }"
              @click="sort(c)">
              {{ c.label }}
              <i v-if="c.sortable" class="sort fa-solid"
                :class="sortKey === c.key ? (sortDir === 1 ? 'fa-caret-up' : 'fa-caret-down') : 'fa-sort'"></i>
            </th>
            <th v-if="$slots.actions" class="act-col"></th>
          </tr>
        </thead>
        <tbody v-if="loading">
          <tr v-for="i in 8" :key="i" class="sk">
            <td v-if="selectable" class="chk-col"><span class="sk-bar"></span></td>
            <td v-for="c in cols" :key="c.key"><span class="sk-bar"></span></td>
            <td v-if="$slots.actions" class="act-col"></td>
          </tr>
        </tbody>
        <tbody v-else-if="!rows.length">
          <tr><td :colspan="cols.length + (selectable ? 1 : 0) + ($slots.actions ? 1 : 0)" class="empty">
            <i class="fa-regular fa-folder-open"></i>
            <span>{{ empty }}</span>
          </td></tr>
        </tbody>
        <tbody v-else>
          <tr v-for="r in view" :key="r[rowKey]"
            :class="{ sel: selectable && selected.has(r[rowKey]), click: true }"
            @click="emit('row', r)">
            <td v-if="selectable" class="chk-col" @click.stop="toggleRow(r)">
              <span class="chk" :class="{ on: selected.has(r[rowKey]) }">
                <i v-if="selected.has(r[rowKey])" class="fa-solid fa-check"></i>
              </span>
            </td>
            <td v-for="c in cols" :key="c.key"
              :style="{ textAlign: c.align || 'left' }"
              :class="{ mono: c.mono }">
              <slot :name="c.key" :row="r" :value="r[c.key]">{{ r[c.key] ?? '—' }}</slot>
            </td>
            <td v-if="$slots.actions" class="act-col" @click.stop>
              <div class="actions"><slot name="actions" :row="r" /></div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <footer v-if="!loading && rows.length > pageSize" class="foot">
      <span>{{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, rows.length) }} of {{ rows.length }}</span>
      <div class="pager">
        <button :disabled="page <= 1" @click="page--"><i class="fa-solid fa-angle-left"></i></button>
        <span>{{ page }} / {{ pages }}</span>
        <button :disabled="page >= pages" @click="page++"><i class="fa-solid fa-angle-right"></i></button>
      </div>
    </footer>
  </div>
</template>

<style scoped>
.dg { background: #fff; border: 1px solid var(--nis-line); border-radius: 12px; overflow: hidden; box-shadow: 0 1px 2px rgba(15,23,42,.04); display: flex; flex-direction: column; }
.scroll { overflow: auto; }

.bulkbar { background: var(--nis-royal); color: #fff; padding: 7px 14px; font-size: 12px; font-weight: 700; display: flex; align-items: center; gap: 12px; }
.bulkbar b { font-weight: 800; }
.bulkbar .act { background: rgba(255,255,255,.14); border: 1px solid rgba(255,255,255,.28); color: #fff; padding: 4px 10px; border-radius: 8px; font-size: 11.5px; font-weight: 700; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; font-family: inherit; }
.bulkbar .act:hover { background: rgba(255,255,255,.22); }
.bulkbar .close { margin-left: auto; background: transparent; border: 0; color: #fff; cursor: pointer; opacity: .75; }
.bulkbar .close:hover { opacity: 1; }

table { width: 100%; border-collapse: separate; border-spacing: 0; font-size: 12.5px; }
thead th { position: sticky; top: 0; background: #f1f5f9; color: var(--nis-muted); font-size: 10.5px; font-weight: 800; letter-spacing: .6px; text-transform: uppercase; padding: 9px 12px; border-bottom: 1px solid var(--nis-line); white-space: nowrap; user-select: none; z-index: 1; }
th.sortable { cursor: pointer; }
th .sort { opacity: .4; font-size: 9px; margin-left: 4px; }
th.sorted .sort { opacity: 1; color: var(--nis-royal); }
.chk-col { width: 36px; padding: 0 10px; }
.act-col { width: 96px; }

td { padding: 8px 12px; border-bottom: 1px solid #f1f5f9; color: var(--nis-ink); vertical-align: middle; }
td.mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11.5px; color: var(--nis-ink-2); }
tbody tr { transition: background .1s; }
tbody tr:nth-child(even) { background: #fafbff; }
tbody tr:hover { background: #eef2ff; }
tbody tr.sel { background: #e0e7ff; }
tbody tr.sel:hover { background: #d9e2ff; }
tr.click { cursor: pointer; }
tbody tr:last-child td { border-bottom: 0; }

.chk { width: 16px; height: 16px; border: 1.5px solid var(--nis-line-2); border-radius: 4px; display: inline-grid; place-items: center; cursor: pointer; background: #fff; font-size: 10px; color: #fff; }
.chk.on { background: var(--nis-royal); border-color: var(--nis-royal); }

.actions { display: inline-flex; gap: 4px; opacity: 0; transition: opacity .1s; justify-content: flex-end; }
tr:hover .actions { opacity: 1; }
.actions :deep(a), .actions :deep(button) { width: 26px; height: 26px; border-radius: 7px; background: #fff; border: 1px solid var(--nis-line-2); color: var(--nis-ink-2); display: grid; place-items: center; cursor: pointer; font-size: 11px; text-decoration: none; }
.actions :deep(a:hover), .actions :deep(button:hover) { color: var(--nis-royal); border-color: var(--nis-royal); }
.actions :deep(.danger:hover) { color: #c62828; border-color: #c62828; }

.empty { text-align: center; padding: 48px 16px !important; color: var(--nis-muted); }
.empty i { display: block; font-size: 28px; margin-bottom: 10px; color: #c3cad8; }
.empty span { display: block; }

.sk-bar { display: block; height: 10px; border-radius: 5px; background: linear-gradient(90deg, #eef1f6 25%, #f7f8fb 50%, #eef1f6 75%); background-size: 200% 100%; animation: sh 1.2s infinite; }
@keyframes sh { to { background-position: -200% 0 } }

.foot { display: flex; justify-content: space-between; align-items: center; padding: 10px 14px; font-size: 11.5px; color: var(--nis-muted); border-top: 1px solid var(--nis-line); background: #fafbff; }
.pager { display: flex; align-items: center; gap: 8px; }
.pager button { width: 24px; height: 24px; border-radius: 6px; border: 1px solid var(--nis-line-2); background: #fff; color: var(--nis-ink-2); cursor: pointer; font-size: 10px; }
.pager button:disabled { opacity: .4; cursor: default; }
</style>
