<script setup lang="ts">
// Which PanCode agent runs the next turn: the main agent or a writer such as PanWrite's.
import { computed } from 'vue'
import PSelect from '../../kernel/ui/PSelect.vue'
import { useWriteStore } from './store'

defineProps<{ disabled?: boolean }>()
const write = useWriteStore()
const options = computed(() => [
  { value: 'main', label: 'PanCode main agent' },
  ...write.writers.map((w) => ({ value: w.id, label: w.name })),
])
</script>

<template>
  <PSelect v-if="write.writers.length" v-model="write.writer" class="writer" label="Writer" :options="options" :disabled="disabled" />
</template>

<style scoped>
.writer {
  max-width: 20rem;
}
</style>
