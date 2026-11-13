<script setup lang="ts">
// A paper before it has a review: what intake found, on the page, and the way on
// to setting up the review.
import { computed } from 'vue'
import PButton from '../../../kernel/ui/PButton.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import PPage from '../../../kernel/ui/PPage.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import { useSourceStore } from '../../../kernel/stores/source'
import { buildMarks } from './layers'
import PaperSurface from './PaperSurface.vue'
import type { FactInputs } from './passage'
import { usePaperAnalysis, useSubmission } from './useFacts'
import { useDeskLayers } from './useLayers'

const props = defineProps<{ submissionId: string }>()

const { submission, error } = useSubmission(() => props.submissionId)
const sourceId = computed(() => submission.value?.sources[0]?.source_id ?? null)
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
const setup = computed(() => ({ path: '/review/new', query: { program: submission.value?.submission.program_id, submission: props.submissionId } }))
</script>

<template>
  <PPage class="submission-page" :crumbs="[{ label: 'Reviews', to: '/review' }]" :title="submission?.submission.title ?? 'Paper'" :source-title="!!submission" flush wide compact>
    <template v-if="submission" #meta>
      <span>{{ submission.sources.length }} {{ submission.sources.length === 1 ? 'file' : 'files' }}</span>
      <span>No review yet</span>
    </template>
    <template v-if="submission" #actions>
      <PButton variant="primary" :to="setup">Set up the review</PButton>
    </template>
    <PEmpty v-if="error && !submission" title="Could not load this paper" tone="bad" icon="alert" class="pad">{{ error }}</PEmpty>
    <PSkeleton v-else-if="!submission" :lines="8" class="pad" />
    <PEmpty v-else-if="!sourceId" title="This submission has no files" icon="document" class="pad" />
    <PaperSurface
      v-else
      :source-id="sourceId"
      :layers="layers"
      :marks="marks"
      :inputs="inputs"
      :analysis="analysis"
      :analysis-error="analysisError"
      :who="null"
      @toggle-layer="toggle"
    />
  </PPage>
</template>

<style scoped>
.submission-page {
  flex: none;
  height: 100dvh;
}

.submission-page :deep(.body) {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.pad {
  margin: var(--pn-space-5);
}

@media (max-width: 900px) {
  .submission-page {
    height: calc(100dvh - 56px);
  }
}

@media (max-width: 700px) {
  .submission-page :deep(.head) {
    padding-block: var(--pn-space-2);
    gap: var(--pn-space-1);
  }

  .submission-page :deep(.title) {
    font-size: var(--pn-text-md);
  }
}
</style>
