<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'

/**
 * One "Export" button that opens a small menu of formats (Excel, PDF, Word,
 * Print, CSV) instead of a row of separate buttons. The page decides what each
 * format does through the `pick` event.
 */
export type ExportFormat = 'xlsx' | 'pdf' | 'docx' | 'print' | 'csv'
const props = withDefaults(defineProps<{
  formats?: ExportFormat[]
  label?: string
  /** pill: the small rounded toolbar style; btn: a normal ghost button; primary: filled */
  look?: 'pill' | 'btn' | 'primary'
  small?: boolean
  disabled?: boolean
  busy?: boolean
}>(), { formats: () => ['xlsx', 'pdf', 'docx', 'print'], label: 'Export', look: 'pill', small: false, disabled: false, busy: false })
const emit = defineEmits<{ (e: 'pick', format: ExportFormat): void }>()

const ITEMS: Record<ExportFormat, { label: string; hint: string; icon: string; tone: string }> = {
  xlsx: { label: 'Excel', hint: 'Spreadsheet (.xlsx)', icon: 'fa-regular fa-file-excel', tone: 'xl' },
  pdf: { label: 'PDF', hint: 'Download a PDF file', icon: 'fa-regular fa-file-pdf', tone: 'pdf' },
  docx: { label: 'Word', hint: 'Editable document (.docx)', icon: 'fa-regular fa-file-word', tone: 'wd' },
  print: { label: 'Print', hint: 'Open ready to print', icon: 'fa-solid fa-print', tone: 'pr' },
  csv: { label: 'CSV', hint: 'For other software', icon: 'fa-solid fa-file-csv', tone: 'csv' },
}
const items = computed(() => props.formats.map(f => ({ f, ...ITEMS[f] })))

const open = ref(false)
const btn = ref<HTMLButtonElement | null>(null)
const menu = ref<HTMLElement | null>(null)
const pos = ref({ top: 0, left: 0, minWidth: 0 })
const uid = `exp-${Math.random().toString(36).slice(2, 8)}`

function place() {
  const r = btn.value?.getBoundingClientRect(); if (!r) return
  const w = Math.max(210, r.width)
  // line up with the button's left edge; flip to its right edge near the screen edge
  const left = r.left + w <= window.innerWidth - 8 ? r.left : Math.max(8, r.right - w)
  const below = r.bottom + 6
  const h = menu.value?.offsetHeight || 60 * items.value.length
  const top = below + h > window.innerHeight - 8 ? Math.max(8, r.top - 6 - h) : below
  pos.value = { top, left, minWidth: w }
}
async function toggle() {
  if (props.disabled || props.busy) return
  open.value = !open.value
  if (open.value) {
    place(); await nextTick(); place()
    menu.value?.querySelector<HTMLButtonElement>('button')?.focus()
    document.addEventListener('mousedown', onOutside, true)
    window.addEventListener('scroll', close, true); window.addEventListener('resize', close)
  } else close()
}
function close() {
  open.value = false
  document.removeEventListener('mousedown', onOutside, true)
  window.removeEventListener('scroll', close, true); window.removeEventListener('resize', close)
}
function onOutside(e: MouseEvent) {
  const t = e.target as Node
  if (!btn.value?.contains(t) && !menu.value?.contains(t)) close()
}
function choose(f: ExportFormat) { close(); btn.value?.focus(); emit('pick', f) }
function onKey(e: KeyboardEvent) {
  const list = Array.from(menu.value?.querySelectorAll<HTMLButtonElement>('button') || [])
  const i = list.indexOf(document.activeElement as HTMLButtonElement)
  if (e.key === 'Escape') { e.preventDefault(); close(); btn.value?.focus() }
  else if (e.key === 'ArrowDown') { e.preventDefault(); list[(i + 1) % list.length]?.focus() }
  else if (e.key === 'ArrowUp') { e.preventDefault(); list[(i - 1 + list.length) % list.length]?.focus() }
  else if (e.key === 'Tab') close()
}
onBeforeUnmount(close)
</script>

<template>
  <button ref="btn" type="button" class="exp-btn" :class="[look, { sm: small, on: open }]" :disabled="disabled || busy"
    aria-haspopup="menu" :aria-expanded="open" :aria-controls="uid" @click="toggle" @keydown.down.prevent="!open && toggle()">
    <span v-if="busy" class="ui-spin"></span><i v-else class="fa-solid fa-download"></i>
    {{ busy ? 'Preparing…' : label }}
    <i class="fa-solid fa-chevron-down caret"></i>
  </button>
  <Teleport to="body">
    <div v-if="open" :id="uid" ref="menu" class="exp-menu" role="menu"
      :style="{ top: pos.top + 'px', left: pos.left + 'px', minWidth: pos.minWidth + 'px' }" @keydown="onKey">
      <button v-for="it in items" :key="it.f" type="button" role="menuitem" class="exp-item" @click="choose(it.f)">
        <span class="exp-ic" :class="it.tone"><i :class="it.icon"></i></span>
        <span class="exp-tx"><b>{{ it.label }}</b><small>{{ it.hint }}</small></span>
      </button>
    </div>
  </Teleport>
</template>

<style scoped>
.exp-btn { display:inline-flex; align-items:center; gap:8px; font:inherit; font-weight:700; cursor:pointer; white-space:nowrap; transition:border-color .15s, background .15s, box-shadow .15s; }
.exp-btn:disabled { opacity:.55; cursor:not-allowed; }
.exp-btn .caret { font-size:10px; opacity:.7; transition:transform .15s; }
.exp-btn.on .caret { transform:rotate(180deg); }
.exp-btn.pill { height:36px; padding:0 14px; border-radius:999px; border:1.5px solid var(--nis-line-2); background:#fff; color:var(--nis-ink-2); font-size:13px; }
.exp-btn.pill:hover:not(:disabled), .exp-btn.pill.on { border-color:var(--nis-royal); color:var(--nis-navy); }
.exp-btn.btn { height:40px; padding:0 16px; border-radius:12px; border:1.5px solid var(--nis-line-2); background:#fff; color:var(--nis-navy); font-size:14px; }
.exp-btn.btn:hover:not(:disabled), .exp-btn.btn.on { border-color:var(--nis-royal); }
.exp-btn.primary { height:40px; padding:0 16px; border-radius:12px; border:0; background:linear-gradient(135deg, #2340b0, #1b2f86); color:#fff; font-size:14px; box-shadow:0 6px 14px rgba(27,47,134,.25); }
.exp-btn.sm { height:32px; padding:0 12px; font-size:12.5px; }
.exp-btn:focus-visible { outline:2px solid var(--nis-royal); outline-offset:2px; }
</style>

<style>
/* The menu is moved to <body> so cards with overflow:hidden can't cut it off. */
.exp-menu { position:fixed; z-index:1000; padding:6px; background:#fff; border:1px solid var(--nis-line, #e5e7eb); border-radius:14px;
  box-shadow:0 18px 40px rgba(15,23,42,.18), 0 2px 6px rgba(15,23,42,.08); animation:exp-in .12s ease-out; }
@keyframes exp-in { from { opacity:0; transform:translateY(-4px); } to { opacity:1; transform:none; } }
.exp-item { display:flex; align-items:center; gap:12px; width:100%; padding:9px 10px; border:0; border-radius:10px; background:transparent; font:inherit; text-align:left; cursor:pointer; color:var(--nis-ink, #0f172a); }
.exp-item:hover, .exp-item:focus-visible { background:var(--nis-surface-2, #f5f7fb); outline:none; }
.exp-ic { width:32px; height:32px; border-radius:9px; display:grid; place-items:center; flex-shrink:0; font-size:15px; }
.exp-ic.xl { background:#e8f5ee; color:#1d7a46; }
.exp-ic.pdf { background:#fdecec; color:#c62828; }
.exp-ic.wd { background:#e7f0fd; color:#1f5fbf; }
.exp-ic.pr { background:#e9eefc; color:#2340b0; }
.exp-ic.csv { background:#fff4e0; color:#b26a00; }
.exp-tx { display:flex; flex-direction:column; line-height:1.25; }
.exp-tx b { font-size:13.5px; font-weight:700; }
.exp-tx small { font-size:11.5px; color:var(--nis-muted, #64748b); }
</style>
