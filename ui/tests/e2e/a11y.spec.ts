// Accessibility gate using @axe-core/playwright across Home, Papers, Settings,
// and Desk in both light and dark themes, plus the command palette and shortcuts.
import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'

const PAPER = fileURLToPath(
  new URL('../../../tests/fixtures/sources/synthetic_systems_paper.md', import.meta.url),
)
const AUTH = { Authorization: 'Bearer smoke-token' }

async function checkNoSeriousA11y(page: Page, contextLabel: string): Promise<void> {
  // Let entrance motion settle first: axe measures contrast as painted, mid-fade included.
  await page.evaluate(() =>
    Promise.all(
      document
        .getAnimations()
        .filter((a) => Number.isFinite(a.effect?.getComputedTiming().endTime ?? Infinity))
        .map((a) => a.finished.catch(() => undefined)),
    ),
  )
  const results = await new AxeBuilder({ page }).analyze()
  const bad = results.violations.filter(
    (v) => v.impact === 'serious' || v.impact === 'critical',
  )
  expect(
    bad.map((v) => `${v.impact}: ${v.id} (${v.help}) -> ${v.nodes.map((n) => n.html).join(' | ')}`),
    `a11y violations on ${contextLabel}`,
  ).toEqual([])
}

test('Home, Papers, Settings, Desk, and command palette have zero serious or critical axe violations', async ({
  page,
  request,
}) => {
  // Upload a synthetic submission for Desk.
  const subForm = new FormData()
  subForm.append('files', new File([await readFile(PAPER)], 'paper.md', { type: 'text/markdown' }))
  subForm.set('title', 'Synthetic accessibility paper')
  subForm.set('fast', '1')
  const subRes = await request.post('/api/v1/apps/review/programs/self_check/submissions', {
    headers: AUTH,
    multipart: subForm,
  })
  expect(subRes.status()).toBe(201)
  const sub = await subRes.json()
  const subId: string = sub.submission.submission_id
  const srcId: string = sub.sources[0].source_id

  // Wait for source parsing to reach ready.
  for (let i = 0; i < 40; i++) {
    const polled = await (await request.get(`/api/v1/sources/${srcId}`, { headers: AUTH })).json()
    if (polled.status === 'ready') break
    await new Promise((r) => setTimeout(r, 250))
  }

  await page.goto('/?token=smoke-token')
  await expect(page.getByRole('heading', { name: 'Home', level: 1 })).toBeVisible()

  const surfaces = [
    { name: 'Home', path: '/', heading: 'Home' },
    { name: 'Papers', path: '/review', heading: 'Papers' },
    { name: 'Settings', path: '/settings/appearance', heading: 'Settings' },
    { name: 'Desk', path: `/review/submissions/${subId}`, heading: 'Synthetic accessibility paper' },
  ]

  for (const theme of ['light', 'dark'] as const) {
    await page.evaluate((t) => {
      window.localStorage.setItem('protoneo.theme', t)
      document.documentElement.setAttribute('data-theme', t)
    }, theme)

    for (const s of surfaces) {
      await page.goto(s.path)
      await expect(page.getByRole('heading', { name: s.heading, level: 1 })).toBeVisible({ timeout: 30_000 })
      await expect(page.locator('.pn-skeleton')).toHaveCount(0, { timeout: 15_000 })
      await checkNoSeriousA11y(page, `${s.name} (${theme})`)
    }
  }

  // Command palette (Ctrl+K) and Keyboard shortcuts (?) overlays.
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Home', level: 1 })).toBeVisible()
  await page.keyboard.press('Control+k')
  await expect(page.getByRole('dialog', { name: 'Jump to…' })).toBeVisible()
  await checkNoSeriousA11y(page, 'CommandPalette')
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog', { name: 'Jump to…' })).toHaveCount(0)

  await page.keyboard.press('Shift+Slash')
  await expect(page.getByRole('dialog', { name: 'Keyboard shortcuts' })).toBeVisible()
  await checkNoSeriousA11y(page, 'ShortcutsDialog')
})
