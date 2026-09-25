import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import HumanTurnForm from './HumanTurnForm.vue'
import { contract } from './schemaForm.fixture'

let app: App | null = null
let host: HTMLElement | null = null

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
})

function mount() {
  const submitted: Record<string, unknown>[] = []
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({
    render: () => h(HumanTurnForm, { schema: contract, onSubmit: (p: Record<string, unknown>) => submitted.push(p) }),
  })
  app.mount(host)
  return { root: host, submitted }
}

async function type(el: Element | null, value: string) {
  const input = el as HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement
  input.value = value
  input.dispatchEvent(new Event(input instanceof HTMLSelectElement ? 'change' : 'input'))
  await nextTick()
}

async function submit(root: HTMLElement) {
  root.querySelector('form')!.dispatchEvent(new Event('submit', { cancelable: true }))
  await nextTick()
}

describe('HumanTurnForm', () => {
  it('renders one control per schema field', () => {
    const { root } = mount()
    expect(root.querySelector('textarea#sf-summary')).not.toBeNull()
    expect(root.querySelector('input#sf-label[type=text]')).not.toBeNull()
    expect(root.querySelector('input#sf-score[type=number]')!.getAttribute('step')).toBe('1')
    expect(root.querySelector('input#sf-confidence[type=number]')!.getAttribute('max')).toBe('1')
    expect(root.querySelector('input#sf-agree[type=checkbox]')).not.toBeNull()
    expect([...root.querySelectorAll('select#sf-verdict option')].map((o) => o.textContent)).toEqual(['Choose', 'accept', 'reject'])
    // The array of objects starts with one item (minItems 1) with its own fields.
    expect(root.querySelector('textarea#sf-claims-0-text')).not.toBeNull()
    expect(root.querySelector('textarea#sf-extra')).not.toBeNull()
  })

  it('blocks the response until required fields are filled', async () => {
    const { root, submitted } = mount()
    await submit(root)
    expect(submitted).toEqual([])
    const alerts = [...root.querySelectorAll('[role=alert]')].map((a) => a.textContent?.trim())
    expect(alerts).toContain('Required.')
    expect(alerts).toContain('3 fields need attention.')
  })

  it('emits the payload built from the inputs', async () => {
    const { root, submitted } = mount()
    await type(root.querySelector('#sf-summary'), 'Clear and well argued')
    await type(root.querySelector('#sf-score'), '4')
    await type(root.querySelector('#sf-verdict'), '0')
    await type(root.querySelector('#sf-claims-0-text'), 'First claim')
    // Add buttons in DOM order: one per claim's tags, then the claims list's own.
    const addButtons = () => [...root.querySelectorAll('button')].filter((b) => b.textContent?.trim() === 'Add item')
    addButtons().at(-1)!.click()
    await nextTick()
    await type(root.querySelector('#sf-claims-1-text'), 'Second claim')
    addButtons()[1]!.click()
    await nextTick()
    await type(root.querySelector('#sf-claims-1-tags-0'), 'method')
    ;(root.querySelector('#sf-agree') as HTMLInputElement).click()
    await nextTick()
    await submit(root)

    expect(submitted).toEqual([
      {
        summary: 'Clear and well argued',
        score: 4,
        agree: true,
        verdict: 'accept',
        claims: [{ text: 'First claim', tags: [] }, { text: 'Second claim', tags: ['method'] }],
      },
    ])
  })
})
