<script setup lang="ts">
// An item the server says is not there (404). Not an error the human caused or can
// fix here, so it reads as a calm decision, like the NotFound page, not an alarm.
import { useRoute, type RouteLocationRaw } from 'vue-router'
import PButton from '../../kernel/ui/PButton.vue'
import PDecision from '../../kernel/ui/PDecision.vue'

withDefaults(defineProps<{ what: string; list?: { label: string; to: RouteLocationRaw } }>(), {
  list: () => ({ label: 'All reviews', to: { name: 'review-list' } }),
})
const route = useRoute()
</script>

<template>
  <div class="gone">
    <PDecision :title="`This ${what} is not here`" eyebrow="Nothing at this address">
      No {{ what }} has the address <code class="addr">{{ route.path }}</code>. It may have been deleted, or the link came
      from another ProtoNeo home. Your other papers and reviews are untouched.
      <template #secondary>
        <PButton variant="ghost" :to="list.to">{{ list.label }}</PButton>
      </template>
      <template #primary>
        <PButton variant="primary" :to="{ name: 'review-queue' }">Open papers</PButton>
      </template>
    </PDecision>
  </div>
</template>

<style scoped>
.gone {
  max-width: 880px;
  padding: var(--pn-space-7) var(--pn-page-pad);
}

.gone.flat {
  padding: 0;
}

.addr {
  font-family: var(--pn-font-mono);
  font-size: 0.9em;
  padding: 1px 6px;
  border: 1px dashed var(--pn-pencil-line);
  border-radius: var(--pn-radius-sm);
  text-decoration: line-through;
  text-decoration-color: var(--pn-text-faint);
  overflow-wrap: anywhere;
}
</style>
