<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { resetAll, startTour, tourForRoute } from '@/lib/tour'
import { useToast } from '@/lib/toast'

const route = useRoute(); const router = useRouter(); const toast = useToast()
const open = ref(false)
const here = computed(() => tourForRoute(route.path))
function tourHere() { open.value = false; if (here.value) startTour(here.value) }
function restart() { resetAll(); open.value = false; toast.success('Tours will show again on each page.'); router.push('/home') }
</script>

<template>
  <div class="hm" data-tour="nav.help">
    <button class="hm-btn" :class="{ on: open }" @click="open = !open" title="Help & tours"><i class="fa-regular fa-circle-question"></i><span>Help</span></button>
    <Transition name="pop">
      <div v-if="open" class="hm-menu" @mouseleave="open = false">
        <button :disabled="!here" @click="tourHere"><i class="fa-solid fa-route"></i><span><b>Tour this page</b><small>{{ here ? here.title + ' · ' + here.steps.length + ' steps' : 'No tour for this page' }}</small></span></button>
        <button @click="restart"><i class="fa-solid fa-rotate-left"></i><span><b>Restart all tours</b><small>Show every tour again</small></span></button>
        <a href="https://nisdas.com/" target="_blank" rel="noopener"><i class="fa-solid fa-globe"></i><span><b>School website</b><small>nisdas.com</small></span></a>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.hm { position:relative; }
.hm-btn { display:inline-flex; align-items:center; gap:8px; height:38px; padding:0 14px; border-radius:10px; border:1.5px solid var(--nis-line-2); background:#fff; font:inherit; font-size:13.5px; font-weight:700; color:var(--nis-ink-2); cursor:pointer; } .hm-btn:hover, .hm-btn.on { border-color:var(--nis-royal); color:var(--nis-brand); }
.hm-menu { position:absolute; right:0; top:46px; width:300px; background:#fff; border-radius:14px; box-shadow:0 18px 50px rgba(18,31,92,.22); border:1px solid var(--nis-line); padding:6px; z-index:40; }
.hm-menu > * { display:flex; align-items:center; gap:12px; width:100%; text-align:left; padding:10px 12px; border-radius:10px; border:0; background:transparent; font:inherit; color:var(--nis-ink); cursor:pointer; text-decoration:none; }
.hm-menu > *:hover { background:var(--nis-bg); } .hm-menu > *:disabled { opacity:.5; cursor:default; }
.hm-menu i { width:18px; color:var(--nis-brand); } .hm-menu b { display:block; font-size:13.5px; } .hm-menu small { font-size:12px; color:var(--nis-muted); }
.pop-enter-active,.pop-leave-active { transition:opacity .15s, transform .15s } .pop-enter-from,.pop-leave-to { opacity:0; transform:translateY(-4px) }
</style>
