// Reads asked for in the same moment go out together, as one GET /api/v1/batch.
// The server streams each reply back as soon as it is ready, as a JSON line
// {i, status, type, length} and then exactly `length` body bytes, and each
// read gets the Response it would have had alone, so the client treats it the
// same. A lone read goes out alone, and so does a read the browser may keep
// (the server marks source files, spans and structure cacheable), so batching
// never trades away a cache hit. If the batch itself fails, each read in it
// goes out again alone; a read the stream never answered does too.

export const BATCH_PATH = '/api/v1/batch'
export const BATCH_MEDIA = 'application/x-protoneo-batch'
/** The server's limit on parts in one batch (protoneo/api/v1/batch.py). */
export const BATCH_PARTS = 32
// Mirrors protoneo/api/caching.py: replies the browser keeps for a while.
const KEPT = /^\/api\/v1\/sources\/[^/?]+\/(?:file|spans|structure|figures\/[^/?]+\/image)(?:\?|$)/
// A store's reads often start a few awaits apart; this many microtask turns
// gathers them without waiting on another task.
const HOPS = 8

/** Fetches one full URL as a GET with the client's credentials. */
export type SendGet = (url: string) => Promise<Response>

export interface Batcher {
  /** A GET of `path` (under /api/v1, with its query): alone or in a batch. */
  get(path: string): Promise<Response>
}

interface Waiting {
  path: string
  resolve: (res: Response) => void
  reject: (cause: unknown) => void
}

export const batchable = (path: string): boolean =>
  path.startsWith('/api/v1/') && !path.startsWith(`${BATCH_PATH}?`) && !KEPT.test(path)

function later(fn: () => void, hops: number): void {
  queueMicrotask(() => (hops > 1 ? later(fn, hops - 1) : fn()))
}

export function createBatcher(send: SendGet, baseUrl = ''): Batcher {
  let queue: Waiting[] = []

  function alone(w: Waiting): void {
    send(`${baseUrl}${w.path}`).then(w.resolve, w.reject)
  }

  function flush(): void {
    const parts = queue
    queue = []
    const [only] = parts
    if (only && parts.length === 1) return alone(only)
    for (let k = 0; k < parts.length; k += BATCH_PARTS) void together(parts.slice(k, k + BATCH_PARTS))
  }

  async function together(parts: Waiting[]): Promise<void> {
    const query = parts.map((w) => `path=${encodeURIComponent(w.path)}`).join('&')
    let res: Response
    try {
      res = await send(`${baseUrl}${BATCH_PATH}?${query}`)
    } catch (cause) {
      for (const w of parts) w.reject(cause)
      return
    }
    const open = new Map(parts.entries())
    if (res.ok && res.body && (res.headers.get('content-type') ?? '').startsWith(BATCH_MEDIA)) {
      // Chrome reports a fetch whose own stream script reads to its end as
      // cancelled when the end beats the load's completion. A tee of the body,
      // its other half dropped at once, lets the load finish as it should.
      void res.clone().body?.cancel().catch(() => undefined)
      try {
        for await (const [i, reply] of readParts(res.body)) {
          open.get(i)?.resolve(reply)
          open.delete(i)
        }
      } catch {
        // A stream cut short: what it did not answer goes out alone below.
      }
    } else {
      await res.body?.cancel().catch(() => undefined)
    }
    for (const w of open.values()) alone(w)
  }

  return {
    get(path) {
      return new Promise<Response>((resolve, reject) => {
        queue.push({ path, resolve, reject })
        if (queue.length === 1) later(flush, HOPS)
      })
    },
  }
}

interface Head {
  i: number
  status: number
  type: string
  length: number
}

const NO_BODY = new Set([204, 205, 304])

function joined(a: Uint8Array, b: Uint8Array): Uint8Array {
  const out = new Uint8Array(a.length + b.length)
  out.set(a)
  out.set(b, a.length)
  return out
}

function headOf(line: string): Head {
  const head = JSON.parse(line) as Head
  if (!Number.isSafeInteger(head.i) || !Number.isSafeInteger(head.length) || head.length < 0) {
    throw new SyntaxError(`not a batch frame: ${line}`)
  }
  return head
}

/** The parts of a batch reply, each as the Response it stands for, as they arrive.
 * Each body is copied once, into a buffer of its stated length. A stream that
 * ends inside a frame just ends: the caller sends what it did not answer again. */
export async function* readParts(body: ReadableStream<Uint8Array>): AsyncGenerator<[number, Response]> {
  const reader = body.getReader()
  const text = new TextDecoder()
  let ended = false
  const next = async (): Promise<Uint8Array | null> => {
    const { done, value } = await reader.read()
    ended = done
    return done ? null : value
  }
  let rest: Uint8Array = new Uint8Array(0)
  try {
    while (true) {
      let nl = rest.indexOf(10)
      while (nl < 0) {
        const chunk = await next()
        if (!chunk) return
        rest = joined(rest, chunk)
        nl = rest.indexOf(10)
      }
      const head = headOf(text.decode(rest.subarray(0, nl)))
      const bytes = new Uint8Array(head.length)
      let filled = Math.min(head.length, rest.length - nl - 1)
      bytes.set(rest.subarray(nl + 1, nl + 1 + filled))
      rest = rest.subarray(nl + 1 + filled)
      while (filled < head.length) {
        const chunk = await next()
        if (!chunk) return
        const n = Math.min(chunk.length, head.length - filled)
        bytes.set(chunk.subarray(0, n), filled)
        filled += n
        rest = chunk.subarray(n)
      }
      const init = { status: head.status, headers: { 'content-type': head.type } }
      yield [head.i, new Response(NO_BODY.has(head.status) ? null : bytes, init)]
    }
  } finally {
    // Only a stream left unread is cancelled, which stops its request.
    if (!ended) await reader.cancel().catch(() => undefined)
  }
}
