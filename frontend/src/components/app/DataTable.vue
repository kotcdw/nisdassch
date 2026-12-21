<script setup lang="ts" generic="T extends Record<string, any>">
import { computed, ref } from 'vue'
export interface Col { key: string; label: string; width?: string; align?: 'left' | 'right' | 'center'; sortable?: boolean }
const props = withDefaults(defineProps<{
  cols: Col[]; rows: T[]; loading?: boolean; empty?: string; emptyIcon?: string
  rowKey?: string; pageSize?: number; clickable?: boolean; dense?: boolean
}>(), { rowKey: 'id', pageSize: 25, empty: 'Nothing here yet.', emptyIcon: 'fa-regular fa-folder-open' })
const emit = defineEmits<{ (e: 'row', row: T): void }>()
const page = ref(1)
const sortKey = ref(''); const sortDir = ref<1 | -1>(1)
const sorted = computed(() => {
  if (!sortKey.value) return props.rows
  return [...props.rows].sort((a, b) => {
    const x = a[sortKey.value], y = b[sortKey.value]
    if (x == null) return 1; if (y == null) return -1
    return (typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y))) * sortDir.value
  })
})
const pages = computed(() => Math.max(1, Math.ceil(sorted.value.length / props.pageSize)))
const view = computed(() => { if (page.value > pages.value) page.value = pages.value; return sorted.value.slice((page.value - 1) * props.pageSize, page.value * props.pageSize) })
function sort(c: Col) { if (!c.sortable) return; if (sortKey.value === c.key) sortDir.value = sortDir.value === 1 ? -1 : 1; else { sortKey.value = c.key; sortDir.value = 1 } }
</script>
<template>
  <div class="dt" :class="{ dense }">
    <div class="dt-scroll">
      <table>
        <thead><tr>
          <th v-for="c in cols" :key="c.key" :style="{ width: c.width, textAlign: c.align || 'left' }" :class="{ sortable: c.sortable, on: sortKey === c.key }" @click="sort(c)">
            {{ c.label }}<i v-if="c.sortable" class="fa-solid" :class="sortKey === c.key ? (sortDir === 1 ? 'fa-arrow-up' : 'fa-arrow-down') : 'fa-arrows-up-down'"></i>
          </th>
        </tr></thead>
        <tbody v-if="loading">
          <tr v-for="i in 6" :key="i" class="sk"><td v-for="c in cols" :key="c.key"><span class="sk-bar"></span></td></tr>
        </tbody>
        <tbody v-else-if="!rows.length">
          <tr><td :colspan="cols.length" class="empty"><i :class="emptyIcon"></i><span>{{ empty }}</span><slot name="empty-action" /></td></tr>
        </tbody>
        <tbody v-else>
          <tr v-for="r in view" :key="r[rowKey]" :class="{ click: clickable }" @click="clickable && emit('row', r)">
            <td v-for="c in cols" :key="c.key" :style="{ textAlign: c.align || 'left' }">
              <slot :name="c.key" :row="r" :value="r[c.key]">{{ r[c.key] ?? '—' }}</slot>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <footer v-if="!loading && rows.length > pageSize" class="dt-foot">
      <span>{{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, rows.length) }} of {{ rows.length }}</span>
      <div class="pager">
        <button :disabled="page <= 1" @click="page--"><i class="fa-solid fa-chevron-left"></i></button>
        <span>{{ page }} / {{ pages }}</span>
        <button :disabled="page >= pages" @click="page++"><i class="fa-solid fa-chevron-right"></i></button>
      </div>
    </footer>
  </div>
</template>
<style scoped>
.dt { background:#fff; border:1px solid var(--nis-line); border-radius:var(--nis-r-lg); box-shadow:var(--nis-shadow-sm); overflow:hidden; }
.dt-scroll { overflow:auto; }
table { width:100%; border-collapse:separate; border-spacing:0; font-size:14px; }
th { position:sticky; top:0; background:var(--nis-surface-2); color:var(--nis-muted); font-size:11.5px; font-weight:700; letter-spacing:.6px; text-transform:uppercase; padding:11px 16px; border-bottom:1px solid var(--nis-line); white-space:nowrap; user-select:none; }
th.sortable { cursor:pointer; } th.sortable i { margin-left:6px; font-size:10px; opacity:.4; } th.on i { opacity:1; color:var(--nis-brand); }
td { padding:13px 16px; border-bottom:1px solid var(--nis-line); color:var(--nis-ink); vertical-align:middle; }
.dense td { padding:9px 14px; }
tbody tr:last-child td { border-bottom:0; }
tr.click { cursor:pointer; } tr.click:hover td { background:#f8f9fc; }
.empty { text-align:center; padding:48px 16px !important; color:var(--nis-muted); }
.empty i { display:block; font-size:28px; margin-bottom:10px; color:#c3cad8; } .empty span { display:block; margin-bottom:10px; }
.sk-bar { display:block; height:12px; border-radius:6px; background:linear-gradient(90deg,#eef1f6 25%,#f7f8fb 50%,#eef1f6 75%); background-size:200% 100%; animation:sh 1.2s infinite; }
@keyframes sh { to { background-position:-200% 0 } }
.dt-foot { display:flex; justify-content:space-between; align-items:center; padding:10px 16px; font-size:13px; color:var(--nis-muted); border-top:1px solid var(--nis-line); background:var(--nis-surface-2); }
.pager { display:flex; align-items:center; gap:10px; }
.pager button { width:30px; height:30px; border-radius:8px; border:1px solid var(--nis-line-2); background:#fff; color:var(--nis-ink-2); cursor:pointer; } .pager button:disabled { opacity:.4; cursor:default; }
</style>
