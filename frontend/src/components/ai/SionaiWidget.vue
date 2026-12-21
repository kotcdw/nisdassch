<script setup lang="ts">
import { onMounted, ref, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAiStore } from '@/stores/ai'
import { useAuthStore } from '@/stores/auth'
import ChatThread from './ChatThread.vue'
import SionaiAvatar from './SionaiAvatar.vue'

const ai = useAiStore()
const auth = useAuthStore()
// Only for accounts given SIONAI (staff) or the family portal: the access grid decides.
const allowed = computed(() => auth.can('ai', 'portal'))
const route = useRoute()
const router = useRouter()
const teaser = ref(false)

// Hide on the full assistant page — it already is the assistant.
const hidden = computed(() => route.name === 'ai' || !allowed.value)

onMounted(() => {
  if (!allowed.value) return
  ai.init()
  // Friendly teaser once per session
  if (!sessionStorage.getItem('sionai-teased')) {
    setTimeout(() => { teaser.value = true; sessionStorage.setItem('sionai-teased', '1') }, 1500)
    setTimeout(() => (teaser.value = false), 9000)
  }
})
function toggle() { ai.widgetOpen = !ai.widgetOpen; teaser.value = false }
function openFull() { ai.widgetOpen = false; router.push({ name: 'ai' }) }
</script>

<template>
  <div v-if="!hidden" class="sionai">
    <!-- Panel -->
    <Transition name="pop">
      <div v-if="ai.widgetOpen" class="panel">
        <div class="panel-head">
          <SionaiAvatar :size="30" />
          <div class="ph-text">
            <div class="ph-title">SIONAI <span class="online"></span></div>
            <div class="ph-sub">{{ ai.staff ? 'App help · live data · curriculum' : 'Homework · study tips · curriculum' }}</div>
          </div>
          <button class="ph-btn" title="Open full assistant" @click="openFull">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 3h6v6M10 14 21 3M21 14v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5"/></svg>
          </button>
          <button class="ph-btn" title="Close" @click="toggle">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg>
          </button>
        </div>
        <ChatThread compact :empty-prompts="ai.groups.slice(0, 2).flatMap(g => g.prompts.slice(0, 2))" />
      </div>
    </Transition>

    <!-- Teaser bubble -->
    <Transition name="pop">
      <button v-if="teaser && !ai.widgetOpen" class="teaser" @click="toggle">
        <div class="t-title">SIONAI · AI Study Bot ✨</div>
        <div class="t-body">Hi! Need help with homework, study tips or NISDAS? Click me — let's learn together!</div>
      </button>
    </Transition>

    <!-- Launcher -->
    <button class="fab" :class="{ open: ai.widgetOpen }" @click="toggle" aria-label="Open SIONAI">
      <span class="ring"></span>
      <SionaiAvatar :size="56" />
      <span class="badge">AI</span>
    </button>
  </div>
</template>

<style scoped>
.sionai { position:fixed; right:22px; bottom:22px; z-index:60; display:flex; flex-direction:column; align-items:flex-end; gap:12px; font-family:'Times New Roman', Times, serif; }

.fab { position:relative; width:64px; height:64px; border-radius:50%; display:grid; place-items:center; background:#fff; box-shadow:0 10px 28px rgba(16,24,40,.18), 0 2px 6px rgba(16,24,40,.08); transition:transform .15s, box-shadow .15s; }
.fab:hover { transform:translateY(-2px); box-shadow:0 14px 34px rgba(18,31,92,.25); }
.fab.open { transform:scale(.94); }
.ring { position:absolute; inset:-4px; border-radius:50%; border:2px solid rgba(35,64,176,.35); animation:pulse 2.4s infinite; }
@keyframes pulse { 0%{transform:scale(.92);opacity:.9} 70%{transform:scale(1.18);opacity:0} 100%{opacity:0} }
.badge { position:absolute; top:-2px; right:-2px; background:#f0782a; color:#fff; font-size:10px; font-weight:800; padding:2px 6px; border-radius:999px; border:2px solid #fff; letter-spacing:.3px; }

.teaser { max-width:270px; text-align:left; background:#fff; border:1px solid #e3e7ee; border-radius:14px; padding:12px 14px; box-shadow:0 10px 28px rgba(16,24,40,.14); }
.t-title { font-size:13px; font-weight:800; color:#2340b0; }
.t-body { font-size:12.5px; color:#3a4459; margin-top:3px; line-height:1.45; }

.panel { width:380px; height:min(560px, calc(100vh - 120px)); background:#fff; border:1px solid #e3e7ee; border-radius:18px; box-shadow:0 18px 48px rgba(16,24,40,.22); display:flex; flex-direction:column; overflow:hidden; }
.panel-head { display:flex; align-items:center; gap:10px; padding:10px 12px; background:linear-gradient(135deg,#1b2f86,#121f5c); color:#fff; }
.ph-text { flex:1; min-width:0; }
.ph-title { font-weight:800; font-size:14px; display:flex; align-items:center; gap:6px; }
.online { width:7px; height:7px; border-radius:50%; background:#22c55e; box-shadow:0 0 0 2px rgba(34,197,94,.3); }
.ph-sub { font-size:11px; color:rgba(255,255,255,.75); }
.ph-btn { width:30px; height:30px; border-radius:8px; display:grid; place-items:center; color:#fff; background:rgba(255,255,255,.1); }
.ph-btn:hover { background:rgba(255,255,255,.2); }
.panel :deep(.thread) { flex:1; min-height:0; }

.pop-enter-active, .pop-leave-active { transition: opacity .16s, transform .16s; }
.pop-enter-from, .pop-leave-to { opacity:0; transform:translateY(8px) scale(.98); }

@media (max-width: 480px) { .panel { width:calc(100vw - 32px); } .sionai { right:16px; bottom:16px; } }
</style>
