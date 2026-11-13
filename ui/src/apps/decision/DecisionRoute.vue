<script setup lang="ts">
// Where this decision is and whose move it is (spec 09, path): the route of
// views on the left, the move on the right. The panel leg's stops are its
// phases; the record leg ends on your choice, an ink diamond.
import PButton from '../../kernel/ui/PButton.vue'
import PDecision, { type DecisionState } from '../../kernel/ui/PDecision.vue'
import PRoute, { type RouteLeg } from '../../kernel/ui/PRoute.vue'

export interface DecisionMove {
  state: DecisionState
  title: string
  why: string | null
  step: string | null
  go: { id: 'panel' | 'build' | 'choose'; label: string; icon?: string } | null
}

defineProps<{ legs: readonly RouteLeg[]; move: DecisionMove }>()
const tab = defineModel<string>({ required: true })
const emit = defineEmits<{ go: [] }>()
</script>

<template>
  <div :class="['decision-route', `move-${move.state}`, { 'has-go': move.go }]">
    <PRoute v-model="tab" :legs="legs" label="Views of this decision, along its route" />
    <PDecision class="move" compact :state="move.state" :title="move.title" :step="move.step">
      <template v-if="move.why">{{ move.why }}</template>
      <template v-if="move.go" #primary>
        <PButton :variant="move.state === 'waiting' ? 'primary' : 'secondary'" size="sm" :icon="move.go.icon" :icon-right="move.go.icon ? undefined : 'right'" @click="emit('go')">{{ move.go.label }}</PButton>
      </template>
    </PDecision>
  </div>
</template>

<style scoped>
.decision-route {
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
  -webkit-line-clamp: 2;
  line-clamp: 2;
  overflow: hidden;
}

@media (max-width: 1100px) {
  .decision-route {
    grid-template-columns: minmax(0, 1fr);
    gap: 0;
  }

  .move {
    margin-block: 0 10px;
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

  .has-go .move :deep(.title) {
    display: none;
  }

  .has-go .move :deep(.say) {
    flex: 1 1 auto;
    white-space: nowrap;
  }

  .has-go .move :deep(.step) {
    display: none;
  }
}
</style>
