import { afterEach, describe, expect, it } from 'vitest'
import { createApp, defineComponent, h, nextTick, ref, type App } from 'vue'
import type { Worksheet } from './api'
import { provideReview, type ReviewContext } from './context'
import RulingBar from './RulingBar.vue'

let app: App | null = null
let host: HTMLElement | null = null

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
})

const SIDES = [
  { side: 'lower' as const, label: 'With the lower', sub: '3 · Moderate', value: '3. Moderate' },
  { side: 'neither' as const, label: 'Neither' },
  { side: 'higher' as const, label: 'With the higher', sub: '5 · Groundbreaking', value: '5. Groundbreaking' },
]

function mount(side: 'lower' | 'neither' | 'higher', unscored: string | null) {
  const sheet = ref({ rulings: { 'criterion:novelty': { side, note: 'Builds on known ideas.', at: '2026-11-14T06:47:09Z' } } } as unknown as Worksheet)
  const went: string[] = []
  const Host = defineComponent({
    setup() {
      provideReview({ sheet, rule: async () => true, goTo: () => {}, goToField: (id: string) => went.push(id) } as unknown as ReviewContext)
      return () => h(RulingBar, { cruxId: 'criterion:novelty', title: 'Novelty', sides: SIDES, unscored })
    },
  })
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp(Host)
  app.mount(host)
  return { root: host, went }
}

describe('RulingBar', () => {
  it('ruling neither on an empty score says the score is yours and goes to it', async () => {
    const { root, went } = mount('neither', 'novelty')
    expect(root.querySelector('.next')?.textContent).toContain('the score is yours to give')
    ;[...root.querySelectorAll('button')].find((b) => b.textContent?.trim() === 'Give your score')!.click()
    await nextTick()
    expect(went).toEqual(['novelty'])
  })

  it('says nothing more once the score is given, or when a side carried its score', () => {
    expect(mount('neither', null).root.querySelector('.next')).toBeNull()
    app?.unmount()
    host?.remove()
    expect(mount('higher', 'novelty').root.querySelector('.next')).toBeNull()
  })
})
