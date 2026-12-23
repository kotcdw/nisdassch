<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import { useAiStore } from '@/stores/ai'
import { renderMarkdown } from '@/lib/markdown'
import SionaiAvatar from './SionaiAvatar.vue'

const props = defineProps<{ compact?: boolean; emptyPrompts?: string[] }>()
const ai = useAiStore()
const draft = ref('')
const scroller = ref<HTMLElement | null>(null)

function fmt(ts: string) {
  const d = new Date(ts); return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}
async function send(text?: string) {
  const t = (text ?? draft.value).trim(); if (!t) return
  draft.value = ''
  await ai.send(t)
}
function onKey(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() }
}
watch(() => [ai.messages.length, ai.sending], async () => {
  await nextTick(); if (scroller.value) scroller.value.scrollTop = scroller.value.scrollHeight
})
// The backend appends a plain-text '**Sources**' block for printers / older clients;
// here we hide it because we render structured badges instead.
function stripFooter(s: string): string {
  if (!s) return ''
  const idx = s.indexOf('\n\n**Sources**')
  return idx >= 0 ? s.slice(0, idx) : s
}
defineExpose({ send })
</script>

<template>
  <div class="thread" :class="{ compact }">
    <div ref="scroller" class="msgs app-scroll">
      <!-- Empty state -->
      <div v-if="!ai.messages.length" class="empty">
        <SionaiAvatar :size="compact ? 44 : 56" />
        <div class="empty-title">Hi! I'm SIONAI</div>
        <div class="empty-sub">Ask about homework, study tips, the GES curriculum{{ ai.staff ? ', live school numbers or how to use NISDAS' : '' }}.</div>
        <div v-if="emptyPrompts?.length" class="chips">
          <button v-for="p in emptyPrompts" :key="p" class="chip" @click="send(p)">{{ p }}</button>
        </div>
      </div>

      <!-- Messages -->
      <div v-for="m in ai.messages" :key="m.id" class="row" :class="m.role">
        <SionaiAvatar v-if="m.role === 'assistant'" :size="compact ? 26 : 30" class="av" />
        <div class="bubble-wrap">
          <div class="bubble md" v-if="m.role === 'assistant'" v-html="renderMarkdown(stripFooter(m.content))"></div>
          <div class="bubble" v-else>{{ m.content }}</div>

          <!-- Citations: small source badges under the reply -->
          <div v-if="m.role === 'assistant' && m.citations && m.citations.length" class="cites">
            <a v-for="c in m.citations" :key="c.n" :href="c.url" target="_blank" rel="noopener"
               class="cite-badge" :title="c.title">
              <span class="cite-n">{{ c.n }}</span>
              <span class="cite-src">{{ c.source }}</span>
            </a>
          </div>

          <div class="meta">
            {{ m.role === 'assistant' ? 'SIONAI' : 'You' }}
            <span v-if="m.provider" class="prov">· {{ m.provider }}</span>
            · {{ fmt(m.created_at) }}
          </div>
        </div>
      </div>

      <!-- Typing -->
      <div v-if="ai.sending" class="row assistant">
        <SionaiAvatar :size="compact ? 26 : 30" class="av" />
        <div class="bubble typing"><span></span><span></span><span></span></div>
      </div>
    </div>

    <!-- Composer -->
    <form class="composer" @submit.prevent="send()">
      <textarea v-model="draft" rows="1" @keydown="onKey"
        :placeholder="compact ? 'Ask SIONAI…' : 'Ask SIONAI anything — homework, study tips, NISDAS, curriculum…'"></textarea>
      <button type="submit" class="send" :disabled="!draft.trim() || ai.sending" aria-label="Send">
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 2 11 13M22 2l-7 20-4-9-9-4z"/></svg>
      </button>
    </form>
  </div>
</template>

<style scoped>
.thread { display:flex; flex-direction:column; height:100%; min-height:0; }
.msgs { flex:1; min-height:0; overflow-y:auto; padding:18px 18px 6px; display:flex; flex-direction:column; gap:14px; }
.compact .msgs { padding:14px 12px 4px; gap:10px; }

.empty { margin:auto; text-align:center; max-width:420px; padding:24px 8px; }
.empty-title { margin-top:12px; font-size:18px; font-weight:800; color:#121f5c; }
.empty-sub { margin-top:4px; font-size:13.5px; color:#5b6478; line-height:1.5; }
.chips { margin-top:14px; display:flex; flex-wrap:wrap; gap:8px; justify-content:center; }
.chip { font-size:12.5px; padding:6px 11px; border-radius:999px; background:#eaeefb; color:#1b2f86; border:1px solid #d6dcf5; }
.chip:hover { background:#dfe5fb; }

.row { display:flex; gap:10px; align-items:flex-end; max-width:86%; }
.row.user { align-self:flex-end; flex-direction:row-reverse; }
.row.assistant { align-self:flex-start; }
.av { flex-shrink:0; margin-bottom:18px; }
.bubble-wrap { display:flex; flex-direction:column; min-width:0; }
.row.user .bubble-wrap { align-items:flex-end; }
.bubble { padding:11px 14px; border-radius:16px; font-size:14px; line-height:1.55; word-break:break-word; }
.row.assistant .bubble { background:#eef2ff; color:#1a2233; border-bottom-left-radius:6px; border:1px solid #e3e7ee; }
.row.user .bubble { background:#121f5c; color:#fff; border-bottom-right-radius:6px; white-space:pre-wrap; }
.meta { font-size:10.5px; color:#8d99bd; margin:4px 6px 0; }

.typing { display:flex; gap:5px; align-items:center; padding:12px 14px; }
.typing span { width:7px; height:7px; border-radius:50%; background:#2340b0; opacity:.35; animation:blink 1.2s infinite; }
.typing span:nth-child(2){ animation-delay:.2s } .typing span:nth-child(3){ animation-delay:.4s }
@keyframes blink { 0%,80%,100%{opacity:.25; transform:translateY(0)} 40%{opacity:1; transform:translateY(-3px)} }

.composer { display:flex; gap:8px; padding:10px 12px 12px; border-top:1px solid #e3e7ee; background:#fff; }
.composer textarea { flex:1; resize:none; max-height:120px; border:1px solid #cfd6e1; border-radius:12px; padding:10px 12px; font:inherit; font-size:14px; outline:none; }
.composer textarea:focus { border-color:#2340b0; box-shadow:0 0 0 3px rgba(27,47,134,.15); }
.send { width:42px; height:42px; border-radius:12px; background:#2340b0; color:#fff; display:grid; place-items:center; transition:background .12s; }
.send:hover { background:#1b2f86; } .send:disabled { background:#cfd6e1; }

/* Markdown inside bubbles */
.md :deep(p) { margin:0 0 6px; } .md :deep(p:last-child){ margin-bottom:0; }
.md :deep(ul), .md :deep(ol) { margin:4px 0 6px 18px; padding:0; }
.md :deep(li) { margin:2px 0; }
.md :deep(ul) { list-style:disc; } .md :deep(ol) { list-style:decimal; }
.md :deep(h3), .md :deep(h4), .md :deep(h5) { margin:6px 0 4px; font-weight:800; color:#121f5c; }
.md :deep(strong) { color:#121f5c; font-weight:700; }
.md :deep(code) { background:#fff; border:1px solid #e3e7ee; border-radius:5px; padding:1px 5px; font-size:12.5px; font-family:ui-monospace,Menlo,Consolas,monospace; }
.md :deep(a) { color:#2340b0; text-decoration:underline; }

/* Citation badges */
.cites { display:flex; flex-wrap:wrap; gap:6px; margin-top:6px; padding:0; }
.cite-badge { display:inline-flex; align-items:center; gap:5px; padding:3px 9px 3px 4px; border-radius:999px; background:#fff; border:1px solid var(--nis-line); text-decoration:none; color:var(--nis-ink-2); font-size:11px; font-weight:600; transition:all .12s; }
.cite-badge:hover { border-color:var(--nis-brand); color:var(--nis-brand); background:var(--nis-brand-soft); }
.cite-n { display:inline-flex; align-items:center; justify-content:center; width:16px; height:16px; border-radius:50%; background:var(--nis-brand); color:#fff; font-size:10px; font-weight:700; }
.cite-src { white-space:nowrap; max-width:180px; overflow:hidden; text-overflow:ellipsis; }

/* Provider tag — tiny grey chip beside the SIONAI label */
.prov { color:var(--nis-ink-3, #94a3b8); font-size:10.5px; font-weight:500; text-transform:lowercase; }
</style>
