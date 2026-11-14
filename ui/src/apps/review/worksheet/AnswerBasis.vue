<script setup lang="ts">
// Where a draft's evidence came from (spec 09): the seats whose points its
// passages came through, set beside the writer's name. The quote check is the
// grounding line under the draft; this says whose reading it was.
import { computed } from 'vue'
import { useRecord } from '../../../kernel/record/context'
import type { WorksheetField } from './api'
import { useReview } from './context'
import { answerBasis } from './judging'

const props = defineProps<{ field: WorksheetField }>()
const record = useRecord()
const review = useReview()
const basis = computed(() => answerBasis(props.field, (id) => record?.event(id)?.speaker ?? null, review?.sheet.value?.cruxes ?? []))
const said = computed(() => {
  const names = basis.value.seats.map((s) => record?.roster.short(s) ?? s)
  return names.length ? `Drawn from the points of ${names.join(', ')}` : ''
})
</script>

<template>
  <span v-if="basis.seats.length" class="basis" :title="said">
    <span class="pn-sr-only">{{ said }}</span>
    <span class="from" aria-hidden="true">from</span>
    <span v-for="s in basis.seats" :key="s" class="seat" aria-hidden="true">
      <i :style="{ background: record?.roster.color(s) }" />{{ record?.roster.short(s) ?? s }}
    </span>
  </span>
</template>

<style scoped>
.basis {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 2px 8px;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.from {
  color: var(--pn-text-faint);
  font-style: italic;
  font-family: var(--pn-font-display);
}

.seat {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  white-space: nowrap;
}

.seat i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}
</style>
