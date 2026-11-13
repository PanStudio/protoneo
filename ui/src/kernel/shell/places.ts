// Where an address that names nothing most likely meant to go.
import type { AppNavLink } from './registry'

function words(link: AppNavLink): string[] {
  return [link.label.toLowerCase(), link.to.split('/').filter(Boolean).pop() ?? ''].filter(Boolean)
}

function near(a: string, b: string): boolean {
  return a === b || a + 's' === b || b + 's' === a || a + 'es' === b || b + 'es' === a
}

/** The place whose name or address the last segment of `path` names, give or take a plural. */
export function nearestPlace(path: string, links: readonly AppNavLink[]): AppNavLink | null {
  const last = decodeURIComponent(path.split('/').filter(Boolean).pop() ?? '').toLowerCase()
  if (!last) return null
  return links.find((l) => l.to !== path && words(l).some((w) => near(last, w))) ?? null
}
