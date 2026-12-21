<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useAiStore } from '@/stores/ai'
import { useToast, errMsg } from '@/lib/toast'
import PageHeader from '@/components/app/PageHeader.vue'
import ChatThread from '@/components/ai/ChatThread.vue'
import LessonNoteBuilder from '@/components/ai/LessonNoteBuilder.vue'

const auth = useAuthStore()
const ai = useAiStore()
const toast = useToast()
const tab = ref<'chat' | 'lesson'>('chat')
const openGroup = ref<string | null>(null)
const thread = ref<InstanceType<typeof ChatThread> | null>(null)
const isStaff = () => ['superadmin', 'head', 'admin', 'bursar', 'teacher'].includes(auth.user?.role || '')

onMounted(async () => {
  try { await ai.init() } catch (e) { toast.error(errMsg(e, 'Could not load SIONAI right now.')) }
})
function ask(p: string) { tab.value = 'chat'; thread.value?.send(p) }

const icons: Record<string, string> = {
  pulse: 'fa-heart-pulse', book: 'fa-book', bulb: 'fa-lightbulb',
  cap: 'fa-graduation-cap', pencil: 'fa-pen', app: 'fa-table-cells-large',
}
</script>

<template>
  <div class="ai-page">
    <PageHeader eyebrow="SIONAI" title="AI assistant" data-tour="ai.head">
      <div class="seg" data-tour="ai.tabs">
        <button type="button" :class="{ on: tab === 'chat' }" @click="tab = 'chat'"><i class="fa-solid fa-comments"></i> Chat</button>
        <button v-if="isStaff()" type="button" :class="{ on: tab === 'lesson' }" @click="tab = 'lesson'"><i class="fa-solid fa-file-pen"></i> Lesson notes</button>
      </div>
    </PageHeader>

    <div class="body">
      <aside class="rail ui-card app-scroll" data-tour="ai.rail">
        <button class="ui-btn ui-btn-primary new" @click="ai.newChat(); tab = 'chat'"><i class="fa-solid fa-plus"></i> New conversation</button>

        <div class="rail-title">Ask about</div>
        <div v-for="g in ai.groups" :key="g.key" class="cat">
          <button class="cat-head" @click="openGroup = openGroup === g.key ? null : g.key">
            <span class="cat-ico" :style="{ background: g.color + '18', color: g.color }">
              <i class="fa-solid" :class="icons[g.icon] || 'fa-circle'"></i>
            </span>
            <span class="cat-label">{{ g.label }}</span>
            <i class="fa-solid chev" :class="openGroup === g.key ? 'fa-chevron-down' : 'fa-chevron-right'"></i>
          </button>
          <div v-show="openGroup === g.key" class="prompts">
            <button v-for="p in g.prompts" :key="p" class="prompt" @click="ask(p)">{{ p }}</button>
          </div>
        </div>

        <div class="rail-title recent">Recent conversations</div>
        <div v-if="!ai.conversations.length" class="none">No conversations yet</div>
        <div v-for="c in ai.conversations" :key="c.id" class="conv" :class="{ on: ai.current?.id === c.id }" @click="ai.open(c); tab = 'chat'">
          <i class="fa-regular fa-message conv-icon"></i>
          <span class="conv-title">{{ c.title }}</span>
          <button class="conv-x" type="button" title="Delete conversation" aria-label="Delete conversation" @click.stop="ai.remove(c)"><i class="fa-solid fa-xmark"></i></button>
        </div>
      </aside>

      <section class="main ui-card" data-tour="ai.main">
        <ChatThread v-show="tab === 'chat'" ref="thread" :empty-prompts="ai.groups.slice(0, 2).flatMap(g => g.prompts.slice(0, 2))" />
        <LessonNoteBuilder v-if="tab === 'lesson' && isStaff()" />
      </section>
    </div>
  </div>
</template>

<style scoped>
.ai-page { height:100%; min-height:0; display:flex; flex-direction:column; gap:14px; font-family:var(--nis-font-body); overflow:hidden; }
.ai-page :deep(.pg) { margin-bottom:0; flex-shrink:0; }
.seg { display:flex; border:1.5px solid var(--nis-line-2); border-radius:12px; overflow:hidden; background:#fff; }
.seg button { height:40px; padding:0 14px; border:0; background:transparent; font:inherit; font-size:13.5px; font-weight:700; color:var(--nis-muted); cursor:pointer; display:flex; gap:8px; align-items:center; }
.seg button i { font-size:12px; }
.seg button.on { background:var(--nis-brand-soft); color:var(--nis-brand); }

.body { flex:1; min-height:0; display:grid; grid-template-columns:280px minmax(0,1fr); gap:14px; }
.rail { padding:12px; display:flex; flex-direction:column; min-height:0; overflow-y:auto; }
.new { width:100%; height:40px; padding:0 14px; font-size:13.5px; margin-bottom:14px; flex-shrink:0; }
.rail-title { font-size:10.5px; font-weight:800; letter-spacing:1.2px; text-transform:uppercase; color:var(--nis-muted); margin:0 4px 6px; }
.rail-title.recent { margin-top:16px; }
.cat { margin-bottom:2px; }
.cat-head { width:100%; display:flex; align-items:center; gap:9px; padding:7px 6px; border-radius:8px; text-align:left; background:transparent; border:0; cursor:pointer; font:inherit; }
.cat-head:hover { background:var(--nis-surface-2); }
.cat-ico { width:26px; height:26px; border-radius:7px; display:grid; place-items:center; flex-shrink:0; font-size:11px; }
.cat-label { flex:1; font-size:13px; font-weight:700; color:var(--nis-ink); }
.chev { color:var(--nis-muted); font-size:9px; }
.prompts { display:flex; flex-direction:column; gap:3px; padding:2px 0 8px 41px; }
.prompt { text-align:left; font:inherit; font-size:12.5px; color:var(--nis-ink-2); padding:5px 8px; border-radius:6px; border:0; background:transparent; cursor:pointer; }
.prompt:hover { background:var(--nis-brand-soft); color:var(--nis-brand); }
.none { font-size:12.5px; color:var(--nis-muted); padding:4px 6px; }
.conv { display:flex; align-items:center; gap:7px; padding:8px 8px; border-radius:8px; text-align:left; font-size:13px; color:var(--nis-ink); cursor:pointer; }
.conv:hover { background:var(--nis-surface-2); }
.conv.on { background:var(--nis-brand-soft); color:var(--nis-brand); font-weight:700; }
.conv-icon { font-size:11px; color:var(--nis-muted); flex-shrink:0; }
.conv-title { flex:1; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.conv-x { width:22px; height:22px; border-radius:6px; border:0; background:transparent; color:var(--nis-muted); font-size:10px; cursor:pointer; opacity:0; display:grid; place-items:center; flex-shrink:0; }
.conv:hover .conv-x, .conv.on .conv-x { opacity:1; }
.conv-x:hover { background:var(--nis-danger-soft); color:var(--nis-danger); }

.main { overflow:hidden; min-height:0; display:flex; flex-direction:column; }
.main > * { flex:1; min-height:0; }

@media (max-width: 900px) {
  .ai-page { overflow-y:auto; }
  .body { grid-template-columns:1fr; }
  .rail { max-height:230px; }
}
</style>
