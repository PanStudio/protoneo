// One end-to-end pass through the product (S5.06): upload the synthetic
// paper, launch a review under the self-check program, wait for the scripted
// panel to finish, open the report, follow a citation into the source, and
// export Markdown.
import { expect, test } from '@playwright/test'
import { fileURLToPath } from 'node:url'

const PAPER = fileURLToPath(new URL('../../../tests/fixtures/sources/synthetic_systems_paper.md', import.meta.url))

test('launch a review, read the report, export it', async ({ page }) => {
  await page.goto('/?token=smoke-token')
  await expect(page.getByRole('heading', { name: 'Reviews', level: 1 })).toBeVisible()

  await page.getByRole('link', { name: 'New review' }).first().click()
  await page.locator('input[type=file]').setInputFiles(PAPER)
  await expect(page.getByText('Parsed')).toBeVisible({ timeout: 60_000 })

  await page.getByText('Pre-submission self-check').click()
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
