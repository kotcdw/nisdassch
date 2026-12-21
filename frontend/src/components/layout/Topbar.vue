<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import HelpMenu from '@/components/app/HelpMenu.vue'
import NotificationBell from '@/components/app/NotificationBell.vue'
import { useCampusStore } from '@/stores/campus'
import { pwa, installApp } from '@/lib/pwa'

const auth = useAuthStore()
const campus = useCampusStore()
const router = useRouter()
const route = useRoute()
const menuOpen = ref(false)

/* Profile menu: opens centred under the avatar, and stays on screen. The
   little arrow always points at the avatar, even when the menu has to be
   nudged in from the edge of the window. */
const MENU_W = 264, EDGE = 12
const avatarBtn = ref<HTMLButtonElement | null>(null)
const menuEl = ref<HTMLElement | null>(null)
const menuPos = ref({ left: 0, top: 0, arrow: MENU_W / 2 })
function place() {
  const b = avatarBtn.value?.getBoundingClientRect(); if (!b) return
  const centre = b.left + b.width / 2
  const left = Math.min(Math.max(centre - MENU_W / 2, EDGE), window.innerWidth - MENU_W - EDGE)
  menuPos.value = { left, top: b.bottom + 10, arrow: Math.min(Math.max(centre - left, 18), MENU_W - 18) }
}
async function toggleMenu() { menuOpen.value = !menuOpen.value; if (menuOpen.value) { place(); await nextTick(); menuEl.value?.querySelector<HTMLElement>('a,button')?.focus() } }
function closeMenu() { menuOpen.value = false }
function onDocDown(e: MouseEvent) {
  if (!menuOpen.value) return
  const t = e.target as Node
  if (menuEl.value?.contains(t) || avatarBtn.value?.contains(t)) return
  closeMenu()
}
function onKey(e: KeyboardEvent) { if (e.key === 'Escape' && menuOpen.value) { closeMenu(); avatarBtn.value?.focus() } }
function onResize() { if (menuOpen.value) place() }
onMounted(() => { document.addEventListener('mousedown', onDocDown); document.addEventListener('keydown', onKey); window.addEventListener('resize', onResize) })
onBeforeUnmount(() => { document.removeEventListener('mousedown', onDocDown); document.removeEventListener('keydown', onKey); window.removeEventListener('resize', onResize) })
watch(() => route.fullPath, closeMenu)
const isFamily = computed(() => ['parent', 'student'].includes(auth.user?.role || ''))
onMounted(() => { if (!isFamily.value) campus.load() })
function reload() { window.location.reload() }
function setCampus(e: Event) { campus.set((e.target as HTMLSelectElement).value) }

async function doLogout() {
  await auth.logout()
  router.push({ name: 'public_home' })
}
</script>

<template>
  <header class="h-16 bg-white border-b border-slate-200 flex items-center justify-between px-6 flex-shrink-0">
    <RouterLink to="/profile" class="text-sm text-slate-500 hover:opacity-80">
      <span class="text-[10px] font-bold tracking-widest text-slate-400 uppercase">{{ (auth.user as any)?.role_label || auth.user?.role || '' }}</span>
      <div class="font-semibold text-slate-800">{{ auth.user?.full_name }}</div>
    </RouterLink>
    <div class="flex items-center gap-3">
      <div v-if="!isFamily && campus.campuses.length" class="campus-switch">
        <i class="fa-solid fa-building-columns"></i>
        <select :value="campus.campusId" aria-label="Active campus" @change="setCampus">
          <option value="">All campuses</option>
          <option v-for="c in campus.campuses" :key="c.id" :value="String(c.id)">{{ c.name }}</option>
        </select>
      </div>
      <button v-if="pwa.updateReady" class="pwa-btn upd" type="button" @click="reload"><i class="fa-solid fa-rotate"></i> New version: reload</button>
      <button v-else-if="pwa.canInstall && !pwa.installed" class="pwa-btn" type="button" title="Install NISDAS on this device" @click="installApp"><i class="fa-solid fa-download"></i> Install app</button>
      <RouterLink
        v-if="auth.recoveryLow || auth.recoveryNone"
        to="/profile?tab=security"
        class="rc-badge"
        :class="{ none: auth.recoveryNone }"
        :title="auth.recoveryNone ? 'No 2FA recovery codes left — regenerate now' : '2FA recovery codes are running low — regenerate soon'"
      >
        <i class="fa-solid fa-life-ring"></i>
        <span v-if="auth.recoveryNone">0 recovery codes</span>
        <span v-else>{{ auth.totp.recovery_codes_left }} recovery {{ auth.totp.recovery_codes_left === 1 ? 'code' : 'codes' }} left</span>
      </RouterLink>
      <NotificationBell />
      <HelpMenu />
    <div class="relative">
      <button ref="avatarBtn" type="button" @click="toggleMenu" aria-haspopup="menu" :aria-expanded="menuOpen" title="Your account"
        class="h-10 w-10 rounded-full bg-brand-600 text-white font-semibold grid place-items-center hover:bg-brand-700">
        {{ auth.initials }}
      </button>
      <Teleport to="body">
        <Transition name="pm">
          <div v-if="menuOpen" ref="menuEl" class="pm" role="menu" :style="{ left: menuPos.left + 'px', top: menuPos.top + 'px', width: MENU_W + 'px' }">
            <span class="pm-arrow" :style="{ left: menuPos.arrow + 'px' }"></span>
            <div class="pm-head">
              <span class="pm-av">{{ auth.initials }}</span>
              <div class="pm-name">{{ auth.user?.full_name }}</div>
              <div class="pm-mail">{{ auth.user?.email }}</div>
              <div v-if="(auth.user as any)?.role_label" class="pm-role">{{ (auth.user as any).role_label }}</div>
            </div>
            <RouterLink to="/profile" role="menuitem" class="pm-item" @click="closeMenu"><i class="fa-solid fa-id-card"></i> My profile</RouterLink>
            <RouterLink v-if="auth.can('users')" to="/profile" role="menuitem" class="pm-item" @click="closeMenu"><i class="fa-solid fa-users-gear"></i> Users &amp; roles</RouterLink>
            <RouterLink v-if="auth.can('settings')" to="/settings" role="menuitem" class="pm-item" @click="closeMenu"><i class="fa-solid fa-school"></i> School settings</RouterLink>
            <RouterLink to="/help" role="menuitem" class="pm-item" @click="closeMenu"><i class="fa-regular fa-circle-question"></i> Help &amp; guides</RouterLink>
            <div class="pm-sep"></div>
            <button type="button" role="menuitem" class="pm-item out" @click="doLogout"><i class="fa-solid fa-right-from-bracket"></i> Sign out</button>
          </div>
        </Transition>
      </Teleport>
    </div>
    </div>
  </header>
</template>

<style scoped>
.pwa-btn { display:inline-flex; align-items:center; gap:6px; height:38px; padding:0 12px; border-radius:11px; border:1px solid var(--nis-line, #e2e8f0); background:#fff; font:inherit; font-size:12.5px; font-weight:700; color:var(--nis-brand, #1b2f86); cursor:pointer; }
.pwa-btn.upd { background:#fffbeb; border-color:#fcd34d; color:#92400e; }
@media (max-width: 640px) { .pwa-btn { padding:0 10px; } }
.campus-switch { display: flex; align-items: center; gap: 7px; height: 38px; padding: 0 10px; border-radius: 11px; border: 1px solid var(--nis-line); background: #fff; color: var(--nis-muted); }
.campus-switch i { font-size: 12px; }
.campus-switch select { border: 0; outline: 0; background: transparent; font: inherit; font-size: 12.5px; font-weight: 700; color: var(--nis-navy); max-width: 180px; cursor: pointer; }

.rc-badge { display: inline-flex; align-items: center; gap: 6px; height: 34px; padding: 0 12px; border-radius: 8px; background: #fff8e6; color: #b26a00; border: 1px solid #fde8b0; font-size: 12.5px; font-weight: 700; text-decoration: none; letter-spacing: .2px; transition: background .15s, border-color .15s; white-space: nowrap; }
.rc-badge:hover { background: #fff3cd; border-color: #f59e0b; }
.rc-badge.none { background: #fdecec; color: #c62828; border-color: #fecaca; }
.rc-badge.none:hover { background: #fcd9d9; border-color: #c62828; }
.rc-badge i { font-size: 13px; }
@media (max-width: 720px) { .rc-badge span { display: none; } .rc-badge { padding: 0 10px; } }
</style>

<style>
/* teleported to <body>, so not scoped */
.pm { position:fixed; z-index:60; background:#fff; border-radius:16px; box-shadow:0 18px 48px rgba(15,23,42,.18), 0 2px 6px rgba(15,23,42,.08); border:1px solid rgba(15,23,42,.06); padding:8px; }
.pm-arrow { position:absolute; top:-7px; width:14px; height:14px; margin-left:-7px; background:#fff; transform:rotate(45deg); border-left:1px solid rgba(15,23,42,.06); border-top:1px solid rgba(15,23,42,.06); }
.pm-head { text-align:center; padding:14px 10px 12px; border-bottom:1px solid #eef1f6; margin-bottom:6px; }
.pm-av { display:inline-grid; place-items:center; width:48px; height:48px; border-radius:50%; background:var(--nis-brand, #1b2f86); color:#fff; font-weight:700; font-size:16px; margin-bottom:8px; }
.pm-name { font-weight:700; color:#0f172a; font-size:14.5px; }
.pm-mail { font-size:12px; color:#64748b; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.pm-role { display:inline-block; margin-top:6px; font-size:10.5px; font-weight:700; letter-spacing:.6px; text-transform:uppercase; color:var(--nis-brand, #1b2f86); background:var(--nis-brand-soft, #eef2ff); border-radius:999px; padding:2px 9px; }
.pm-item { display:flex; align-items:center; justify-content:center; gap:10px; width:100%; padding:9px 12px; border-radius:10px; font-size:13.5px; color:#334155; background:transparent; border:0; cursor:pointer; text-decoration:none; font:inherit; font-size:13.5px; }
.pm-item i { width:16px; text-align:center; color:#64748b; }
.pm-item:hover, .pm-item:focus-visible { background:#f1f5f9; outline:none; }
.pm-item.out { color:#dc2626; } .pm-item.out i { color:#dc2626; } .pm-item.out:hover { background:#fef2f2; }
.pm-sep { height:1px; background:#eef1f6; margin:6px 4px; }
.pm-enter-active, .pm-leave-active { transition:opacity .12s ease, transform .12s ease; }
.pm-enter-from, .pm-leave-to { opacity:0; transform:translateY(-4px); }
</style>
