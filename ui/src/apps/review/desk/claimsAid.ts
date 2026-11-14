// The paper's claims with the server's own checks on them (each quote, and the
// numbers no quote holds), read once per finished analysis and only once the
// map is opened. The map itself is composed in the page from the analysis.
import { ref, shallowRef, watch } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import { problemText } from '../../../kernel/reading/notes'
import { useKernelServices } from '../../../kernel/services'
import type { ClaimsAid } from './claimsMap'
import type { PaperAnalysis } from './layers'

const PATH = '/api/v1/apps/review/sources/{source_id}/aids/claims' as const
const read = new Map<string, Promise<ClaimsAid>>()

export function useClaimsAid(sourceId: () => string, analysis: () => PaperAnalysis | null, wanted: () => boolean) {
  const { api } = useKernelServices()
  const aid = shallowRef<ClaimsAid | null>(null)
  const error = ref<string | null>(null)
  let key: string | null = null

  async function fetchAll(id: string): Promise<ClaimsAid> {
    let page = await api.get(PATH, { path: { source_id: id }, query: { limit: 100 } })
    const claims = [...page.claims]
    while (page.next_offset != null) {
      page = await api.get(PATH, { path: { source_id: id }, query: { limit: 100, offset: page.next_offset } })
      claims.push(...page.claims)
    }
    return { ...page, claims, offset: 0, next_offset: null }
  }

  watch(
    () => [sourceId(), analysis()?.status === 'done' ? analysis()!.version : null, wanted()] as const,
    ([id, version, want]) => {
      const next = version === null ? null : `${id}:${version}`
      if (next !== key) [aid.value, error.value, key] = [null, null, next]
      if (!next || aid.value || (!want && !read.has(next))) return
      let pending = read.get(next)
      if (!pending) {
        pending = fetchAll(id)
        read.set(next, pending)
        pending.catch(() => read.delete(next))
      }
      error.value = null
      pending.then(
        (value) => {
          if (key === next) aid.value = value
        },
        (cause: unknown) => {
          if (key !== next) return
          if (!(cause instanceof ApiError)) throw cause
          error.value = problemText(cause)
        },
      )
    },
    { immediate: true },
  )

  return { aid, error }
}
