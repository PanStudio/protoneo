import { describe, expect, it } from 'vitest'
import { contract } from './schemaForm.fixture'
import { compileSchema, initialValue, placeServerErrors, toPayload, validate } from './schemaForm'

describe('schema form model', () => {
  const spec = compileSchema(contract)

  it('maps JSON Schema types to field kinds', () => {
    expect(spec.kind).toBe('object')
    expect(Object.fromEntries(spec.fields.map((f) => [f.key, f.kind]))).toEqual({
      summary: 'text',
      label: 'string',
      score: 'integer',
      confidence: 'number',
      agree: 'boolean',
      verdict: 'enum',
      claims: 'array',
      extra: 'json',
    })
    const claims = spec.fields.find((f) => f.key === 'claims')!
    expect(claims.item!.kind).toBe('object')
    expect(claims.item!.fields.map((f) => [f.key, f.kind, f.required])).toEqual([
      ['text', 'text', true],
      ['tags', 'array', false],
    ])
    expect(spec.fields.find((f) => f.key === 'confidence')!).toMatchObject({ required: false, minimum: 0, maximum: 1 })
    expect(spec.fields[0]!.label).toBe('Summary')
    expect(spec.fields.map((f) => f.key).slice(0, 3)).toEqual(['summary', 'score', 'claims'])
  })

  it('starts with one item per minItems and flags missing required values', () => {
    const value = initialValue(spec) as Record<string, unknown>
    expect(value.claims).toEqual([{ text: '', tags: [] }])
    expect(validate(spec, value)).toEqual({
      summary: 'Required.',
      score: 'Required.',
      'claims.0.text': 'Required.',
    })
  })

  it('checks ranges, enums, lengths and JSON', () => {
    const errors = validate(spec, {
      summary: 'ok',
      score: 7,
      confidence: 1.5,
      verdict: 'maybe',
      claims: [],
      extra: '{bad',
    })
    expect(errors).toEqual({
      summary: 'Enter at least 3 characters.',
      score: 'Must be at most 5.',
      confidence: 'Must be at most 1.',
      verdict: 'Choose one of the listed options.',
      claims: 'Add at least 1 item.',
      extra: 'Enter valid JSON.',
    })
  })

  it('builds the payload without empty optional fields', () => {
    const value = {
      summary: 'Solid work',
      label: '',
      score: 4,
      confidence: null,
      agree: true,
      verdict: 'accept',
      claims: [{ text: 'Claim one', tags: ['a'] }],
      extra: '{"k": 1}',
    }
    expect(validate(spec, value)).toEqual({})
    expect(toPayload(spec, value)).toEqual({
      summary: 'Solid work',
      score: 4,
      agree: true,
      verdict: 'accept',
      claims: [{ text: 'Claim one', tags: ['a'] }],
      extra: { k: 1 },
    })
  })
})

describe('placeServerErrors', () => {
  const spec = compileSchema(contract)
  const value = { summary: 'ok', score: 9, claims: [{ text: 'c', tags: [] }] }

  it('puts each violation next to its field and keeps the rest', () => {
    const placed = placeServerErrors(spec, value, [
      'output.score: 9 is greater than the maximum of 5',
      "output.claims[0]: 'text' is a required property",
      "output: 'summary' is a required property",
      'output.nowhere: unknown field',
      'e3: the quote is not in span s:12',
      'output.claims is empty; name at least one claim',
      'claims[0].tags must not repeat',
    ])
    expect(placed.fields).toEqual({
      score: '9 is greater than the maximum of 5',
      'claims.0.text': 'Required.',
      summary: 'Required.',
      claims: 'claims is empty; name at least one claim',
      'claims.0.tags': 'claims[0].tags must not repeat',
    })
    expect(placed.other).toEqual(['output.nowhere: unknown field', 'e3: the quote is not in span s:12'])
  })
})
