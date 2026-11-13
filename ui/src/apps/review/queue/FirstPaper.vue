<script setup lang="ts">
// Papers before the first paper: the shared first-time layout with the paper's
// route, and, if the panel has no models yet, the setup step that blocks it.
import { computed } from 'vue'
import { useSetupMove } from '../../../kernel/shell/setupMove'
import PButton from '../../../kernel/ui/PButton.vue'
import PFirstTime, { type FirstStop } from '../../../kernel/ui/PFirstTime.vue'
import PIcon from '../../../kernel/ui/PIcon.vue'

defineProps<{ programId: string }>()

const { next, guide } = useSetupMove()
const blocker = computed(() => (next.value && (next.value.id === 'models' || next.value.id === 'seats') && guide.value ? { step: next.value, guide: guide.value } : null))

const STOPS: FirstStop[] = [
  { who: 'you', label: 'Add the paper', body: 'A PDF, or a folder of packets. ProtoNeo reads it before anyone writes a word.' },
  { who: 'machines', label: 'The panel drafts', body: "Model reviewers answer the program's criteria. Each answer shows the passage it rests on and how sure it is." },
  { who: 'you', label: 'You pick the agenda', body: 'The panel stops where its reviewers disagree. You choose what it argues out.' },
  { who: 'you', label: 'You review and sign', body: 'Confirm or rewrite every drafted answer. Only then do you export the venue\u2019s form.' },
]
</script>

<template>
  <PFirstTime eyebrow="Your first paper" :stops="STOPS" route-label="The route every paper walks">
    <template #title>Bring a paper. The panel drafts; <em>you decide.</em></template>
    Add a PDF and the program that holds the venue's criteria. Machine work stays in pencil until you confirm it in ink,
    and nothing leaves as your review without you.
    <template #actions>
      <PButton variant="primary" size="lg" icon="plus" :to="{ name: 'review-new', query: { program: programId || undefined } }">Add your first paper</PButton>
      <PButton variant="ghost" :to="{ name: 'review-programs' }">See the programs</PButton>
    </template>
    <template v-if="blocker" #notice>
      <RouterLink class="blocker" :to="blocker.step.actionTo">
        <PIcon name="alert" :size="16" />
        <span><strong>Before the panel can read:</strong> {{ blocker.guide.instruction }}</span>
        <PIcon class="arrow" name="right" :size="14" />
      </RouterLink>
    </template>
  </PFirstTime>
</template>

<style scoped>
.blocker {
  display: grid;
  grid-template-columns: auto 1fr auto;
  align-items: start;
  gap: var(--pn-space-3);
  max-width: 52ch;
  margin-top: var(--pn-space-3);
  padding: var(--pn-space-3) var(--pn-space-4);
  border: 1px solid var(--pn-warn);
  border-radius: var(--pn-radius-md);
  background: var(--pn-warn-soft);
  color: var(--pn-text);
  font-size: var(--pn-text-sm);
  text-decoration: none;
  transition: border-color var(--pn-dur-1), transform var(--pn-dur-1) var(--pn-ease-out);
}

.blocker > :first-child {
  margin-top: 2px;
  color: var(--pn-warn);
}

.blocker .arrow {
  align-self: center;
  color: var(--pn-text-muted);
  transition: transform var(--pn-dur-1) var(--pn-ease-out);
}

.blocker:hover .arrow,
.blocker:focus-visible .arrow {
  transform: translateX(3px);
}

.blocker:focus-visible {
  outline: 2px solid var(--pn-ink);
  outline-offset: 2px;
}
</style>
