<script setup lang="ts">
// How the panel deliberates. The review protocol is a sequence of phases; the
// debate phase carries the parameters a person may tune. Other protocols are
// shown as JSON and edited through the API (F3: user-designed protocols are
// API only).
import { computed } from 'vue'
import type { ProgramInput } from './store'

type Protocol = ProgramInput['protocol']
interface Phase {
  name: string
  params: Record<string, unknown>
}

defineProps<{ editing: boolean }>()
const protocol = defineModel<Protocol>({ required: true })

const PHASES: Record<string, { title: string; text: string }> = {
  independent: { title: 'Independent assessment', text: 'Each panelist reads the work alone and scores their assigned criteria with quoted evidence.' },
  moderated_debate: { title: 'Moderated debate', text: 'Panelists who disagree answer each other. A change of score needs new evidence.' },
  synthesize: { title: 'Synthesis', text: 'The synthesizer records agreements, open cruxes and the decisions.' },
  vote: { title: 'Vote', text: 'Panelists vote once without discussion.' },
}

const phases = computed<Phase[] | null>(() => {
  if (protocol.value.name !== 'sequence') return null
  const list = protocol.value.params?.phases
  return Array.isArray(list) ? (list as Phase[]) : null
})
const debate = computed(() => phases.value?.find((p) => p.name === 'moderated_debate') ?? null)

function toggleDebate(on: boolean): void {
  const list = [...(phases.value ?? [])]
  const i = list.findIndex((p) => p.name === 'moderated_debate')
  if (on && i < 0) {
    const at = Math.max(0, list.findIndex((p) => p.name === 'synthesize'))
    list.splice(at, 0, { name: 'moderated_debate', params: { max_steps: 4, crux_threshold: 0.25, patience: 1, visibility: 'anonymized', require_basis_for_change: true } })
  }
  if (!on && i >= 0) list.splice(i, 1)
  protocol.value = { ...protocol.value, params: { ...protocol.value.params, phases: list } }
}

function num(v: unknown, d: number): number {
  return typeof v === 'number' ? v : d
}
</script>

<template>
  <div class="proto">
    <template v-if="phases">
      <ol class="phases">
        <li v-for="(p, i) in phases" :key="p.name + i" class="phase">
          <span class="n pn-mono">{{ i + 1 }}</span>
          <div class="col">
            <b>{{ PHASES[p.name]?.title ?? p.name }}</b>
            <span class="pn-muted">{{ PHASES[p.name]?.text }}</span>
          </div>
        </li>
      </ol>
      <div v-if="!editing && debate" class="params pn-muted">
        Debate stops after {{ num(debate.params.max_steps, 4) }} rounds, or earlier when {{ num(debate.params.patience, 1) }}
        round{{ num(debate.params.patience, 1) === 1 ? '' : 's' }} pass without a new dispute or change of position.
        Panelists see each other {{ debate.params.visibility === 'named' ? 'by role' : 'anonymized' }}.
        {{ debate.params.require_basis_for_change === false ? 'A change of score needs no new basis.' : 'A change of score needs a new, verified basis.' }}
      </div>
      <div v-if="editing" class="edit">
        <label class="pn-check"><input type="checkbox" :checked="!!debate" @change="toggleDebate(($event.target as HTMLInputElement).checked)" />Include a moderated debate</label>
        <div v-if="debate" class="grid">
          <label class="f"><span>Most debate rounds</span><input v-model.number="debate.params.max_steps" type="number" min="1" max="12" class="pn-input" /></label>
          <label class="f"><span>Stop after quiet rounds</span><input v-model.number="debate.params.patience" type="number" min="1" max="4" class="pn-input" /></label>
          <label class="f"><span>Dispute threshold (spread)</span><input v-model.number="debate.params.crux_threshold" type="number" min="0" max="1" step="0.05" class="pn-input" /></label>
          <label class="f"><span>Panelists see each other</span>
            <select v-model="debate.params.visibility" class="pn-input"><option value="anonymized">Anonymized</option><option value="named">By role</option></select>
          </label>
          <label class="pn-check full"><input v-model="debate.params.require_basis_for_change" type="checkbox" />Require new evidence for a change of score</label>
        </div>
      </div>
    </template>
    <pre v-else class="raw">{{ JSON.stringify(protocol, null, 2) }}</pre>
  </div>
</template>

<style scoped>
.proto {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.phases {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  border-left: 1px solid var(--pn-border);
}

.phase {
  display: flex;
  gap: 10px;
  padding: 12px;
  border: 1px solid var(--pn-border);
  border-left: 0;
  font-size: var(--pn-text-sm);
}

.n {
  display: grid;
  place-items: center;
  flex: none;
  width: 20px;
  height: 20px;
  background: var(--pn-text);
  color: var(--pn-on-strong);
  font-size: var(--pn-text-xs);
}

.col {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.params {
  font-size: var(--pn-text-sm);
  max-width: 80ch;
}

.edit {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}

.f {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: var(--pn-text-sm);
  font-weight: 500;
}

.full {
  grid-column: 1 / -1;
}

.raw {
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
  padding: 12px;
  background: var(--pn-surface-muted);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

@media (max-width: 700px) {
  .grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
