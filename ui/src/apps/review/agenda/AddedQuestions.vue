<script setup lang="ts">
// Questions the chair adds that the panel did not prepare. They are yours, so
// each one sits on your ground with the ink rule.
import type { Participant } from '../../../kernel/run/adapters'
import type { Roster } from '../../../kernel/run/display'
import PButton from '../../../kernel/ui/PButton.vue'

export interface AddedQuestion {
  key: number
  text: string
  /** One seat, or empty for the whole panel. */
  to: string
}

defineProps<{ seats: readonly Participant[]; people: Roster; disabled: boolean }>()
const questions = defineModel<AddedQuestion[]>({ required: true })

let nextKey = 0

function add(): void {
  questions.value = [...questions.value, { key: nextKey++, text: '', to: '' }]
}

function remove(key: number): void {
  questions.value = questions.value.filter((q) => q.key !== key)
}
</script>

<template>
  <div class="added">
    <ul v-if="questions.length">
      <li v-for="q in questions" :key="q.key" class="pn-yours">
        <input v-model="q.text" class="pn-input" type="text" :disabled="disabled" aria-label="Your question" placeholder="Your question" />
        <select v-model="q.to" class="pn-input" :disabled="disabled" aria-label="Who answers">
          <option value="">Whole panel</option>
          <option v-for="s in seats" :key="s.participantId" :value="s.participantId">{{ people.short(s.participantId) }}</option>
        </select>
        <PButton variant="ghost" icon="close" label="Remove this question" :disabled="disabled" @click="remove(q.key)" />
      </li>
    </ul>
    <PButton icon="plus" size="sm" :disabled="disabled" @click="add">Add a question</PButton>
  </div>
</template>

<style scoped>
.added {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--pn-space-2);
}

ul {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  width: 100%;
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2);
  padding: var(--pn-space-2) var(--pn-space-2) var(--pn-space-2) calc(var(--pn-edge) + var(--pn-space-3));
}

li::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: var(--pn-edge);
  border-radius: var(--pn-radius-md) 0 0 var(--pn-radius-md);
  background: var(--pn-ink);
}

li input {
  flex: 1 1 100%;
  min-width: 0;
}

li select {
  flex: 1 1 160px;
  min-width: 0;
}
</style>
