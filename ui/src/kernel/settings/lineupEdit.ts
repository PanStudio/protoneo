// The seat editor's pure side (D-43): the model choices as select options, a draft of
// the active lineup's roles, and the roles a save sends, only those that changed.
import type { components } from '../api/schema'
import type { LineupRole } from './adapters'
import { modelName } from './adapters'

export type ModelChoice = components['schemas']['ModelChoice']

export interface RoleDraft {
  role: string
  route: string
  thinking: boolean
}

export interface ChoiceOption {
  value: string
  label: string
}

function contextLabel(n: number | null | undefined): string {
  return n ? ` · ${Math.round(n / 1024)}K` : ''
}

/** Gateway models by node, then subscriptions; a route a seat holds but nobody serves
 *  stays listed, marked, so the draft never shows a blank seat. */
export function choiceOptions(models: readonly ModelChoice[], held: readonly string[] = []): ChoiceOption[] {
  const sorted = [...models].sort((a, b) =>
    a.kind === b.kind ? a.node.localeCompare(b.node) || a.route.localeCompare(b.route) : a.kind === 'gateway' ? -1 : 1,
  )
  const out = sorted.map((m) => ({
    value: m.route,
    label: `${m.kind === 'subscription' ? 'cloud' : m.node} · ${modelName(m.route)}${contextLabel(m.context_window)}`,
  }))
  const listed = new Set(out.map((o) => o.value))
  for (const route of new Set(held)) {
    if (!listed.has(route)) out.push({ value: route, label: `${route} (not served now)` })
  }
  return out
}

export function draftOf(roles: readonly LineupRole[]): RoleDraft[] {
  return roles.map((r) => ({ role: r.role, route: r.route, thinking: r.thinking }))
}

/** The roles whose model or thinking differ from ``roles``, as PUT /lineups/{name} takes them. */
export function changedRoles(roles: readonly LineupRole[], draft: readonly RoleDraft[]): Record<string, { route: string; thinking: boolean }> {
  const before = new Map(roles.map((r) => [r.role, r]))
  const out: Record<string, { route: string; thinking: boolean }> = {}
  for (const d of draft) {
    const was = before.get(d.role)
    if (!was || was.route !== d.route || was.thinking !== d.thinking) out[d.role] = { route: d.route, thinking: d.thinking }
  }
  return out
}

export const LINEUP_NAME = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/
