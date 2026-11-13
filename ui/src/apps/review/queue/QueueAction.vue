<script setup lang="ts">
// The one next action of a queue row: a link when it leads somewhere, a
// button when it acts on the queue.
import PButton from '../../../kernel/ui/PButton.vue'
import type { QueueItem } from './format'
import { paperAction, type PaperDetails } from './papers'

// `primary` makes it the surface's one ink button (the next paper on Home).
defineProps<{ item: QueueItem; details?: PaperDetails; busy?: boolean; primary?: boolean }>()
defineEmits<{ start: [item: QueueItem]; retry: [item: QueueItem] }>()
</script>

<template>
  <PButton v-if="paperAction(item, details).href" :size="primary ? 'md' : 'sm'" :variant="primary ? 'primary' : undefined" :to="paperAction(item, details).href!">
    {{ paperAction(item, details).label }}
  </PButton>
  <PButton
    v-else
    :size="primary ? 'md' : 'sm'"
    :variant="primary ? 'primary' : undefined"
    :loading="busy"
    @click="item.next_action.kind === 'retry' ? $emit('retry', item) : $emit('start', item)"
  >
    {{ paperAction(item, details).label }}
  </PButton>
</template>
