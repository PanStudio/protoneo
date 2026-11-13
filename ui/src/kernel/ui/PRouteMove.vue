<script setup lang="ts">
// Where a piece of work is and whose move it is (spec 09, path): the route of
// views on the left, the move on the right. Under 1100px the move goes under
// the route; on a phone it keeps one line, whose turn then the button. A done
// move steps back: there is nothing left to ask.
import PButton from './PButton.vue'
import PDecision from './PDecision.vue'
import PRoute, { type RouteLeg } from './PRoute.vue'
import type { Move } from './move'

withDefaults(
  defineProps<{
    legs: readonly RouteLeg[]
    move: Move | null
    /** The route's accessible name: "Views of this decision, along its route". */
    label: string
    /** Lines the why keeps before it clips. */
    whyLines?: 1 | 2
  }>(),
  { whyLines: 2 },
)
const tab = defineModel<string>({ required: true })
const emit = defineEmits<{ go: [id: string] }>()
</script>

<template>
  <div :class="['pn-route-move', move && `move-${move.state}`, { 'has-go': move?.go }]" :style="{ '--why-lines': whyLines }">
    <PRoute v-model="tab" :legs="legs" :label="label" />
    <PDecision v-if="move" class="move" compact :state="move.state" :title="move.title" :step="move.step" :eyebrow="move.eyebrow">
      <template v-if="move.why">{{ move.why }}</template>
      <template v-if="move.go" #primary>
        <PButton :variant="move.state === 'waiting' ? 'primary' : 'secondary'" size="sm" :icon="move.go.icon" :icon-right="move.go.icon ? undefined : 'right'" @click="emit('go', move.go.id)">{{ move.go.label }}</PButton>
      </template>
    </PDecision>
  </div>
</template>

<style scoped>
.pn-route-move {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(300px, 460px);
  align-items: center;
  gap: var(--pn-space-5);
}

.move {
  margin-block: 6px;
  padding-block: 10px;
}

.move :deep(.say) {
  flex-basis: 180px;
}

.move :deep(.why) {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: var(--why-lines);
  line-clamp: var(--why-lines);
  overflow: hidden;
}

.move-done .move {
  background: none;
  box-shadow: none;
}

.move-done .move::before {
  display: none;
}

@media (max-width: 1100px) {
  .pn-route-move {
    grid-template-columns: minmax(0, 1fr);
    gap: 0;
  }

  .move {
    margin-block: 0 10px;
  }

  .move-done .move {
    display: none;
  }
}

/* A phone keeps one line for the move: whose turn, then the button that names it. */
@media (max-width: 700px) {
  .move :deep(.why) {
    display: none;
  }

  .move {
    flex-wrap: nowrap;
    padding-block: 8px;
  }

  .has-go .move :deep(.title),
  .has-go .move :deep(.step) {
    display: none;
  }

  .has-go .move :deep(.say) {
    flex: 1 1 auto;
    white-space: nowrap;
  }
}
</style>
