<script setup lang="ts">
// The one next action of a queue row: a link when it leads somewhere, a
// button when it acts on the queue.
import PButton from '../../../kernel/ui/PButton.vue'
import type { QueueItem } from './format'

defineProps<{ item: QueueItem; busy?: boolean }>()
defineEmits<{ start: [item: QueueItem]; retry: [item: QueueItem] }>()
</script>

<template>
  <PButton v-if="item.next_action.href" variant="primary" size="sm" :to="item.next_action.href">
    {{ item.next_action.label }}
  </PButton>
  <PButton
    v-else
    variant="primary"
    size="sm"
    :loading="busy"
    @click="item.next_action.kind === 'retry' ? $emit('retry', item) : $emit('start', item)"
  >
    {{ item.next_action.label }}
  </PButton>
</template>
