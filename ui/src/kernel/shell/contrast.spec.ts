import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

interface Oklch {
  l: number
  c: number
  h: number
}

function parseOklch(raw: string): Oklch {
  const m = /oklch\(\s*([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)/.exec(raw)
  if (!m) throw new Error(`Invalid oklch color: ${raw}`)
  return { l: Number(m[1]), c: Number(m[2]), h: Number(m[3]) }
}

function srgbToLinear(c: number): number {
  return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
}

function linearToSrgb(c: number): number {
  const clamped = Math.max(0, Math.min(1, c))
  return clamped <= 0.0031308 ? 12.92 * clamped : 1.055 * clamped ** (1 / 2.4) - 0.055
}

function oklchLuminance({ l, c, h }: Oklch): number {
  const rad = (h * Math.PI) / 180
  const a = c * Math.cos(rad)
  const b = c * Math.sin(rad)
  const l_ = l + 0.3963377774 * a + 0.2158037573 * b
  const m_ = l - 0.1055613458 * a - 0.0638541728 * b
  const s_ = l - 0.0894841775 * a - 1.291485548 * b
  const lc = l_ ** 3
  const mc = m_ ** 3
  const sc = s_ ** 3
  const r = 4.0767416621 * lc - 3.3077115913 * mc + 0.2309699292 * sc
  const g = -1.2684380046 * lc + 2.6097574011 * mc - 0.3413193965 * sc
  const bl = -0.0041960863 * lc - 0.7034186147 * mc + 1.707614701 * sc
  const rl = srgbToLinear(linearToSrgb(r))
  const gl = srgbToLinear(linearToSrgb(g))
  const bll = srgbToLinear(linearToSrgb(bl))
  return 0.2126 * rl + 0.7152 * gl + 0.0722 * bll
}

function contrastRatio(a: Oklch, b: Oklch): number {
  const l1 = oklchLuminance(a)
  const l2 = oklchLuminance(b)
  return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05)
}

function loadTokens(): Record<string, [Oklch, Oklch]> {
  const themeCss = readFileSync(resolve(import.meta.dirname, 'theme.css'), 'utf8')
  const re = /--(pn-[a-z0-9-]+):\s*light-dark\(\s*(oklch\([^)]+\))\s*,\s*(oklch\([^)]+\))\s*\)/g
  const out: Record<string, [Oklch, Oklch]> = {}
  for (const m of themeCss.matchAll(re)) {
    if (!m[1] || !m[2] || !m[3]) continue
    if (m[2].includes('/') || m[3].includes('/')) continue
    out[m[1]] = [parseOklch(m[2]), parseOklch(m[3])]
  }
  // Role tokens alias a palette token (`--pn-accent: var(--pn-ink)`); test what they resolve to.
  for (const m of themeCss.matchAll(/--(pn-[a-z0-9-]+):\s*var\(--(pn-[a-z0-9-]+)\)\s*;/g)) {
    const target = m[2] ? out[m[2]] : undefined
    if (m[1] && target && !out[m[1]]) out[m[1]] = target
  }
  return out
}

describe('theme.css OKLCH WCAG AA contrast', () => {
  const tokens = loadTokens()

  it('meets >= 4.5:1 for text and semantic foregrounds on all primary surfaces in light and dark', () => {
    const fgs = ['pn-text', 'pn-text-muted', 'pn-text-faint', 'pn-accent', 'pn-signal', 'pn-ok', 'pn-warn', 'pn-danger']
    const bgs = ['pn-bg', 'pn-surface', 'pn-surface-muted', 'pn-surface-raised']
    for (const [mode, idx] of [['light', 0], ['dark', 1]] as const) {
      for (const fg of fgs) {
        for (const bg of bgs) {
          const ratio = contrastRatio(tokens[fg]![idx], tokens[bg]![idx])
          expect(ratio, `${mode}: --${fg} on --${bg} = ${ratio.toFixed(2)}`).toBeGreaterThanOrEqual(4.5)
        }
      }
      for (const sem of ['pn-accent', 'pn-signal', 'pn-ok', 'pn-warn', 'pn-danger']) {
        const ratio = contrastRatio(tokens[sem]![idx], tokens[`${sem}-soft`]![idx])
        expect(ratio, `${mode}: --${sem} on --${sem}-soft = ${ratio.toFixed(2)}`).toBeGreaterThanOrEqual(4.5)
      }
      for (let i = 1; i <= 5; i++) {
        const ratio = contrastRatio(tokens[`pn-stance-ink-${i}`]![idx], tokens[`pn-stance-${i}`]![idx])
        expect(ratio, `${mode}: stance ${i} = ${ratio.toFixed(2)}`).toBeGreaterThanOrEqual(4.5)
      }
      // Text set on an ink fill (the one primary button) and ink deepened on hover.
      for (const [fg, bg] of [['pn-on-ink', 'pn-ink'], ['pn-on-ink', 'pn-ink-deep'], ['pn-on-ink', 'pn-ink-press'], ['pn-ink-deep', 'pn-surface']] as const) {
        const ratio = contrastRatio(tokens[fg]![idx], tokens[bg]![idx])
        expect(ratio, `${mode}: --${fg} on --${bg} = ${ratio.toFixed(2)}`).toBeGreaterThanOrEqual(4.5)
      }
    }
  })

  it('meets >= 3.0:1 non-text contrast for authorship ink rules and control borders in light and dark', () => {
    const rules = ['pn-own-you', 'pn-own-panel', 'pn-own-source', 'pn-border-strong']
    const bgs = ['pn-bg', 'pn-surface', 'pn-surface-muted']
    for (const [mode, idx] of [['light', 0], ['dark', 1]] as const) {
      for (const rule of rules) {
        for (const bg of bgs) {
          const ratio = contrastRatio(tokens[rule]![idx], tokens[bg]![idx])
          expect(ratio, `${mode}: --${rule} on --${bg} = ${ratio.toFixed(2)}`).toBeGreaterThanOrEqual(3.0)
        }
      }
    }
  })
})
