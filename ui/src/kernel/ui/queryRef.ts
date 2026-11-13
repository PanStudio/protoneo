import { computed, type WritableComputedRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'

/** A string kept in the route query, so a reload, Back and a shared link keep it. Empty drops the key. */
export function useQueryRef(key: string): WritableComputedRef<string> {
  const route = useRoute()
  const router = useRouter()
  return computed({
    get: () => {
      const v = route.query[key]
      return typeof v === 'string' ? v : ''
    },
    set: (v) => void router.replace({ query: { ...route.query, [key]: v || undefined } }),
  })
}
