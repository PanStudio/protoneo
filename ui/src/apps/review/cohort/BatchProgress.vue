<script setup lang="ts">
// A batch while it is unfinished: the machines at work, or, once it stopped,
// your move to resume it. Under that, every paper and where it got to; a
// failure says why in words and keeps the raw code folded.
import { computed, ref } from 'vue'
import { runWords } from '../../../kernel/run/display'
import PButton from '../../../kernel/ui/PButton.vue'
import PDecision from '../../../kernel/ui/PDecision.vue'
import PIcon from '../../../kernel/ui/PIcon.vue'
import PStatus from '../../../kernel/ui/PStatus.vue'
import PWorking from '../../../kernel/ui/PWorking.vue'
import { ITEM_STATUS, type Batch, type BatchItem } from './model'

const props = defineProps<{ batch: Batch; resuming: boolean }>()
const emit = defineEmits<{ resume: [concurrency: number] }>()
const level = ref(1)
const total = computed(() => props.batch.items.length)
const done = computed(() => props.batch.counts.completed ?? 0)
const unfinished = computed(() => props.batch.items.filter((i) => i.status !== 'completed').length)
const TONE: Record<string, string> = { pending: 'pending', running: 'running', completed: 'completed', failed: 'failed', stopped: 'paused' }

const left = computed(() => {
  const c = props.batch.counts
  const parts = [c.failed && `${c.failed} failed`, c.stopped && `${c.stopped} stopped part way`, c.pending && `${c.pending} not started`]
  return parts.filter(Boolean).join(', ')
})

function why(i: BatchItem) {
  return i.error ? runWords('failed', i.error) : {}
}
</script>

<template>
  <section class="prog" aria-labelledby="prog-h">
    <PWorking
      v-if="batch.running"
      :label="`Panels reviewing ${total} ${total === 1 ? 'paper' : 'papers'}`"
      :phase="`${batch.concurrency ?? 1} at a time`"
      :since="batch.createdAt"
      :done="done"
      :total="total"
    />
    <PDecision v-else-if="unfinished" :title="unfinished === 1 ? 'Resume the paper left unfinished' : `Resume the ${unfinished} papers left unfinished`">
      <p class="say">{{ done }} of {{ total }} done<template v-if="left">; {{ left }}</template>.</p>
      <p class="pn-faint">Resuming runs only the unfinished papers. A run that stopped part way continues from its last saved turn, and finished papers keep their reviews.</p>
      <template #secondary>
        <label class="lvl">
          At a time
          <select v-model.number="level" class="pn-input"><option v-for="n in 4" :key="n" :value="n">{{ n }}</option></select>
        </label>
      </template>
      <template #primary>
        <PButton variant="primary" icon="play" :loading="resuming" @click="emit('resume', level)">Resume the batch</PButton>
      </template>
    </PDecision>

    <h2 id="prog-h" class="pn-eyebrow">Every paper</h2>
    <ul class="items">
      <li v-for="i in batch.items" :key="i.itemKey" :class="['item', `is-${i.status}`, { 'pn-open-row': i.jobId }]">
        <span class="name">
          <RouterLink v-if="i.jobId" class="pn-cover" :to="{ name: 'review-job', params: { jobId: i.jobId } }">{{ i.itemKey }}</RouterLink>
          <span v-else>{{ i.itemKey }}</span>
          <span class="file pn-mono">{{ i.inputName }}</span>
        </span>
        <PWorking v-if="i.status === 'running'" inline label="A panel is reading" />
        <PStatus v-else :status="TONE[i.status] ?? i.status" :label="ITEM_STATUS[i.status] ?? i.status" />
        <PIcon v-if="i.jobId" class="pn-chev" name="right" :size="16" />
        <p v-if="why(i).sentence" class="why">{{ why(i).sentence }}</p>
        <details v-if="why(i).detail" class="raw">
          <summary>The raw code</summary>
          <code class="pn-mono">{{ why(i).detail }}</code>
        </details>
        <p v-else-if="i.error && !why(i).sentence" class="why">{{ i.error }}</p>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.prog {
  container-type: inline-size;
}

.pn-decision {
  margin-bottom: var(--pn-rhythm);
}

.pn-working:not(.inline) {
  margin-bottom: var(--pn-rhythm);
}

.say {
  margin: 0 0 var(--pn-space-1);
}

.pn-faint {
  margin: 0;
  max-width: var(--pn-reading-measure);
  font-size: var(--pn-text-sm);
}

.lvl {
  display: inline-flex;
  align-items: center;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-sm);
}

.lvl .pn-input {
  width: auto;
}

.pn-eyebrow {
  margin-bottom: var(--pn-space-2);
}

.items {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 0 var(--pn-gutter);
  margin: 0;
  padding: 0;
  list-style: none;
  border-top: 1px solid var(--pn-border-strong);
}

.item {
  display: grid;
  grid-template-columns: minmax(12ch, 1fr) auto auto;
  align-content: start;
  align-items: baseline;
  gap: 4px var(--pn-space-3);
  padding: var(--pn-space-3) 0;
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.name {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px var(--pn-space-2);
  min-width: 0;
}

.name a,
.name > span:first-child {
  color: var(--pn-text);
  font-weight: 550;
}

.file {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.why,
.raw {
  grid-column: 1 / -1;
  margin: 0;
}

.why {
  color: var(--pn-text-muted);
  line-height: 1.45;
}

.raw summary {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  cursor: pointer;
}

.raw code {
  display: block;
  margin-top: 4px;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  overflow-wrap: anywhere;
}

@container (max-width: 420px) {
  .item {
    grid-template-columns: minmax(0, 1fr);
  }

  .pn-chev {
    display: none;
  }
}
</style>
