export const LEGACY_PREFIX = '/legacy'

export function isLegacyPath(pathname: string): boolean {
  return pathname === LEGACY_PREFIX || pathname.startsWith(`${LEGACY_PREFIX}/`)
}
