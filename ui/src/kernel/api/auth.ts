// Auth bootstrap (architecture section 17). The server answers `/?token=<t>` by
// setting the HttpOnly `protoneo_session` cookie and redirecting without the
// token. When the page still carries `?token=` (the Vite dev server, or a
// server that did not redirect), the token is sent as a bearer header, kept in
// memory only, and removed from the address bar after the first successful call.

export const TOKEN_PARAM = 'token'

export interface BearerSource {
  /** Token to send as `Authorization: Bearer`, or null to rely on the cookie. */
  bearer(): string | null
  /** Called after any successful API response. */
  confirmed(): void
}

export function readUrlToken(href: string): string | null {
  const token = new URL(href).searchParams.get(TOKEN_PARAM)
  return token ? token : null
}

/** Rewrites the current history entry without the token, keeping other params and the hash. */
export function stripUrlToken(win: Pick<Window, 'location' | 'history'>): void {
  const url = new URL(win.location.href)
  if (!url.searchParams.has(TOKEN_PARAM)) return
  url.searchParams.delete(TOKEN_PARAM)
  win.history.replaceState(win.history.state, '', `${url.pathname}${url.search}${url.hash}`)
}

export function createTokenBootstrap(win: Pick<Window, 'location' | 'history'>): BearerSource {
  const token = readUrlToken(win.location.href)
  let stripped = token === null
  return {
    bearer: () => token,
    confirmed() {
      if (stripped) return
      stripped = true
      stripUrlToken(win)
    },
  }
}
