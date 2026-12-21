<script setup lang="ts">
import { useRoute } from 'vue-router'
import Sidebar from './Sidebar.vue'
import Topbar from './Topbar.vue'
import SionaiWidget from '@/components/ai/SionaiWidget.vue'
import Toast from '@/components/app/Toast.vue'
import TourOverlay from '@/components/app/TourOverlay.vue'
import ConsentGate from '@/components/app/ConsentGate.vue'
import FirstLoginBanner from '@/components/app/FirstLoginBanner.vue'
import { useCampusStore } from '@/stores/campus'

const route = useRoute()
const campus = useCampusStore()
</script>

<template>
  <div class="h-screen flex bg-slate-100 overflow-hidden">
    <Sidebar />
    <main class="flex-1 min-w-0 flex flex-col h-screen overflow-hidden">
      <FirstLoginBanner />
      <Topbar />
      <!-- Route pages decide their own scrolling: pages with meta.noScroll fill the viewport exactly -->
      <div :class="route.meta?.noScroll ? 'flex-1 overflow-hidden' : 'app-scroll flex-1 overflow-auto'">
        <div :class="route.meta?.noScroll
          ? 'h-full px-4 sm:px-6 lg:px-8 py-6'
          : 'max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8'">
          <RouterView v-slot="{ Component }">
            <Transition name="fade" mode="out-in">
              <component :is="Component" :key="route.fullPath + '|' + (campus.campusId || 'all')" />
            </Transition>
          </RouterView>
        </div>
      </div>
    </main>
    <SionaiWidget />
    <Toast />
    <TourOverlay />
    <ConsentGate />
  </div>
</template>

<style scoped>
.fade-enter-active, .fade-leave-active { transition: opacity .15s ease; }
.fade-enter-from, .fade-leave-to { opacity: 0; }
</style>
