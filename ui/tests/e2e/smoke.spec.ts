// One end-to-end pass through the product (S5.06): upload the synthetic
// paper, launch a review under the self-check program, wait for the scripted
// panel to finish, open the report, follow a citation into the source, and
// export Markdown.
import { expect, test, type Page } from '@playwright/test'
import { fileURLToPath } from 'node:url'
import { readFile } from 'node:fs/promises'

const PAPER = fileURLToPath(new URL('../../../tests/fixtures/sources/synthetic_systems_paper.md', import.meta.url))

/** A leg of the paper's route: a view you open, current when you are on it. */
function leg(page: Page, name: string) {
  return page.getByRole('navigation', { name: 'Views of this paper, along its route' }).getByRole('button', { name: new RegExp(`^${name}\\b`) })
}

/** Upload the paper as the submission under the chosen program and wait until it can start. */
async function submit(page: Page): Promise<void> {
  await page.locator('.intake input[type=file]').setInputFiles(PAPER)
  await page.getByRole('button', { name: 'Upload and check' }).click()
  await expect(page.getByRole('button', { name: 'Start panel' })).toBeEnabled({ timeout: 60_000 })
}

test('launch a review, read the report, export it', async ({ page }) => {
  await page.goto('/?token=smoke-token')
  await expect(page.getByRole('heading', { name: 'Home', level: 1 })).toBeVisible()

  await page.getByRole('link', { name: 'Add papers' }).first().click()
  await page.getByText('Pre-submission self-check').click()
  await submit(page)
  await expect(page.locator('.cast .seat').first()).toBeVisible()
  await page.getByLabel('Chair this review').uncheck()
  await page.getByRole('button', { name: 'Start panel' }).click()

  await expect(page.getByText('Report ready')).toBeVisible({ timeout: 120_000 })
  await leg(page, 'Report').click()
  await expect(page.locator('#dec-h')).toBeVisible()
  await expect(page.locator('.grid tbody tr').first()).toBeVisible()

  const quote = page.locator('.ev .q .quote, .doc .quotes .quote').first()
  if (await quote.count()) {
    await quote.click()
    await expect(page.locator('.focused[data-span-id]').first()).toBeVisible()
  }

  await page.getByRole('button', { name: 'Export', exact: true }).click()
  const download = page.waitForEvent('download')
  await page.getByRole('menu').getByText('Markdown').click()
  const file = await download
  expect(file.suggestedFilename()).toMatch(/\.md$/)
})

// The reviewer path (D-37): a venue program with a Linklings review form. The Your review tab is
// the form: blank ratings with the panel's median, drafts until confirmed, and the download
// carries only what the reviewer took.
const FORM = fileURLToPath(new URL('../../../tests/fixtures/forms/linklings_synthetic.txt', import.meta.url))
const AUTH = { Authorization: 'Bearer smoke-token' }
const MERIT = ['1. REJECT: The paper should not appear.', '2. BORDERLINE: The paper could go either way.', '3. ACCEPT: The paper should appear.']

test('read a batch cohort and export its decisions at a narrow width', async ({ page, request }) => {
  const form = new FormData()
  form.set('program_id', 'self_check')
  form.set('role', 'author')
  form.set('label', 'Synthetic cohort')
  form.set('concurrency', '1')
  form.append('files', new File([await readFile(PAPER)], 'paper.md', { type: 'text/markdown' }))
  const created = await request.post('/api/v1/apps/review/batches', { headers: AUTH, multipart: form })
  expect(created.status()).toBe(201)
  const batch = await created.json()

  await page.goto(`/review/batches/${batch.batch_id}?token=smoke-token`)
  await expect(page.getByRole('heading', { name: 'Cohort', exact: true })).toBeVisible()
  await expect(page.locator('.cohort tbody tr').first().locator('[data-label="Rank"]')).toHaveText('1', { timeout: 120_000 })
  await expect(page.getByRole('heading', { name: 'Calibration', exact: true })).toBeVisible()
  await page.setViewportSize({ width: 400, height: 860 })
  expect(await page.locator('.cohort tbody tr').first().evaluate((el) => getComputedStyle(el).display)).toBe('block')
  expect(await page.locator('.cohort').evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true)
  const saved = page.waitForEvent('download')
  await page.getByRole('link', { name: 'Export CSV', exact: true }).click()
  expect((await saved).suggestedFilename()).toMatch(/\.csv$/)

  await page.goto('/review/compare?program=self_check')
  const sort = page.getByRole('combobox', { name: 'Sort decisions', exact: true })
  await expect(sort).toBeVisible()
  await sort.selectOption({ index: 1 })
  await page.getByRole('button', { name: 'Prepare CSV', exact: true }).click()
  await expect(page.getByRole('link', { name: 'Download CSV', exact: true })).toBeVisible()
  await sort.selectOption({ label: 'Original order' })
  await expect(page.getByRole('button', { name: 'Prepare CSV', exact: true })).toBeVisible()
})

test('review as a reviewer and fill the venue form', async ({ page, request }) => {
  const base = await (await request.get('/api/v1/apps/review/programs/self_check', { headers: AUTH })).json()
  const created = await request.post('/api/v1/apps/review/programs', {
    headers: AUTH,
    data: {
      ...base,
      program_id: 'syn_venue',
      name: 'Synthetic venue',
      kind: 'venue',
      source: 'custom',
      reports: ['author_report', 'reviewer_report'],
      review_form: {
        format: 'linklings',
        fields: [
          { field_id: 'strengths', question: 'Strengths', kind: 'text', required: true, source: 'section', ref: 'strengths' },
          { field_id: 'committee', question: 'Comments for the Committee', kind: 'text', required: false, source: 'section', ref: 'committee' },
          { field_id: 'overall_merit', question: 'Overall Merit', kind: 'choice', required: true, source: 'criterion', ref: 'readiness', options: MERIT, values: [1, 2, 3] },
          { field_id: 'expertise', question: 'Reviewer Expertise', kind: 'choice', required: true, source: 'human', options: ['1. Some familiarity', '2. Expert'] },
        ],
      },
    },
  })
  expect(created.status()).toBe(201)

  await page.goto('/review/new?token=smoke-token')
  await page.getByText('Synthetic venue').click()
  await page.locator('input[name=role][value=reviewer]').check()
  await submit(page)
  await page.getByLabel('Chair this review').uncheck()
  await page.getByRole('button', { name: 'Start panel' }).click()

  await expect(page.getByText('Report ready')).toBeVisible({ timeout: 120_000 })
  await leg(page, 'Your review').click()
  const merit = page.locator('li.field', { hasText: 'Overall Merit' })
  await expect(merit.getByText('Panel median', { exact: true })).toBeVisible()
  await expect(merit.locator('input:checked')).toHaveCount(0)
  await expect(page.locator('li.field', { hasText: 'Strengths' }).getByText('Panel draft')).toBeVisible()
  await expect(page.locator('.missing').getByRole('link')).toHaveText(['Strengths', 'Overall Merit', 'Reviewer Expertise'])
  const download = page.getByRole('button', { name: 'Export the form' })
  await expect(download).toBeDisabled()

  await page.locator('.prompt input[type=file]').setInputFiles(FORM)
  await page.getByLabel(/syn001/).check()
  await page.getByRole('button', { name: 'Use this submission' }).click()
  await page.locator('li.field', { hasText: 'Strengths' }).getByRole('button', { name: 'Accept', exact: true }).click()
  await merit.getByRole('button', { name: 'Use panel median' }).click()
  await expect(merit.locator('input:checked')).toHaveCount(1)
  await page.locator('li.field', { hasText: 'Reviewer Expertise' }).getByText('Expert', { exact: true }).click()
  await expect(page.getByText('Ready to export')).toBeVisible()

  const saved = page.waitForEvent('download')
  await download.click()
  const file = await saved
  expect(file.suggestedFilename()).toBe('syn001_offline_review.txt')
  const text = await (await import('node:fs/promises')).readFile((await file.path())!, 'utf-8')
  const block = text.split('<<NEW REVIEW>>').find((b) => b.includes('(syn001)'))!
  const lines = block.split(/\r?\n/)
  expect(lines.filter((l) => MERIT.includes(l))).toHaveLength(1)
  expect(lines).toContain('2. Expert')
  expect(text).not.toContain('ProtoNeo')
  await expect(page.getByText('Exported', { exact: true })).toBeVisible()
})

// The chaired path (D-36): the run holds at each gate with a prepared agenda, picks go
// to the panel, a panelist's question to the chair can be answered, a question to a
// panelist reopens the debate, and a reload at a gate lands on the same gate.
test('chair a review through its agendas', async ({ page }) => {
  await page.goto('/review/new?token=smoke-token')
  await page.getByText('Adaptive venue', { exact: false }).first().click()
  await submit(page)
  await expect(page.getByLabel('Intake progress').getByRole('button', { name: /Analysis/ })).toBeVisible()
  await expect(page.getByLabel('Intake progress').getByText(/\d+ references?, \d+ flagged/)).toBeVisible()
  await expect(page.getByLabel('Chair this review')).toBeChecked()
  await page.getByLabel('Stop before the synthesis').check()
  await page.getByRole('button', { name: 'Start panel' }).click()

  const bar = page.getByRole('region', { name: 'Chair' })
  const ready = bar.getByRole('link', { name: 'Your agenda is ready' })
  const panelTab = leg(page, 'Panel')
  await expect(ready).toBeVisible({ timeout: 60_000 })
  await page.reload()
  await expect(ready).toBeVisible({ timeout: 30_000 })

  await ready.click()
  await expect(page.getByRole('heading', { name: 'Approve the agenda' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Where the panel split' })).toBeVisible()
  await expect(page.getByText(/At most \d+ debate rounds? can answer these/)).toBeVisible()
  await page.getByRole('button', { name: /^Send \d+ to the panel/ }).click()
  await expect(panelTab).toHaveAttribute('aria-current', 'page')

  // The route's agenda leg names the gate that holds the run; the last of them sits before the synthesis.
  const lastGate = leg(page, 'Agenda').filter({ hasText: /Agenda (\d+) of \1 · waiting for you/ })
  await expect(lastGate).toBeVisible({ timeout: 60_000 })
  await bar.getByRole('button', { name: /1 panelist question is waiting/ }).click()
  await bar.getByRole('button', { name: 'Answer', exact: true }).click()
  await bar.getByRole('textbox', { name: 'Your answer' }).fill('Yes, that workload is in scope.')
  await bar.getByRole('button', { name: 'Send answer' }).click()
  await expect(bar.getByText('It goes to the panel when you send your agenda.')).toBeVisible()
  await expect(bar.getByRole('button', { name: /panelist question/ })).toHaveCount(0)

  await page.reload()
  await expect(lastGate).toBeVisible({ timeout: 30_000 })

  await panelTab.click()
  const box = page.getByRole('region', { name: 'Steer the panel', exact: true })
  await box.getByText('Question', { exact: true }).click()
  await box.getByLabel('Your question for the panel').fill('Does this hold for the larger runs?')
  await box.locator('details.aim > summary').click()
  await box.locator('.to label').first().click()
  await box.getByRole('button', { name: 'Send question' }).click()
  await expect(ready).toBeVisible()

  const steps = page.getByText(/^Step \d+$/)
  const seen = await steps.count()
  await ready.click()
  await expect(page.getByText(/already put to the panel/)).toBeVisible()
  await page.getByRole('button', { name: 'Skip the debate' }).click()
  await expect(panelTab).toHaveAttribute('aria-current', 'page')
  await expect.poll(() => steps.count(), { timeout: 60_000 }).toBeGreaterThan(seen)
  // The timeline folds finished steps; open the debate that just ran to read it.
  const debate = page.getByRole('region', { name: 'Timeline' }).getByRole('button', { name: /Moderated debate/ }).last()
  if ((await debate.getAttribute('aria-expanded')) !== 'true') await debate.click()
  await expect(page.getByText("As the source states, on the chair's item.").locator('visible=true').first()).toBeVisible()

  await ready.click()
  await page.getByRole('button', { name: 'Skip the debate' }).click()
  await expect(page.getByText('Report ready')).toBeVisible({ timeout: 120_000 })
  await expect(bar).toHaveCount(0)
})

// The desk (C5a): at a gate, select words on the paper, ask the panel about them from
// the passage, continue, and the answer lands on the paper without a reload.
test('ask from a passage and see the answer on the paper', async ({ page }) => {
  await page.goto('/review/new?token=smoke-token')
  await page.getByText('Adaptive venue', { exact: false }).first().click()
  await submit(page)
  await page.getByRole('button', { name: 'Start panel' }).click()

  const bar = page.getByRole('region', { name: 'Chair' })
  const ready = bar.getByRole('link', { name: 'Your agenda is ready' })
  await expect(ready).toBeVisible({ timeout: 60_000 })
  await expect(leg(page, 'Paper')).toHaveAttribute('aria-current', 'page')
  const cited = page.locator('.span.marked').first()
  await expect(cited).toBeVisible({ timeout: 30_000 })
  const before = await page.locator('.span.marked').count()

  // Inline text wraps, so drag along one whole line of it.
  await cited.scrollIntoViewIfNeeded()
  const line = await cited.evaluate((el) => {
    const r = [...el.getClientRects()].find((c) => c.width > 200)!
    return { x: r.left, y: r.top + r.height / 2, width: r.width }
  })
  await page.mouse.move(line.x + 4, line.y)
  await page.mouse.down()
  await page.mouse.move(line.x + line.width - 4, line.y, { steps: 6 })
  await page.mouse.up()
  const passage = page.locator('.passage-panel')
  await expect(passage.getByRole('region', { name: 'Who cited it' })).toContainText('claim')
  await expect(passage.locator('.pn-verify.k-match').first()).toBeVisible()
  await expect(passage.locator('.pn-verify.k-match').first()).toHaveAttribute('title', /quotation matches the stored span/)

  await passage.getByRole('button', { name: 'Ask', exact: true }).click()
  await passage.getByRole('textbox').fill('Does this hold for the larger runs?')
  await passage.getByRole('button', { name: 'Send question' }).click()
  await expect(passage.getByText('It goes to the panel when you send your agenda.')).toBeVisible()
  await ready.click()
  await page.getByRole('button', { name: 'Skip the debate' }).click()
  await expect(leg(page, 'Panel')).toHaveAttribute('aria-current', 'page')
  await leg(page, 'Paper').click()

  const inspector = page.locator('aside.inspect')
  // The panel's views fold to one tab while the paper's are open.
  const seats = inspector.getByRole('tab', { name: 'Seats', exact: true })
  await inspector.getByRole('tab', { name: /^Panel: / }).or(seats).first().click()
  await seats.click()
  const answer = inspector.locator('.entry', { hasText: "As the source states, on the chair's item." }).first()
  await expect(answer).toBeVisible({ timeout: 60_000 })
  await expect.poll(() => page.locator('.span.marked').count()).toBeGreaterThan(before)
  await answer.click()
  await expect(passage.getByRole('region', { name: 'Who cited it' })).toContainText("As the source states, on the chair's item.")
  await expect(page.locator('.span.focused')).toBeVisible()
})

// The reading room (D-40): a source opens beside its notes and the reader, the reading keys
// work, and selected text offers to note, ask or quote it.
test('read a source in the reading room', async ({ page, request }) => {
  const file = { name: 'paper.md', mimeType: 'text/markdown', buffer: await readFile(PAPER) }
  const created = await request.post('/api/v1/sources', { headers: AUTH, multipart: { file } })
  expect(created.status()).toBe(202)
  const id = (await created.json()).source_id as string
  const status = async () => (await (await request.get(`/api/v1/sources/${id}`, { headers: AUTH })).json()).status
  await expect.poll(status, { timeout: 60_000 }).toBe('ready')

  await page.goto(`/sources/${id}?token=smoke-token`)
  const views = page.getByRole('tablist', { name: 'Reading views' })
  await expect(views.getByRole('tab')).toHaveCount(4)
  for (const name of ['Passage', 'Ask the source', 'AI text estimate', 'Notes']) await expect(views.getByRole('tab', { name, exact: true })).toBeVisible()
  await expect(page.locator('.span[data-span-id]').first()).toBeVisible({ timeout: 30_000 })

  await page.keyboard.press('?')
  const help = page.getByRole('dialog').filter({ has: page.getByRole('heading', { name: 'Reading keys' }) })
  await expect(help).toContainText('Ask about the selection or passage')
  await page.keyboard.press('Escape')
  await expect(help).toBeHidden()
  await page.keyboard.press('f')
  await expect(page.locator('.room.alone')).toHaveCount(1)
  await page.keyboard.press('Escape')
  await expect(page.locator('.room.alone')).toHaveCount(0)

  await views.getByRole('tab', { name: /^Notes/ }).click()
  await expect(page.getByText(/Private to you|Notes are not available yet/).first()).toBeVisible()

  // Drag along one whole visible line of text.
  const line = await page.locator('.span[data-span-id]').evaluateAll((els) => {
    for (const el of els) {
      const r = [...el.getClientRects()].find((c) => c.width > 200 && c.top > 120 && c.bottom < innerHeight - 40)
      if (r) return { x: r.left, y: r.top + r.height / 2, width: r.width }
    }
    return null
  })
  expect(line).not.toBeNull()
  await page.mouse.move(line!.x + 4, line!.y)
  await page.mouse.down()
  await page.mouse.move(line!.x + line!.width - 4, line!.y, { steps: 6 })
  await page.mouse.up()
  const menu = page.getByRole('menu', { name: 'Selection' })
  await expect(menu.getByRole('menuitem', { name: /^Note/ })).toBeVisible()
  await expect(menu.getByRole('menuitem', { name: 'Quote' })).toBeVisible()
  await menu.getByRole('menuitem', { name: /^Ask the source/ }).click()
  await expect(views.getByRole('tab', { name: 'Ask the source' })).toHaveAttribute('aria-selected', 'true')
  await expect(menu).toBeHidden()
})
