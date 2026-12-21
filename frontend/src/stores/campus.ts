import { defineStore } from 'pinia'
import { api } from '@/lib/api'
import { rows } from '@/lib/format'

const KEY = 'nisdas.campus'

export const useCampusStore = defineStore('campus', {
  state: () => ({
    campuses: [] as any[],
    campusId: localStorage.getItem(KEY) || '',
    loaded: false,
  }),
  getters: {
    active: (s) => s.campuses.find((c: any) => String(c.id) === s.campusId) || null,
    isFiltered: (s) => !!s.campusId,
  },
  actions: {
    async load() {
      if (this.loaded) return
      try {
        const { data } = await api.get('/campuses/')
        this.campuses = rows(data)
        this.loaded = true
        if (this.campusId && !this.campuses.some(c => String(c.id) === this.campusId)) this.set('')
      } catch { /* campuses are optional */ }
    },
    set(id: string | number) {
      this.campusId = id ? String(id) : ''
      if (this.campusId) localStorage.setItem(KEY, this.campusId)
      else localStorage.removeItem(KEY)
    },
  },
})
