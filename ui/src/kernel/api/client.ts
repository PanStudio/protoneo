// Typed fetch wrapper over the generated OpenAPI paths. Stores call the API
// through one ApiClient instance built in main.ts; components never call fetch.
import type { BearerSource } from './auth'
import { batchable, createBatcher } from './batch'
import { ApiError, isUnreachable, networkError, parseProblem } from './problem'
import type {
  HttpMethod,
  JsonRequestOptions,
  Operation,
  OptionsArg,
  PathsWith,
  RequestOptions,
  SuccessBody,
} from './types'

export interface ClientOptions {
  /** Origin prefix for every request. Empty means same origin. */
  baseUrl?: string
  fetch?: typeof fetch
  auth?: BearerSource
  /** Called for every 401 before the ApiError is thrown. */
  onUnauthorized?: (error: ApiError) => void
  /** Called after every successful write, so what shows state can read it again. */
  onMutated?: () => void
  /** Called when a request does not reach the server (see isUnreachable). */
  onUnreachable?: () => void
  /** Called when the server answers anything, error or not. */
  onReached?: () => void
  /** Send the GET reads asked for in the same moment as one request (see batch.ts). */
  batch?: boolean
}

export type UploadForm = FormData | Record<string, string | Blob>
export interface StreamMessage {
  event: string
  id: string | null
  data: string
}

type Op<M extends HttpMethod, P extends PathsWith<M>> = Operation<M, P>

export interface ApiClient {
  get<P extends PathsWith<'get'>>(
    path: P,
    ...args: OptionsArg<Op<'get', P>, RequestOptions<Op<'get', P>>>
  ): Promise<SuccessBody<Op<'get', P>>>
  post<P extends PathsWith<'post'>>(
    path: P,
    ...args: OptionsArg<Op<'post', P>, JsonRequestOptions<Op<'post', P>>>
  ): Promise<SuccessBody<Op<'post', P>>>
  put<P extends PathsWith<'put'>>(
    path: P,
    ...args: OptionsArg<Op<'put', P>, JsonRequestOptions<Op<'put', P>>>
  ): Promise<SuccessBody<Op<'put', P>>>
  patch<P extends PathsWith<'patch'>>(
    path: P,
    ...args: OptionsArg<Op<'patch', P>, JsonRequestOptions<Op<'patch', P>>>
  ): Promise<SuccessBody<Op<'patch', P>>>
  delete<P extends PathsWith<'delete'>>(
    path: P,
    ...args: OptionsArg<Op<'delete', P>, RequestOptions<Op<'delete', P>>>
  ): Promise<SuccessBody<Op<'delete', P>>>
  /** Multipart POST. The browser sets the multipart boundary header. */
  upload<P extends PathsWith<'post'>>(
    path: P,
    form: UploadForm,
    ...args: OptionsArg<Op<'post', P>, RequestOptions<Op<'post', P>>>
  ): Promise<SuccessBody<Op<'post', P>>>
  /** Resolved URL for a GET path, for elements that fetch by themselves (PDF viewer, downloads). */
  url<P extends PathsWith<'get'>>(path: P, ...args: OptionsArg<Op<'get', P>, RequestOptions<Op<'get', P>>>): string
  /** Authenticated fetch stream for server sent events. Stores consume and decode messages. */
  stream<P extends PathsWith<'get'>>(path: P, options: RequestOptions<Op<'get', P>>): AsyncIterable<StreamMessage>
  /** Authenticated POST stream for server sent events, such as live reader exchanges. */
  streamPost<P extends PathsWith<'post'>>(
    path: P,
    ...args: OptionsArg<Op<'post', P>, JsonRequestOptions<Op<'post', P>>>
  ): AsyncIterable<StreamMessage>
}

interface LooseOptions {
  path?: Record<string, unknown>
  query?: Record<string, unknown>
  body?: unknown
  signal?: AbortSignal
}

export function buildUrl(baseUrl: string, template: string, options: LooseOptions = {}): string {
  const path = template.replace(/\{([^}]+)\}/g, (_match, name: string) => {
    const value = options.path?.[name]
    if (value === undefined || value === null || value === '') {
      throw new Error(`Missing path parameter "${name}" for ${template}`)
    }
    return encodeURIComponent(String(value))
  })
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(options.query ?? {})) {
    const values: unknown[] = Array.isArray(value) ? value : [value]
    for (const item of values) {
      if (item !== undefined && item !== null) search.append(key, String(item))
    }
  }
  const qs = search.toString()
  return `${baseUrl}${path}${qs ? `?${qs}` : ''}`
}

function toFormData(form: UploadForm): FormData {
  if (form instanceof FormData) return form
  const data = new FormData()
  for (const [key, value] of Object.entries(form)) data.append(key, value)
  return data
}

async function readBody(res: Response): Promise<unknown> {
  if (res.status === 204 || res.status === 205) return undefined
  const contentType = res.headers.get('content-type') ?? ''
  if (contentType.includes('json')) {
    const text = await res.text()
    return text ? JSON.parse(text) : undefined
  }
  return res.blob()
}

export function createApiClient(options: ClientOptions = {}): ApiClient {
  const baseUrl = (options.baseUrl ?? '').replace(/\/$/, '')
  const doFetch = options.fetch ?? ((input: RequestInfo | URL, init?: RequestInit) => fetch(input, init))
  const inFlightGets = new Map<string, Promise<unknown>>()
  const batcher = options.batch ? createBatcher((url) => send('GET', url, {}), baseUrl) : null

  async function request(method: string, template: string, opts: LooseOptions, body?: BodyInit): Promise<unknown> {
    const resolvedUrl = buildUrl(baseUrl, template, opts)
    if (method === 'GET' && !opts.signal) {
      const pending = inFlightGets.get(resolvedUrl)
      if (pending) return pending
      const created = perform(method, resolvedUrl, opts, body).finally(() => {
        inFlightGets.delete(resolvedUrl)
      })
      inFlightGets.set(resolvedUrl, created)
      return created
    }
    return perform(method, resolvedUrl, opts, body)
  }

  async function perform(method: string, resolvedUrl: string, opts: LooseOptions, body?: BodyInit): Promise<unknown> {
    const path = resolvedUrl.slice(baseUrl.length)
    const res =
      batcher && method === 'GET' && !opts.signal && batchable(path)
        ? await batcher.get(path)
        : await send(method, resolvedUrl, opts, body)
    if (!res.ok) {
      const error = new ApiError(await parseProblem(res))
      if (isUnreachable(error)) options.onUnreachable?.()
      else options.onReached?.()
      if (error.isUnauthorized) options.onUnauthorized?.(error)
      throw error
    }
    options.onReached?.()
    options.auth?.confirmed()
    if (method !== 'GET') options.onMutated?.()
    return readBody(res)
  }

  async function send(method: string, resolvedUrl: string, opts: LooseOptions, body?: BodyInit): Promise<Response> {
    const headers = new Headers({ Accept: 'application/json, application/problem+json' })
    if (typeof body === 'string') headers.set('Content-Type', 'application/json')
    const token = options.auth?.bearer()
    if (token) headers.set('Authorization', `Bearer ${token}`)
    try {
      return await doFetch(resolvedUrl, {
        method,
        headers,
        body,
        credentials: 'same-origin',
        signal: opts.signal,
      })
    } catch (cause) {
      if (cause instanceof DOMException && cause.name === 'AbortError') throw cause
      options.onUnreachable?.()
      throw networkError(cause)
    }
  }

  function json(method: string) {
    return (path: string, opts: LooseOptions = {}) =>
      request(method, path, opts, opts.body === undefined ? undefined : JSON.stringify(opts.body))
  }

  async function* stream(template: string, opts: LooseOptions = {}, method = 'GET'): AsyncGenerator<StreamMessage> {
    const headers = new Headers({ Accept: 'text/event-stream' })
    const body = opts.body === undefined ? undefined : JSON.stringify(opts.body)
    if (body !== undefined) headers.set('Content-Type', 'application/json')
    const token = options.auth?.bearer()
    if (token) headers.set('Authorization', `Bearer ${token}`)
    let res: Response
    try {
      res = await doFetch(buildUrl(baseUrl, template, opts), {
        method, headers, body, credentials: 'same-origin', signal: opts.signal,
      })
    } catch (cause) {
      if (cause instanceof DOMException && cause.name === 'AbortError') throw cause
      options.onUnreachable?.()
      throw networkError(cause)
    }
    if (!res.ok) {
      const error = new ApiError(await parseProblem(res))
      if (isUnreachable(error)) options.onUnreachable?.()
      else options.onReached?.()
      if (error.isUnauthorized) options.onUnauthorized?.(error)
      throw error
    }
    options.onReached?.()
    options.auth?.confirmed()
    if (!res.body) throw networkError(new Error('The event stream has no body'))
    const reader = res.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    try {
      while (true) {
        const { done, value } = await reader.read()
        buffer += decoder.decode(value, { stream: !done })
        buffer = buffer.replace(/\r\n/g, '\n')
        let boundary = buffer.indexOf('\n\n')
        while (boundary >= 0) {
          const frame = buffer.slice(0, boundary)
          buffer = buffer.slice(boundary + 2)
          const lines = frame.split('\n')
          const data = lines.filter((line) => line.startsWith('data:')).map((line) => line.slice(5).trimStart())
          if (data.length) {
            yield {
              event: lines.find((line) => line.startsWith('event:'))?.slice(6).trim() ?? 'message',
              id: lines.find((line) => line.startsWith('id:'))?.slice(3).trim() ?? null,
              data: data.join('\n'),
            }
          }
          boundary = buffer.indexOf('\n\n')
        }
        if (done) break
      }
    } finally {
      await reader.cancel().catch(() => undefined)
    }
  }

  const loose = {
    get: (path: string, opts: LooseOptions = {}) => request('GET', path, opts),
    post: json('POST'),
    put: json('PUT'),
    patch: json('PATCH'),
    delete: (path: string, opts: LooseOptions = {}) => request('DELETE', path, opts),
    upload: (path: string, form: UploadForm, opts: LooseOptions = {}) =>
      request('POST', path, opts, toFormData(form)),
    url: (path: string, opts: LooseOptions = {}) => buildUrl(baseUrl, path, opts),
    stream: (path: string, opts: LooseOptions = {}) => stream(path, opts),
    streamPost: (path: string, opts: LooseOptions = {}) => stream(path, opts, 'POST'),
  }
  // The typed surface is enforced by the ApiClient signatures; the runtime
  // implementation is shared and untyped by design.
  return loose as unknown as ApiClient
}
