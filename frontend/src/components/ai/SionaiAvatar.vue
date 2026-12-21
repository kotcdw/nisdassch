<script setup lang="ts">
defineProps<{ size?: number }>()
</script>
<template>
  <!-- Original SIONAI mark: rounded robot head on navy, green "online" dot -->
  <svg :width="size || 40" :height="size || 40" viewBox="0 0 64 64" fill="none" aria-hidden="true">
    <defs>
      <linearGradient id="sionai-g" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#2340b0"/><stop offset="1" stop-color="#121f5c"/>
      </linearGradient>
    </defs>
    <circle cx="32" cy="32" r="32" fill="url(#sionai-g)"/>
    <rect x="17" y="22" width="30" height="24" rx="9" fill="#fff"/>
    <rect x="29" y="14" width="6" height="8" rx="3" fill="#fff"/>
    <circle cx="32" cy="13" r="3" fill="#f0a500"/>
    <circle cx="26" cy="34" r="3.2" fill="#121f5c"/>
    <circle cx="38" cy="34" r="3.2" fill="#121f5c"/>
    <path d="M26 41c2 2.4 10 2.4 12 0" stroke="#121f5c" stroke-width="2.2" stroke-linecap="round"/>
    <rect x="12" y="29" width="4" height="9" rx="2" fill="#fff" opacity=".85"/>
    <rect x="48" y="29" width="4" height="9" rx="2" fill="#fff" opacity=".85"/>
  </svg>
</template>
