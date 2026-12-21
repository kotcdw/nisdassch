import { ref, watch, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

/**
 * A page tab kept in step with a URL query key (default `?tab=`), both ways:
 * clicking a tab updates the address, and opening a link such as
 * `/accounts?tab=expenses` (from the sidebar dropdown, a bookmark or the
 * browser's back button) switches the page to that tab without a reload.
 */
export function useTabQuery<T extends string>(ids: readonly T[], fallback: T, key = 'tab'): Ref<T> {
  const route = useRoute(); const router = useRouter()
  const page = route.path   // only react while we are still on this page
  const pick = (v: unknown): T => (ids.includes(v as T) ? (v as T) : fallback)
  const tab = ref(pick(route.query[key])) as Ref<T>
  watch(() => route.query[key], v => { if (route.path === page) tab.value = pick(v) })
  watch(tab, t => {
    if (route.path === page && route.query[key] !== t) router.replace({ query: { ...route.query, [key]: t } })
  })
  return tab
}
