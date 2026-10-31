// JSON Schema to form model for human turns. A human participant answers the
// same response contract as an AI participant, so the form is generated from
// the contract's JSON Schema. Supported: objects, strings (text or long text),
// numbers, integers, booleans, enums, arrays of scalars and arrays of objects,
// local `$ref`s into `$defs` or `definitions`, and `anyOf`/`oneOf` with null
// (optional fields). Anything else renders as a JSON text field.

export type JsonSchema = Record<string, unknown>

export type FieldKind = 'object' | 'string' | 'text' | 'number' | 'integer' | 'boolean' | 'enum' | 'array' | 'json'

export interface FieldSpec {
  key: string
  label: string
  description: string
  required: boolean
  kind: FieldKind
  options: (string | number | boolean)[]
  minimum: number | null
  maximum: number | null
  minLength: number | null
  maxLength: number | null
  minItems: number | null
  maxItems: number | null
  fields: FieldSpec[]
  item: FieldSpec | null
  default: unknown
}

export type FormErrors = Record<string, string>

const MAX_DEPTH = 8

function obj(value: unknown): JsonSchema {
  return typeof value === 'object' && value !== null && !Array.isArray(value) ? (value as JsonSchema) : {}
}

function numOrNull(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

function resolveRef(root: JsonSchema, ref: string): JsonSchema {
  const match = /^#\/(\$defs|definitions)\/(.+)$/.exec(ref)
  if (!match) return {}
  return obj(obj(root[match[1]!])[decodeURIComponent(match[2]!)])
}

/** Follows local refs and unwraps `anyOf: [X, {type: null}]`, merging annotations. */
function resolve(root: JsonSchema, schema: JsonSchema, depth = 0): JsonSchema {
  if (depth > MAX_DEPTH) return schema
  const { $ref, anyOf, oneOf, allOf, ...rest } = schema
  if (typeof $ref === 'string') return resolve(root, { ...resolveRef(root, $ref), ...rest }, depth + 1)
  const variants = (Array.isArray(anyOf) ? anyOf : Array.isArray(oneOf) ? oneOf : []).map(obj)
  const nonNull = variants.filter((v) => v.type !== 'null')
  if (variants.length > 0 && nonNull.length === 1) return resolve(root, { ...nonNull[0], ...rest }, depth + 1)
  if (Array.isArray(allOf) && allOf.length === 1) return resolve(root, { ...obj(allOf[0]), ...rest }, depth + 1)
  return schema
}

function typeOf(schema: JsonSchema): string {
  if (Array.isArray(schema.type)) return String(schema.type.find((t) => t !== 'null') ?? '')
  if (typeof schema.type === 'string') return schema.type
  if (schema.properties) return 'object'
  if (schema.items) return 'array'
  return ''
}

function kindOf(schema: JsonSchema): FieldKind {
  if (Array.isArray(schema.enum) && schema.enum.length > 0) return 'enum'
  switch (typeOf(schema)) {
    case 'object':
      return schema.properties ? 'object' : 'json'
    case 'array':
      return 'array'
    case 'boolean':
      return 'boolean'
    case 'integer':
      return 'integer'
    case 'number':
      return 'number'
    case 'string': {
      const max = numOrNull(schema.maxLength)
      return max !== null && max <= 200 ? 'string' : 'text'
    }
    default:
      return 'json'
  }
}

function humanize(key: string): string {
  const words = key.replace(/[_-]+/g, ' ').trim()
  return words ? words[0]!.toUpperCase() + words.slice(1) : key
}

/** Required fields first, in the order the schema lists them; the rest keep theirs. */
function fieldRank(required: readonly string[], key: string): number {
  const i = required.indexOf(key)
  return i < 0 ? required.length : i
}

function compileField(root: JsonSchema, raw: JsonSchema, key: string, required: boolean, depth: number): FieldSpec {
  const schema = resolve(root, raw)
  const kind = depth > MAX_DEPTH ? 'json' : kindOf(schema)
  const requiredOrder = Array.isArray(schema.required) ? schema.required.map(String) : []
  const requiredKeys = new Set(requiredOrder)
  const fields =
    kind === 'object'
      ? Object.entries(obj(schema.properties))
          .map(([k, s]) => compileField(root, obj(s), k, requiredKeys.has(k), depth + 1))
          .sort((a, b) => fieldRank(requiredOrder, a.key) - fieldRank(requiredOrder, b.key))
      : []
  const item = kind === 'array' ? compileField(root, obj(schema.items), '', true, depth + 1) : null
  return {
    key,
    label: typeof schema.title === 'string' ? schema.title : humanize(key),
    description: typeof schema.description === 'string' ? schema.description : '',
    required,
    kind,
    options: Array.isArray(schema.enum) ? (schema.enum as (string | number | boolean)[]) : [],
    minimum: numOrNull(schema.minimum),
    maximum: numOrNull(schema.maximum),
    minLength: numOrNull(schema.minLength),
    maxLength: numOrNull(schema.maxLength),
    minItems: numOrNull(schema.minItems),
    maxItems: numOrNull(schema.maxItems),
    fields,
    item,
    default: schema.default,
  }
}

export function compileSchema(schema: JsonSchema): FieldSpec {
  return compileField(schema, schema, '', true, 0)
}

export function initialValue(spec: FieldSpec): unknown {
  if (spec.default !== undefined) {
    return spec.kind === 'json' ? JSON.stringify(spec.default, null, 2) : structuredClone(spec.default)
  }
  switch (spec.kind) {
    case 'object':
      return Object.fromEntries(spec.fields.map((f) => [f.key, initialValue(f)]))
    case 'array':
      return Array.from({ length: spec.minItems ?? 0 }, () => initialValue(spec.item!))
    case 'boolean':
      return spec.required ? false : null
    case 'number':
    case 'integer':
    case 'enum':
      return null
    default:
      return ''
  }
}

function isEmpty(value: unknown): boolean {
  return value === null || value === undefined || value === ''
}

function childPath(path: string, key: string | number): string {
  return path ? `${path}.${key}` : String(key)
}

function checkScalar(spec: FieldSpec, value: unknown): string | null {
  switch (spec.kind) {
    case 'number':
    case 'integer': {
      if (typeof value !== 'number' || !Number.isFinite(value)) return 'Enter a number.'
      if (spec.kind === 'integer' && !Number.isInteger(value)) return 'Enter a whole number.'
      if (spec.minimum !== null && value < spec.minimum) return `Must be at least ${spec.minimum}.`
      if (spec.maximum !== null && value > spec.maximum) return `Must be at most ${spec.maximum}.`
      return null
    }
    case 'enum':
      return spec.options.includes(value as string) ? null : 'Choose one of the listed options.'
    case 'string':
    case 'text': {
      const s = String(value)
      if (spec.minLength !== null && s.length < spec.minLength) return `Enter at least ${spec.minLength} characters.`
      if (spec.maxLength !== null && s.length > spec.maxLength) return `Enter at most ${spec.maxLength} characters.`
      return null
    }
    case 'json':
      try {
        JSON.parse(String(value))
        return null
      } catch {
        return 'Enter valid JSON.'
      }
    default:
      return null
  }
}

function validateInto(spec: FieldSpec, value: unknown, path: string, errors: FormErrors): void {
  if (spec.kind === 'object') {
    const o = obj(value)
    for (const field of spec.fields) validateInto(field, o[field.key], childPath(path, field.key), errors)
    return
  }
  if (spec.kind === 'array') {
    const items = Array.isArray(value) ? value : []
    if (spec.required && spec.minItems !== null && items.length < spec.minItems) {
      errors[path] = `Add at least ${spec.minItems} ${spec.minItems === 1 ? 'item' : 'items'}.`
    } else if (spec.maxItems !== null && items.length > spec.maxItems) {
      errors[path] = `Add at most ${spec.maxItems} items.`
    }
    items.forEach((item, i) => validateInto(spec.item!, item, childPath(path, i), errors))
    return
  }
  if (isEmpty(value)) {
    if (spec.required) errors[path] = 'Required.'
    return
  }
  const problem = checkScalar(spec, value)
  if (problem) errors[path] = problem
}

export function validate(spec: FieldSpec, value: unknown): FormErrors {
  const errors: FormErrors = {}
  validateInto(spec, value, '', errors)
  return errors
}

/** The value to submit: optional empty fields are left out, JSON fields parsed. */
export function toPayload(spec: FieldSpec, value: unknown): unknown {
  switch (spec.kind) {
    case 'object': {
      const o = obj(value)
      const out: Record<string, unknown> = {}
      for (const field of spec.fields) {
        const v = o[field.key]
        if (!field.required && isEmpty(v)) continue
        out[field.key] = toPayload(field, v)
      }
      return out
    }
    case 'array':
      return (Array.isArray(value) ? value : []).map((item) => toPayload(spec.item!, item))
    case 'json':
      return isEmpty(value) ? null : JSON.parse(String(value))
    default:
      return value
  }
}

/** Every path the form renders for `value`, objects and arrays included. */
export function fieldPaths(spec: FieldSpec, value: unknown, path = '', out: Set<string> = new Set()): Set<string> {
  out.add(path)
  if (spec.kind === 'object') {
    const o = obj(value)
    for (const field of spec.fields) fieldPaths(field, o[field.key], childPath(path, field.key), out)
  } else if (spec.kind === 'array') {
    ;(Array.isArray(value) ? value : []).forEach((item, i) => fieldPaths(spec.item!, item, childPath(path, i), out))
  }
  return out
}

// Schema checks say "output.scores[0].value: 9 is not one of [1, 2]"; policy
// checks say "scores[0].confidence 7 must be between 0 and 1" or
// "output.weaknesses is empty; ...". Both name the field first.
const SCHEMA_ERROR = /^output((?:\.[A-Za-z_][\w-]*|\[\d+\])*): (.+)$/
const POLICY_ERROR = /^(?:output\.)?([A-Za-z_][\w-]*(?:\.[A-Za-z_][\w-]*|\[\d+\])*) (.+)$/
const REQUIRED = /^'([^']+)' is a required property$/

function dotted(path: string): string {
  return path.replace(/\[(\d+)\]/g, '.$1').replace(/^\./, '')
}

function locate(error: string): { path: string; message: string } | null {
  const schema = SCHEMA_ERROR.exec(error)
  if (schema) {
    const required = REQUIRED.exec(schema[2]!)
    if (required) return { path: childPath(dotted(schema[1]!), required[1]!), message: 'Required.' }
    return { path: dotted(schema[1]!), message: schema[2]! }
  }
  const policy = POLICY_ERROR.exec(error)
  return policy ? { path: dotted(policy[1]!), message: error.replace(/^output\./, '') } : null
}

/**
 * Places the server's violations next to the fields they name. A violation
 * whose field the form does not show stays in `other`, so nothing the server
 * said is dropped.
 */
export function placeServerErrors(spec: FieldSpec, value: unknown, errors: readonly string[]): { fields: FormErrors; other: string[] } {
  const known = fieldPaths(spec, value)
  const fields: FormErrors = {}
  const other: string[] = []
  for (const error of errors) {
    const at = locate(error)
    if (at && at.path && known.has(at.path)) fields[at.path] = fields[at.path] ? `${fields[at.path]} ${at.message}` : at.message
    else other.push(error)
  }
  return { fields, other }
}

/** The value at a dotted form path, for telling which fields the user changed. */
export function valueAt(value: unknown, path: string): unknown {
  if (!path) return value
  let cur: unknown = value
  for (const key of path.split('.')) {
    if (Array.isArray(cur)) cur = cur[Number(key)]
    else if (typeof cur === 'object' && cur !== null) cur = (cur as Record<string, unknown>)[key]
    else return undefined
  }
  return cur
}
