import { defineStore } from 'pinia'
import { api, tokens } from '@/lib/api'

export interface User {
  id: number
  email: string
  full_name: string
  role: string
  role_label?: string
  phone: string
  avatar?: string | null
  /** Module keys this account may reach, decided by the server. */
  modules?: string[]
  is_super_admin?: boolean
  is_active?: boolean
}

function parseError(e: any): string {
  // Network error — no response from server at all
  if (e?.code === 'ERR_NETWORK' || e?.message === 'Network Error') {
    return 'Cannot reach the API server. Is Django running on http://127.0.0.1:8000/ ?'
  }
  const data = e?.response?.data
  if (!data) return e?.message || 'Could not sign in.'
  if (typeof data === 'string') return data
  if (data.detail) return Array.isArray(data.detail) ? data.detail[0] : data.detail
  if (data.non_field_errors) return data.non_field_errors[0]
  // Generic — join any field errors
  const first = Object.values(data)[0]
  if (Array.isArray(first)) return first[0]
  if (typeof first === 'string') return first
  return 'Could not sign in.'
}

export const useAuthStore = defineStore('auth', {
  state: () => ({
    user: null as User | null,
    loading: false,
    error: '' as string,
    // Fine-grained RBAC loaded from /auth/my-access/ on sign-in.
    access: {
      reports: [] as string[],
      canteen: { read: false, write: false },
    } as { reports: string[]; canteen: { read: boolean; write: boolean } },
    totp: { enabled: false, recovery_codes_left: 0 } as { enabled: boolean; recovery_codes_left: number },
    _preAuth: null as { token: string; remember: boolean; role_label?: string } | null,
  }),
  getters: {
    isAuthenticated: (s) => !!s.user && !!tokens.get('access'),
    initials: (s) => {
      const name = s.user?.full_name || s.user?.email || 'U'
      const parts = name.split(/\s+/)
      if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
      return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase()
    },
    isSuperAdmin: (s) => !!s.user?.is_super_admin,
    modules: (s) => s.user?.modules || [],
    /**
     * May this account reach a module? The Super Administrator always
     * can; everyone else holds what their role has been granted.
     */
    can: (s) => (...keys: string[]) =>
      !!s.user && (s.user.is_super_admin === true || keys.some(k => (s.user!.modules || []).includes(k))),
    /** May this account fetch / view a specific report kind? */
    canReport: (s) => (kind: string) =>
      !!s.user && (s.user.is_super_admin === true || s.access.reports.includes(kind)),
    /** Canteen access flags. */
    canteen: (s) => s.access.canteen,
    /** True when 2FA is on and recovery codes are nearly out. */
    recoveryLow: (s) => s.totp.enabled && s.totp.recovery_codes_left > 0 && s.totp.recovery_codes_left <= 2,
    /** True when 2FA is on and recovery codes are exhausted. */
    recoveryNone: (s) => s.totp.enabled && s.totp.recovery_codes_left === 0,
  },
  actions: {
    /** Fetch fine-grained RBAC (report kinds, canteen rights). */
    async loadAccess() {
      try {
        const { data } = await api.get('/auth/my-access/')
        this.access = {
          reports: Array.isArray(data.reports) ? data.reports : [],
          canteen: {
            read:  !!(data.canteen && data.canteen.read),
            write: !!(data.canteen && data.canteen.write),
          },
        }
      } catch {
        // Fall back to a safe no-permissions stance; backend still enforces.
        this.access = { reports: [], canteen: { read: false, write: false } }
      }
      // Pull TOTP status in parallel; failure is non-fatal
      try {
        const { data } = await api.get('/auth/totp/status/')
        this.totp = {
          enabled: !!data.enabled,
          recovery_codes_left: Number(data.recovery_codes_left ?? 0),
        }
      } catch {
        this.totp = { enabled: false, recovery_codes_left: 0 }
      }
    },
        async login(email: string, password: string, remember = true): Promise<true | 'two_factor' | 'two_factor_setup' | false> {
      this.loading = true
      this.error = ''
      try {
        const { data } = await api.post('/auth/login/', { email, password })
        if (data.two_factor_required) {
          this._preAuth = { token: data.pre_auth, remember }
          return 'two_factor'
        }
        if (data.two_factor_setup_required) {
          this._preAuth = { token: data.pre_auth, remember, role_label: data.role_label }
          return 'two_factor_setup'
        }
        tokens.set(data.access, data.refresh, remember)
        this.user = data.user
        await this.loadAccess()
        return true
      } catch (e: any) {
        this.error = parseError(e)
        return false
      } finally {
        this.loading = false
      }
    },
    async requestTotpSetup(): Promise<{ secret: string; uri: string; issuer: string } | null> {
      if (!this._preAuth) { this.error = 'Setup step expired. Please sign in again.'; return null }
      try {
        const { data } = await api.post('/auth/totp/preauth-setup/', { pre_auth: this._preAuth.token })
        // Backend re-issues the pre-auth so the user has time to finish setup
        if (data.pre_auth) this._preAuth = { ...this._preAuth, token: data.pre_auth }
        // If backend saw the user is already enrolled, they get kicked to verify
        if (data.two_factor_required) return null
        return { secret: data.secret, uri: data.uri, issuer: data.issuer }
      } catch (e: any) { this.error = parseError(e); return null }
    },
    async confirmTotpSetup(code: string): Promise<{ ok: boolean; recovery_codes?: string[] }> {
      if (!this._preAuth) { this.error = 'Setup step expired. Please sign in again.'; return { ok: false } }
      this.loading = true; this.error = ''
      try {
        const { data } = await api.post('/auth/totp/preauth-confirm/', { pre_auth: this._preAuth.token, code })
        tokens.set(data.access, data.refresh, this._preAuth.remember)
        this.user = data.user
        this._preAuth = null
        await this.loadAccess()
        return { ok: true, recovery_codes: data.recovery_codes }
      } catch (e: any) { this.error = parseError(e); return { ok: false } }
      finally { this.loading = false }
    },
    async verifyTotp(code: string): Promise<true | false> {
      if (!this._preAuth) { this.error = '2FA step has expired. Please sign in again.'; return false }
      this.loading = true; this.error = ''
      try {
        const { data } = await api.post('/auth/totp/verify/', { pre_auth: this._preAuth.token, code })
        tokens.set(data.access, data.refresh, this._preAuth.remember)
        this.user = data.user
        this._preAuth = null
        // The verify response already carries the up-to-date recovery count
        // (decremented if a recovery code was burned). Use it directly so the
        // Topbar badge flips in the same tick, before loadAccess() fires.
        if (typeof data.recovery_codes_left === 'number') {
          this.totp = { enabled: true, recovery_codes_left: data.recovery_codes_left }
        }
        await this.loadAccess()
        return true
      } catch (e: any) {
        this.error = parseError(e)
        return false
      } finally {
        this.loading = false
      }
    },
    clearPreAuth() { this._preAuth = null },
    /** Sign in with an SMS code (parents). Returns true on success. */
    async otpSend(phone: string) {
      this.error = ''
      try {
        const { data } = await api.post('/auth/otp/send/', { phone })
        return data as { ok: boolean; phone: string; simulated: boolean; dev_code?: string }
      } catch (e: any) {
        this.error = parseError(e)
        return null
      }
    },
    async otpVerify(phone: string, code: string, remember = true) {
      this.loading = true
      this.error = ''
      try {
        const { data } = await api.post('/auth/otp/verify/', { phone, code })
        tokens.set(data.access, data.refresh, remember)
        this.user = data.user
        return true
      } catch (e: any) {
        this.error = parseError(e)
        return false
      } finally {
        this.loading = false
      }
    },
    async hydrate() {
      if (!tokens.get('access')) return
      try {
        const { data } = await api.get('/auth/me/')
        this.user = data
        await this.loadAccess()
      } catch {
        tokens.clear()
      }
    },
    async logout() {
      const refresh = tokens.get('refresh')
      try {
        await api.post('/auth/logout/', { refresh })
      } catch {}
      tokens.clear()
      this.user = null
    },
  },
})
