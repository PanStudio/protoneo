<script setup lang="ts">
// The synthesizer's note as prose: each agreement, split and plan item is a
// sentence with one chip for the events behind it, not a list of event ids.
import { computed } from 'vue'
import EventRef from './EventRef.vue'
import { refLabel, type Synthesis } from './synthesis'

const props = withDefaults(defineProps<{ synthesis: Synthesis; compact?: boolean }>(), { compact: false })

const groups = computed(() =>
  [
    { key: 'agree', title: 'Where the panel agrees', items: props.synthesis.agreements },
    { key: 'split', title: 'Where it splits', items: props.synthesis.splits },
    { key: 'plan', title: 'What it would change', items: props.synthesis.plan },
  ].filter((g) => g.items.length),
)
</script>

<template>
  <div :class="['synth', { compact }]">
    <section v-for="g in groups" :key="g.key" :class="['group', g.key]">
      <h4 class="pn-label">{{ g.title }} <span class="pn-num">{{ g.items.length }}</span></h4>
      <ol>
        <li v-for="(item, i) in g.items" :key="i">
          <i v-if="g.key === 'split'" :class="['diamond', { settled: item.tag === 'resolved' }]" aria-hidden="true" />
          <span v-if="g.key === 'plan' && item.tag" class="tag pn-mono">{{ item.tag }}</span>
          {{ item.text }}
          <EventRef v-if="item.events.length" :ids="item.events" :label="refLabel(item.events)" />
        </li>
      </ol>
    </section>
  </div>
</template>

<style scoped>
.synth {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
  gap: var(--pn-space-5);
  font-size: var(--pn-text-sm);
  line-height: 1.55;
}

.synth.compact {
  gap: var(--pn-space-2);
}

.group h4 {
  margin: 0 0 var(--pn-space-2);
  padding-bottom: var(--pn-space-2);
  border-bottom: 1px solid var(--pn-border);
  color: var(--pn-text-muted);
}

ol {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  margin: 0;
  padding: 0;
  list-style: none;
  counter-reset: item;
}

/* Numbered like a ledger: the figure hangs in the margin, the finding reads on. */
li {
  position: relative;
  padding-left: 30px;
  color: var(--pn-text);
  counter-increment: item;
  max-width: var(--pn-read-measure);
}

li::before {
  content: counter(item);
  position: absolute;
  left: 0;
  top: 0.15em;
  width: 20px;
  font: 500 12px / 1.55 var(--pn-font-mono);
  color: var(--pn-text-faint);
  text-align: right;
}

.split li::before {
  color: var(--pn-signal);
}

.compact li {
  display: -webkit-box;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  line-clamp: 3;
}

.diamond {
  display: inline-block;
  width: 7px;
  height: 7px;
  margin-right: 6px;
  background: var(--pn-signal);
  transform: rotate(45deg);
  vertical-align: 1px;
}

.diamond.settled {
  border: 1px solid var(--pn-signal);
  background: none;
}

.tag {
  margin-right: 4px;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}
</style>
