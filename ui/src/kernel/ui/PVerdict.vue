<script setup lang="ts">
// Your verdict (spec 09, human controls): a scale you set yourself. The
// machines' suggestion sits under it as a pencil tick, never preselected; the
// value you choose fills in ink. Native radios, so arrow keys and screen
// readers work as they do everywhere.
import { useId } from 'vue'

export type VerdictValue = string | number

withDefaults(
  defineProps<{
    modelValue: VerdictValue | null
    options: readonly { value: VerdictValue; label: string; hint?: string }[]
    label: string
    /** The machines' suggestion, drawn as a pencil tick. */
    suggested?: VerdictValue | null
    /** Who suggests it: "Panel median". */
    suggestedBy?: string
    disabled?: boolean
    dense?: boolean
  }>(),
  { suggested: null, suggestedBy: 'Suggested', disabled: false },
)
const emit = defineEmits<{ 'update:modelValue': [value: VerdictValue] }>()
const name = useId()
</script>

<template>
  <fieldset :class="['pn-verdict', { dense, set: modelValue !== null }]" :disabled="disabled">
    <legend class="legend"><span class="pn-sign pn-sign--ink" aria-hidden="true" />{{ label }}</legend>
    <div class="scale">
      <label v-for="o in options" :key="String(o.value)" :class="['opt', { on: modelValue === o.value, hinted: suggested === o.value }]" :title="o.hint">
        <input class="pn-sr-only" type="radio" :name="name" :value="o.value" :checked="modelValue === o.value" @change="emit('update:modelValue', o.value)" />
        <span class="val">{{ o.value }}</span>
        <span class="word">{{ o.label }}</span>
        <span v-if="suggested === o.value" class="tick"><span class="pn-sr-only">, {{ suggestedBy }}</span></span>
      </label>
    </div>
    <p v-if="suggested !== null" class="key"><span class="mini" aria-hidden="true" />{{ suggestedBy }}</p>
  </fieldset>
</template>

<style scoped>
.pn-verdict {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}

.legend {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  padding: 0;
  margin-bottom: var(--pn-space-2);
  font-size: var(--pn-text-sm);
  font-weight: 650;
  color: var(--pn-text);
}

.scale {
  display: grid;
  grid-auto-columns: minmax(0, 1fr);
  grid-auto-flow: column;
  gap: 4px;
}

.opt {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  padding: var(--pn-space-2) var(--pn-space-2) var(--pn-space-3);
  border-radius: var(--pn-radius);
  background: var(--pn-surface);
  box-shadow: inset 0 0 0 1px var(--pn-border-control);
  cursor: pointer;
  transition:
    background-color var(--pn-dur-1) var(--pn-ease),
    box-shadow var(--pn-dur-1) var(--pn-ease),
    transform var(--pn-dur-1) var(--pn-ease);
}

.opt:hover {
  box-shadow: inset 0 0 0 1.5px var(--pn-ink-line);
}

.opt:active {
  transform: translateY(1px);
}

.opt:has(input:focus-visible) {
  outline: 2px solid var(--pn-ink);
  outline-offset: 2px;
}

.opt.on {
  background: var(--pn-ink);
  box-shadow: none;
  color: var(--pn-on-ink);
}

.val {
  font-family: var(--pn-font-display);
  font-size: var(--pn-text-lg);
  font-weight: 650;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}

.word {
  font-size: var(--pn-text-xs);
  line-height: 1.25;
  color: var(--pn-text-muted);
  overflow-wrap: anywhere;
}

.on .word {
  color: inherit;
}

.tick,
.mini {
  display: block;
  height: 4px;
  border-radius: 1px;
  background: var(--pn-hatch-fine);
  box-shadow: inset 0 0 0 1px var(--pn-graphite);
}

.tick {
  position: absolute;
  inset: auto 8px 5px;
}

.key {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.mini {
  width: 18px;
}

.dense .opt {
  padding: 6px 6px 10px;
}

.dense .val {
  font-size: var(--pn-text-md);
}

.dense .word {
  display: none;
}

fieldset:disabled .opt {
  cursor: default;
  opacity: 0.6;
}
</style>
