import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, reactive, type App } from 'vue'
import type { WorksheetField } from './api'
import TextAnswer from './TextAnswer.vue'

let app: App | null = null
let host: HTMLElement | null = null

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
})

const DRAFT = 'The super-linear claim rests on one run.'

function mount(over: Partial<WorksheetField> = {}) {
  const field = reactive({
    fieldId: 'weaknesses', question: 'Weaknesses', instructions: '', kind: 'text', required: true, options: [],
    value: DRAFT, origin: 'panel', confirmed: false, panelValue: DRAFT, panelSpread: null, panelLabel: null,
    citations: [], suggestion: null, revising: false, reviseError: null, criterionId: null, seats: {}, ...over,
  } as WorksheetField)
  const sets: unknown[] = []
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(TextAnswer, { field, activeSpan: null, inputId: 'f-w', onSet: (_: string, body: unknown) => sets.push(body) }) })
  app.mount(host)
  return { root: host, sets }
}

const button = (root: HTMLElement, name: string) => [...root.querySelectorAll('button')].find((b) => b.textContent?.trim() === name)
const names = (root: HTMLElement) => [...root.querySelectorAll('button')].map((b) => b.textContent?.trim()).filter((n) => n && !n.startsWith('Quote'))

async function editTo(root: HTMLElement, words: string): Promise<HTMLTextAreaElement> {
  button(root, 'Edit')!.click()
  await nextTick()
  await nextTick()
  const box = root.querySelector('textarea')!
  box.dispatchEvent(new Event('focus'))
  box.value = words
  box.dispatchEvent(new Event('input'))
  await nextTick()
  return box
}

describe('TextAnswer editing a draft', () => {
  it('says how to finish an edit, and saving sends it once even after the box blurs', async () => {
    const { root, sets } = mount()
    const box = await editTo(root, 'My own weaknesses.')
    expect(names(root)).toEqual(['Save the edit', 'Cancel', 'Send back to the writer'])

    box.dispatchEvent(new Event('blur'))
    button(root, 'Save the edit')!.click()
    expect(sets).toEqual([{ value: 'My own weaknesses.' }])
  })

  it('cancels with Esc and keeps the draft', async () => {
    const { root, sets } = mount()
    const box = await editTo(root, 'Half a thought')
    box.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await nextTick()
    expect(sets).toEqual([])
    expect(root.querySelector('textarea')).toBeNull()
    expect(root.querySelector('.words')?.textContent).toBe(DRAFT)
    expect(names(root)).toContain('Edit')
  })

  it('offers the draft back once the answer is your edit', () => {
    const { root, sets } = mount({ value: 'My own weaknesses.', origin: 'you' })
    button(root, 'Restore the draft')!.click()
    expect(sets).toEqual([{ value: null }])
  })
})
