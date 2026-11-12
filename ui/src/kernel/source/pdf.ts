// pdf.js loading, kept out of the main chunk. pdf.js fetches the original
// file itself from the API URL; auth rides on the same-origin session cookie.
// Page canvases are only drawn into, never read back, so they may live on the
// GPU (enableHWA); pdf.js otherwise asks for CPU canvases.
import type { PDFDocumentProxy } from 'pdfjs-dist'

export type { PDFDocumentProxy, PDFPageProxy } from 'pdfjs-dist'

export async function openPdf(url: string): Promise<PDFDocumentProxy> {
  const [pdfjs, worker] = await Promise.all([import('pdfjs-dist'), import('pdfjs-dist/build/pdf.worker.min.mjs?url')])
  pdfjs.GlobalWorkerOptions.workerSrc = worker.default
  return pdfjs.getDocument({ url, withCredentials: true, enableHWA: true }).promise
}
