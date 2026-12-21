<script setup lang="ts">
import { RouterLink } from 'vue-router'
defineProps<{ back?: string; backLabel?: string }>()
</script>

<template>
  <header class="ph">
    <div class="ph-in">
      <RouterLink to="/" class="ph-brand">
        <img src="/img/app-logo.png" alt="" />
        <span><b>NISDAS</b><small>Naylor International S.D.A School</small></span>
      </RouterLink>
      <nav class="ph-actions">
        <slot />
        <RouterLink to="/login" class="ph-btn ghost">Sign in</RouterLink>
        <RouterLink :to="back || '/'" class="ph-btn solid">
          <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M19 12H5M12 19l-7-7 7-7"/></svg>
          {{ backLabel || 'Home' }}
        </RouterLink>
      </nav>
    </div>
  </header>
</template>

<style scoped>
.ph { background:rgba(18,31,92,.97); color:#fff; height:70px; position:sticky; top:0; z-index:20; backdrop-filter:blur(8px); box-shadow:0 6px 20px rgba(18,31,92,.25); flex-shrink:0; }
.ph-in { height:100%; padding:0 32px; display:flex; align-items:center; justify-content:space-between; }
.ph-brand { display:flex; align-items:center; gap:12px; color:#fff; text-decoration:none; }
.ph-brand img { width:40px; height:40px; border-radius:50%; box-shadow:0 0 0 2px rgba(255,255,255,.14); }
.ph-brand span { display:flex; flex-direction:column; line-height:1.1; }
.ph-brand b { font-family:var(--nis-font-display); font-weight:800; font-size:20px; }
.ph-brand small { font-size:10px; font-weight:700; letter-spacing:1.4px; text-transform:uppercase; color:rgba(255,255,255,.7); margin-top:3px; }
.ph-actions { display:flex; gap:10px; align-items:center; }
.ph-btn { display:inline-flex; align-items:center; gap:7px; height:36px; padding:0 14px; border-radius:9px; font-size:13.5px; font-weight:700; text-decoration:none; transition:background .15s; }
.ph-btn.ghost { color:#fff; border:1.5px solid rgba(255,255,255,.38); } .ph-btn.ghost:hover { background:rgba(255,255,255,.1); }
.ph-btn.solid { background:#fff; color:var(--nis-navy); } .ph-btn.solid:hover { background:#eef2f9; }
@media (max-width:640px) { .ph-in { padding:0 16px; } .ph-brand small { display:none; } }
</style>
