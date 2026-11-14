// Understanding aids computed once per parsed source: notation and defined
// terms, each a verbatim extract with its span. Nothing here is inferred, and
// an empty list does not prove the source defines nothing.
import { defineStore } from 'pinia'
import { ref, shallowRef } from 'vue'
import { ApiError } from '../api/problem'
import { useKernelServices } from '../services'
import { useOnReconnect } from '../stores/connection'
import { problemText } from './notes'
import type { AidsPage, DefinitionAid, LoadStatus } from './types'

type DefinitionKind = 'notation' | 'glossary'

/** Definitions of `term`: exact for symbols, case-blind for words. */
export function definitionsOf(term: string, notation: readonly DefinitionAid[], glossary: readonly DefinitionAid[]): DefinitionAid[] {
  const exact = term.trim()
  const folded = exact.toLowerCase()
  return [...notation.filter((d) => d.term === exact), ...glossary.filter((d) => d.term.toLowerCase() === folded)]
}

export function aidsStoreSetup(sourceId: string) {
  const { api } = useKernelServices()
  const notation = shallowRef<DefinitionAid[]>([])
  const glossary = shallowRef<DefinitionAid[]>([])
  const limitations = shallowRef<string[]>([])
  const status = ref<LoadStatus>('idle')
  const error = ref<string | null>(null)

  async function all(kind: DefinitionKind): Promise<DefinitionAid[]> {
    const out: DefinitionAid[] = []
    let offset: number | null | undefined = 0
    while (offset !== null && offset !== undefined) {
      const page: AidsPage = await api.get('/api/v1/sources/{id}/aids', { path: { id: sourceId }, query: { kind, offset, limit: 100 } })
      out.push(...page[kind])
      limitations.value = page.limitations
      offset = page.next_offset
    }
    return out
  }

  async function load(): Promise<void> {
    if (status.value === 'loading' || status.value === 'ready') return
    status.value = 'loading'
    try {
      const [n, g] = await Promise.all([all('notation'), all('glossary')])
      notation.value = n
      glossary.value = g
      status.value = 'ready'
    } catch (cause) {
      if (!(cause instanceof ApiError)) throw cause
      status.value = cause.status === 501 || cause.status === 404 ? 'unavailable' : 'error'
      error.value = problemText(cause)
    }
  }

  useOnReconnect(() => status.value === 'error' && load())
  return { sourceId, notation, glossary, limitations, status, error, load, define: (term: string) => definitionsOf(term, notation.value, glossary.value) }
}

export function useAidsStore(sourceId: string) {
  return defineStore(`aids:${sourceId}`, () => aidsStoreSetup(sourceId))()
}

export type AidsStore = ReturnType<typeof useAidsStore>
