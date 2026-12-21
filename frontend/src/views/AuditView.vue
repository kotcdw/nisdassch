<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '@/lib/api'
import { rows, fmtDateTime } from '@/lib/format'
import { errMsg } from '@/lib/toast'
import PageHeader from '@/components/app/PageHeader.vue'
import Toolbar from '@/components/app/Toolbar.vue'
import DataTable from '@/components/app/DataTable.vue'
import SidePanel from '@/components/app/SidePanel.vue'

const items = ref<any[]>([])
const loading = ref(true)
const loadError = ref('')
const q = ref('')
const selected = ref<any>(null)
const panel = ref(false)

async function load() {
  loading.value = true; loadError.value = ''
  try {
    const { data } = await api.get('/audit/')
    items.value = rows(data)
  } catch (e: any) {
    loadError.value = e?.response?.status === 403
      ? 'The audit trail is only available to school administrators.'
      : errMsg(e, 'Could not load the audit trail.')
  } finally { loading.value = false }
}
onMounted(load)

const cols = [
  { key: 'created_at', label: 'When', width: '150px', sortable: true },
  { key: 'actor', label: 'Who', width: '170px', sortable: true },
  { key: 'action', label: 'Action', width: '170px' },
  { key: 'summary', label: 'What happened' },
]
const filtered = computed(() => {
  const s = q.value.toLowerCase().trim()
  if (!s) return items.value
  return items.value.filter(r =>
    [r.actor, r.actor_email, r.action, r.entity, r.object_id, r.summary].some(v => String(v || '').toLowerCase().includes(s)))
})
const actionTone = (a: string) => a.includes('failed') ? 'ui-badge-amber' : a.includes('callback') ? 'ui-badge-green' : a.includes('payment') || a.includes('momo') ? 'ui-badge-green' : a.includes('bulk') ? 'ui-badge-navy' : 'ui-badge-navy'
const actionLabel = (a: string) => a.replace(/\./g, ' · ')
function open(row: any) { selected.value = row; panel.value = true }
</script>

<template>
  <div>
    <PageHeader eyebrow="Administration" title="Audit trail">
      <button class="ui-btn ui-btn-ghost" :disabled="loading" @click="load"><i class="fa-solid fa-rotate" :class="{ 'fa-spin': loading }"></i> Refresh</button>
    </PageHeader>

    <div v-if="loadError" class="ui-alert ui-alert-danger">{{ loadError }}</div>
    <template v-else>
      <Toolbar v-model="q" placeholder="Search actor, action or summary…">
        <span class="spacer"></span><span class="count">{{ filtered.length }} of {{ items.length }} events</span>
      </Toolbar>
      <DataTable :cols="cols" :rows="filtered" :loading="loading" clickable empty="No audit events recorded yet." @row="open">
        <template #created_at="{ value }">{{ fmtDateTime(value) }}</template>
        <template #actor="{ row }"><span class="actor">{{ row.actor || 'System' }}</span></template>
        <template #action="{ value }"><span class="ui-badge" :class="actionTone(value)">{{ actionLabel(value) }}</span></template>
        <template #summary="{ row }"><span class="sum">{{ row.summary }}</span><span v-if="row.entity" class="ent">{{ row.entity }}<template v-if="row.object_id"> #{{ row.object_id }}</template></span></template>
      </DataTable>
    </template>

    <SidePanel :open="panel" title="Audit entry" :subtitle="selected ? fmtDateTime(selected.created_at) : ''" @close="panel = false">
      <template v-if="selected">
        <dl class="ui-kv">
          <dt>Actor</dt><dd>{{ selected.actor || 'System' }}<span v-if="selected.actor_email" class="sub"> · {{ selected.actor_email }}</span></dd>
          <dt>Action</dt><dd><span class="ui-badge" :class="actionTone(selected.action)">{{ actionLabel(selected.action) }}</span></dd>
          <dt>Entity</dt><dd>{{ selected.entity || '—' }}<template v-if="selected.object_id"> #{{ selected.object_id }}</template></dd>
          <dt>When</dt><dd>{{ fmtDateTime(selected.created_at) }}</dd>
        </dl>
        <h2 class="sec">Summary</h2><p class="para">{{ selected.summary }}</p>
        <h2 class="sec">Details</h2>
        <pre class="json">{{ JSON.stringify(selected.details || {}, null, 2) }}</pre>
      </template>
    </SidePanel>
  </div>
</template>

<style scoped>
.actor { font-weight: 650; color: var(--nis-navy); }
.sum { display: block; font-size: 13.5px; color: var(--nis-ink); }
.ent { display: inline-block; margin-top: 2px; font-size: 11.5px; color: var(--nis-muted); text-transform: uppercase; letter-spacing: .4px; }
.sub { color: var(--nis-muted); font-weight: 500; font-size: 12px; }
.sec { font-size: 11.5px; font-weight: 800; letter-spacing: 1px; text-transform: uppercase; color: var(--nis-muted); margin: 20px 0 8px; }
.para { font-size: 14px; color: var(--nis-ink); line-height: 1.55; }
.json { background: var(--nis-surface-2); border: 1px solid var(--nis-line); border-radius: 10px; padding: 12px; font-family: var(--nis-font-mono); font-size: 12px; color: var(--nis-ink-2); overflow: auto; }
</style>
