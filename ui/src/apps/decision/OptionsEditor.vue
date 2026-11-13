<script setup lang="ts">
// The options a decision weighs: a short ID each (what the panel votes on)
// and an optional label. Problems show per row as the user types.
import { computed } from 'vue'
import PButton from '../../kernel/ui/PButton.vue'
import { checkOptions, type OptionDraft } from './api'

const options = defineModel<OptionDraft[]>({ required: true })
defineProps<{ disabled?: boolean }>()
const check = computed(() => checkOptions(options.value))

function set(i: number, key: keyof OptionDraft, value: string): void {
  options.value = options.value.map((o, j) => (j === i ? { ...o, [key]: value } : o))
}

function add(): void {
  const next = String.fromCharCode(65 + (options.value.length % 26))
  options.value = [...options.value, { optionId: next, label: '' }]
}

function remove(i: number): void {
  options.value = options.value.filter((_, j) => j !== i)
}
</script>

<template>
  <fieldset class="opts" :disabled="disabled">
    <legend class="pn-sr-only">Options</legend>
    <div class="cols" aria-hidden="true">
      <span>ID</span>
      <span>What the option is, as the record names it</span>
    </div>
    <ol class="rows">
      <li v-for="(o, i) in options" :key="i" :class="['row', { bad: !!check.rows[i] }]">
        <label class="id">
          <span class="pn-sr-only">Option {{ i + 1 }} ID</span>
          <input class="pn-input pn-mono" :value="o.optionId" :aria-invalid="!!check.rows[i]" placeholder="ID" @input="set(i, 'optionId', ($event.target as HTMLInputElement).value)" />
        </label>
        <label class="label">
          <span class="pn-sr-only">Option {{ i + 1 }} label</span>
          <input class="pn-input" :value="o.label" placeholder="For example: Keep the current JSON files" @input="set(i, 'label', ($event.target as HTMLInputElement).value)" />
        </label>
        <PButton size="sm" variant="ghost" :disabled="options.length <= 2" :label="`Remove option ${i + 1}`" icon="close" @click="remove(i)" />
        <p v-if="check.rows[i]" class="pn-error err" role="alert">{{ check.rows[i] }}</p>
      </li>
    </ol>
    <div class="foot">
      <PButton size="sm" icon="plus" :disabled="options.length >= 12" @click="add">Add option</PButton>
      <span v-if="check.overall" class="pn-error">{{ check.overall }}</span>
      <span v-else class="pn-faint">Each option gets its own advocate on the panel. The panel votes on the IDs.</span>
    </div>
  </fieldset>
</template>

<style scoped>
/* Options as a ruled list: a short ID the panel votes on, then the record's own name for it. */
.opts {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}

.cols,
.row {
  display: grid;
  grid-template-columns: 88px minmax(0, 1fr) 32px;
  gap: var(--pn-space-3);
  align-items: center;
}

.cols {
  padding-bottom: var(--pn-space-2);
  border-bottom: 1px solid var(--pn-border-strong);
  font-size: var(--pn-label-size);
  color: var(--pn-text-faint);
}

.rows {
  margin: calc(-1 * var(--pn-space-3)) 0 0;
  padding: 0;
  list-style: none;
}

.row {
  padding: var(--pn-space-2) 0;
  border-bottom: 1px solid var(--pn-border);
}

.row.bad {
  box-shadow: inset 2px 0 0 var(--pn-danger);
  padding-left: var(--pn-space-2);
}

.err {
  grid-column: 1 / -1;
  margin: 0;
  font-size: var(--pn-text-xs);
}

.foot {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2) var(--pn-space-3);
  align-items: center;
  font-size: var(--pn-text-xs);
}
</style>
