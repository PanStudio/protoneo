import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, reactive, type App } from 'vue'
import type { ApiClient } from '../../../kernel/api/client'
import { ApiError } from '../../../kernel/api/problem'
import { kernelServicesKey } from '../../../kernel/services'
import type { Answer, WorksheetField } from './api'
import TextAnswer from './TextAnswer.vue'
import { useWorksheet } from './useWorksheet'

let app: App | null = null
let host: HTMLElement | null = null

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
})

const DRAFT = 'The super-linear claim rests on one run.'

type Body = { value?: Answer | null; confirmed?: boolean; discard_suggestion?: boolean }

// Given an api, saves go through the worksheet's own setField, wired as the worksheet wires it.
function mount(over: Partial<WorksheetField> = {}, api?: ApiClient) {
  const field = reactive({
    fieldId: 'weaknesses', question: 'Weaknesses', instructions: '', kind: 'text', required: true, options: [],
    value: DRAFT, origin: 'panel', confirmed: false, panelValue: DRAFT, panelSpread: null, panelLabel: null,
    citations: [], suggestion: null, revising: false, reviseError: null, draftSha: null, criterionId: null, seats: {}, ...over,
  } as WorksheetField)
  const sets: unknown[] = []
  host = document.createElement('div')
  document.body.appendChild(host)
  const Host = defineComponent({
    setup() {
      const ws = api ? useWorksheet('job_1') : null
      const onSet = (id: string, body: Body, done?: (ok: boolean) => void) => {
        sets.push(body)
        if (ws) void ws.setField(id, body).then((ok) => done?.(ok))
      }
      return () => h(TextAnswer, { field, activeSpan: null, inputId: 'f-w', onSet })
    },
  })
  app = createApp(Host)
  if (api) app.provide(kernelServicesKey, { api, apps: [] } as never)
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

  it('sends a save again after the first one failed', async () => {
    const put = vi
      .fn()
      .mockRejectedValueOnce(new ApiError({ type: 'about:blank', title: 'Server error', status: 503, detail: 'the store is busy' }))
      .mockResolvedValue({ status: 'draft', fields: [] })
    const { root } = mount({}, { put } as unknown as ApiClient)
    await editTo(root, 'My own weaknesses.')
    const settle = () => new Promise((r) => setTimeout(r, 0))

    button(root, 'Save the edit')!.click()
    await settle()
    expect(put).toHaveBeenCalledTimes(1)

    button(root, 'Save the edit')!.click()
    await settle()
    expect(put).toHaveBeenCalledTimes(2)
    expect(put).toHaveBeenLastCalledWith(expect.any(String), expect.objectContaining({ body: expect.objectContaining({ value: 'My own weaknesses.' }) }))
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
