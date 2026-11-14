<script setup lang="ts">
// The scores your signature gives, each on its own scale: the panel's median a
// pencil ring, yours an ink dot, the two words beside it when they differ.
import { computed } from 'vue'
import type { Worksheet } from './api'
import { finalScores, optionSaid } from './signed'

const props = defineProps<{ sheet: Worksheet }>()
const scores = computed(() => finalScores(props.sheet))
</script>

<template>
  <div v-if="scores.length" class="scores">
    <h4>Final scores</h4>
    <ol>
      <li v-for="s in scores" :key="s.fieldId">
        <span class="name">{{ s.name }}</span>
        <span class="track" :style="{ '--n': s.scale.length }" aria-hidden="true">
          <i v-for="(o, i) in s.scale" :key="String(o.value)" :class="{ you: i === s.yours, med: i === s.median }" />
        </span>
        <span class="said">
          <b v-if="s.yours !== null">{{ optionSaid(s.scale[s.yours]) }}</b>
          <em v-else>Not set</em>
          <small v-if="s.median !== null && s.median !== s.yours">panel {{ optionSaid(s.scale[s.median]) }}</small>
        </span>
      </li>
    </ol>
  </div>
</template>

<style scoped>
.scores {
  container-type: inline-size;
}

h4 {
  margin: 0 0 var(--pn-space-2);
  color: var(--pn-text-muted);
  font: italic 500 var(--pn-text-sm) var(--pn-font-display);
}

.scores ol {
  display: grid;
  gap: var(--pn-space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.scores li {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 7rem minmax(0, 1fr);
  align-items: center;
  gap: var(--pn-space-3);
  font-size: var(--pn-text-sm);
}

.name {
  font-weight: 600;
}

/* Each score on its own scale: the panel's median a pencil ring, yours an ink dot. */
.track {
  position: relative;
  display: grid;
  grid-template-columns: repeat(var(--n), 1fr);
  height: 14px;
}

.track::before {
  content: '';
  position: absolute;
  inset: 50% 0 auto;
  height: 1px;
  background: var(--pn-border-strong);
}

.track i {
  position: relative;
  display: grid;
  place-items: center;
}

.track i::before {
  content: '';
  width: 1px;
  height: 6px;
  background: var(--pn-border-strong);
}

.track i.med::before {
  width: 10px;
  height: 10px;
  border: 1.5px dashed var(--pn-graphite);
  border-radius: 50%;
  background: var(--pn-bg);
}

.track i.you::before {
  width: 10px;
  height: 10px;
  border: 0;
  border-radius: 50%;
  background: var(--pn-ink);
}

.track i.you.med::before {
  box-shadow: 0 0 0 3px var(--pn-bg), 0 0 0 4.5px var(--pn-graphite);
}

.said {
  display: grid;
  line-height: 1.3;
}

.said b {
  color: var(--pn-ink);
  font-weight: 600;
}

.said em {
  color: var(--pn-text-faint);
}

.said small {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

/* Narrow: the name over the words, the scale beside both. */
@container (max-width: 420px) {
  .scores li {
    grid-template-columns: minmax(0, 1fr) 6rem;
    row-gap: 0;
  }

  .track {
    grid-column: 2;
    grid-row: 1 / span 2;
  }
}
</style>
