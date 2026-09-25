// Test fixture shared by the schema form model and component tests.
import type { JsonSchema } from './schemaForm'

// Shaped like a pydantic-generated response contract.
export const contract: JsonSchema = {
  type: 'object',
  required: ['summary', 'score', 'claims'],
  properties: {
    summary: { type: 'string', title: 'Summary', minLength: 3 },
    label: { type: 'string', maxLength: 40 },
    score: { type: 'integer', minimum: 1, maximum: 5 },
    confidence: { anyOf: [{ type: 'number', minimum: 0, maximum: 1 }, { type: 'null' }], default: null },
    agree: { type: 'boolean' },
    verdict: { enum: ['accept', 'reject'] },
    claims: { type: 'array', minItems: 1, items: { $ref: '#/$defs/Claim' } },
    extra: { type: 'object' },
  },
  $defs: {
    Claim: {
      type: 'object',
      required: ['text'],
      properties: {
        text: { type: 'string' },
        tags: { type: 'array', items: { type: 'string', maxLength: 30 } },
      },
    },
  },
}
