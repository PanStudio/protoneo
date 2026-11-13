<script setup lang="ts">
// Progress of counted work: a hatched track filling with graphite (the panel's
// pencil, never your ink), the current item named, the elapsed time in mono.
// Without a count the bar marches.
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    done?: number | null
    total?: number | null
    /** What is being counted, e.g. "Reading pages". */
    label: string
    /** The item in hand now, e.g. "Figure 3". */
    current?: string | null
    /** Preformatted elapsed time, e.g. "2:14". */
    elapsed?: string | null
  }>(),
  { done: null, total: null, current: null, elapsed: null },
)

const counted = computed(() => props.total !== null && props.total > 0 && props.done !== null)
const pct = computed(() => (counted.value ? Math.min(100, Math.max(0, (props.done! / props.total!) * 100)) : 0))
</script>

<template>
  <div class="pn-progress">
    <div class="line">
      <span class="label">{{ label }}<template v-if="counted"> <span class="pn-num">{{ done }} of {{ total }}</span></template></span>
      <span v-if="elapsed" class="elapsed">{{ elapsed }}</span>
    </div>
    <div
      class="track"
      role="progressbar"
      :aria-label="label"
      :aria-valuemin="counted ? 0 : undefined"
      :aria-valuemax="counted ? total! : undefined"
      :aria-valuenow="counted ? done! : undefined"
      :aria-valuetext="current ?? undefined"
    >
      <span v-if="counted" class="fill" :style="{ width: `${pct}%` }" />
      <span v-else class="fill pn-march indeterminate" />
    </div>
    <p v-if="current" class="current">{{ current }}</p>
  </div>
</template>

<style scoped>
.pn-progress {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  min-width: 0;
}

.line {
  display: flex;
  justify-content: space-between;
  gap: var(--pn-space-3);
  font-size: var(--pn-text-sm);
}

.label {
  color: var(--pn-text);
}

.label .pn-num {
  margin-inline-start: var(--pn-space-1);
}

.elapsed {
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.track {
  position: relative;
  height: 4px;
  border-radius: var(--pn-radius-pill);
  background: var(--pn-hatch-soft);
  overflow: hidden;
}

.fill {
  position: absolute;
  inset: 0 auto 0 0;
  background-color: var(--pn-graphite);
  transition: width var(--pn-dur-3) var(--pn-ease);
}

.fill.indeterminate {
  width: 100%;
  background-color: transparent;
}

.current {
  overflow: hidden;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
