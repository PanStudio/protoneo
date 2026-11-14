<script setup lang="ts">
// An item the server says is not there (404). Not an error the human caused or can
// fix here, so it reads as a calm decision, like the NotFound page, not an alarm
// with a retry that cannot help.
import { useRoute, type RouteLocationRaw } from 'vue-router'
import PButton from './PButton.vue'
import PDecision from './PDecision.vue'

interface Way {
  label: string
  to: RouteLocationRaw
}

withDefaults(defineProps<{ what: string; back: Way; also?: Way | null; untouched?: string }>(), {
  also: null,
  untouched: 'Everything else you made is untouched.',
})
const route = useRoute()
</script>

<template>
  <div class="gone">
    <PDecision :title="`This ${what} is not here`" eyebrow="Nothing at this address">
      No {{ what }} has the address <code class="addr">{{ route.path }}</code>. It may have been deleted, or the link came
      from another ProtoNeo home. {{ untouched }}
      <template v-if="also" #secondary>
        <PButton variant="ghost" :to="also.to">{{ also.label }}</PButton>
      </template>
      <template #primary>
        <PButton variant="primary" :to="back.to">{{ back.label }}</PButton>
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
