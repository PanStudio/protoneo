<script setup lang="ts">
// Each item of a batch as it runs: waiting, reviewing, done, failed or
// stopped, with a link to its review. A stopped batch can be resumed.
import { computed, ref } from 'vue'
import PButton from '../../../kernel/ui/PButton.vue'
import PProgress from '../../../kernel/ui/PProgress.vue'
import PStatus from '../../../kernel/ui/PStatus.vue'
import { ITEM_STATUS, type Batch } from './model'

const props = defineProps<{ batch: Batch; resuming: boolean }>()
const emit = defineEmits<{ resume: [concurrency: number] }>()
const level = ref(1)
const total = computed(() => props.batch.items.length)
const done = computed(() => props.batch.counts.completed ?? 0)
const unfinished = computed(() => props.batch.items.some((i) => i.status !== 'completed'))
const TONE: Record<string, string> = { pending: 'pending', running: 'running', completed: 'completed', failed: 'failed', stopped: 'paused' }
</script>

<template>
  <section class="prog" aria-labelledby="prog-h">
    <div class="head">
      <h2 id="prog-h">Progress</h2>
      <span v-if="batch.running" class="pn-faint">{{ batch.concurrency ?? 1 }} at a time</span>
      <span class="grow" />
      <template v-if="!batch.running && unfinished">
        <label class="lvl">
          At a time
          <select v-model.number="level" class="pn-input"><option v-for="n in 4" :key="n" :value="n">{{ n }}</option></select>
        </label>
        <PButton variant="primary" size="sm" icon="play" :loading="resuming" @click="emit('resume', level)">Resume the batch</PButton>
      </template>
    </div>
    <PProgress label="Papers completed" :done="done" :total="total" />
    <ul class="items">
      <li v-for="i in batch.items" :key="i.itemKey">
        <PProgress v-if="i.status === 'running'" label="Panel at work" class="item-progress" />
        <PStatus v-else :status="TONE[i.status] ?? i.status" :label="ITEM_STATUS[i.status] ?? i.status" />
        <span class="name">
          <RouterLink v-if="i.jobId" :to="{ name: 'review-job', params: { jobId: i.jobId } }">{{ i.itemKey }}</RouterLink>
          <span v-else>{{ i.itemKey }}</span>
          <span class="pn-mono pn-faint">{{ i.inputName }}</span>
        </span>
        <span v-if="i.error" class="err">{{ i.error }}</span>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.prog {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.head {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
  padding-top: 10px;
  border-top: 1px solid var(--pn-border-strong);
}

h2 {
  font-size: var(--pn-text-lg);
}

.grow {
  flex: 1;
}

.lvl {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: var(--pn-text-sm);
}

.lvl .pn-input {
  width: auto;
}

.items {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 0 32px;
}

.items li {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px 12px;
  padding: 8px 0;
  border-top: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.name {
  display: inline-flex;
  gap: 8px;
  flex-wrap: wrap;
}

.name a {
  color: var(--pn-text);
  font-weight: 500;
}

.err {
  flex-basis: 100%;
  color: var(--pn-danger);
  overflow-wrap: anywhere;
}
.item-progress { flex: 1 1 180px; }
.pn-mono { font-size: var(--pn-text-xs); }
@media (max-width: 600px) {
  .items { grid-template-columns: minmax(0, 1fr); }
}
</style>
