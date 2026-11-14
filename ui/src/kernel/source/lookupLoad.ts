// The matchers in ./lookup, fetched once and shared; a failed fetch is tried
// again the next time they are wanted.
let pending: Promise<typeof import('./lookup')> | null = null

export function lookup(): Promise<typeof import('./lookup')> {
  return (pending ??= import('./lookup').catch((error: unknown) => {
    pending = null
    throw error
  }))
}
