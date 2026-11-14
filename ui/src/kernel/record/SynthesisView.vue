<script setup lang="ts">
// The synthesizer's note as prose: each agreement, split and plan item is a
// sentence with one chip for the events behind it, not a list of event ids.
// It is the panel's word, so it reads in pencil: a hatched rule under each head.
// `only` picks the groups when the splits are drawn elsewhere; the groups sit
// side by side when there is room. `speaker`, the synthesizer, names its
// "Panelist A" mentions as the seats they were.
import { computed } from 'vue'
import EventRef from './EventRef.vue'
import SeatText from './SeatText.vue'
import { refLabel, type Synthesis } from './synthesis'

type Group = 'agree' | 'split' | 'plan'
const props = withDefaults(defineProps<{ synthesis: Synthesis; compact?: boolean; only?: readonly Group[] | null; speaker?: string | null }>(), { compact: false, only: null, speaker: null })

const groups = computed(() =>
  [
    { key: 'agree', title: 'Where the panel agrees', items: props.synthesis.agreements },
    { key: 'split', title: 'Where it splits', items: props.synthesis.splits },
    { key: 'plan', title: 'What it would change', items: props.synthesis.plan },
  ].filter((g) => g.items.length && (!props.only || props.only.includes(g.key as Group))),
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
          <SeatText :text="item.text" :speaker="speaker" />
          <EventRef v-if="item.events.length" :ids="item.events" :label="refLabel(item.events)" />
        </li>
      </ol>
    </section>
  </div>
</template>

<style scoped>
.synth {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 300px), 1fr));
  align-items: start;
  gap: var(--pn-space-5) var(--pn-space-6);
  font-size: var(--pn-text-sm);
  line-height: 1.55;
}

.synth.compact {
  grid-template-columns: minmax(0, 1fr);
  gap: var(--pn-space-2);
}

.group {
  min-width: 0;
}

.group h4 {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 0 0 var(--pn-space-3);
  padding-bottom: var(--pn-space-2);
  color: var(--pn-text-muted);
  background: linear-gradient(var(--pn-pencil-line), var(--pn-pencil-line)) bottom / 100% 1px no-repeat;
}

.group h4::before {
  content: '';
  width: var(--pn-sign);
  height: var(--pn-sign);
  border-radius: 1.5px;
  background: var(--pn-hatch-fine);
  box-shadow: inset 0 0 0 1px var(--pn-graphite);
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

.synth.compact li {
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
