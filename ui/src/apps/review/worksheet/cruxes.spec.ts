import { describe, expect, it } from 'vitest'
import type { Criterion, LedgerSnapshot } from '../../../kernel/run/adapters'
import type { Worksheet, WorksheetField } from './api'
import { cappedReason, criterionSplit, fieldSplit, looseCruxes, rulingSaid, sideValue } from './cruxes'

const OPTIONS = ['1. Strong reject: a fatal flaw.', '2. Weak reject', '3. Borderline', '4. Weak accept']
const rating = (seats: Record<string, string>) => ({ fieldId: 'merit', question: 'Overall merit (required)', kind: 'choice', options: OPTIONS, criterionId: 'merit', seats }) as unknown as WorksheetField

describe('crux rulings', () => {
  it('splits a rating into its lowest and highest camps, the rest between', () => {
    const split = fieldSplit(rating({ a: OPTIONS[0]!, b: OPTIONS[2]!, c: OPTIONS[1]!, d: OPTIONS[2]!, e: 'off the form' }))!
    expect(split.low).toMatchObject({ label: '1 · Strong reject', seats: ['a'] })
    expect(split.high).toMatchObject({ option: OPTIONS[2], seats: ['b', 'd'] })
    expect(split.between).toEqual([{ seat: 'c', label: '2 · Weak reject' }])
    expect(sideValue(split, 'higher')).toBe(OPTIONS[2])
    expect(sideValue(split, 'lower')).toBe(OPTIONS[0])
    expect(sideValue(split, 'neither')).toBeNull()
  })

  it('finds no split when every seat stands in one place', () => {
    expect(fieldSplit(rating({ a: OPTIONS[1]!, b: OPTIONS[1]! }))).toBeNull()
    expect(fieldSplit(rating({ a: OPTIONS[1]! }))).toBeNull()
  })

  it('reads a score the form does not ask from the stances, in the scale’s words', () => {
    const criterion: Criterion = { criterionId: 'clarity', title: 'Clarity', scale: { kind: 'ordinal', min: 1, max: 3, step: 1, labels: ['Poor', 'Fair', 'Good'], options: [] } }
    const snapshot = { stances: { a: { clarity: { value: 1 } }, b: { clarity: { value: 3 } }, c: { other: { value: 2 } } } } as unknown as LedgerSnapshot
    const split = criterionSplit(criterion, snapshot)!
    expect(split.low).toMatchObject({ label: '1 · Poor', option: null, seats: ['a'] })
    expect(split.high).toMatchObject({ label: '3 · Good', seats: ['b'] })
    expect(sideValue(split, 'higher')).toBeNull()
    const bare = criterionSplit({ ...criterion, scale: { ...criterion.scale, labels: [] } }, snapshot)!
    expect(bare.high.label).toBe('3 of 3')
  })

  it('keeps a ruled crux in view after the panel’s split closes, and sets aside rated ones', () => {
    const sheet = {
      fields: [rating({})],
      cruxes: ['criterion:merit', 'criterion:clarity', 'claim:e7'],
      rulings: { 'claim:e9': { side: 'falls', note: '', at: '' } },
    } as unknown as Worksheet
    expect(looseCruxes(sheet)).toEqual({ criteria: ['clarity'], claims: ['e7', 'e9'] })
  })

  it('says a ruling once, with the score it took', () => {
    expect(rulingSaid('Overall merit (required)', 'higher', '3 · Borderline')).toBe('Overall merit: you ruled with the higher score. Your score is 3 · Borderline.')
    expect(rulingSaid('Clarity', 'neither', null)).toBe('Clarity: you ruled for neither side.')
    expect(rulingSaid('Clarity', null, null)).toBe('Clarity: your ruling is withdrawn.')
  })
})

describe('cappedReason', () => {
  it('takes the cap note off a reason and says it first', () => {
    // Clarity argued for accept, and the rubric's cap made it a weak reject.
    const text = 'The theory is robust and the impact warrants an accept despite the baseline (w1). Lowered from 4 to 2: w1 is major and hard to fix.'
    expect(cappedReason(text)).toEqual({
      reason: 'The theory is robust and the impact warrants an accept despite the baseline (w1).',
      capped: 'Scored 4, lowered to 2: the weakness it rests on is major and hard to fix.',
    })
    expect(cappedReason("Weak baseline. Lowered from '4. Weak accept' to '2. Weak reject': w3 is major and moderate to fix.").capped).toBe(
      'Scored 4. Weak accept, lowered to 2. Weak reject: the weakness it rests on is major and moderate to fix.',
    )
  })

  it('leaves an uncapped reason whole', () => {
    expect(cappedReason('Lowered expectations aside, the method is sound.')).toEqual({ reason: 'Lowered expectations aside, the method is sound.', capped: null })
  })
})
