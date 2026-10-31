// Full program documents for the program pages and editor. The server
// validates every save (Program model validators); the editor shows its
// problem+json detail rather than duplicating the rules here.
import { defineStore } from 'pinia'
import { shallowRef } from 'vue'
import type { components } from '../../../kernel/api/schema'
import { useKernelServices } from '../../../kernel/services'
import { toCasting, type Casting } from '../api'

export type Program = components['schemas']['Program-Output']
export type ProgramInput = components['schemas']['Program-Input']
export type Criterion = components['schemas']['Criterion']
export type RoleTemplate = components['schemas']['RoleTemplate']
export type Capability = RoleTemplate['capabilities'][number]
export type ImportRequest = components['schemas']['ImportRequest']
export type FormField = components['schemas']['FormField']
export type VenueProfile = components['schemas']['VenueProfile']
export type Citation = components['schemas']['Citation']

export const CAPABILITIES: { id: Capability; label: string }[] = [
  { id: 'assess', label: 'Assesses the work' },
  { id: 'respond', label: 'Debates' },
  { id: 'synthesize', label: 'Synthesizes' },
  { id: 'adjudicate', label: 'Adjudicates' },
  { id: 'moderate', label: 'Moderates' },
]

export const useProgramsStore = defineStore('app-review-programs', () => {
  const { api } = useKernelServices()
  const all = shallowRef<Program[]>([])

  async function list(): Promise<Program[]> {
    all.value = await api.get('/api/v1/apps/review/programs')
    return all.value
  }

  function get(programId: string): Promise<Program> {
    return api.get('/api/v1/apps/review/programs/{program_id}', { path: { program_id: programId } })
  }

  function update(program: ProgramInput): Promise<Program> {
    return api.put('/api/v1/apps/review/programs/{program_id}', {
      path: { program_id: program.program_id },
      body: program,
    })
  }

  function clone(programId: string, newId: string, name: string): Promise<Program> {
    return api.post('/api/v1/apps/review/programs/{program_id}/clone', {
      path: { program_id: programId },
      body: { program_id: newId, name },
    })
  }

  /** Drafts a program from a venue's form and CFP. The server calls a model; this can take a minute. */
  async function importProgram(body: ImportRequest): Promise<Program> {
    const p = await api.post('/api/v1/apps/review/programs/import', { body })
    all.value = [...all.value.filter((x) => x.program_id !== p.program_id), p]
    return p
  }

  async function confirm(programId: string): Promise<Program> {
    const p = await api.post('/api/v1/apps/review/programs/{program_id}/confirm', { path: { program_id: programId } })
    all.value = all.value.map((x) => (x.program_id === p.program_id ? p : x))
    return p
  }

  async function casting(programId: string): Promise<Casting> {
    return toCasting(
      await api.get('/api/v1/apps/review/programs/{program_id}/casting', { path: { program_id: programId } }),
    )
  }

  /** Persona files the server ships, gathered from the programs it knows. */
  function personas(): string[] {
    return [...new Set(all.value.flatMap((p) => p.panel.map((r) => r.persona_file)))].sort()
  }

  return { all, list, get, update, clone, importProgram, confirm, casting, personas }
})

/** A lowercase id derived from a name, unique against `taken`. */
export function slugId(name: string, taken: readonly string[]): string {
  const base = name.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '').replace(/^[^a-z]+/, '') || 'program'
  let id = base
  for (let i = 2; taken.includes(id); i++) id = `${base}_${i}`
  return id
}
