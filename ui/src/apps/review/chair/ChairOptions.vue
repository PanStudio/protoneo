<script setup lang="ts">
// Whether you chair this review, and where it holds for you. An ensemble runs
// without a chair, because a word to one panel would break their independence.
import { computed } from 'vue'
import type { GateId } from '../api'

defineProps<{ panels: number }>()
const chair = defineModel<boolean>('chair', { required: true })
const gates = defineModel<GateId[]>('gates', { required: true })

const GATES: { id: GateId; label: string; hint: string }[] = [
  { id: 'assessments', label: 'Stop after the independent assessments', hint: 'Read what each panelist found alone and put your items on the agenda before the debate starts.' },
  { id: 'cruxes', label: 'Stop before the synthesis', hint: 'Check the open disagreements. A question you put to a panelist here reopens the debate.' },
]

const selected = computed(() => new Set(gates.value))

function toggle(id: GateId, on: boolean): void {
  gates.value = GATES.map((g) => g.id).filter((g) => (g === id ? on : selected.value.has(g)))
}
</script>

<template>
  <p v-if="panels > 1" class="pn-faint off">An ensemble runs without a chair, so that each panel stays independent of the others.</p>
  <div v-else class="options">
    <label class="pn-check head">
      <input v-model="chair" type="checkbox" />
      <span class="col"><b>Chair this review</b><span class="pn-faint">You can question, challenge or leave a note for the panel while it works.</span></span>
    </label>
    <div v-if="chair" class="gates">
      <label v-for="g in GATES" :key="g.id" class="pn-check">
        <input type="checkbox" :checked="selected.has(g.id)" @change="toggle(g.id, ($event.target as HTMLInputElement).checked)" />
        <span class="col"><span class="name">{{ g.label }}</span><span class="pn-faint">{{ g.hint }}</span></span>
      </label>
      <p v-if="!gates.length" class="pn-faint">The run will not stop for you, but you can still step in while it works.</p>
    </div>
    <p v-else class="pn-faint">The panel runs to the end on its own. You read the report and can question the panel afterwards.</p>
  </div>
</template>

<style scoped>
.options {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 6px;
  font-size: var(--pn-text-sm);
}

.off {
  margin-top: 6px;
  font-size: var(--pn-text-sm);
}

.col {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.head b {
  font-size: var(--pn-text-md);
  font-weight: 550;
}

.gates {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-left: 7px;
  padding-left: 20px;
  border-left: 1px solid var(--pn-border);
}

.col .pn-faint {
  line-height: 1.45;
}

.name {
  font-weight: 550;
}
</style>
