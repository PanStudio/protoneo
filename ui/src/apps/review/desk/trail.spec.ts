import { describe, expect, it } from 'vitest'
import type { Band } from './record'
import { signature } from './trail'

const band = (models: Band['models'], tokens = 0, seconds = 0): Band => ({ id: 'panel', label: 'Panel', owner: 'machine', events: [], top: [], models, tokens, seconds })

describe('record trail signature', () => {
  it('names the one model and where it ran', () => {
    const s = signature(band([{ name: 'local/qwen3-27b', turns: 3 }]))
    expect(s).toEqual({ model: 'local/qwen3-27b', where: 'local', cost: ['3 turns'] })
  })

  it('counts models and says both places when a stage ran on this machine and in the cloud', () => {
    const s = signature(band([{ name: 'local/qwen3-27b', turns: 2 }, { name: 'codex/gpt-6', turns: 1 }], 0, 0))
    expect(s.model).toBeNull()
    expect(s.where).toBeNull()
    expect(s.cost).toEqual(['3 turns', '2 models', 'this machine and cloud'])
  })

  it('says the local network when a stage reached another node', () => {
    const s = signature(band([{ name: 'local/qwen3-27b', turns: 1 }, { name: 'gpu/qwopus3.8-27b', turns: 1 }, { name: 'claude/sonnet', turns: 1 }]))
    expect(s.cost).toEqual(['3 turns', '3 models', 'this machine, the local network and cloud'])
    expect(signature(band([{ name: 'gpu/qwopus3.8-27b', turns: 2 }])).where).toBe('network')
  })
})
