// pdf.js loading, kept out of the main chunk. The original file comes from the
// API URL; auth rides on the same-origin session cookie.
// Page canvases are only drawn into, never read back, so they may live on the
// GPU (enableHWA); pdf.js otherwise asks for CPU canvases.
//
// The source store warms a PDF as soon as its row says it is one, while the
// spans are still on their way: the file's bytes and a worker start together,
// and the pane that opens the paper next adopts the document they made.
// A page that expects a paper before any row has come back (a job opening on
// its paper) loads pdf.js and boots a spare worker even earlier, so the bytes
// find a worker ready instead of waiting ~50 ms for one to compile.
// Panes hand their document back through closePdf, and the last one stays
// parsed a while: a reviewer stepping back to the paper they just left (job,
// queue, the job again) sees it drawn without another fetch, worker and parse.
import type { PDFDocumentProxy, PDFWorker } from 'pdfjs-dist'

export type { PDFDocumentProxy, PDFPageProxy } from 'pdfjs-dist'

type PdfJs = typeof import('pdfjs-dist')
type Task = ReturnType<PdfJs['getDocument']>

/** How long a warmed or closed document waits for a pane before it is let go. */
export const KEEP_MS = 30_000

let lib: Promise<PdfJs> | null = null
let warm: { url: string; task: Promise<Task>; timer: ReturnType<typeof setTimeout> } | null = null
let spare: { worker: PDFWorker; timer: ReturnType<typeof setTimeout> } | null = null
let kept: { url: string; doc: PDFDocumentProxy; timer: ReturnType<typeof setTimeout> } | null = null
const urls = new WeakMap<PDFDocumentProxy, string>()

function pdfjs(): Promise<PdfJs> {
  lib ??= Promise.all([import('pdfjs-dist'), import('pdfjs-dist/build/pdf.worker.min.mjs?url')]).then(
    ([pdfjs, worker]) => {
      pdfjs.GlobalWorkerOptions.workerSrc = worker.default
      return pdfjs
    },
    (cause: unknown) => {
      // A failed chunk load (a deploy, a dropped connection) may succeed next time.
      lib = null
      throw cause
    },
  )
  return lib
}

/** The worker was made for this document, so destroying the document takes it along. */
function own(pdf: PdfJs, worker: PDFWorker, source: { data: ArrayBuffer } | { url: string; withCredentials: true }): Task {
  const task = pdf.getDocument({ ...source, worker, enableHWA: true })
  const destroy = task.destroy.bind(task)
  task.destroy = () => destroy().finally(() => worker.destroy())
  return task
}

function dropSpare(): void {
  if (!spare) return
  clearTimeout(spare.timer)
  spare.worker.destroy()
  spare = null
}

/** A new worker. One let go before it starts rejects its own readiness, which no one else awaits. */
function boot(pdf: PdfJs): PDFWorker {
  const fresh = new pdf.PDFWorker()
  fresh.promise.catch(() => undefined)
  return fresh
}

function worker(pdf: PdfJs): PDFWorker {
  if (!spare) return boot(pdf)
  const { worker: ready, timer } = spare
  clearTimeout(timer)
  spare = null
  return ready
}

/** A paper is probably next: have pdf.js and a booted worker waiting for its bytes. */
export function expectPdf(): void {
  if (spare || warm || typeof Worker === 'undefined') return
  pdfjs().then(
    (pdf) => {
      if (spare || warm) return
      spare = { worker: boot(pdf), timer: setTimeout(dropSpare, KEEP_MS) }
    },
    () => undefined,
  )
}

async function early(url: string): Promise<Task> {
  const bytes = fetch(url, { credentials: 'include' }).then(
    (r) => (r.ok ? r.arrayBuffer() : null),
    () => null,
  )
  const pdf = await pdfjs()
  const ready = worker(pdf)
  const data = await bytes
  return own(pdf, ready, data ? { data } : { url, withCredentials: true })
}

function letGo(): void {
  if (!warm) return
  clearTimeout(warm.timer)
  warm.task.then((t) => t.destroy()).catch(() => undefined)
  warm = null
}

export function warmPdf(url: string): void {
  if (warm?.url === url || kept?.url === url || typeof Worker === 'undefined') return
  letGo()
  const task = early(url)
  task.catch(() => undefined)
  warm = { url, task, timer: setTimeout(letGo, KEEP_MS) }
}

/** Opens a PDF, adopting the kept or warmed document when it is this file; the caller then owns it and hands it to closePdf. */
export async function openPdf(url: string): Promise<PDFDocumentProxy> {
  if (kept?.url === url) {
    const { doc, timer } = kept
    clearTimeout(timer)
    kept = null
    return doc
  }
  if (warm?.url === url) {
    const { task, timer } = warm
    clearTimeout(timer)
    warm = null
    return opened(url, (await task).promise)
  }
  const pdf = await pdfjs()
  return opened(url, own(pdf, worker(pdf), { url, withCredentials: true }).promise)
}

async function opened(url: string, doc: Promise<PDFDocumentProxy>): Promise<PDFDocumentProxy> {
  const ready = await doc
  urls.set(ready, url)
  return ready
}

/** A pane is done with its paper: the last one closed is kept a while, worker and all, for a pane that opens it again. */
export function closePdf(doc: PDFDocumentProxy): void {
  if (kept?.doc === doc) return
  const url = urls.get(doc)
  dropKept()
  if (!url) {
    void doc.destroy()
    return
  }
  kept = { url, doc, timer: setTimeout(dropKept, KEEP_MS) }
}

function dropKept(): void {
  if (!kept) return
  clearTimeout(kept.timer)
  void kept.doc.destroy()
  kept = null
}

/** Why a PDF did not open, in plain words, never with the file's address. */
export function pdfFailure(cause: unknown): string {
  const e = (cause ?? {}) as { name?: string; status?: number; missing?: boolean; message?: string }
  if (e.name === 'PasswordException') return 'The file is locked with a password.'
  if (e.name === 'InvalidPDFException' || e.name === 'FormatError') return 'The file is damaged or is not a PDF.'
  if (e.missing || e.status === 404) return 'The server has no file for it.'
  if (e.status) return `The server answered ${e.status} when asked for the file.`
  if (e.name === 'TypeError' || e.name === 'ResponseException') return 'The connection dropped before the file arrived.'
  return 'The viewer stopped while opening the file.'
}
