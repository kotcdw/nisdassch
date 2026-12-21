<script setup lang="ts">
import { useToast } from '@/lib/toast'
const { items, dismiss } = useToast()
</script>
<template>
  <Teleport to="body">
    <div class="toasts">
      <TransitionGroup name="t">
        <div v-for="t in items" :key="t.id" class="toast" :class="t.type" @click="dismiss(t.id)">
          <i class="fa-solid" :class="t.type === 'error' ? 'fa-circle-exclamation' : t.type === 'success' ? 'fa-circle-check' : 'fa-circle-info'"></i>
          <span>{{ t.text }}</span>
        </div>
      </TransitionGroup>
    </div>
  </Teleport>
</template>
<style scoped>
.toasts { position:fixed; right:20px; bottom:20px; z-index:100; display:flex; flex-direction:column; gap:10px; }
.toast { display:flex; align-items:center; gap:10px; padding:12px 16px; border-radius:12px; background:#121f5c; color:#fff; font-size:14px; box-shadow:0 14px 32px rgba(18,31,92,.3); cursor:pointer; max-width:380px; }
.toast.success { background:#1f7a4d; } .toast.error { background:#b42318; }
.t-enter-active,.t-leave-active{transition:all .25s} .t-enter-from,.t-leave-to{opacity:0; transform:translateY(10px)}
</style>
