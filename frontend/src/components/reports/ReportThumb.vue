<script setup lang="ts">
/**
 * A stylized miniature of a report's PDF — used as a thumbnail on the Reports page.
 * `kind` picks the layout pattern; `tone` colors the accent strip.
 */
defineProps<{ kind: string; tone: string; title?: string }>()

const PATTERN: Record<string, 'directory' | 'ledger' | 'receipts' | 'checkgrid' | 'summary'> = {
  students: 'directory',
  staff: 'directory',
  waec_candidates: 'directory',
  enquiries: 'directory',
  leave_register: 'directory',
  debtors: 'ledger',
  invoices: 'ledger',
  scholarships: 'ledger',
  payslips: 'ledger',
  income_expense: 'ledger',
  cashbook: 'ledger',
  trial_balance: 'ledger',
  balance_sheet: 'ledger',
  account_ledger: 'ledger',
  journals: 'ledger',
  canteen_summary: 'ledger',
  payments: 'receipts',
  canteen_sales: 'receipts',
  attendance: 'checkgrid',
  homework: 'checkgrid',
  exam_results: 'checkgrid',
  ges_enrolment: 'summary',
  audit_trail: 'directory',
}
function patternFor(k: string) { return PATTERN[k] || 'directory' }
</script>

<template>
  <svg viewBox="0 0 140 196" preserveAspectRatio="xMidYMid meet" class="thumb-svg" :aria-label="title">
    <rect x="0" y="0" width="140" height="196" rx="6" fill="#ffffff" stroke="#e5e7eb" />
    <rect x="0" y="0" width="140" height="4" rx="6" :class="['strip', tone]" />
    <rect x="12" y="12" width="60" height="4" rx="1" fill="#121f5c" />
    <rect x="12" y="19" width="36" height="2.5" rx="1" fill="#94a3b8" />
    <line x1="10" y1="27" x2="130" y2="27" stroke="#e5e7eb" stroke-width="0.6" />

    <g v-if="patternFor(kind) === 'directory'">
      <rect x="10" y="33" width="120" height="6" rx="1" fill="#f1f5f9" />
      <g v-for="n in 12" :key="n">
        <circle :cx="14" :cy="46 + n * 10" r="2.4" fill="#e7ecff" />
        <rect :x="20" :y="44 + n * 10" width="48" height="2.2" rx="0.8" fill="#334155" />
        <rect :x="20" :y="48 + n * 10" width="30" height="1.6" rx="0.8" fill="#94a3b8" />
        <rect :x="92" :y="44 + n * 10" width="36" height="2" rx="0.8" fill="#64748b" />
      </g>
    </g>

    <g v-if="patternFor(kind) === 'ledger'">
      <rect x="10" y="33" width="120" height="6" rx="1" fill="#f1f5f9" />
      <g v-for="n in 11" :key="n">
        <rect :x="12" :y="45 + n * 11" width="18" height="2.2" rx="0.6" fill="#1d7a46" />
        <rect :x="34" :y="45 + n * 11" width="46" height="2.2" rx="0.6" fill="#334155" />
        <rect :x="34" :y="49 + n * 11" width="30" height="1.6" rx="0.6" fill="#94a3b8" />
        <rect :x="100" :y="45 + n * 11" width="28" height="3" rx="0.6" :fill="n % 3 === 0 ? '#b91c1c' : '#1d7a46'" />
      </g>
      <line x1="10" y1="178" x2="130" y2="178" stroke="#121f5c" stroke-width="0.8" />
      <rect x="80" y="181" width="48" height="4" rx="0.8" fill="#121f5c" />
    </g>

    <g v-if="patternFor(kind) === 'receipts'">
      <g v-for="n in 5" :key="n">
        <rect :x="12" :y="33 + n * 26" width="116" height="22" rx="2" fill="#fafbff" stroke="#e5e7eb" stroke-width="0.4" />
        <rect :x="16" :y="37 + n * 26" width="50" height="2.4" rx="0.6" fill="#121f5c" />
        <rect :x="16" :y="42 + n * 26" width="34" height="1.8" rx="0.6" fill="#94a3b8" />
        <rect :x="16" :y="47 + n * 26" width="22" height="3" rx="0.8" fill="#b26a00" />
        <rect :x="42" :y="47 + n * 26" width="24" height="3" rx="0.8" fill="#64748b" />
        <rect :x="88" :y="42 + n * 26" width="36" height="6" rx="0.8" fill="#1d7a46" />
      </g>
    </g>

    <g v-if="patternFor(kind) === 'checkgrid'">
      <rect x="10" y="33" width="120" height="6" rx="1" fill="#f1f5f9" />
      <g v-for="n in 11" :key="n">
        <rect :x="12" :y="44 + n * 11" width="56" height="2.4" rx="0.6" fill="#334155" />
        <template v-for="d in 6" :key="d">
          <rect
            :x="72 + (d - 1) * 10"
            :y="43 + n * 11"
            width="7" height="7" rx="1.2"
            :fill="(n * 7 + d) % 5 === 0 ? '#fdecec' : (n + d) % 3 === 0 ? '#fff4e0' : '#e8f5ee'"
            :stroke="(n * 7 + d) % 5 === 0 ? '#c62828' : (n + d) % 3 === 0 ? '#b26a00' : '#1d7a46'"
            stroke-width="0.4"
          />
        </template>
      </g>
    </g>

    <g v-if="patternFor(kind) === 'summary'">
      <g v-for="(t, i) in 3" :key="i">
        <rect :x="12 + i * 40" y="34" width="36" height="24" rx="2" fill="#f5f7fb" stroke="#e5e7eb" stroke-width="0.4" />
        <rect :x="16 + i * 40" y="38" width="14" height="2" rx="0.6" fill="#94a3b8" />
        <rect :x="16 + i * 40" y="44" width="22" height="6" rx="0.8" :fill="['#121f5c', '#2340b0', '#1d7a46'][i]" />
      </g>
      <g v-for="n in 7" :key="'b' + n">
        <rect :x="12" :y="66 + n * 13" width="40" height="2.2" rx="0.6" fill="#334155" />
        <rect :x="56" :y="65 + n * 13" :width="20 + (n * 7) % 60" height="5" rx="1" fill="#2340b0" />
      </g>
    </g>

    <line x1="10" y1="186" x2="130" y2="186" stroke="#e5e7eb" stroke-width="0.4" />
    <rect x="12" y="189" width="20" height="2" rx="0.6" fill="#94a3b8" />
    <rect x="108" y="189" width="20" height="2" rx="0.6" fill="#94a3b8" />
  </svg>
</template>

<style scoped>
.thumb-svg { width: 100%; height: 100%; display: block; background: #fff; }
.strip.navy { fill: #121f5c; }
.strip.royal { fill: #2340b0; }
.strip.green { fill: #1d7a46; }
.strip.amber { fill: #b26a00; }
</style>
