import { describe, expect, it } from 'vitest'
import { ApiError } from '../../../kernel/api/problem'
import { cfpUrlProblem, importProblems, programIdProblem } from './importing'

const problem = (status: number, detail: string, errors?: string[]) =>
  new ApiError({ type: 'x', title: 't', status, detail, ...(errors ? { errors } : {}) })

describe('programIdProblem', () => {
  it('accepts the server pattern and rejects the rest', () => {
    expect(programIdProblem('venuex27', [])).toBeNull()
    expect(programIdProblem('', [])).not.toBeNull()
    expect(programIdProblem('VenueX', [])).not.toBeNull()
    expect(programIdProblem('7up', [])).not.toBeNull()
    expect(programIdProblem('a-b', [])).not.toBeNull()
    expect(programIdProblem('taken', ['taken'])).toMatch(/already exists/)
  })
})

describe('cfpUrlProblem', () => {
  it('accepts only the http and https addresses the server fetches', () => {
    expect(cfpUrlProblem('')).toBeNull()
    expect(cfpUrlProblem('https://example.org/cfp.html')).toBeNull()
    expect(cfpUrlProblem('ftp://example.org/cfp')).not.toBeNull()
    expect(cfpUrlProblem('example.org/cfp')).not.toBeNull()
    expect(cfpUrlProblem('https://example.org/a b')).not.toBeNull()
  })
})

describe('importProblems', () => {
  it('puts request validation errors under the field they name', () => {
    const p = importProblems(problem(422, '', ["body.program_id: String should match pattern", 'body.form_text: too short', 'body: other']))
    expect(p.fields.program_id).toBe('String should match pattern')
    expect(p.fields.form_text).toBe('too short')
    expect(p.general).toBe('body: other')
  })

  it('maps domain errors without a field list by what they are about', () => {
    expect(importProblems(problem(409, "program 'x' already exists")).fields.program_id).toMatch(/exists/)
    expect(importProblems(problem(422, 'not a Linklings offline form: no block')).fields.form_text).toMatch(/Linklings/)
    expect(importProblems(problem(422, 'fetching the CFP https://x returned HTTP 404')).fields.cfp_url).toMatch(/404/)
    expect(importProblems(problem(422, 'both', ['cfp_url: leave empty when cfp_text is given'])).fields.cfp_url).toMatch(/leave empty/)
    expect(importProblems(problem(500, 'Internal Server Error')).general).toMatch(/server failed.*HTTP 500/)
  })
})
