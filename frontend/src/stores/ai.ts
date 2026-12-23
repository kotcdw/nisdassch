import { defineStore } from 'pinia'
import { api } from '@/lib/api'

export interface Citation { n: number; source: string; title: string; url: string; license?: string }
export interface AiMessage {
  id: number
  role: 'user' | 'assistant' | 'system'
  content: string
  created_at: string
  citations?: Citation[]
  provider?: string
}
export interface AiConversation { id: number; title: string; updated_at: string; messages?: AiMessage[] }
export interface SuggestionGroup { key: string; label: string; icon: string; color: string; prompts: string[] }

export const useAiStore = defineStore('ai', {
  state: () => ({
    conversations: [] as AiConversation[],
    current: null as AiConversation | null,
    messages: [] as AiMessage[],
    groups: [] as SuggestionGroup[],
    staff: false,
    sending: false,
    widgetOpen: false,
    loaded: false,
  }),
  actions: {
    async init() {
      if (this.loaded) return
      const [s, c] = await Promise.all([api.get('/ai/suggestions/'), api.get('/ai/conversations/')])
      this.groups = s.data.groups; this.staff = s.data.staff
      this.conversations = (c.data.results ?? c.data)
      this.loaded = true
    },
    async open(conv: AiConversation | null) {
      this.current = conv
      if (!conv) { this.messages = []; return }
      const { data } = await api.get(`/ai/conversations/${conv.id}/`)
      this.messages = data.messages ?? []
    },
    newChat() { this.current = null; this.messages = [] },
    async send(text: string) {
      const t = text.trim(); if (!t || this.sending) return
      this.sending = true
      const temp: AiMessage = { id: -Date.now(), role: 'user', content: t, created_at: new Date().toISOString() }
      this.messages.push(temp)
      try {
        const { data } = await api.post('/ai/chat/', { message: t, conversation: this.current?.id })
        const conv: AiConversation = data.conversation
        const isNew = !this.current
        this.current = conv
        const reply: AiMessage = { ...data.reply }
        if (Array.isArray(data.citations) && data.citations.length) reply.citations = data.citations
        if (data.provider) reply.provider = data.provider
        this.messages.push(reply)
        if (isNew) this.conversations.unshift(conv)
        else {
          const i = this.conversations.findIndex(c => c.id === conv.id)
          if (i >= 0) this.conversations.splice(i, 1, conv)
          this.conversations.sort((a, b) => (a.updated_at < b.updated_at ? 1 : -1))
        }
      } catch (e: any) {
        this.messages.push({ id: -Date.now() - 1, role: 'assistant', created_at: new Date().toISOString(),
          content: e?.response?.data?.detail || 'Sorry — I could not reach the server. Please try again.' })
      } finally { this.sending = false }
    },
    async remove(conv: AiConversation) {
      await api.delete(`/ai/conversations/${conv.id}/`)
      this.conversations = this.conversations.filter(c => c.id !== conv.id)
      if (this.current?.id === conv.id) this.newChat()
    },
  },
})
