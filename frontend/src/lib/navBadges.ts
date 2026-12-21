import { ref } from 'vue'
import { api } from '@/lib/api'

/** Counts shown beside sidebar entries. Pages that change them set them directly. */
export const pendingApprovals = ref(0)

let last = 0
/** Expenses waiting for approval (refreshed at most every 30 seconds unless forced). */
export async function refreshPendingApprovals(force = false) {
  if (!force && Date.now() - last < 30_000) return
  last = Date.now()
  try {
    const { data } = await api.get('/finance/expenses/', { params: { status: 'pending', page_size: 1 } })
    pendingApprovals.value = Number(data?.count ?? (Array.isArray(data) ? data.length : data?.results?.length ?? 0))
  } catch { /* no finance access or offline: leave the badge as it is */ }
}
