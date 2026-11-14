<script setup lang="ts">
// The record's replay control: the whole record until asked, then one event at
// a time in ledger order, with the place in the record as a rail you can drag.
import PButton from '../../../kernel/ui/PButton.vue'
import { SPEEDS, type ReplayState } from './replay'

const props = defineProps<{ replay: ReplayState; band: string | null; who: { name: string; color: string } | null }>()

function onSeek(event: Event): void {
  props.replay.pause()
  props.replay.seek(Number((event.target as HTMLInputElement).value) - 1)
}
</script>

<template>
  <div v-if="replay.at === null" class="idle">
    <PButton size="sm" variant="ghost" icon="history" :disabled="!replay.order.length" @click="replay.play()">Replay the record</PButton>
    <span class="pn-faint">{{ replay.order.length }} events, in the order they were written</span>
  </div>
  <div v-else class="deck" role="group" aria-label="Replay of the record">
    <div class="row">
      <span class="keys">
        <PButton size="sm" variant="ghost" icon="left" label="Previous event" :disabled="replay.at === 0" @click="replay.step(-1)" />
        <PButton size="sm" variant="primary" :icon="replay.playing ? 'pause' : 'play'" :label="replay.playing ? 'Pause' : 'Play'" @click="replay.toggle()" />
        <PButton size="sm" variant="ghost" icon="right" label="Next event" :disabled="replay.at >= replay.order.length - 1" @click="replay.step(1)" />
      </span>
      <p class="where" :aria-live="replay.playing ? 'off' : 'polite'">
        <b class="pn-num">Event {{ replay.at + 1 }} of {{ replay.order.length }}</b>
        <span v-if="band"> · {{ band }}</span>
      </p>
      <span class="speed" role="group" aria-label="Speed">
        <button v-for="s in SPEEDS" :key="s" type="button" :class="{ on: replay.speed === s }" :aria-pressed="replay.speed === s" @click="replay.setSpeed(s)">{{ s }}×</button>
      </span>
      <PButton size="sm" variant="ghost" icon="close" @click="replay.stop()">Back to now</PButton>
    </div>
    <input class="scrub" type="range" min="1" :max="replay.order.length" :value="replay.at + 1" aria-label="Place in the record" :aria-valuetext="`Event ${replay.at + 1} of ${replay.order.length}`" @input="onSeek" />
    <p v-if="replay.current" class="now">
      <b v-if="who" class="pn-who" :style="{ '--who': who.color }">{{ who.name }}</b>
      <span>{{ replay.current.kind }}</span>
      <span class="pn-mono">{{ replay.current.eventId }}</span>
      <span class="pn-faint">Later events are hidden.</span>
    </p>
  </div>
</template>

<style scoped>
.idle {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-1) var(--pn-space-3);
  margin-bottom: var(--pn-space-3);
  font-size: var(--pn-text-xs);
}

.deck {
  position: sticky;
  top: var(--pn-above, 0px);
  z-index: 2;
  display: grid;
  gap: var(--pn-space-2);
  margin-bottom: var(--pn-space-3);
  padding: var(--pn-space-2) var(--pn-space-3) var(--pn-space-2) var(--pn-space-4);
  border-radius: var(--pn-radius-md);
  background: var(--pn-accent-soft);
  box-shadow: inset 3px 0 0 var(--pn-accent);
  font-size: var(--pn-text-sm);
}

.row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2) var(--pn-space-3);
}

.keys {
  display: inline-flex;
  align-items: center;
  gap: 2px;
}

.where {
  margin-right: auto;
  min-width: 11ch;
}

.speed {
  display: inline-flex;
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-sm);
  overflow: hidden;
}

.speed button {
  min-height: var(--pn-control-height-sm);
  padding: 0 var(--pn-space-2);
  border: 0;
  background: none;
  color: var(--pn-text-muted);
  font: 500 var(--pn-text-xs) var(--pn-font);
  cursor: pointer;
}

.speed button.on {
  background: var(--pn-surface);
  color: var(--pn-text);
}

.speed button:focus-visible {
  outline: 2px solid var(--pn-accent);
  outline-offset: -2px;
}

.scrub {
  width: 100%;
  margin: 0;
  accent-color: var(--pn-accent);
  cursor: pointer;
}

.now {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0 var(--pn-space-2);
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.now .pn-faint {
  margin-left: auto;
}
</style>
