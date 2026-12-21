<script setup lang="ts">
import { onBeforeUnmount, onMounted, watch } from 'vue'
const props = defineProps<{ open: boolean; title: string; subtitle?: string; wide?: boolean }>()
const emit = defineEmits<{ (e: 'close'): void }>()
function onKey(e: KeyboardEvent) { if (e.key === 'Escape' && props.open) emit('close') }
onMounted(() => window.addEventListener('keydown', onKey)); onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
watch(() => props.open, v => { document.body.style.overflow = v ? 'hidden' : '' })
</script>
<template>
  <Teleport to="body">
    <Transition name="fade"><div v-if="open" class="sp-back" @click="emit('close')"></div></Transition>
    <Transition name="slide">
      <aside v-if="open" class="sp" :class="{ wide }" role="dialog" aria-modal="true">
        <header class="sp-head">
          <div><h2>{{ title }}</h2><p v-if="subtitle">{{ subtitle }}</p></div>
          <button class="sp-x" @click="emit('close')" aria-label="Close"><i class="fa-solid fa-xmark"></i></button>
        </header>
        <div class="sp-body app-scroll"><slot /></div>
        <footer v-if="$slots.footer" class="sp-foot"><slot name="footer" /></footer>
      </aside>
    </Transition>
  </Teleport>
</template>
<style scoped>
.sp-back { position:fixed; inset:0; z-index:70; background:rgba(10,16,40,.45); backdrop-filter:blur(2px); }
.sp { position:fixed; top:0; right:0; bottom:0; z-index:71; width:min(100%, 460px); background:#fff; display:flex; flex-direction:column; box-shadow:-20px 0 60px rgba(10,16,40,.25); border-radius:18px 0 0 18px; }
.sp.wide { width:min(100%, 680px); }
.sp-head { display:flex; justify-content:space-between; align-items:flex-start; padding:22px 24px 16px; border-bottom:1px solid var(--nis-line); }
.sp-head h2 { font-family:var(--nis-font-display); font-size:21px; font-weight:800; color:var(--nis-navy); } .sp-head p { font-size:13px; color:var(--nis-muted); margin-top:2px; }
.sp-x { width:34px; height:34px; border-radius:50%; border:1px solid var(--nis-line); background:var(--nis-bg); color:var(--nis-muted); cursor:pointer; } .sp-x:hover { color:var(--nis-navy); }
.sp-body { flex:1; overflow:auto; padding:20px 24px; }
.sp-foot { padding:14px 24px; border-top:1px solid var(--nis-line); display:flex; justify-content:flex-end; gap:10px; background:var(--nis-surface-2); border-radius:0 0 0 18px; }
.fade-enter-active,.fade-leave-active{transition:opacity .2s} .fade-enter-from,.fade-leave-to{opacity:0}
.slide-enter-active,.slide-leave-active{transition:transform .3s cubic-bezier(.22,.9,.26,1), opacity .3s} .slide-enter-from,.slide-leave-to{transform:translateX(40px); opacity:0}
</style>
