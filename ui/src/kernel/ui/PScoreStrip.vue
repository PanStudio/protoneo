<script setup lang="ts">
// A criterion's scale drawn as boxes, one per step. Each seat is a series dot
// above the box it scored, the median is a 2px ink tick, your own score is an
// ink square under its box, and a spread of 2 or more is marked in signal
// between the extreme scores. `micro` is a 14px strip for list rows.
import { computed } from 'vue'

export interface StripValue {
  who: string
  value: number
  /** Participant series index (0 to 6) from roster(). */
  series?: number
}

const props = withDefaults(
  defineProps<{
    min?: number
    max?: number
    values: readonly StripValue[]
    median?: number | null
    mine?: number | null
    micro?: boolean
    label?: string
  }>(),
  { min: 1, max: 5, median: null, mine: null, label: 'Scores' },
)

const steps = computed(() => {
  const out: number[] = []
  for (let v = props.min; v <= props.max; v++) out.push(v)
  return out
})
const n = computed(() => Math.max(1, steps.value.length))
const clamp = (v: number) => Math.min(props.max, Math.max(props.min, v))
/** Center of value v as a percentage of the strip width. */
const at = (v: number) => ((clamp(v) - props.min + 0.5) / n.value) * 100

const byStep = computed(() => {
  const map = new Map<number, StripValue[]>()
  for (const v of props.values) {
    const k = Math.round(clamp(v.value))
    map.set(k, [...(map.get(k) ?? []), v])
  }
  return map
})
const lo = computed(() => (props.values.length ? Math.min(...props.values.map((v) => v.value)) : null))
const hi = computed(() => (props.values.length ? Math.max(...props.values.map((v) => v.value)) : null))
const spread = computed(() => (lo.value !== null && hi.value !== null ? hi.value - lo.value : 0))
const split = computed(() => spread.value >= 2)

const summary = computed(() => {
  const parts = [`${props.label}: ${props.values.map((v) => `${v.who} ${v.value}`).join(', ') || 'none'}`]
  parts.push(`scale ${props.min} to ${props.max}`)
  if (props.median !== null) parts.push(`median ${props.median}`)
  if (props.mine !== null) parts.push(`yours ${props.mine}`)
  if (split.value) parts.push(`spread ${spread.value}`)
  return parts.join('; ')
})
const dotColor = (v: StripValue) => `var(--pn-series-${v.series ?? 0})`
</script>

<template>
  <div :class="['pn-strip', { micro, split }]" role="img" :aria-label="summary">
    <div v-if="!micro" class="dots" aria-hidden="true">
      <span v-for="s in steps" :key="s" class="slot">
        <span v-for="v in byStep.get(s) ?? []" :key="v.who" class="dot" :style="{ background: dotColor(v) }" :title="`${v.who}: ${v.value}`" />
      </span>
    </div>
    <div class="scale" aria-hidden="true">
      <span v-for="s in steps" :key="s" :class="['box', { hit: byStep.has(s) }]">
        <template v-if="micro">
          <span v-for="v in byStep.get(s) ?? []" :key="v.who" class="tick" :style="{ background: dotColor(v) }" />
        </template>
        <span v-else class="num">{{ s }}</span>
      </span>
      <span v-if="median !== null" class="median" :style="{ left: `${at(median)}%` }" />
    </div>
    <div v-if="split || mine !== null" class="under" aria-hidden="true">
      <span v-if="split" class="spread" :style="{ left: `${at(lo!)}%`, width: `${at(hi!) - at(lo!)}%` }" />
      <span v-if="mine !== null" class="mine" :style="{ left: `${at(mine)}%` }" title="Yours" />
    </div>
  </div>
</template>

<style scoped>
.pn-strip {
  --box: 28px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: calc(var(--box) * 3);
}

.dots,
.scale {
  display: grid;
  grid-auto-columns: minmax(0, 1fr);
  grid-auto-flow: column;
  gap: 2px;
}

.slot {
  display: flex;
  flex-wrap: wrap-reverse;
  justify-content: center;
  align-content: flex-start;
  gap: 2px;
  min-height: 8px;
}

.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.scale {
  position: relative;
}

.box {
  display: grid;
  place-items: center;
  height: var(--box);
  border: 1px solid var(--pn-border);
  background: var(--pn-surface);
  font: 400 var(--pn-text-xs) / 1 var(--pn-font-mono);
  color: var(--pn-text-faint);
}

.box.hit {
  border-color: var(--pn-border-strong);
  color: var(--pn-text);
}

.median {
  position: absolute;
  top: -4px;
  bottom: -4px;
  width: 2px;
  margin-left: -1px;
  /* Two short ticks, above and below the box, so the numeral under the median stays whole. */
  background: linear-gradient(var(--pn-text) 0 4px, transparent 4px calc(100% - 4px), var(--pn-text) calc(100% - 4px));
}

.under {
  position: relative;
  height: 8px;
}

.spread {
  position: absolute;
  top: 2px;
  height: 3px;
  background: var(--pn-signal);
}

.mine {
  position: absolute;
  top: 0;
  width: 8px;
  height: 8px;
  margin-left: -4px;
  background: var(--pn-own-you);
}

.micro {
  --box: 18px;
  min-width: 100px;
  gap: 2px;
}

.micro .scale {
  gap: 2px;
}

/* In a list row the empty steps recede, so the eye lands on where seats sit. */
.micro .box {
  display: flex;
  justify-content: center;
  gap: 2px;
  padding: 3px 0;
  border-color: color-mix(in oklch, var(--pn-border) 70%, transparent);
  border-radius: 2px;
  background: transparent;
}

.micro .box.hit {
  border-color: var(--pn-border-strong);
  background: var(--pn-surface);
}

.micro .tick {
  width: 4px;
  height: 100%;
  border-radius: 1px;
}

.micro .under {
  height: 5px;
}

.micro .spread {
  top: 1px;
  height: 2px;
}

.micro .mine {
  width: 5px;
  height: 5px;
  margin-left: -2.5px;
}
</style>
