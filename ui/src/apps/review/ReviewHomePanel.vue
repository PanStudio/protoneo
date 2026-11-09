<script setup lang="ts">
// The review app's panel on the kernel home page: the papers across every
// program's queue that are waiting for the human.
import { onMounted, shallowRef } from 'vue'
import { ApiError } from '../../kernel/api/problem'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import { stageStatus, type QueueOverview } from './queue/format'
import QueueAction from './queue/QueueAction.vue'
import { useQueueStore } from './queue/store'

const queue = useQueueStore()
const overview = shallowRef<QueueOverview | null>(null)
const error = shallowRef<string | null>(null)

onMounted(async () => {
  try {
    overview.value = await queue.overview()
  } catch (cause) {
    if (!(cause instanceof ApiError)) throw cause
    error.value = cause.detail ?? cause.message
  }
})
</script>

<template>
  <section class="panel" aria-labelledby="rev-h">
    <div class="top">
      <div class="col">
        <h1 id="rev-h">Reviews</h1>
        <p class="pn-muted">A panel reads the work against the program's criteria, argues over evidence, and reports with every claim traced to the source.</p>
      </div>
      <PButton size="lg" icon="plus" :to="{ name: 'review-new' }">New review</PButton>
      <PButton variant="primary" size="lg" :to="{ name: 'review-queue' }">Open queue</PButton>
    </div>

    <div>
      <div class="sub">
        <h2>Needs you</h2>
        <RouterLink :to="{ name: 'review-queue' }">Whole queue</RouterLink>
      </div>
      <PEmpty v-if="error" title="Could not load the queue" tone="bad" icon="alert">{{ error }}</PEmpty>
      <PSkeleton v-else-if="!overview" :lines="3" />
      <PEmpty v-else-if="!overview.needs_you.length" title="Nothing is waiting for you" icon="document">
        Papers land here when their agenda or your review is ready.
      </PEmpty>
      <ul v-else class="rows">
        <li v-for="item in overview.needs_you" :key="item.submission_id" class="row">
          <div class="title">
            <span class="name">{{ item.title || item.packet_key }}</span>
            <span class="pn-faint pn-mono">{{ item.packet_key }}</span>
          </div>
          <PStatus v-bind="stageStatus(item.stage)" />
          <QueueAction :item="item" />
        </li>
      </ul>
    </div>
  </section>
</template>

<style scoped>
.panel {
  display: flex;
  flex-direction: column;
  gap: 36px;
}

.top {
  display: flex;
  gap: 12px;
  align-items: flex-end;
  flex-wrap: wrap;
}

.col {
  flex: 1;
  min-width: min(100%, 360px);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

h1 {
  font-size: var(--pn-text-2xl);
  letter-spacing: -0.03em;
}

.sub {
  display: flex;
  align-items: baseline;
  gap: 12px;
  padding-bottom: 8px;
  border-bottom: 2px solid var(--pn-text);
}

.sub h2 {
  font-size: var(--pn-text-lg);
  flex: 1;
}

.sub a {
  font-size: var(--pn-text-sm);
}

.rows {
  list-style: none;
  margin: 0;
  padding: 0;
}

.row {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  padding: 12px 0;
  border-bottom: 1px solid var(--pn-border);
}

.title {
  flex: 1;
  min-width: min(100%, 280px);
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.name {
  font-weight: 500;
}
</style>
