import { describe, expect, it } from 'vitest'
import type { SourceInfo } from '../../../kernel/source/adapters'
import { toProgram } from '../api'
import { reviewableSources } from './library'

const src = (sourceId: string, title: string, kind = 'document', status: SourceInfo['status'] = 'ready'): SourceInfo => ({
  sourceId, title, kind, status, mime: 'application/pdf', parser: '', error: null, createdAt: null, meta: {},
})

describe('reviewableSources', () => {
  const items = [
    src('s_auk', 'Auk: A Distributed Framework'),
    src('s_form', 'walk3_venue review form', 'text'),
    src('s_note', 'Your answer', 'transcript'),
    src('s_new', 'Still parsing', 'document', 'parsing'),
    src('s_paste', 'Pasted abstract', 'text'),
  ]
  const programs = [
    toProgram({ program_id: 'walk3_venue', origin: { form_source_id: 's_form' } }),
    toProgram({ program_id: 'adaptive_venue', origin: null }),
  ]

  it('leaves out an imported program form, a human transcript and an unready source', () => {
    expect(reviewableSources(items, programs).map((s) => s.sourceId)).toEqual(['s_auk', 's_paste'])
  })

  it('filters by title', () => {
    expect(reviewableSources(items, programs, ' auk ').map((s) => s.sourceId)).toEqual(['s_auk'])
  })
})
