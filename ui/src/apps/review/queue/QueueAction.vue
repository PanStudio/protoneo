<script setup lang="ts">
// The one next action of a queue row: a link when it leads somewhere, a
// button when it acts on the queue.
import PButton from '../../../kernel/ui/PButton.vue'
import type { QueueItem } from './format'
import { paperAction, type PaperDetails } from './papers'

defineProps<{ item: QueueItem; details?: PaperDetails; busy?: boolean }>()
defineEmits<{ start: [item: QueueItem]; retry: [item: QueueItem] }>()
</script>

<template>
  <PButton v-if="paperAction(item, details).href" size="sm" :to="paperAction(item, details).href!">
    {{ paperAction(item, details).label }}
  </PButton>
  <PButton
    v-else
    size="sm"
    :loading="busy"
    @click="item.next_action.kind === 'retry' ? $emit('retry', item) : $emit('start', item)"
  >
    {{ paperAction(item, details).label }}
  </PButton>
</template>
