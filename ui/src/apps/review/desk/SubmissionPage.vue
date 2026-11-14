<script setup lang="ts">
// A paper before it has a review: what intake found, on the page, and the way on
// to setting up the review. Intake is machine work; the one move that is yours,
// setting up the review, is the decision bar above the paper.
import { computed, watch } from 'vue'
import PButton from '../../../kernel/ui/PButton.vue'
import PDecision from '../../../kernel/ui/PDecision.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import GoneState from '../GoneState.vue'
import PPage from '../../../kernel/ui/PPage.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import { useSourceStore } from '../../../kernel/stores/source'
import { buildMarks } from './layers'
import PaperSurface from './PaperSurface.vue'
import type { FactInputs } from './passage'
import { usePaperAnalysis, useSubmission } from './useFacts'
import { useDeskLayers } from './useLayers'

const props = defineProps<{ submissionId: string }>()

const { submission, error, missing } = useSubmission(() => props.submissionId)
const sourceId = computed(() => submission.value?.sources[0]?.source_id ?? null)
// The submission names its paper's type, so a PDF starts on its way before the source row does.
watch(sourceId, (id) => id && submission.value?.sources[0]?.mime === 'application/pdf' && useSourceStore(id).warmFile())
const { analysis, error: analysisError } = usePaperAnalysis(sourceId)
const compliance = computed(() => submission.value?.compliance ?? null)
const objects = computed(() => (sourceId.value ? useSourceStore(sourceId.value).structure.objects : []))

const marks = computed(() =>
  sourceId.value
    ? buildMarks({ sourceId: sourceId.value, ledger: [], who: null, cruxes: [], compliance: compliance.value, objects: objects.value, analysis: analysis.value, fresh: new Set() })
    : [],
)
const { layers, toggle } = useDeskLayers(['compliance', 'objects', 'graph'], marks, false)
const inputs = computed<FactInputs>(() => ({
  sourceId: sourceId.value ?? '',
  ledger: [],
  cruxes: [],
  snapshot: null,
  criteria: [],
  analysis: analysis.value,
  compliance: compliance.value,
}))
const checks = computed(() => compliance.value?.checks ?? [])
const weigh = computed(() => checks.value.filter((c) => c.status === 'fail' || c.status === 'warn').length)
const found = computed(() => {
  if (!checks.value.length) return 'Intake has read the paper.'
  const passed = checks.value.length - weigh.value
  return `Intake passed ${passed} of ${checks.value.length} checks${weigh.value ? `; ${weigh.value} ${weigh.value === 1 ? 'is' : 'are'} yours to weigh, marked on the page` : ''}.`
})
const setup = computed(() => ({ path: '/review/new', query: { program: submission.value?.submission.program_id, submission: props.submissionId } }))
</script>

<template>
  <PPage class="submission-page" :crumbs="[{ label: 'Reviews', to: '/review' }]" :title="submission?.submission.title ?? 'Paper'" source-title flush wide compact>
    <!-- The meta line holds its row from the first paint so the page does not drop when it arrives. -->
    <template #meta>
      <template v-if="submission">
        <span>{{ submission.sources.length }} {{ submission.sources.length === 1 ? 'file' : 'files' }}</span>
        <span>No review yet</span>
      </template>
      <span v-else aria-hidden="true">&nbsp;</span>
    </template>
    <GoneState v-if="missing && !submission" what="paper" />
    <PEmpty v-else-if="error && !submission" title="Could not load this paper" tone="bad" icon="alert" class="pad">{{ error }}</PEmpty>
    <PSkeleton v-else-if="!submission" :lines="8" class="pad" />
    <PEmpty v-else-if="!sourceId" title="This submission has no files" icon="document" class="pad" />
    <template v-else>
      <PDecision class="move" title="Set up the review" compact>
        {{ found }} Nothing reads it until you choose a panel and start.
        <template #primary><PButton variant="primary" icon="right" :to="setup">Set up the review</PButton></template>
      </PDecision>
      <PaperSurface
        :source-id="sourceId"
        :layers="layers"
        :marks="marks"
        :inputs="inputs"
        :analysis="analysis"
        :analysis-error="analysisError"
        :who="null"
        @toggle-layer="toggle"
      />
    </template>
  </PPage>
</template>

<style scoped>
.submission-page {
  flex: none;
  height: calc(100dvh - var(--pn-drive-h));
}

.submission-page :deep(.body) {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.pad {
  margin: var(--pn-space-5);
}

.move {
  flex: none;
  margin: var(--pn-space-2) var(--pn-space-4);
}

@media (max-width: 700px) {
  .submission-page :deep(.head) {
    padding-block: var(--pn-space-2);
    gap: var(--pn-space-1);
  }

  .submission-page :deep(.title) {
    font-size: var(--pn-text-md);
  }

  /* The button says the decision; one line keeps the paper in view. */
  .move {
    flex-wrap: nowrap;
    padding-block: var(--pn-space-2);
  }

  .move :deep(.why),
  .move :deep(.title) {
    display: none;
  }

  .move :deep(.say) {
    flex: 1 1 auto;
    white-space: nowrap;
  }
}
</style>
