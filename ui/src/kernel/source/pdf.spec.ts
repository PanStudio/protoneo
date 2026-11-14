import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const pdf = vi.hoisted(() => ({
  tasks: [] as { args: Record<string, unknown>; destroy: () => Promise<void>; ended: () => Promise<void>; promise: Promise<unknown> }[],
  workers: [] as { destroy: () => void }[],
}))

vi.mock('pdfjs-dist', () => ({
  GlobalWorkerOptions: {},
  PDFWorker: class {
    // Like pdf.js, a worker let go rejects its own readiness.
    reject: (e: Error) => void = () => undefined
    promise = new Promise<void>((_, reject) => (this.reject = reject))
    destroy = vi.fn(() => this.reject(new Error('Worker was destroyed')))
    constructor() {
      pdf.workers.push(this)
    }
  },
  getDocument: (args: Record<string, unknown>) => {
    // Like pdf.js, a document's destroy goes through its loading task's.
    const ended = vi.fn(async () => undefined)
    const task = { args, destroy: ended, ended, promise: null as unknown as Promise<unknown> }
    task.promise = Promise.resolve({ args, destroy: () => task.destroy() })
    pdf.tasks.push(task)
    return task
  },
}))
vi.mock('pdfjs-dist/build/pdf.worker.min.mjs?url', () => ({ default: '/worker.mjs' }))

const URL_A = '/api/v1/sources/a/file'
const URL_B = '/api/v1/sources/b/file'

beforeEach(() => {
  vi.resetModules()
  pdf.tasks.length = 0
  pdf.workers.length = 0
  vi.stubGlobal('Worker', class {})
  vi.stubGlobal('fetch', vi.fn(async () => new Response(new ArrayBuffer(8))))
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

describe('warmPdf', () => {
  it('hands the warmed paper to the pane that opens it, and its destroy takes the worker along', async () => {
    const { warmPdf, openPdf } = await import('./pdf')
    warmPdf(URL_A)
    warmPdf(URL_A)
    await openPdf(URL_A)

    expect(fetch).toHaveBeenCalledOnce()
    expect(pdf.tasks).toHaveLength(1)
    expect(pdf.tasks[0]!.args.data).toBeInstanceOf(ArrayBuffer)
    await pdf.tasks[0]!.destroy()
    expect(pdf.workers[0]!.destroy).toHaveBeenCalledOnce()

    await openPdf(URL_A)
    expect(pdf.tasks[1]!.args.url).toBe(URL_A)
  })

  it('lets a paper no pane takes go, worker and all', async () => {
    vi.useFakeTimers()
    const { warmPdf, openPdf, KEEP_MS } = await import('./pdf')
    warmPdf(URL_A)
    await vi.advanceTimersByTimeAsync(KEEP_MS)

    expect(pdf.workers[0]!.destroy).toHaveBeenCalledOnce()
    await openPdf(URL_A)
    expect(pdf.tasks.map((t) => t.args.url ?? 'bytes')).toEqual(['bytes', URL_A])
  })

  it('asks for the file by address on the booted worker when the bytes do not come, quietly', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('', { status: 500 })))
    const unhandled = vi.fn()
    process.on('unhandledRejection', unhandled)
    try {
      const { warmPdf, openPdf } = await import('./pdf')
      warmPdf(URL_A)
      await openPdf(URL_A)
      await new Promise((r) => setTimeout(r, 20))
      expect(pdf.workers).toHaveLength(1)
      expect(pdf.workers[0]!.destroy).not.toHaveBeenCalled()
      expect(pdf.tasks.map((t) => t.args.url)).toEqual([URL_A])
      expect(unhandled).not.toHaveBeenCalled()
    } finally {
      process.off('unhandledRejection', unhandled)
    }
  })
})

describe('pdfFailure', () => {
  it('says why in plain words, never with the file address', async () => {
    const { pdfFailure } = await import('./pdf')
    const failed = (name: string, extra: object = {}) => Object.assign(new Error(`Unexpected server response while retrieving PDF "${URL_A}".`), { name, ...extra })
    const said = [
      failed('ResponseException', { status: 500 }),
      failed('ResponseException', { status: 404, missing: true }),
      failed('InvalidPDFException'),
      new TypeError('Failed to fetch'),
    ].map(pdfFailure)
    expect(said).toEqual([
      'The server answered 500 when asked for the file.',
      'The server has no file for it.',
      'The file is damaged or is not a PDF.',
      'The connection dropped before the file arrived.',
    ])
  })
})

describe('expectPdf', () => {
  it('boots a worker before any row comes back, and the warmed paper adopts it', async () => {
    const { expectPdf, warmPdf, openPdf } = await import('./pdf')
    expectPdf()
    await vi.waitFor(() => expect(pdf.workers).toHaveLength(1))
    expectPdf()
    warmPdf(URL_A)
    await openPdf(URL_A)

    expect(pdf.workers).toHaveLength(1)
    expect(pdf.tasks[0]!.args.worker).toBe(pdf.workers[0])
    await pdf.tasks[0]!.destroy()
    expect(pdf.workers[0]!.destroy).toHaveBeenCalledOnce()
  })

  it('hands the spare to a pane opening a paper nobody warmed', async () => {
    const { expectPdf, openPdf } = await import('./pdf')
    expectPdf()
    await vi.waitFor(() => expect(pdf.workers).toHaveLength(1))
    await openPdf(URL_A)

    expect(pdf.tasks[0]!.args).toMatchObject({ url: URL_A, worker: pdf.workers[0] })
    expect(fetch).not.toHaveBeenCalled()
  })

  it('lets a spare no paper takes go', async () => {
    vi.useFakeTimers()
    const { expectPdf, openPdf, KEEP_MS } = await import('./pdf')
    expectPdf()
    await vi.advanceTimersByTimeAsync(KEEP_MS)

    expect(pdf.workers[0]!.destroy).toHaveBeenCalledOnce()
    await openPdf(URL_A)
    expect(pdf.workers).toHaveLength(2)
    expect(pdf.tasks[0]!.args.worker).toBe(pdf.workers[1])
  })
})

describe('closePdf', () => {
  it('hands the paper a pane closed to the next pane that opens it, without a fetch, worker or parse', async () => {
    const { warmPdf, openPdf, closePdf } = await import('./pdf')
    warmPdf(URL_A)
    const doc = await openPdf(URL_A)
    closePdf(doc)
    closePdf(doc)
    warmPdf(URL_A)

    expect(await openPdf(URL_A)).toBe(doc)
    expect(fetch).toHaveBeenCalledOnce()
    expect(pdf.tasks).toHaveLength(1)
    expect(pdf.workers).toHaveLength(1)
    expect(pdf.tasks[0]!.ended).not.toHaveBeenCalled()
  })

  it('keeps only the last paper closed, and lets it go, worker and all, when no pane takes it', async () => {
    vi.useFakeTimers()
    const { openPdf, closePdf, KEEP_MS } = await import('./pdf')
    const a = await openPdf(URL_A)
    const b = await openPdf(URL_B)
    closePdf(a)
    closePdf(b)
    await vi.advanceTimersByTimeAsync(0)

    expect(pdf.tasks[0]!.ended).toHaveBeenCalledOnce()
    expect(pdf.workers[0]!.destroy).toHaveBeenCalledOnce()
    expect(pdf.tasks[1]!.ended).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(KEEP_MS)
    expect(pdf.workers[1]!.destroy).toHaveBeenCalledOnce()
    expect(await openPdf(URL_B)).not.toBe(b)
    expect(pdf.tasks).toHaveLength(3)
  })
})
