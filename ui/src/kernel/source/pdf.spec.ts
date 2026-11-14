import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const pdf = vi.hoisted(() => ({
  tasks: [] as { args: Record<string, unknown>; destroy: () => Promise<void>; promise: Promise<unknown> }[],
  workers: [] as { destroy: () => void }[],
}))

vi.mock('pdfjs-dist', () => ({
  GlobalWorkerOptions: {},
  PDFWorker: class {
    destroy = vi.fn()
    constructor() {
      pdf.workers.push(this)
    }
  },
  getDocument: (args: Record<string, unknown>) => {
    const task = { args, destroy: vi.fn(async () => undefined), promise: Promise.resolve({ args }) }
    pdf.tasks.push(task)
    return task
  },
}))
vi.mock('pdfjs-dist/build/pdf.worker.min.mjs?url', () => ({ default: '/worker.mjs' }))

const URL_A = '/api/v1/sources/a/file'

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
})
