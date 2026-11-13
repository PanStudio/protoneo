import { describe, expect, it, vi } from 'vitest'
import { createTokenBootstrap, stripUrlToken } from './auth'
import { createApiClient } from './client'
import { ApiError, NETWORK_ERROR_TYPE, parseProblem } from './problem'

type Call = { url: string; init: RequestInit }

function fakeFetch(responses: Response[]) {
  const calls: Call[] = []
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    calls.push({ url: String(input), init: init ?? {} })
    const next = responses.shift()
    if (!next) throw new Error('no scripted response')
    return next
  })
  return { fetch: fn as unknown as typeof fetch, calls }
}

const json = (body: unknown, status = 200, type = 'application/json') =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': type } })

const problem = (status: number, body: Record<string, unknown>) => json(body, status, 'application/problem+json')

function fakeWindow(href: string) {
  const location = new URL(href) as unknown as Location
  const history = {
    state: null,
    replaceState: vi.fn((_state: unknown, _title: string, url: string) => {
      ;(location as unknown as URL).href = new URL(url, href).href
    }),
  } as unknown as History
  return { location, history }
}

describe('parseProblem', () => {
  it('reads RFC 9457 fields and keeps extensions', async () => {
    const res = problem(409, {
      type: 'https://protoneo.dev/problems/run-state',
      title: 'Run is not paused',
      status: 409,
      detail: 'Run r1 is running',
      run_id: 'r1',
    })
    expect(await parseProblem(res)).toEqual({
      type: 'https://protoneo.dev/problems/run-state',
      title: 'Run is not paused',
      status: 409,
      detail: 'Run r1 is running',
      run_id: 'r1',
    })
  })

  it('normalizes a FastAPI detail body', async () => {
    const res = new Response(JSON.stringify({ detail: [{ loc: ['body', 'x'], msg: 'required' }] }), {
      status: 422,
      statusText: 'Unprocessable Entity',
      headers: { 'content-type': 'application/json' },
    })
    const parsed = await parseProblem(res)
    expect(parsed.type).toBe('about:blank')
    expect(parsed.title).toBe('Unprocessable Entity')
    expect(parsed.status).toBe(422)
    expect(parsed.detail).toContain('required')
  })

  it('falls back to plain text and to the status code', async () => {
    const text = await parseProblem(new Response('Bad Gateway from proxy', { status: 502 }))
    expect(text).toMatchObject({ type: 'about:blank', title: 'HTTP 502', status: 502, detail: 'Bad Gateway from proxy' })
    const broken = await parseProblem(new Response('{not json', { status: 500, headers: { 'content-type': 'application/json' } }))
    expect(broken).toMatchObject({ status: 500, detail: '{not json' })
  })
})

describe('createApiClient', () => {
  it('substitutes path parameters, encodes the query and sends same-origin credentials', async () => {
    const { fetch, calls } = fakeFetch([json({ items: [], next_cursor: null }), json({ id: 'a/b', status: 'running' })])
    const api = createApiClient({ fetch })

    await api.get('/api/v1/runs', { query: { app: 'decision', limit: 5, status: undefined } })
    const run = await api.get('/api/v1/runs/{id}', { path: { id: 'a/b' } })

    expect(calls[0]?.url).toBe('/api/v1/runs?app=decision&limit=5')
    expect(calls[1]?.url).toBe('/api/v1/runs/a%2Fb')
    expect(calls[0]?.init.credentials).toBe('same-origin')
    expect(run.status).toBe('running')
  })

  it('sends JSON bodies and lets the browser set the multipart boundary', async () => {
    const { fetch, calls } = fakeFetch([json({ id: 'rep1', status: 'building' }, 202), json({ id: 's1', status: 'pending' }, 201)])
    const api = createApiClient({ fetch })

    await api.post('/api/v1/runs/{id}/reports', { path: { id: 'r1' }, body: { template_id: 't' } })
    const source = await api.upload('/api/v1/sources', { file: new Blob(['x'], { type: 'text/plain' }) })

    const jsonHeaders = calls[0]?.init.headers as Headers
    expect(jsonHeaders.get('content-type')).toBe('application/json')
    expect(calls[0]?.init.body).toBe('{"template_id":"t"}')
    const uploadHeaders = calls[1]?.init.headers as Headers
    expect(uploadHeaders.get('content-type')).toBeNull()
    expect(calls[1]?.init.body).toBeInstanceOf(FormData)
    expect(source.status).toBe('pending')
  })

  it('throws a typed ApiError carrying the problem', async () => {
    const { fetch } = fakeFetch([problem(404, { type: 'urn:x:not-found', title: 'Run not found', status: 404 })])
    const onUnauthorized = vi.fn()
    const api = createApiClient({ fetch, onUnauthorized })

    const error = await api.get('/api/v1/runs/{id}', { path: { id: 'nope' } }).catch((e: unknown) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).status).toBe(404)
    expect((error as ApiError).type).toBe('urn:x:not-found')
    expect(onUnauthorized).not.toHaveBeenCalled()
  })

  it('reports 401 through onUnauthorized before throwing', async () => {
    const { fetch } = fakeFetch([problem(401, { type: 'urn:x:auth', title: 'Unauthorized', status: 401 })])
    const onUnauthorized = vi.fn()
    const api = createApiClient({ fetch, onUnauthorized })

    await expect(api.get('/api/v1/apps')).rejects.toMatchObject({ status: 401, isUnauthorized: true })
    expect(onUnauthorized).toHaveBeenCalledTimes(1)
    expect(onUnauthorized.mock.calls[0]?.[0]).toBeInstanceOf(ApiError)
  })

  it('reports a successful write through onMutated; reads and failed writes are not', async () => {
    const { fetch } = fakeFetch([json({}), json({}), problem(409, { title: 'Busy', status: 409 })])
    const onMutated = vi.fn()
    const api = createApiClient({ fetch, onMutated })

    await api.get('/api/v1/apps')
    expect(onMutated).not.toHaveBeenCalled()
    await api.post('/api/v1/runs/{id}/resume', { path: { id: 'r' } } as never)
    expect(onMutated).toHaveBeenCalledTimes(1)
    await api.post('/api/v1/runs/{id}/resume', { path: { id: 'r' } } as never).catch(() => undefined)
    expect(onMutated).toHaveBeenCalledTimes(1)
  })

  it('wraps network failures as ApiError with status 0', async () => {
    const fetch = vi.fn(async () => {
      throw new TypeError('Failed to fetch')
    }) as unknown as typeof globalThis.fetch
    const api = createApiClient({ fetch })
    await expect(api.get('/api/v1/health')).rejects.toMatchObject({ status: 0, type: NETWORK_ERROR_TYPE, detail: undefined, message: 'The ProtoNeo server does not answer' })
  })

  it('says whether a request reached the server: a proxy\'s empty 5xx did not, a refusal did', async () => {
    const onUnreachable = vi.fn()
    const onReached = vi.fn()
    const { fetch } = fakeFetch([
      new Response('', { status: 502, headers: { 'content-type': 'text/html' } }),
      new Response(null, { status: 500 }),
      json({ type: 'urn:protoneo:error:not-found', title: 'Not Found', status: 404, detail: 'no run' }, 404, 'application/problem+json'),
      new Response('Internal Server Error', { status: 500, headers: { 'content-type': 'text/plain' } }),
    ])
    const api = createApiClient({ fetch, onUnreachable, onReached })
    for (let i = 0; i < 4; i++) await api.get('/api/v1/health').catch(() => undefined)
    expect(onUnreachable).toHaveBeenCalledTimes(2)
    expect(onReached).toHaveBeenCalledTimes(2)
  })

  it('posts a JSON body and reads the answer as an event stream; deletes without a body', async () => {
    const sse = new Response('data: {"event":"started"}\n\ndata: {"event":"done"}\n\n', { headers: { 'content-type': 'text/event-stream' } })
    const { fetch, calls } = fakeFetch([sse, new Response(null, { status: 204 })])
    const api = createApiClient({ fetch })

    const events: string[] = []
    for await (const m of api.streamPost('/api/v1/conversations/{conversation_id}/exchanges', {
      path: { conversation_id: 'c1' },
      body: { question: 'Why?', span_ids: [], quote: null },
    })) events.push(m.data)
    const gone = await api.delete('/api/v1/sources/{id}/notes/{note_id}', { path: { id: 's1', note_id: 'n1' } })

    expect(calls[0]?.init.method).toBe('POST')
    expect((calls[0]?.init.headers as Headers).get('content-type')).toBe('application/json')
    expect(calls[0]?.init.body).toBe('{"question":"Why?","span_ids":[],"quote":null}')
    expect(events).toEqual(['{"event":"started"}', '{"event":"done"}'])
    expect(calls[1]?.init.method).toBe('DELETE')
    expect(gone).toBeUndefined()
  })

  it('builds URLs for elements that fetch by themselves', () => {
    const api = createApiClient({ fetch: vi.fn() as unknown as typeof fetch })
    expect(api.url('/api/v1/sources/{id}/file', { path: { id: 's 1' } })).toBe('/api/v1/sources/s%201/file')
  })

  it('deduplicates concurrent GET calls and supports patch, delete, and streamPost', async () => {
    let resolveHealth!: (res: Response) => void
    const pendingHealth = new Promise<Response>((r) => {
      resolveHealth = r
    })
    const calls: Call[] = []
    const sseStream = new ReadableStream({
      start(ctrl) {
        ctrl.enqueue(new TextEncoder().encode('event: delta\ndata: {"text":"hi"}\n\n'))
        ctrl.close()
      },
    })
    const fn = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      calls.push({ url: String(input), init: init ?? {} })
      if (String(input) === '/api/v1/health') return pendingHealth
      if (init?.method === 'PATCH') return Promise.resolve(json({ note_id: 'n1', body: 'updated' }))
      if (init?.method === 'DELETE') return Promise.resolve(new Response(null, { status: 204 }))
      return Promise.resolve(new Response(sseStream, { status: 200, headers: { 'content-type': 'text/event-stream' } }))
    })
    const api = createApiClient({ fetch: fn as unknown as typeof fetch })

    const p1 = api.get('/api/v1/health')
    const p2 = api.get('/api/v1/health')
    resolveHealth(json({ status: 'ok' }))
    const [r1, r2] = await Promise.all([p1, p2])
    expect(r1).toEqual({ status: 'ok' })
    expect(r2).toEqual({ status: 'ok' })
    expect(calls.filter((c) => c.url === '/api/v1/health')).toHaveLength(1)

    await api.patch('/api/v1/sources/{id}/notes/{note_id}', {
      path: { id: 's1', note_id: 'n1' },
      body: { body: 'updated' },
    })
    expect(calls.find((c) => c.init.method === 'PATCH')?.url).toBe('/api/v1/sources/s1/notes/n1')

    await api.delete('/api/v1/sources/{id}/notes/{note_id}', { path: { id: 's1', note_id: 'n1' } })
    expect(calls.find((c) => c.init.method === 'DELETE')?.url).toBe('/api/v1/sources/s1/notes/n1')

    const frames = []
    for await (const frame of api.streamPost('/api/v1/conversations/{conversation_id}/exchanges', {
      path: { conversation_id: 'c1' },
      body: { question: 'What is measured?', span_ids: [] },
    })) {
      frames.push(frame)
    }
    expect(frames).toEqual([{ event: 'delta', id: null, data: '{"text":"hi"}' }])
  })
})

describe('token bootstrap', () => {
  it('sends the URL token as bearer and strips it after the first success', async () => {
    const win = fakeWindow('http://127.0.0.1:3000/review?token=secret&tab=2#top')
    const auth = createTokenBootstrap(win)
    const { fetch, calls } = fakeFetch([json({ status: 'ok' }), json({ status: 'ok' })])
    const api = createApiClient({ fetch, auth })

    await api.get('/api/v1/health')
    expect((calls[0]?.init.headers as Headers).get('authorization')).toBe('Bearer secret')
    expect(win.history.replaceState).toHaveBeenCalledTimes(1)
    expect(win.location.href).toBe('http://127.0.0.1:3000/review?tab=2#top')

    await api.get('/api/v1/health')
    expect(win.history.replaceState).toHaveBeenCalledTimes(1)
  })

  it('does not strip the token when the call fails', async () => {
    const win = fakeWindow('http://127.0.0.1:5002/?token=bad')
    const { fetch } = fakeFetch([problem(401, { type: 'urn:x:auth', title: 'Unauthorized', status: 401 })])
    const api = createApiClient({ fetch, auth: createTokenBootstrap(win) })
    await expect(api.get('/api/v1/health')).rejects.toBeInstanceOf(ApiError)
    expect(win.history.replaceState).not.toHaveBeenCalled()
  })

  it('relies on the cookie when the URL has no token', async () => {
    const win = fakeWindow('http://127.0.0.1:5002/')
    const { fetch, calls } = fakeFetch([json({ status: 'ok' })])
    await createApiClient({ fetch, auth: createTokenBootstrap(win) }).get('/api/v1/health')
    expect((calls[0]?.init.headers as Headers).has('authorization')).toBe(false)
    stripUrlToken(win)
    expect(win.history.replaceState).not.toHaveBeenCalled()
  })
})
