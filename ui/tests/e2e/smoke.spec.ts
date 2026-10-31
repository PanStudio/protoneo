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
