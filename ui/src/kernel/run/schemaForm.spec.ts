import { describe, expect, it } from 'vitest'
import { contract } from './schemaForm.fixture'
import { compileSchema, initialValue, toPayload, validate } from './schemaForm'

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
    expect(spec.fields[2]!.label).toBe('Score')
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
