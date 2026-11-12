import { describe, expect, it } from 'vitest'
import { createRenderQueue } from './renderQueue'

function deferred() {
  let resolve!: () => void
  const promise = new Promise<void>((r) => (resolve = r))
  return { promise, resolve }
}

const tick = () => new Promise((r) => setTimeout(r, 0))

describe('createRenderQueue', () => {
  it('draws one page at a time, nearest first, and skips cancelled pages', async () => {
    const queue = createRenderQueue(1)
    const order: string[] = []
    const gates: Record<string, ReturnType<typeof deferred>> = {}
    const job = (name: string) => () => {
      order.push(name)
      const gate = deferred()
      gates[name] = gate
      return gate.promise
    }
    queue.enqueue(job('a'), () => 5)
    await tick()
    const far = queue.enqueue(job('far'), () => 900)
    queue.enqueue(job('near'), () => 10)
    const gone = queue.enqueue(job('gone'), () => 0)
    gone.cancel()
    await tick()
    expect(order).toEqual(['a'])

    gates.a?.resolve()
    await tick()
    expect(order).toEqual(['a', 'near'])

    far.cancel()
    gates.near?.resolve()
    await tick()
    expect(order).toEqual(['a', 'near'])
    expect(queue.pending).toBe(0)
  })

  it('keeps going after a failed draw', async () => {
    const queue = createRenderQueue(1)
    const order: string[] = []
    queue.enqueue(async () => {
      order.push('bad')
      throw new Error('broken page')
    }, () => 0)
    queue.enqueue(async () => {
      order.push('next')
    }, () => 1)
    await tick()
    await tick()
    expect(order).toEqual(['bad', 'next'])
  })
})
