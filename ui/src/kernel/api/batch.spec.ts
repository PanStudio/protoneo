import { describe, expect, it, vi } from 'vitest'
import { BATCH_MEDIA } from './batch'
import { createApiClient } from './client'
import { ApiError } from './problem'

type Part = [i: number, status: number, type: string, body: string]

const enc = new TextEncoder()
const frame = ([i, status, type, body]: Part) => {
  const bytes = enc.encode(body)
  const head = enc.encode(`${JSON.stringify({ i, status, type, length: bytes.length })}\n`)
  const out = new Uint8Array(head.length + bytes.length)
  out.set(head)
  out.set(bytes, head.length)
  return out
}

/** A batch reply, sent in chunks of `size` bytes so frames split across reads;
 * `drop` bytes are cut off its end, as when a stream stops short. */
function batchReply(parts: Part[], size = 7, drop = 0): Response {
  const whole = parts.map(frame).reduce((a, b) => {
    const out = new Uint8Array(a.length + b.length)
    out.set(a)
    out.set(b, a.length)
    return out
  }, new Uint8Array(0))
  const all = whole.subarray(0, whole.length - drop)
  const stream = new ReadableStream<Uint8Array>({
    start(c) {
      for (let k = 0; k < all.length; k += size) c.enqueue(all.slice(k, k + size))
      c.close()
    },
  })
  return new Response(stream, { status: 200, headers: { 'content-type': BATCH_MEDIA } })
}

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })

function client(answer: (url: string) => Response) {
  const urls: string[] = []
  const fetch = vi.fn(async (input: RequestInfo | URL) => {
    urls.push(String(input))
    return answer(String(input))
  })
  const onReached = vi.fn()
  const api = createApiClient({ fetch: fetch as unknown as typeof window.fetch, batch: true, onReached })
  return { api, urls, onReached }
}

const pathsOf = (url: string) => new URL(url, 'http://x').searchParams.getAll('path')

describe('batched reads', () => {
  it('sends reads asked for together as one request and gives each its own answer', async () => {
    const { api, urls, onReached } = client((url) => {
      expect(pathsOf(url)).toEqual(['/api/v1/runs?limit=2', '/api/v1/sources/a%2Fb', '/api/v1/apps'])
      return batchReply([
        [2, 200, 'application/json', '{"items":["app"]}'],
        [1, 404, 'application/problem+json', '{"type":"urn:x","title":"Not found","status":404,"detail":"no a/b"}'],
        [0, 200, 'application/json', '{"items":[],"next_cursor":null}'],
      ])
    })

    const [runs, source, apps] = await Promise.allSettled([
      api.get('/api/v1/runs', { query: { limit: 2 } }),
      api.get('/api/v1/sources/{id}', { path: { id: 'a/b' } }),
      api.get('/api/v1/apps'),
    ])

    expect(urls).toHaveLength(1)
    expect(urls[0]).toMatch(/^\/api\/v1\/batch\?/)
    expect(runs).toEqual({ status: 'fulfilled', value: { items: [], next_cursor: null } })
    expect(apps).toEqual({ status: 'fulfilled', value: { items: ['app'] } })
    expect(source.status).toBe('rejected')
    const error = (source as PromiseRejectedResult).reason as ApiError
    expect(error).toBeInstanceOf(ApiError)
    expect(error.problem).toMatchObject({ status: 404, detail: 'no a/b' })
    expect(onReached).toHaveBeenCalledTimes(3)
  })

  it('gathers reads that start a few awaits apart', async () => {
    const { api, urls } = client(() =>
      batchReply([
        [0, 200, 'application/json', '{"n":0}'],
        [1, 200, 'application/json', '{"n":1}'],
      ]),
    )
    const first = api.get('/api/v1/health')
    await Promise.resolve()
    await Promise.resolve()
    const second = api.get('/api/v1/apps')
    expect(await Promise.all([first, second])).toEqual([{ n: 0 }, { n: 1 }])
    expect(urls).toHaveLength(1)
  })

  it('sends a lone read, a read the browser keeps, and an abortable read alone', async () => {
    const { api, urls } = client((url) => json({ url }))
    await api.get('/api/v1/health')
    await Promise.all([
      api.get('/api/v1/sources/{id}/spans', { path: { id: 's1' } }),
      api.get('/api/v1/sources/{id}/structure', { path: { id: 's1' } }),
      api.get('/api/v1/apps', { signal: new AbortController().signal }),
    ])
    expect(urls.sort()).toEqual(['/api/v1/apps', '/api/v1/health', '/api/v1/sources/s1/spans', '/api/v1/sources/s1/structure'])
  })

  it('sends each read alone when the batch fails or its stream stops short', async () => {
    let batches = 0
    const { api, urls } = client((url) => {
      if (!url.startsWith('/api/v1/batch')) return json({ alone: url })
      batches += 1
      return batches === 1
        ? json({ type: 'about:blank', title: 'Not Found', status: 404 }, 404)
        : batchReply(
            [
              [1, 200, 'application/json', '{"in":"batch"}'],
              [0, 200, 'application/json', '{"cut":"inside this reply"}'],
            ],
            7,
            5,
          )
    })
    const failed = await Promise.all([api.get('/api/v1/health'), api.get('/api/v1/apps')])
    expect(failed).toEqual([{ alone: '/api/v1/health' }, { alone: '/api/v1/apps' }])
    const short = await Promise.all([api.get('/api/v1/health'), api.get('/api/v1/apps')])
    expect(short).toEqual([{ alone: '/api/v1/health' }, { in: 'batch' }])
    expect(urls.filter((u) => u.startsWith('/api/v1/batch'))).toHaveLength(2)
  })
})
