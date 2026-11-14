// pdf.js loading, kept out of the main chunk. The original file comes from the
// API URL; auth rides on the same-origin session cookie.
// Page canvases are only drawn into, never read back, so they may live on the
// GPU (enableHWA); pdf.js otherwise asks for CPU canvases.
//
// The source store warms a PDF as soon as its row says it is one, while the
// spans are still on their way: the file's bytes and a worker start together,
// and the pane that opens the paper next adopts the document they made.
import type { PDFDocumentProxy, PDFWorker } from 'pdfjs-dist'

export type { PDFDocumentProxy, PDFPageProxy } from 'pdfjs-dist'

type PdfJs = typeof import('pdfjs-dist')
type Task = ReturnType<PdfJs['getDocument']>

/** How long a warmed document waits for a pane before it is let go. */
export const KEEP_MS = 30_000

let lib: Promise<PdfJs> | null = null
let warm: { url: string; task: Promise<Task>; timer: ReturnType<typeof setTimeout> } | null = null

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

function byUrl(pdf: PdfJs, url: string): Task {
  return pdf.getDocument({ url, withCredentials: true, enableHWA: true })
}

/** The worker was made for these bytes, so destroying the document takes it along. */
function byData(pdf: PdfJs, worker: PDFWorker, data: ArrayBuffer): Task {
  const task = pdf.getDocument({ data, worker, enableHWA: true })
  const destroy = task.destroy.bind(task)
  task.destroy = () => destroy().finally(() => worker.destroy())
  return task
}

async function early(url: string): Promise<Task> {
  const bytes = fetch(url, { credentials: 'include' }).then(
    (r) => (r.ok ? r.arrayBuffer() : null),
    () => null,
  )
  const pdf = await pdfjs()
  const worker = new pdf.PDFWorker()
  // A worker let go before it starts rejects its own readiness, which no one else awaits.
  worker.promise.catch(() => undefined)
  const data = await bytes
  if (data) return byData(pdf, worker, data)
  worker.destroy()
  return byUrl(pdf, url)
}

function letGo(): void {
  if (!warm) return
  clearTimeout(warm.timer)
  warm.task.then((t) => t.destroy()).catch(() => undefined)
  warm = null
}

export function warmPdf(url: string): void {
  if (warm?.url === url || typeof Worker === 'undefined') return
  letGo()
  const task = early(url)
  task.catch(() => undefined)
  warm = { url, task, timer: setTimeout(letGo, KEEP_MS) }
}

/** Opens a PDF, adopting the warmed document when it is this file; the caller then owns it. */
export async function openPdf(url: string): Promise<PDFDocumentProxy> {
  if (warm?.url === url) {
    const { task, timer } = warm
    clearTimeout(timer)
    warm = null
    return (await task).promise
  }
  return byUrl(await pdfjs(), url).promise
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
