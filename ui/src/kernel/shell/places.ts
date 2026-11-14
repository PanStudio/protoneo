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

/**
 * The same item under the place a leading segment names, if the app has a
 * page there: "/batches/b1" is "/review/batches/b1". `resolves` says whether
 * an address matches a real route; whether the item exists is that page's say.
 */
export function movedItem(path: string, links: readonly AppNavLink[], resolves: (to: string) => boolean): { label: string; to: string } | null {
  const parts = path.split('/').filter(Boolean)
  // Shortest head first, so more of the address is kept: "/decisions/runs/r1" is a decision, not a run.
  for (let i = 1; i < parts.length; i++) {
    const place = nearestPlace(`/${parts.slice(0, i).join('/')}`, links)
    if (!place) continue
    const to = `${place.to.replace(/\/$/, '')}/${parts.slice(i).join('/')}`
    if (to !== path && resolves(to)) return { label: place.label, to }
  }
  return null
}
