// RFC 9457 problem details. The server emits application/problem+json for
// every error; anything else (a proxy error page, a FastAPI default `{detail}`
// body) is normalized into the same shape so callers handle one type.

export interface Problem {
  type: string
  title: string
  status: number
  detail?: string
  instance?: string
  [extension: string]: unknown
}

export const NETWORK_ERROR_TYPE = 'urn:protoneo:ui:network-error'

export class ApiError extends Error {
  readonly status: number
  readonly problem: Problem

  constructor(problem: Problem) {
    super(problem.detail ? `${problem.title}: ${problem.detail}` : problem.title)
    this.name = 'ApiError'
    this.status = problem.status
    this.problem = problem
  }

  get type(): string {
    return this.problem.type
  }

  get detail(): string | undefined {
    return this.problem.detail
  }

  get isUnauthorized(): boolean {
    return this.status === 401
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function describe(value: unknown): string | undefined {
  if (value === undefined || value === null || value === '') return undefined
  return typeof value === 'string' ? value : JSON.stringify(value)
}

function fallbackTitle(res: Response): string {
  return res.statusText || `HTTP ${res.status}`
}

/** Builds a Problem from a parsed body, trusting only well-typed fields. */
export function toProblem(res: Response, body: unknown): Problem {
  if (!isRecord(body)) {
    return { type: 'about:blank', title: fallbackTitle(res), status: res.status, detail: describe(body) }
  }
  const title = typeof body.title === 'string' ? body.title : fallbackTitle(res)
  const detail = typeof body.detail === 'string' ? body.detail : describe(body.detail)
  return {
    ...body,
    type: typeof body.type === 'string' ? body.type : 'about:blank',
    title,
    status: typeof body.status === 'number' ? body.status : res.status,
    ...(detail === undefined ? {} : { detail }),
  }
}

/** Reads an error response body into a Problem. Never throws. */
export async function parseProblem(res: Response): Promise<Problem> {
  let text = ''
  try {
    text = await res.text()
  } catch {
    return toProblem(res, undefined)
  }
  const contentType = res.headers.get('content-type') ?? ''
  if (contentType.includes('json') && text) {
    try {
      return toProblem(res, JSON.parse(text))
    } catch {
      // Malformed JSON falls through to the plain-text form.
    }
  }
  return toProblem(res, text.trim() || undefined)
}

// Pages show `detail ?? message`, so the title is the sentence a person reads;
// the browser's own words ("Failed to fetch") stay on the problem as `cause`.
export function networkError(cause: unknown): ApiError {
  const said = cause instanceof Error ? cause.message : describe(cause)
  return new ApiError({ type: NETWORK_ERROR_TYPE, title: 'The ProtoNeo server does not answer', status: 0, cause: said })
}

/** The request never reached ProtoNeo: no answer at all, or a proxy's 5xx in
 * its place. ProtoNeo's own errors always carry a type URI; its crash page is
 * a 500 that says so, while a proxy with nothing behind it sends an empty one. */
export function isUnreachable(error: ApiError): boolean {
  if (error.status === 0) return true
  if (error.type !== 'about:blank') return false
  return error.status === 502 || error.status === 503 || error.status === 504 || (error.status === 500 && !error.detail)
}
