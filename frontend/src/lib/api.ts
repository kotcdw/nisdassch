import axios, { AxiosError } from 'axios'
import router from '@/router'

// Relative by default → goes through Vite's proxy in dev, and the same host in production.
const API_BASE = import.meta.env.VITE_API_URL || '/api/v1'

/** Tokens live in localStorage ("remember me") or sessionStorage (this tab only). */
export const tokens = {
  get(k: 'access' | 'refresh') { return localStorage.getItem(k) ?? sessionStorage.getItem(k) },
  set(access: string, refresh: string | null, remember = true) {
    const w = remember ? localStorage : sessionStorage
    const o = remember ? sessionStorage : localStorage
    w.setItem('access', access); if (refresh) w.setItem('refresh', refresh)
    o.removeItem('access'); o.removeItem('refresh')
  },
  update(access: string, refresh?: string) {
    const w = localStorage.getItem('refresh') ? localStorage : sessionStorage
    w.setItem('access', access); if (refresh) w.setItem('refresh', refresh)
  },
  clear() { for (const st of [localStorage, sessionStorage]) { st.removeItem('access'); st.removeItem('refresh') } },
}

export const api = axios.create({
  baseURL: API_BASE,
  withCredentials: false,
})

api.interceptors.request.use((config) => {
  const token = tokens.get('access')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  const campus = localStorage.getItem('nisdas.campus')
  if (campus) config.headers['X-Campus-Id'] = campus
  return config
})

let isRefreshing = false
let queue: Array<{ resolve: (t: string) => void; reject: (e: unknown) => void }> = []
const isAuthEndpoint = (url?: string) => !!url && (url.includes('/auth/login') || url.includes('/auth/refresh'))

api.interceptors.response.use(
  (r) => r,
  async (error: AxiosError) => {
    const original = error.config as any
    if (error.response?.status === 401 && !original._retry && !isAuthEndpoint(original.url)) {
      const refresh = tokens.get('refresh')
      const onPublicPage = !!router.currentRoute.value.meta?.public
      if (!refresh) {
        if (!onPublicPage) router.push({ name: 'login', query: { next: router.currentRoute.value.fullPath } })
        return Promise.reject(error)
      }
      if (isRefreshing) {
        return new Promise((resolve, reject) => {
          queue.push({
            resolve: (t) => {
              original.headers.Authorization = `Bearer ${t}`
              resolve(api(original))
            },
            reject,
          })
        })
      }
      isRefreshing = true
      original._retry = true
      try {
        const { data } = await axios.post(`${API_BASE}/auth/refresh/`, { refresh })
        tokens.update(data.access, data.refresh)
        queue.forEach((q) => q.resolve(data.access))
        queue = []
        original.headers.Authorization = `Bearer ${data.access}`
        return api(original)
      } catch (e) {
        tokens.clear()
        queue.forEach((q) => q.reject(e))
        queue = []
        if (!onPublicPage) router.push({ name: 'login', query: { next: router.currentRoute.value.fullPath } })
        return Promise.reject(e)
      } finally {
        isRefreshing = false
      }
    }
    return Promise.reject(error)
  }
)
