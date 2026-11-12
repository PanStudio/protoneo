// Page rasterizing runs on the main thread in 15 ms slices, one per frame, so
// two pages drawing at once spend two slices of every frame. The queue draws one
// page at a time, nearest the view first; a page that scrolls away while it
// waits drops out and costs nothing.

export interface RenderTicket {
  cancel(): void
}

interface Job {
  run: () => Promise<void>
  /** Lower draws sooner; read when the job is picked, so it reflects the scroll then. */
  rank: () => number
  done: boolean
}

export interface RenderQueue {
  enqueue(run: () => Promise<void>, rank: () => number): RenderTicket
  readonly pending: number
}

export function createRenderQueue(limit = 1): RenderQueue {
  const waiting: Job[] = []
  let running = 0

  function pump(): void {
    while (running < limit && waiting.length) {
      let best = 0
      let bestRank = Infinity
      waiting.forEach((job, i) => {
        const rank = job.rank()
        if (rank < bestRank) {
          best = i
          bestRank = rank
        }
      })
      const [job] = waiting.splice(best, 1)
      if (!job) return
      running += 1
      void job
        .run()
        .catch(() => undefined)
        .finally(() => {
          job.done = true
          running -= 1
          pump()
        })
    }
  }

  return {
    enqueue(run, rank) {
      const job: Job = { run, rank, done: false }
      waiting.push(job)
      queueMicrotask(pump)
      return {
        cancel() {
          const i = waiting.indexOf(job)
          if (i >= 0) waiting.splice(i, 1)
        },
      }
    },
    get pending() {
      return waiting.length
    },
  }
}

/** One queue for every PDF on screen: they share one main thread. */
export const pageRenders = createRenderQueue(1)
