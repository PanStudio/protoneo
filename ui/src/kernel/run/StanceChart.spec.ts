import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, type App } from 'vue'
import type { Criterion } from './adapters'
import type { Roster } from './display'
import StanceChart from './StanceChart.vue'
import type { CriterionTrajectory } from './stances'

let app: App | null = null
let host: HTMLElement | null = null

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
})

const roster: Roster = { label: (id) => id, short: (id) => id, color: () => '#000', resolve: (id) => id, ids: ['a'] }

function mount(phases: { label: string; from: number; to: number }[], seqs: number[]) {
  const trajectory: CriterionTrajectory = {
    criterion: { criterionId: 'merit', title: 'Merit', scale: {} as Criterion['scale'] },
    axis: { min: 1, max: 5, ticks: [], ordered: true },
    series: [{ participantId: 'a', label: 'A', points: seqs.map((seq, i) => ({ seq, y: 3, value: 3, confidence: null, eventId: `e${i}` })) }],
    offScale: 0,
  }
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(StanceChart, { trajectories: [trajectory], roster, maxSeq: phases.at(-1)!.to, phases }) })
  app.mount(host)
  const bands = [...host.querySelectorAll('.phases rect')].map((r) => [Number(r.getAttribute('x')), Number(r.getAttribute('width'))] as const)
  const labels = [...host.querySelectorAll('.phases text')].map((t) => t.textContent?.trim())
  const cx = [...host.querySelectorAll('circle')].map((c) => Number(c.getAttribute('cx')))
  return { bands, labels, cx }
}

describe('StanceChart', () => {
  it('gives each phase an equal band, so a short debate is not squeezed out', () => {
    const { bands, labels, cx } = mount(
      [
        { label: 'independent', from: 0, to: 90 },
        { label: 'moderated debate', from: 90, to: 95 },
        { label: 'moderated debate', from: 95, to: 97 },
        { label: 'synthesize', from: 97, to: 100 },
      ],
      [10, 92],
    )
    const widths = bands.map(([, w]) => w)
    expect(Math.max(...widths) - Math.min(...widths)).toBeLessThan(0.01)
    expect(labels).toEqual(['alone', 'debate', 'debate', 'synthesis'])
    const [debateX, debateW] = bands[1]!
    expect(cx[1]).toBeGreaterThan(debateX)
    expect(cx[1]).toBeLessThan(debateX + debateW)
  })

  it('numbers the bands whose names do not fit', () => {
    const phases = Array.from({ length: 8 }, (_, i) => ({ label: i ? 'moderated debate' : 'independent', from: i * 10, to: i * 10 + 10 }))
    expect(mount(phases, [5]).labels).toEqual(['1', '2', '3', '4', '5', '6', '7', '8'])
  })
})
