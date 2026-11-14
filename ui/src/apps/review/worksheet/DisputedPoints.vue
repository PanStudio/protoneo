<script setup lang="ts">
// The splits the form has no question for (spec 09, judging the review):
// scores the venue does not ask and points of the paper the panel left in
// dispute. Your rulings on them go on the record with the signed review.
import { computed } from 'vue'
import { useRecord } from '../../../kernel/record/context'
import { useReview } from './context'
import CruxCard from './CruxCard.vue'
import { looseCruxes } from './cruxes'

const review = useReview()
const record = useRecord()
const loose = computed(() => (review?.sheet.value ? looseCruxes(review.sheet.value) : { criteria: [], claims: [] }))
const criterionTitle = (id: string) => review?.criterion(id)?.title ?? id
const claimTitle = (id: string) => {
  const text = record?.event(id)?.text ?? ''
  return text ? `The point “${text.length > 60 ? `${text.slice(0, 60).trimEnd()}…` : text}”` : 'The disputed point'
}
</script>

<template>
  <section v-if="loose.criteria.length || loose.claims.length" class="disputes" aria-labelledby="ws-disputes">
    <h3 id="ws-disputes">Still in dispute</h3>
    <p class="lede">The panel did not settle these and the form does not ask about them. Rule on them for the record. Your rulings go out with the signed review.</p>
    <CruxCard v-for="id in loose.criteria" :key="`c-${id}`" :crux-id="`criterion:${id}`" :title="criterionTitle(id)" />
    <CruxCard v-for="id in loose.claims" :key="`p-${id}`" :crux-id="`claim:${id}`" :title="claimTitle(id)" />
  </section>
</template>

<style scoped>
.disputes {
  display: grid;
  gap: var(--pn-space-3);
  padding: var(--pn-space-5) 0 var(--pn-space-4);
  border-top: 1px solid var(--pn-border);
}

h3 {
  margin: 0;
  font: 600 var(--pn-text-lg) / 1.25 var(--pn-font-display);
}

.lede {
  max-width: var(--pn-reading-measure);
  margin: 0 0 var(--pn-space-2);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}
</style>
