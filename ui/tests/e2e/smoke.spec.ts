// One end-to-end pass through the product (S5.06): upload the synthetic
// paper, launch a review under the self-check program, wait for the scripted
// panel to finish, open the report, follow a citation into the source, and
// export Markdown.
import { expect, test, type Page } from '@playwright/test'
import { fileURLToPath } from 'node:url'

const PAPER = fileURLToPath(new URL('../../../tests/fixtures/sources/synthetic_systems_paper.md', import.meta.url))

/** Upload the paper as the submission under the chosen program and wait until it can start. */
async function submit(page: Page): Promise<void> {
  await page.locator('.intake input[type=file]').setInputFiles(PAPER)
  await page.getByRole('button', { name: 'Upload and check' }).click()
  await expect(page.getByRole('button', { name: 'Start review' })).toBeEnabled({ timeout: 60_000 })
}

test('launch a review, read the report, export it', async ({ page }) => {
  await page.goto('/?token=smoke-token')
  await expect(page.getByRole('heading', { name: 'Reviews', level: 1 })).toBeVisible()

  await page.getByRole('link', { name: 'New review' }).first().click()
  await page.getByText('Pre-submission self-check').click()
  await submit(page)
  await expect(page.locator('.cast .seat').first()).toBeVisible()
  await page.getByLabel('Chair this review').uncheck()
  await page.getByRole('button', { name: 'Start review' }).click()

  await expect(page.getByText('Report ready')).toBeVisible({ timeout: 120_000 })
  await page.getByRole('tab', { name: 'Report' }).click()
  await expect(page.locator('#dec-h')).toBeVisible()
  await expect(page.locator('.grid tbody tr').first()).toBeVisible()

  const quote = page.locator('.ev .q, .notes .q').first()
  if (await quote.count()) {
    await quote.click()
    await expect(page.locator('.focused[data-span-id]').first()).toBeVisible()
  }

  await page.getByRole('button', { name: 'Export' }).click()
  const download = page.waitForEvent('download')
  await page.getByRole('menu').getByText('Markdown').click()
  const file = await download
  expect(file.suggestedFilename()).toMatch(/\.md$/)
})

// The reviewer path (U3): a venue program with a Linklings review form and
// the reviewer report. Launch in the reviewer role with the policy
// acknowledgment, read the reviewer report, then fill the venue's offline
// form and check the downloaded file carries the ledger's rating.
const FORM = fileURLToPath(new URL('../../../tests/fixtures/forms/linklings_synthetic.txt', import.meta.url))
const AUTH = { Authorization: 'Bearer smoke-token' }
const MERIT = ['1. REJECT: The paper should not appear.', '2. BORDERLINE: The paper could go either way.', '3. ACCEPT: The paper should appear.']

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
  await page.getByRole('button', { name: 'Start review' }).click()
  await page.getByText('I have read this').click()
  await page.getByRole('button', { name: 'Acknowledge and start' }).click()

  await expect(page.getByText('Report ready')).toBeVisible({ timeout: 120_000 })
  await page.getByRole('tab', { name: 'Report', exact: true }).click()
  await expect(page.getByRole('tab', { name: /Reviewer report/ })).toHaveAttribute('aria-selected', 'true')
  await expect(page.getByText("This job's report")).toBeVisible()
  await expect(page.getByRole('heading', { name: /Comments for the Committee/ })).toBeVisible()
  await expect(page.getByText('Committee only')).toBeVisible()

  await page.getByRole('button', { name: 'Fill venue form' }).click()
  const dialog = page.locator('dialog[open]')
  await dialog.locator('input[type=file]').setInputFiles(FORM)
  await dialog.locator('input[name=block][value=syn001]').click()
  const merit = dialog.locator('li.field', { hasText: 'Overall Merit' })
  await expect(merit.getByText("From the panel's decision")).toBeVisible()
  const rating = (await merit.locator('.pick').innerText()).trim()
  expect(MERIT).toContain(rating)
  const download = dialog.getByRole('button', { name: 'Download filled file' })
  await expect(download).toBeDisabled()
  await dialog.getByLabel('2. Expert').check()
  await expect(download).toBeEnabled()

  const saved = page.waitForEvent('download')
  await download.click()
  const file = await saved
  expect(file.suggestedFilename()).toBe('syn001_offline_review.txt')
  const text = await (await import('node:fs/promises')).readFile((await file.path())!, 'utf-8')
  const block = text.split('<<NEW REVIEW>>').find((b) => b.includes('(syn001)'))!
  const lines = block.split(/\r?\n/)
  expect(lines).toContain(rating)
  expect(lines.filter((l) => MERIT.includes(l))).toEqual([rating])
  expect(lines).toContain('2. Expert')
})

// The chaired path (D-31): the run holds at both gates, a panelist's question to the
// chair can be answered, a question to a panelist reopens the debate, the gate comes
// back after the answer, and a reload at a gate lands on the same gate.
test('chair a review through both gates', async ({ page }) => {
  await page.goto('/review/new?token=smoke-token')
  await page.getByText('Adaptive venue', { exact: false }).first().click()
  await submit(page)
  await expect(page.getByLabel('Intake progress').getByText('Graph')).toBeVisible()
  await expect(page.getByLabel('Intake progress').getByText(/\d+ references?, \d+ flagged/)).toBeVisible()
  await expect(page.getByLabel('Chair this review')).toBeChecked()
  await page.getByRole('button', { name: 'Start review' }).click()

  const bar = page.getByRole('region', { name: 'Chair' })
  await expect(bar.getByRole('heading', { name: 'The independent assessments are in' })).toBeVisible({ timeout: 60_000 })
  await expect(bar.getByText('Waiting for you', { exact: true })).toBeVisible()
  await expect(bar.getByText('None of your items are open.')).toBeVisible()

  await page.reload()
  await expect(bar.getByRole('heading', { name: 'The independent assessments are in' })).toBeVisible({ timeout: 30_000 })
  await bar.getByRole('button', { name: 'Continue to debate' }).click()

  await expect(bar.getByRole('heading', { name: 'The debate has settled what it can' })).toBeVisible({ timeout: 60_000 })
  await bar.getByRole('button', { name: /1 panelist question is waiting/ }).click()
  await bar.getByRole('button', { name: 'Answer', exact: true }).click()
  await bar.getByRole('textbox', { name: 'Your answer' }).fill('Yes, that workload is in scope.')
  await bar.getByRole('button', { name: 'Send answer' }).click()
  await expect(bar.getByText('It goes to the panel when you continue.')).toBeVisible()
  await expect(bar.getByRole('button', { name: /panelist question/ })).toHaveCount(0)
  await expect(bar.getByRole('button', { name: 'Continue to synthesis' })).toBeVisible()

  await page.reload()
  await expect(bar.getByRole('heading', { name: 'The debate has settled what it can' })).toBeVisible({ timeout: 30_000 })

  await page.getByRole('tab', { name: 'Deliberation' }).click()
  const box = page.getByRole('region', { name: 'Intervene' })
  await box.getByText('Question', { exact: true }).click()
  await box.getByLabel('Intervention text').fill('Does this hold for the larger runs?')
  await box.locator('.to label').first().click()
  await box.getByRole('button', { name: 'Send question' }).click()
  await expect(bar.getByText('1 of your items goes to the panel.')).toBeVisible()

  await bar.getByRole('button', { name: 'Send to the panel' }).click()
  await expect(bar.getByRole('heading', { name: 'The debate has settled what it can' })).toBeVisible({ timeout: 60_000 })
  await expect(bar.getByText('None of your items are open.')).toBeVisible()
  await expect(page.getByText("As the source states, on the chair's item.").locator('visible=true').first()).toBeVisible()

  await bar.getByRole('button', { name: 'Continue to synthesis' }).click()
  await expect(page.getByText('Report ready')).toBeVisible({ timeout: 120_000 })
  await expect(bar.getByRole('heading')).toHaveCount(0)
})

// The desk (C5a): at a gate, select words on the paper, ask the panel about them from
// the passage, continue, and the answer lands on the paper without a reload.
test('ask from a passage and see the answer on the paper', async ({ page }) => {
  await page.goto('/review/new?token=smoke-token')
  await page.getByText('Adaptive venue', { exact: false }).first().click()
  await submit(page)
  await page.getByRole('button', { name: 'Start review' }).click()

  const bar = page.getByRole('region', { name: 'Chair' })
  await expect(bar.getByRole('heading', { name: 'The independent assessments are in' })).toBeVisible({ timeout: 60_000 })
  await expect(page.getByRole('tab', { name: 'Paper', exact: true })).toHaveAttribute('aria-selected', 'true')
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
  await expect(passage.getByText('Verified').first()).toBeVisible()

  await passage.getByRole('button', { name: 'Ask', exact: true }).click()
  await passage.getByRole('textbox').fill('Does this hold for the larger runs?')
  await passage.getByRole('button', { name: 'Send question' }).click()
  await expect(passage.getByText('It goes to the panel when you continue.')).toBeVisible()
  await bar.getByRole('button', { name: /Send to the panel|Continue to debate/ }).click()

  const inspector = page.locator('aside.inspect')
  await inspector.getByRole('tab', { name: 'Panel', exact: true }).click()
  const answer = inspector.locator('.entry', { hasText: "As the source states, on the chair's item." }).first()
  await expect(answer).toBeVisible({ timeout: 60_000 })
  await expect.poll(() => page.locator('.span.marked').count()).toBeGreaterThan(before)
  await answer.click()
  await expect(passage.getByRole('region', { name: 'Who cited it' })).toContainText("As the source states, on the chair's item.")
  await expect(page.locator('.span.focused')).toBeVisible()
})
