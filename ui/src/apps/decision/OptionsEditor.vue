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
  <fieldset class="opts pn-card" :disabled="disabled">
    <legend class="pn-sr-only">Options</legend>
    <div v-for="(o, i) in options" :key="i" class="row">
      <label class="id">
        <span class="sr">Option {{ i + 1 }} ID</span>
        <input class="pn-input pn-mono" :value="o.optionId" :aria-invalid="!!check.rows[i]" placeholder="ID" @input="set(i, 'optionId', ($event.target as HTMLInputElement).value)" />
      </label>
      <label class="label">
        <span class="sr">Option {{ i + 1 }} label</span>
        <input class="pn-input" :value="o.label" placeholder="What the option is, as the record names it" @input="set(i, 'label', ($event.target as HTMLInputElement).value)" />
      </label>
      <PButton size="sm" variant="ghost" :disabled="options.length <= 2" :label="`Remove option ${i + 1}`" icon="close" @click="remove(i)" />
      <p v-if="check.rows[i]" class="pn-error err" role="alert">{{ check.rows[i] }}</p>
    </div>
    <div class="foot">
      <PButton size="sm" icon="plus" :disabled="options.length >= 12" @click="add">Add option</PButton>
      <span v-if="check.overall" class="pn-error">{{ check.overall }}</span>
      <span v-else class="pn-faint">Each option gets its own advocate. The panel votes on the IDs.</span>
    </div>
  </fieldset>
</template>

<style scoped>
.opts {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin: 0;
  padding: var(--pn-space-3) var(--pn-space-4);
  min-width: 0;
}

legend {
  font-size: 13px;
  font-weight: 600;
  padding: 0 4px;
}

.row {
  display: grid;
  grid-template-columns: 76px minmax(0, 1fr) auto;
  gap: var(--pn-space-2);
  align-items: center;
}

.err {
  grid-column: 1 / -1;
  margin: 0;
  font-size: var(--pn-text-xs);
}

.foot {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 12px;
  align-items: center;
  font-size: var(--pn-text-xs);
}

.sr {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
}
</style>
