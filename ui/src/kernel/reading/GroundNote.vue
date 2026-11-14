<script setup lang="ts">
// A quote the room could not find, said plainly over the page: the check's own
// shape and words, where the cited passage is, then the quote as quoted, so it
// is read as the citation's words and not the source's.
import VerifyMark from '../record/VerifyMark.vue'
import { useSourceNoun } from '../record/verify'
import PButton from '../ui/PButton.vue'
import type { Unplaced } from './ground'

defineProps<{ note: Unplaced }>()
const emit = defineEmits<{ close: [] }>()
const noun = useSourceNoun()
</script>

<template>
  <div class="unplaced" role="status">
    <VerifyMark status="unverified" class="mark" />
    <PButton class="close" variant="ghost" size="sm" icon="close" label="Dismiss" @click="emit('close')" />
    <p class="where">
      {{ note.known ? `The passage it cites${note.page === null ? '' : `, on p. ${note.page},`} is outlined.` : `The passage it cites is not in this ${noun()}.` }}
    </p>
    <q class="quote pn-source">{{ note.quote }}</q>
  </div>
</template>

<style scoped>
.unplaced {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--pn-space-1) var(--pn-space-2);
  padding: var(--pn-space-2) var(--pn-space-2) var(--pn-space-3) var(--pn-space-3);
  border: 1px solid var(--pn-warn);
  border-radius: var(--pn-radius);
  background: var(--pn-surface-raised);
  box-shadow: var(--pn-shadow-sheet);
  font-size: var(--pn-text-sm);
  animation: drop var(--pn-dur-3) var(--pn-ease-out) both;
}

.mark {
  justify-self: start;
}

.where,
.quote {
  grid-column: 1 / -1;
  margin: 0;
}

.where {
  color: var(--pn-text-muted);
}

.quote {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  line-clamp: 3;
  overflow: hidden;
  font-style: italic;
  line-height: 1.45;
}

@keyframes drop {
  from {
    opacity: 0;
    transform: translateY(-4px);
  }
}
</style>
