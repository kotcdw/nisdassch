<script setup lang="ts">
defineProps<{ steps: { label: string; short?: string; hint?: string }[]; current: number; done?: number[] }>()
const emit = defineEmits<{ (e: 'go', i: number): void }>()
</script>

<template>
  <ol class="st" :style="{ '--n': steps.length }">
    <li v-for="(s, i) in steps" :key="s.label"
        :class="{ active: i === current, done: (done || []).includes(i) || i < current }">
      <button type="button" class="st-btn" :disabled="i > current && !(done || []).includes(i)" @click="emit('go', i)">
        <span class="st-n">
          <svg v-if="(done || []).includes(i) || i < current" viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
          <template v-else>{{ i + 1 }}</template>
        </span>
        <span class="st-t"><b class="full">{{ s.label }}</b><b class="short">{{ s.short || s.label }}</b><small v-if="s.hint">{{ s.hint }}</small></span>
      </button>
      <span v-if="i < steps.length - 1" class="st-line" aria-hidden="true"></span>
    </li>
  </ol>
</template>

<style scoped>
.st { display:flex; flex-direction:column; gap:0; }
.st li { position:relative; display:flex; flex-direction:column; }
.st-btn { display:flex; align-items:center; gap:12px; text-align:left; background:none; border:0; padding:4px 0; cursor:pointer; color:inherit; }
.st-btn:disabled { cursor:default; }
.st-n { width:30px; height:30px; border-radius:50%; display:grid; place-items:center; font-size:13px; font-weight:800; flex-shrink:0; border:1.5px solid rgba(255,255,255,.4); background:rgba(255,255,255,.12); color:#fff; transition:all .2s; }
.st-t { display:flex; flex-direction:column; line-height:1.2; }
.st-t b { font-size:14px; color:rgba(255,255,255,.82); } .st-t .short { display:none; } .st-t small { font-size:12px; color:rgba(255,255,255,.6); margin-top:2px; }
.st-line { width:2px; height:22px; margin-left:14px; background:rgba(255,255,255,.22); border-radius:2px; }
li.active .st-n { background:#fff; color:var(--nis-navy); border-color:#fff; box-shadow:0 0 0 5px rgba(255,255,255,.14); }
li.active .st-t b { color:#fff; font-size:15px; }
li.done .st-n { background:var(--nis-green); border-color:var(--nis-green); }
li.done .st-line { background:var(--nis-green); }

/* horizontal variant on narrow screens */
@media (max-width: 960px) {
  .st { flex-direction:row; align-items:flex-start; }
  .st li { flex:1; flex-direction:row; align-items:center; }
  .st-btn { flex-direction:column; gap:6px; align-items:center; text-align:center; flex:0 0 auto; }
  .st-t small { display:none; } .st-t .full { display:none; } .st-t .short { display:block; font-size:12.5px; }
  .st-line { height:2px; width:auto; flex:1; margin:0 6px 20px; }
}
</style>
